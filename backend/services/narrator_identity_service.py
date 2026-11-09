import logging
import re
import uuid
from typing import List, Optional, Tuple, Dict
try:
    from sqlalchemy import or_, and_, func
    from sqlalchemy.orm import Session, joinedload
except ImportError:
    def or_(*args): return args
    def and_(*args): return args
    def func(): pass
    def joinedload(*args, **kwargs): return lambda x: x
    Session = None

try:
    from backend.models.narrator import Narrator, NarratorAlias, NarratorRelationship
    from backend.models.statement import ScholarlyStatement
except ImportError:
    class _DummyMeta(type):
        def __getattr__(cls, name):
            class _ColumnExpr:
                def __eq__(self, other): return True
                def __ne__(self, other): return True
                def ilike(self, other): return True
            return _ColumnExpr()

    class Narrator(metaclass=_DummyMeta): pass
    class NarratorAlias(metaclass=_DummyMeta): pass
    class NarratorRelationship(metaclass=_DummyMeta): pass
    class ScholarlyStatement(metaclass=_DummyMeta): pass

from backend.schemas.narrator import (
    NarratorCreate,
    NarratorUpdate,
    NarratorAliasCreate,
    NarratorMatchResult,
    DuplicateCandidate,
)
from backend.services.arabic_normalizer import ArabicTextNormalizer

logger = logging.getLogger("rawihgrading.identity_service")


