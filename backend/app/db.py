from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class Database:
    def __init__(self, url: str):
        self.sqlite = url.startswith("sqlite:")
        options = {"pool_pre_ping": True}
        if self.sqlite:
            options["connect_args"] = {"check_same_thread": False, "timeout": 12}
            if ":memory:" in url:
                options["poolclass"] = StaticPool
        else:
            options["pool_timeout"] = 6
            options["connect_args"] = {"connect_timeout": 6, "gssencmode": "disable"}
        self.engine = create_engine(url, **options)
        if self.sqlite:
            @event.listens_for(self.engine, "connect")
            def configure(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
        else:
            @event.listens_for(self.engine, "connect")
            def configure_postgres(connection, _):
                previous = connection.autocommit
                connection.autocommit = True
                try:
                    with connection.cursor() as cursor:
                        cursor.execute("SET TIME ZONE 'UTC'; SET statement_timeout = '10s'; SET lock_timeout = '8s'")
                finally:
                    connection.autocommit = previous
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def transaction(self, write=False):
        with self.sessions.begin() as session:
            if write and self.sqlite:
                session.execute(text("BEGIN IMMEDIATE"))
            yield session
