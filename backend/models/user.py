import uuid
from sqlalchemy import Column, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from backend.models.base import TimeStampedModel


class User(TimeStampedModel):
    """
    1. users:
    Represents system users, including academic researchers and administrative book uploaders.
    Role-based access control enforces read-only access for regular users and upload permissions for admins.
    """
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    role = Column(String(32), default="viewer", nullable=False, index=True)  # admin, researcher, viewer
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    # Relationships
    bookmarks = relationship("Bookmark", back_populates="user", cascade="all, delete-orphan")
    search_queries = relationship("SearchHistory", back_populates="user", cascade="all, delete-orphan")
    index_jobs = relationship("IndexJob", back_populates="initiated_by_user")
    api_activities = relationship("ApiUsage", back_populates="user")

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} role={self.role}>"