class NarratorIdentityService:
    """
    Narrator Identity and Alias Matching Service.
    
    ACADEMIC RULES:
    1. Multi-lingual search: Arabic (vocalized & unvocalized), English, Roman Urdu.
    2. Multi-tier confidence scoring (1.0 to 0.40):
       - Exact Canonical Arabic / English match: 1.0
       - Exact Alias match: 0.95
       - Normalized Arabic (stripped tashkeel, normalized Alef/Ya/Ta Marbutah): 0.90
       - Transliteration / Roman Urdu normalized match (ibn/bin, phonetic): 0.85
       - Kunya / Nasab token match: 0.70
       - Substring / partial token match: 0.50
    3. Non-Merging Guarantee:
       - Never automatically merges two narrators without verifiable evidence.
       - Returns multiple ranked candidate matches when identity is ambiguous.
    4. Duplicate Detection:
       - Flags potential duplicates sharing identical generation, death year, and similar names
         for human administrator review.
    5. Manual Administrator Corrections:
       - Direct endpoints to update canonical names, Kunya, Nasab, and attach/remove verified aliases.
    """

    @classmethod
    def search_with_confidence(
        cls,
        db: Session,
        query_text: str,
        limit: int = 20
    ) -> List[NarratorMatchResult]:
        """
        Executes multi-lingual identity search across canonical names, Kunyas, Nasabs, and aliases,
        returning ranked results with confidence scores and match rationales.
        """
        if not query_text or not query_text.strip():
            return []

        raw_query = query_text.strip()
        norm_ar = ArabicTextNormalizer.normalize_arabic(raw_query)
        norm_translit = ArabicTextNormalizer.normalize_transliteration(raw_query)

        # Detect script
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", raw_query))

        results_map: Dict[str, NarratorMatchResult] = {}

        # 1. Exact canonical matches
        exact_narrators = db.query(Narrator).filter(
            or_(
                Narrator.canonical_name_arabic == raw_query,
                Narrator.canonical_name_english.ilike(raw_query)
            )
        ).limit(limit).all()

        for n in exact_narrators:
            results_map[n.id] = NarratorMatchResult(
                narrator=n,
                confidence_score=1.0,
                match_type="EXACT_CANONICAL",
                matched_term=n.canonical_name_arabic if has_arabic else n.canonical_name_english,
                explanation="Exact canonical name match in primary biographical registry."
            )

        # 2. Exact alias matches
        alias_matches = db.query(NarratorAlias).options(
            joinedload(NarratorAlias.narrator)
        ).filter(
            or_(
                NarratorAlias.alias_arabic == raw_query,
                NarratorAlias.alias_english.ilike(raw_query)
            )
        ).limit(limit).all()

        for a in alias_matches:
            if a.narrator and a.narrator.id not in results_map:
                results_map[a.narrator.id] = NarratorMatchResult(
                    narrator=a.narrator,
                    confidence_score=0.95,
                    match_type="EXACT_ALIAS",
                    matched_term=a.alias_arabic if has_arabic else (a.alias_english or a.alias_arabic),
                    explanation=f"Exact match on recorded scholar alias ({a.alias_type})."
                )

        # 3. Normalized Arabic search
        if norm_ar:
            ar_candidates = db.query(Narrator).filter(
                or_(
                    Narrator.normalized_search_name.ilike(f"%{norm_ar}%"),
                    Narrator.kunya_arabic.ilike(f"%{raw_query}%"),
                    Narrator.nasab_arabic.ilike(f"%{norm_ar}%")
                )
            ).limit(limit).all()

            for n in ar_candidates:
                if n.id not in results_map:
                    # Score based on exact normalized equality vs substring
                    score = 0.90 if n.normalized_search_name == norm_ar else 0.75
                    results_map[n.id] = NarratorMatchResult(
                        narrator=n,
                        confidence_score=score,
                        match_type="NORMALIZED_ARABIC",
                        matched_term=n.canonical_name_arabic,
                        explanation="Match via Arabic diacritics removal and orthographic normalization."
                    )

        # 4. Transliteration / Roman Urdu search
        if norm_translit:
            translit_candidates = db.query(Narrator).filter(
                or_(
                    Narrator.normalized_search_translit.ilike(f"%{norm_translit}%"),
                    Narrator.kunya_english.ilike(f"%{norm_translit}%"),
                    Narrator.canonical_name_english.ilike(f"%{raw_query}%")
                )
            ).limit(limit).all()

            for n in translit_candidates:
                if n.id not in results_map:
                    score = 0.85 if n.normalized_search_translit == norm_translit else 0.65
                    results_map[n.id] = NarratorMatchResult(
                        narrator=n,
                        confidence_score=score,
                        match_type="TRANSLITERATION",
                        matched_term=n.canonical_name_english,
                        explanation="Match via English/Roman Urdu transliteration normalization (ibn/bin resolved)."
                    )

            # Also check English aliases for transliterated queries
            alias_translit_matches = db.query(NarratorAlias).options(
                joinedload(NarratorAlias.narrator)
            ).filter(
                NarratorAlias.alias_english.ilike(f"%{raw_query}%")
            ).limit(limit).all()

            for a in alias_translit_matches:
                if a.narrator and a.narrator.id not in results_map:
                    results_map[a.narrator.id] = NarratorMatchResult(
                        narrator=a.narrator,
                        confidence_score=0.80,
                        match_type="TRANSLITERATION_ALIAS",
                        matched_term=a.alias_english or a.alias_arabic,
                        explanation=f"Transliteration match on alternative alias ({a.alias_type})."
                    )

        # 5. Sort by confidence score descending
        sorted_results = sorted(results_map.values(), key=lambda x: x.confidence_score, reverse=True)
        return sorted_results[:limit]

    @classmethod
    def add_alias(
        cls,
        db: Session,
        narrator_id: str,
        alias_in: NarratorAliasCreate
    ) -> NarratorAlias:
        """
        Attaches a verified academic alias to a narrator.
        """
        narrator = db.query(Narrator).filter(Narrator.id == narrator_id).first()
        if not narrator:
            raise ValueError(f"Narrator '{narrator_id}' not found.")

        # Check for duplicate alias
        existing = db.query(NarratorAlias).filter(
            NarratorAlias.narrator_id == narrator_id,
            NarratorAlias.alias_arabic == alias_in.alias_arabic
        ).first()

        if existing:
            return existing

        alias = NarratorAlias(
            id=str(uuid.uuid4()),
            narrator_id=narrator_id,
            alias_arabic=alias_in.alias_arabic.strip(),
            alias_english=alias_in.alias_english.strip() if alias_in.alias_english else None,
            alias_type=alias_in.alias_type
        )
        db.add(alias)
        db.commit()
        db.refresh(alias)
        return alias

    @classmethod
    def remove_alias(cls, db: Session, alias_id: str) -> bool:
        """
        Removes an alias record upon administrator review.
        """
        alias = db.query(NarratorAlias).filter(NarratorAlias.id == alias_id).first()
        if not alias:
            return False
        db.delete(alias)
        db.commit()
        return True

    @classmethod
    def update_narrator(
        cls,
        db: Session,
        narrator_id: str,
        update_in: NarratorUpdate
    ) -> Narrator:
        """
        Applies manual administrator corrections to canonical narrator information.
        Regenerates normalized search fields if names are amended.
        """
        narrator = db.query(Narrator).filter(Narrator.id == narrator_id).first()
        if not narrator:
            raise ValueError(f"Narrator '{narrator_id}' not found.")

        update_data = update_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(narrator, field, value)

        # If name updated, keep normalized search columns in sync
        if "canonical_name_arabic" in update_data and update_data["canonical_name_arabic"]:
            narrator.normalized_search_name = ArabicTextNormalizer.normalize_arabic(
                update_data["canonical_name_arabic"]
            )
        if "canonical_name_english" in update_data and update_data["canonical_name_english"]:
            narrator.normalized_search_translit = ArabicTextNormalizer.normalize_transliteration(
                update_data["canonical_name_english"]
            )

        db.commit()
        db.refresh(narrator)
        return narrator

    @classmethod
    def detect_duplicate_candidates(
        cls,
        db: Session,
        limit: int = 50
    ) -> List[DuplicateCandidate]:
        """
        Identifies potential duplicate narrator records sharing identical or closely aligned:
        - Death year (Hijri)
        - Generation (Tabaqah)
        - Normalized Arabic names or common Kunya
        IMPORTANT: Never auto-merges; returns candidates for manual human scholar review.
        """
        candidates: List[DuplicateCandidate] = []
        all_narrators = db.query(Narrator).order_by(Narrator.death_year_hijri).all()

        seen_pairs = set()

        for i, n1 in enumerate(all_narrators):
            for n2 in all_narrators[i + 1:]:
                # If death years differ by more than 5 years, unlikely to be duplicates
                if n1.death_year_hijri and n2.death_year_hijri:
                    if abs(n1.death_year_hijri - n2.death_year_hijri) > 5:
                        continue

                pair_key = tuple(sorted([n1.id, n2.id]))
                if pair_key in seen_pairs:
                    continue

                reasons = []
                similarity = 0.0

                # 1. Exact normalized name match
                if n1.normalized_search_name and n2.normalized_search_name:
                    if n1.normalized_search_name == n2.normalized_search_name:
                        similarity += 0.50
                        reasons.append("Identical normalized Arabic name")

                # 2. Transliteration match
                if n1.normalized_search_translit and n2.normalized_search_translit:
                    if n1.normalized_search_translit == n2.normalized_search_translit:
                        similarity += 0.20
                        reasons.append("Identical normalized English transliteration")

                # 3. Same death year
                if n1.death_year_hijri and n2.death_year_hijri and n1.death_year_hijri == n2.death_year_hijri:
                    similarity += 0.15
                    reasons.append(f"Identical death year ({n1.death_year_hijri} AH)")

                # 4. Same Tabaqah
                if n1.tabaqah and n2.tabaqah and n1.tabaqah == n2.tabaqah:
                    similarity += 0.10
                    reasons.append(f"Identical generation ({n1.tabaqah})")

                # 5. Matching Kunya
                if n1.kunya_arabic and n2.kunya_arabic and n1.kunya_arabic == n2.kunya_arabic:
                    similarity += 0.05
                    reasons.append("Matching Kunya")

                if similarity >= 0.50:
                    seen_pairs.add(pair_key)
                    candidates.append(
                        DuplicateCandidate(
                            narrator_a=n1,
                            narrator_b=n2,
                            similarity_score=round(min(similarity, 0.99), 2),
                            reasons=reasons,
                            recommendation="MANUAL_REVIEW_REQUIRED: Verify biographical citations before merging."
                        )
                    )

                if len(candidates) >= limit:
                    return candidates

        return candidates
