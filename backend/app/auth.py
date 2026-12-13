import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .errors import ApiError
from .models import Portfolio, Profile, UserSettings, Watchlist, now, utc


@dataclass(frozen=True)
class Identity:
    id: str
    demo: bool
    email: str | None = None
    admin: bool = False


class Auth:
    def __init__(self, settings):
        self.settings = settings
        self.secret = settings.demo_secret or secrets.token_urlsafe(48)
        self.http = httpx.Client(timeout=5, follow_redirects=False)

    def issue_demo(self, user_id):
        return jwt.encode({"sub": user_id, "iss": "jebitrade-demo", "aud": "jebitrade", "exp": now() + timedelta(days=2)}, self.secret, algorithm="HS256")

    def verify(self, authorization):
        if not authorization or not authorization.startswith("Bearer ") or len(authorization) > 8192:
            raise ApiError(401, "authentication_required", "A valid session is required.")
        token = authorization[7:]
        try:
            jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise ApiError(401, "invalid_session", "This session has expired or is invalid.") from None
        try:
            claims = jwt.decode(token, self.secret, algorithms=["HS256"], issuer="jebitrade-demo", audience="jebitrade", options={"require": ["sub", "exp"]})
            if self.settings.enable_demo:
                return Identity(str(UUID(claims["sub"])), demo=True)
        except (jwt.PyJWTError, ValueError):
            pass
        try:
            claims = jwt.decode(token, options={"verify_signature": False})
            if claims.get("iss") == "jebitrade-demo":
                raise ApiError(401, "invalid_session", "This session has expired or is invalid.")
        except jwt.PyJWTError:
            raise ApiError(401, "invalid_session", "This session has expired or is invalid.") from None
        if self.settings.supabase_url:
            try:
                response = self.http.get(self.settings.supabase_url.rstrip("/") + "/auth/v1/user", headers={
                    "apikey": self.settings.supabase_publishable_key,
                    "Authorization": authorization,
                })
                if response.status_code == 429 or response.status_code >= 500:
                    raise ApiError(503, "auth_unavailable", "Authentication service is temporarily unavailable.")
                if response.status_code == 200:
                    user = response.json()
                    if user.get("email_confirmed_at"):
                        user_id = str(UUID(user["id"]))
                        return Identity(user_id, demo=False, email=user.get("email"), admin=user_id in self.settings.admins)
            except httpx.HTTPError:
                raise ApiError(503, "auth_unavailable", "Authentication service is temporarily unavailable.") from None
            except (ValueError, KeyError, TypeError):
                pass
        raise ApiError(401, "invalid_session", "This session has expired or is invalid.")


def ensure_account(session, identity):
    profile = session.get(Profile, identity.id)
    if not profile:
        insert = sqlite_insert if session.bind.dialect.name == "sqlite" else pg_insert
        result = session.execute(insert(Profile).values(
            id=identity.id, email=identity.email, is_demo=identity.demo, display_name="Demo trader" if identity.demo else "Trader",
        ).on_conflict_do_nothing(index_elements=["id"]))
        if result.rowcount:
            session.add_all([Portfolio(user_id=identity.id), UserSettings(user_id=identity.id), Watchlist(user_id=identity.id)])
            session.flush()
        profile = session.get(Profile, identity.id)
    if not profile.active or profile.is_demo != identity.demo:
        raise ApiError(403, "account_unavailable", "This account is unavailable.")
    return profile


def account_status(session, identity):
    profile = ensure_account(session, identity)
    last_seen = utc(profile.last_seen)
    if now() - last_seen > timedelta(minutes=5):
        profile.last_seen = now()
    return profile


def require_admin(identity):
    if identity.demo or not identity.admin:
        raise ApiError(403, "admin_required", "Administrator permission is required.")

