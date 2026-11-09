from datetime import datetime, timezone
from sqlalchemy import Column, DateTime
from backend.database import Base


class TimeStampedModel(Base):
    """
    Abstract base model that automatically provides UTC timestamp tracking.
    """
    __abstract__ = True

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )
