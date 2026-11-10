import logging
from typing import Generator
try:
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import declarative_base, sessionmaker, Session
except ImportError:
    create_engine = text = None
    sessionmaker = Session = None
    def declarative_base():
        class MockBase:
            __tablename__ = ""
        return MockBase

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

database_url = settings.get_database_url()

# Configure SQLAlchemy engine with resilient connection pool parameters
# SQLite fallback support if sqlite:// is passed for unit tests
connect_args = {}
if create_engine is not None:
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        engine = create_engine(
            database_url,
            connect_args=connect_args
        )
    else:
        try:
            engine = create_engine(
                database_url,
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_pre_ping=settings.DB_POOL_PRE_PING,
                pool_timeout=settings.DB_POOL_TIMEOUT,
                connect_args=connect_args
            )
        except ModuleNotFoundError:
            logger.warning("PostgreSQL driver (psycopg2) not installed in current environment; using SQLite in-memory engine fallback.")
            engine = create_engine(
                "sqlite:///:memory:",
                connect_args={"check_same_thread": False}
            )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
else:
    engine = None
    SessionLocal = None

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a SQLAlchemy database session per request
    and guarantees its closure upon request completion.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> bool:
    """
    Performs a lightweight query (SELECT 1) to verify database connectivity.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning(f"Database health check failed: {exc}")
        return False
