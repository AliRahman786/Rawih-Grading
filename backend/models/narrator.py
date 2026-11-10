import uuid
from typing import Optional
from sqlalchemy import Column, String, Integer, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from backend.models.base import TimeStampedModel



class Narrator(TimeStampedModel):
    """
    5. narrators:
    Central canonical registry for Hadith narrators (Ruwat) examined in Asma-ur-Rijal literature.
    Maintains canonical Arabic and transliterated names, lineage, Kunya, Tabaqah (generation),
    and historical lifespans.
    """
    __tablename__ = "narrators"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    canonical_name_arabic = Column(String(255), nullable=False, index=True)
    canonical_name_english = Column(String(255), nullable=False, index=True)
    normalized_search_name = Column(String(255), nullable=True, index=True)  # Normalized Arabic name
    normalized_search_translit = Column(String(255), nullable=True, index=True)  # Normalized English transliteration
    kunya_arabic = Column(String(128), nullable=True, index=True)
    kunya_english = Column(String(128), nullable=True, index=True)
    laqab_arabic = Column(String(128), nullable=True)  # Title / cognomen
    nasab_arabic = Column(Text, nullable=True)  # Full lineage
    tabaqah = Column(String(128), nullable=False, index=True)  # e.g., Sahabi, Senior Tabi'i, 5th Tabaqah
    birth_year_hijri = Column(Integer, nullable=True)
    death_year_hijri = Column(Integer, nullable=True, index=True)
    places_of_stay = Column(String(255), nullable=True)  # e.g., Medina, Kufa, Basra
    biography_summary = Column(Text, nullable=True)

    # Relationships
    aliases = relationship("NarratorAlias", back_populates="narrator", cascade="all, delete-orphan")
    statements = relationship("ScholarlyStatement", back_populates="narrator", cascade="all, delete-orphan")
    teacher_relationships = relationship(
        "NarratorRelationship",
        foreign_keys="NarratorRelationship.narrator_id",
        back_populates="narrator",
        cascade="all, delete-orphan"
    )
    student_relationships = relationship(
        "NarratorRelationship",
        foreign_keys="NarratorRelationship.related_narrator_id",
        back_populates="related_narrator",
        cascade="all, delete-orphan"
    )
    bookmarks = relationship("Bookmark", back_populates="narrator", cascade="all, delete-orphan")

    @property
    def generation(self) -> Optional[str]:
        return self.tabaqah

    @property
    def evaluations(self):
        return self.statements

    def __repr__(self) -> str:
        return f"<Narrator id={self.id} name={self.canonical_name_english} tabaqah={self.tabaqah}>"


class NarratorAlias(TimeStampedModel):
    """
    6. narrator_aliases:
    Alternative names, regional spellings, common titles, or incomplete attributions for a narrator.
    Vital for resolving diverse scribal variations in Isnad chains without duplicating canonical records.
    """
    __tablename__ = "narrator_aliases"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    narrator_id = Column(String(36), ForeignKey("narrators.id", ondelete="CASCADE"), nullable=False, index=True)
    alias_arabic = Column(String(255), nullable=False, index=True)
    alias_english = Column(String(255), nullable=True, index=True)
    alias_type = Column(String(64), default="alternative_name", nullable=False)  # kunya, nisbah, title, variant_spelling

    __table_args__ = (
        UniqueConstraint("narrator_id", "alias_arabic", name="uq_narrator_alias_arabic"),
    )

    # Relationships
    narrator = relationship("Narrator", back_populates="aliases")

    def __repr__(self) -> str:
        return f"<NarratorAlias id={self.id} narrator_id={self.narrator_id} alias={self.alias_arabic}>"


class NarratorRelationship(TimeStampedModel):
    """
    7. narrator_relationships:
    Records teacher-student links, family ties (e.g. father, son), or transmission chains between narrators.
    Essential for verifying Sama' (direct hearing) vs. Irsal (interrupted transmission) in chain analysis.
    """
    __tablename__ = "narrator_relationships"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    narrator_id = Column(String(36), ForeignKey("narrators.id", ondelete="CASCADE"), nullable=False, index=True)
    related_narrator_id = Column(String(36), ForeignKey("narrators.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship_type = Column(String(64), nullable=False, index=True)  # teacher, student, father, brother, peer
    transmission_status = Column(String(64), default="verified_sama", nullable=False)  # verified_sama, disputed, munqati
    notes = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("narrator_id", "related_narrator_id", "relationship_type", name="uq_narrator_relationship_pair"),
    )

    # Relationships
    narrator = relationship("Narrator", foreign_keys=[narrator_id], back_populates="teacher_relationships")
    related_narrator = relationship("Narrator", foreign_keys=[related_narrator_id], back_populates="student_relationships")

    def __repr__(self) -> str:
        return f"<NarratorRelationship narrator={self.narrator_id} related={self.related_narrator_id} type={self.relationship_type}>"
