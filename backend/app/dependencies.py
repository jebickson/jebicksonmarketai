from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .auth import Identity, account_status, require_admin

bearer = HTTPBearer(auto_error=False)


def identity(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    who = request.app.state.auth.verify("Bearer " + credentials.credentials if credentials else None)
    request.state.actor = who.id
    with request.app.state.db.transaction(write=True) as session:
        account_status(session, who)
    return who


CurrentUser = Annotated[Identity, Depends(identity)]


def admin(who: CurrentUser):
    require_admin(who)
    return who


Admin = Annotated[Identity, Depends(admin)]
