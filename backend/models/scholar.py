import uuid
try:
    from sqlalchemy import Column, String, Integer, Text
    from sqlalchemy.orm import relationship
except ImportError:
    Column = String = Integer = Text = relationship = lambda *a, **kw: None

from backend.models.base import TimeStampedModel


class Scholar(TimeStampedModel):
    """
    Represents a canonical classical Hadith critic (Imam of Jarh wa Ta'dil)
    such as Yahya ibn Ma'in, Ahmad ibn Hanbal, Al-Bukhari, Abu Hatim al-Razi,
    Ibn Adi, Al-Daraqutni, Al-Mizzi, Al-Dhahabi, or Ibn Hajar al-Asqalani.
    """
    __tablename__ = "scholars"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    canonical_name_arabic = Column(String(255), nullable=False, unique=True, index=True)
    canonical_name_english = Column(String(255), nullable=False, index=True)
    kunya_arabic = Column(String(128), nullable=True)
    death_year_hijri = Column(Integer, nullable=True, index=True)
    critical_methodology_tier = Column(
        String(64),
        nullable=True,
        default="moderate"
    )  # e.g., mutashaddid (strict), mu'tadil (moderate), mutasahil (lenient)
    biography_notes = Column(Text, nullable=True)

    statements = relationship("ScholarlyStatement", back_populates="scholar")

    def __repr__(self) -> str:
        return f"<Scholar id={self.id} name={self.canonical_name_english} d={self.death_year_hijri}>"
