from typing import List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload
from backend.models.narrator import Narrator
from backend.models.statement import ScholarlyStatement
from backend.schemas.narrator import NarratorCreate


class NarratorService:
    @staticmethod
    def get_all(
        db: Session,
        query: Optional[str] = None,
        tabaqah: Optional[str] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[Narrator]:
        """
        Retrieves a filtered, paginated list of Hadith narrators.
        """
        stmt = db.query(Narrator)

        if query:
            from backend.services.arabic_normalizer import ArabicTextNormalizer
            clean_raw = f"%{query.strip()}%"
            normalized_ar = f"%{ArabicTextNormalizer.normalize_arabic(query)}%"
            normalized_translit = f"%{ArabicTextNormalizer.normalize_transliteration(query)}%"

            stmt = stmt.filter(
                or_(
                    Narrator.canonical_name_arabic.ilike(clean_raw),
                    Narrator.canonical_name_english.ilike(clean_raw),
                    Narrator.normalized_search_name.ilike(normalized_ar),
                    Narrator.normalized_search_translit.ilike(normalized_translit),
                    Narrator.kunya_arabic.ilike(clean_raw),
                    Narrator.kunya_english.ilike(clean_raw),
                    Narrator.tabaqah.ilike(clean_raw),
                )
            )

        if tabaqah:
            stmt = stmt.filter(Narrator.tabaqah == tabaqah)

        return stmt.offset(skip).limit(limit).all()

    @staticmethod
    def get_by_id(db: Session, narrator_id: str) -> Optional[Narrator]:
        """
        Fetches a narrator by ID, eagerly joining aliases, relationships, statements, and citations.
        """
        return (
            db.query(Narrator)
            .options(
                joinedload(Narrator.aliases),
                joinedload(Narrator.teacher_relationships),
                joinedload(Narrator.statements).joinedload(ScholarlyStatement.citations),
            )
            .filter(Narrator.id == narrator_id)
            .first()
        )

    @staticmethod
    def create(db: Session, narrator_in: NarratorCreate) -> Narrator:
        """
        Creates a new narrator canonical record, automatically generating normalized search tokens.
        """
        from backend.services.arabic_normalizer import ArabicTextNormalizer
        narrator_data = narrator_in.model_dump()
        
        # Populate normalized search fields without altering original Arabic / English names
        narrator_data["normalized_search_name"] = ArabicTextNormalizer.normalize_arabic(
            narrator_in.canonical_name_arabic
        )
        narrator_data["normalized_search_translit"] = ArabicTextNormalizer.normalize_transliteration(
            narrator_in.canonical_name_english
        )

        narrator = Narrator(**narrator_data)
        db.add(narrator)
        db.commit()
        db.refresh(narrator)
        return narrator
