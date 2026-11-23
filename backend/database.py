from contextlib import contextmanager
import logging
import os
import threading
import time
from typing import Generator, Optional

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

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    _HAS_PSYCOPG3 = True
except ImportError:
    psycopg = None  # type: ignore
    dict_row = None  # type: ignore
    ConnectionPool = None  # type: ignore
    _HAS_PSYCOPG3 = False

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

database_url = settings.get_database_url()


def get_psycopg_dsn(raw_url: Optional[str] = None) -> Optional[str]:
    """
    Converts a DATABASE_URL into a standard libpq / psycopg v3 DSN with SSL enforced
    for Neon PostgreSQL pooled endpoints. Returns None for SQLite URLs.
    """
    url = (raw_url or os.getenv("DATABASE_URL") or settings.DATABASE_URL or "").strip()
    if not url:
        # Fall back to configured settings URL unless SQLite
        candidate = settings.get_database_url()
        if candidate.startswith("sqlite"):
            return None
        url = candidate

    if url.startswith("sqlite"):
        return None
    if url.startswith("postgresql+psycopg2://"):
        url = "postgresql://" + url[len("postgresql+psycopg2://"):]
    elif url.startswith("postgresql+psycopg://"):
        url = "postgresql://" + url[len("postgresql+psycopg://"):]
    elif url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]

    # Enforce SSL for Neon / remote PostgreSQL unless explicitly disabled for local dev
    is_local = any(host in url for host in ("@localhost", "@127.0.0.1", "@postgres:"))
    if "sslmode=" not in url and not is_local:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


# ---------------------------------------------------------------------------
# psycopg (v3) Connection Pool for Neon PostgreSQL (scale-to-zero resilient)
# ---------------------------------------------------------------------------
_psycopg_pool: Optional["ConnectionPool"] = None
_psycopg_pool_lock = threading.Lock()


def get_psycopg_pool() -> Optional["ConnectionPool"]:
    """
    Lazily initializes a psycopg (v3) ConnectionPool against Neon's pooled DATABASE_URL
    with SSL required and automatic connection health checks (`check_connection`) so
    Neon scale-to-zero wakeups reconnect cleanly without crashing requests.
    """
    global _psycopg_pool
    if not _HAS_PSYCOPG3:
        return None

    dsn = get_psycopg_dsn()
    if not dsn:
        return None

    if _psycopg_pool is not None:
        return _psycopg_pool

    with _psycopg_pool_lock:
        if _psycopg_pool is not None:
            return _psycopg_pool
        try:
            _psycopg_pool = ConnectionPool(
                conninfo=dsn,
                min_size=1,
                max_size=max(2, min(settings.DB_POOL_SIZE, 6)),
                timeout=30.0,
                max_idle=240.0,  # Recycle connections before Neon idle suspension
                reconnect_timeout=30.0,
                check=ConnectionPool.check_connection,
                kwargs={
                    "row_factory": dict_row,
                    "connect_timeout": 15,
                    "keepalives": 1,
                    "keepalives_idle": 30,
                    "keepalives_interval": 10,
                    "keepalives_count": 3,
                },
                open=True,
            )
            logger.info("Initialized psycopg v3 ConnectionPool for Neon PostgreSQL")
        except Exception as exc:
            logger.warning("Could not initialize psycopg v3 pool (will retry on demand): %s", exc)
            _psycopg_pool = None
    return _psycopg_pool


@contextmanager
def get_psycopg_conn():
    """
    Yields a healthy psycopg v3 connection from the pool, automatically retrying once
    if Neon was waking from scale-to-zero suspension.
    """
    pool = get_psycopg_pool()
    if pool is None:
        raise RuntimeError("psycopg v3 connection pool is not available for the current database configuration.")

    last_exc: Optional[Exception] = None
    for attempt in range(2):
        try:
            with pool.connection(timeout=30.0) as conn:
                yield conn
                return
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                logger.warning("Neon connection interrupted (scale-to-zero wakeup?); retrying once: %s", exc)
                time.sleep(0.35)
                continue
            raise
    if last_exc is not None:
        raise last_exc


def close_db_pool() -> None:
    """Gracefully closes the psycopg v3 connection pool during FastAPI shutdown."""
    global _psycopg_pool
    with _psycopg_pool_lock:
        if _psycopg_pool is not None:
            try:
                _psycopg_pool.close()
            except Exception as exc:
                logger.warning("Error closing psycopg pool: %s", exc)
            _psycopg_pool = None


# ---------------------------------------------------------------------------
# SQLAlchemy Engine (preserved for ORM models, Alembic, and local SQLite tests)
# ---------------------------------------------------------------------------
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
                pool_recycle=240,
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
    Performs a lightweight query (`SELECT 1`) to verify Neon PostgreSQL connectivity
    (and wake Neon from scale-to-zero if needed).
    """
    pool = get_psycopg_pool()
    if pool is not None:
        try:
            with get_psycopg_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    cur.fetchone()
            return True
        except Exception as exc:
            logger.warning("psycopg v3 health check failed: %s", exc)

    try:
        if engine is None:
            return False
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database health check failed: %s", exc)
        return False
