from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from sqlalchemy.engine import make_url


def create_database_engine(settings: Settings) -> Engine:
    database_url = settings.database_url
    try:
        url = make_url(database_url)
    except ArgumentError:
        raise ValueError("DATABASE_URL is invalid.") from None
    if url.drivername == "sqlite":
        connect_args = {"check_same_thread": False}
    elif url.drivername.startswith("postgresql"):
        connect_args = {}
    else:
        raise ValueError("DATABASE_URL must use SQLite or PostgreSQL.")

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args=connect_args,
    )
    if url.drivername == "sqlite":
        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


settings = get_settings()
engine = create_database_engine(settings)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
