from sqlalchemy import BigInteger, Column, Index, Integer, Text
from backend.database import Base


class NarratorRef(Base):
    """
    Deterministic, verbatim Hadith narrator biography entry extracted from classical EPUB works
    and stored in Neon PostgreSQL with pg_trgm GIN indexes.
    """
    __tablename__ = "narrator_refs"

    id = Column(Integer().with_variant(BigInteger, "postgresql"), primary_key=True, autoincrement=True)
    narrator_id = Column(BigInteger, nullable=True, index=True)
    book_title = Column(Text, nullable=False, index=True)
    edition = Column(Text, nullable=True)
    volume = Column(Text, nullable=False, index=True)
    page = Column(Text, nullable=False)
    entry_no = Column(Text, nullable=True)
    drive_url = Column(Text, nullable=True)
    heading_display = Column(Text, nullable=False)
    heading_norm = Column(Text, nullable=False, index=True)
    body_display = Column(Text, nullable=False)
    body_norm = Column(Text, nullable=False)
    ref_hash = Column(Text, nullable=True, unique=True, index=True)

    __table_args__ = (
        Index("idx_narrator_refs_book_vol", "book_title", "volume"),
    )

    def __repr__(self) -> str:
        return (
            f"<NarratorRef id={self.id} book={self.book_title!r} "
            f"vol={self.volume!r} page={self.page!r} entry={self.entry_no!r}>"
        )
