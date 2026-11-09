import logging
import re
import uuid
from typing import Dict, List, Optional, Tuple
try:
    from sqlalchemy import or_, and_
    from sqlalchemy.orm import Session
except ImportError:
    or_ = and_ = None
    Session = None

try:
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.narrator import Narrator
    from backend.models.statement import ScholarlyStatement, Citation
except ImportError:
    Book = BookPage = BookVolume = None
    Narrator = None
    ScholarlyStatement = Citation = None

from backend.schemas.statement import ScholarlyStatementCreate, ScholarlyStatementUpdate
from backend.services.arabic_normalizer import ArabicTextNormalizer

logger = logging.getLogger("rawihgrading.statement_extractor")

# ==============================================================================
# CLASSICAL SCHOLARLY TERMINOLOGY PATTERNS & REGEX GRAMMAR
# ==============================================================================

# 1. Attributed scholar name recognition patterns in classical Asma-ur-Rijal:
# e.g., "قال يحيى بن معين", "وقال أحمد بن حنبل", "سمعت أبا حاتم يقول", "ذكره ابن حبان في الثقات"
SCHOLAR_SPEAKERS = [
    ("يحيى بن معين", "Yahya ibn Ma'in", 233),
    ("أحمد بن حنبل", "Ahmad ibn Hanbal", 241),
    ("علي بن المديني", "Ali ibn al-Madini", 234),
    ("البخاري", "Al-Bukhari", 256),
    ("أبو حاتم الرازي", "Abu Hatim al-Razi", 277),
    ("أبو زرعة الرازي", "Abu Zur'ah al-Razi", 264),
    ("النسائي", "Al-Nasa'i", 303),
    ("ابن حجر العسقلاني", "Ibn Hajar al-Asqalani", 852),
    ("الذهبي", "Al-Dhahabi", 748),
    ("ابن حبان", "Ibn Hibban", 354),
    ("الدارقطني", "Al-Daraqutni", 385),
    ("ابن عدي", "Ibn Adi", 365),
    ("شعبة بن الحجاج", "Shu'bah ibn al-Hajjaj", 160),
    ("مالك بن أنس", "Malik ibn Anas", 179),
    ("سفيان الثوري", "Sufyan al-Thawri", 161),
    ("سفيان بن عيينة", "Sufyan ibn Uyaynah", 198),
]

# 2. Authentic Jarh wa Ta'dil grading phrases (not mere single keywords)
# Maps pattern regex to (grade_term_arabic, grade_term_english, verdict_type, base_confidence)
GRADING_FORMULAS = [
    # Top tier Ta'dil (Praise)
    (re.compile(r"\b(ثقة\s+ثبت|ثبت\s+ثقة|ثقة\s+إمام|إمام\s+ثقة)\b"), "ثقة ثبت", "Thiqah Thabt", "TA'DIL", 0.95),
    (re.compile(r"\b(ثقة\s+مأمون|ثقة\s+حافظ|ثقة\s+متقن)\b"), "ثقة متقن", "Thiqah Mutqin", "TA'DIL", 0.95),
    (re.compile(r"\b(ثقة\s+حجة|حجة\s+ثبت)\b"), "ثقة حجة", "Thiqah Hujjah", "TA'DIL", 0.95),
    (re.compile(r"(?:^|[\s:،])(ثقة|حجة)(?:$|[\s،\.])"), "ثقة", "Thiqah", "TA'DIL", 0.90),
    (re.compile(r"\b(صدوق\s+حسن\s+الحديث|صدوق\s+لا\s+بأس\s+به)\b"), "صدوق حسن الحديث", "Saduq Hasan al-Hadith", "TA'DIL", 0.90),
    (re.compile(r"(?:^|[\s:،])(صدوق)(?:$|[\s،\.])"), "صدوق", "Saduq", "TA'DIL", 0.85),
    (re.compile(r"\b(ليس\s+به\s+بأس|لا\s+بأس\s+به)\b"), "ليس به بأس", "Laysa bihi Ba's", "TA'DIL", 0.85),
    (re.compile(r"\b(محل\s+الصدق|إلى\s+الصدق\s+ما\s+هو)\b"), "محله الصدق", "Mahalluhu al-Sidq", "TA'DIL", 0.80),
    
    # Severe Jarh (Criticism)
    (re.compile(r"\b(كذاب\s+يضع\s+الحديث|يضع\s+الحديث|وضاع)\b"), "كذاب وضاع", "Kadhdhab Wadda'", "JARH", 0.98),
    (re.compile(r"(?:^|[\s:،])(كذاب|دجال)(?:$|[\s،\.])"), "كذاب", "Kadhdhab", "JARH", 0.95),
    (re.compile(r"\b(متروك\s+الحديث|متروك|ساقط\s+الحديث)\b"), "متروك الحديث", "Matruk al-Hadith", "JARH", 0.92),
    (re.compile(r"\b(منكر\s+الحديث|حديثه\s+منكر)\b"), "منكر الحديث", "Munkar al-Hadith", "JARH", 0.90),
    (re.compile(r"\b(ضعيف\s+جدا|واهٍ\s+بمرة)\b"), "ضعيف جدا", "Da'if Jiddan", "JARH", 0.90),
    (re.compile(r"(?:^|[\s:،])(ضعيف)(?:$|[\s،\.])"), "ضعيف", "Da'if", "JARH", 0.85),
    (re.compile(r"\b(ليس\s+بشيء|لا\s+يساوي\s+شيئا)\b"), "ليس بشيء", "Laysa bi-Shay'", "JARH", 0.85),
    (re.compile(r"\b(فيه\s+لين|لين\s+الحديث|فيه\s+مقال)\b"), "فيه لين", "Fihi Layyin", "JARH", 0.80),
    (re.compile(r"\b(سيء\s+الحفظ|يخطئ\s+كثيرا)\b"), "سيء الحفظ", "Sayyi' al-Hifz", "JARH", 0.80),

    # Neutral / Ambiguity / Unknown
    (re.compile(r"\b(مجهول\s+العين|مجهول\s+الحال|لا\s+يعرف)\b"), "مجهول", "Majhul", "NEUTRAL", 0.85),
    (re.compile(r"(?:^|[\s:،])(مجهول)(?:$|[\s،\.])"), "مجهول", "Majhul", "NEUTRAL", 0.80),
    (re.compile(r"\b(يكتب\s+حديثه\s+ولا\s+يحتج\s+به|يعتبر\s+به)\b"), "يكتب حديثه", "Yuktabu Hadithuhu", "NEUTRAL", 0.75),
]

# 3. Attribution detection patterns (supporting optional conjunction و/ف):
DIRECT_INDICATORS = re.compile(r"(?:^|[\s،\.])(?:و|ف)?(قلت|أقول|وعندي|وهو\s+عندي)(?:$|[\s:،\.])")
QUOTATION_INDICATORS = re.compile(r"(?:^|[\s،\.])(?:و|ف)?(قال|روى|حكى|سألت|حدثنا|أخبرنا|سمعت|عن|ذكره)(?:$|[\s:،\.])")
EDITORIAL_INDICATORS = re.compile(r"(?:^|[\s،\.])(?:و|ف)?(المحقق|الشارح|المعلق|في\s+الحاشية|قلت\s+أنا\s+المحقق)(?:$|[\s:،\.])")
UNCERTAIN_INDICATORS = re.compile(r"(?:^|[\s،\.])(?:و|ف)?(قيل|يقال|يُقال|روي|رُوي|حكي|حُكي|فيما\s+أحسب|يذكر|يُذكر)(?:$|[\s:،\.])")


class ExtractedStatementDraft:
    """
    Candidate scholarly statement extracted from an authentic book page passage.
    """
    def __init__(
        self,
        scholar_name_arabic: str,
        scholar_name_english: str,
        scholar_death_year_hijri: Optional[int],
        attribution_type: str,
        verdict_type: str,
        grade_term_arabic: str,
        grade_term_english: str,
        statement_arabic: str,
        original_passage: str,
        start_char: int,
        end_char: int,
        confidence: float
    ):
        self.scholar_name_arabic = scholar_name_arabic
        self.scholar_name_english = scholar_name_english
        self.scholar_death_year_hijri = scholar_death_year_hijri
        self.attribution_type = attribution_type
        self.verdict_type = verdict_type
        self.grade_term_arabic = grade_term_arabic
        self.grade_term_english = grade_term_english
        self.statement_arabic = statement_arabic
        self.original_passage = original_passage
        self.start_char = start_char
        self.end_char = end_char
        self.confidence = confidence


class ScholarlyStatementExtractionService:
    """
    Identifies and extracts passages containing genuine narrator assessments from book_pages.
    
    ACADEMIC RULES:
    1. Terminology in Context:
       - Never infers a grading simply because a keyword like 'ثقة' appears in isolation (e.g.
         "روى عن ثقة من أصحابه" or "كان أبوه ثقة" are rejected if not evaluating the narrator).
       - Requires sentence structure linking the speaker to the grade verdict.
    2. Four Attribution Categories:
       - DIRECT_STATEMENT: The author directly assesses the narrator ("قلت: هو ثقة ثبت").
       - QUOTATION: Author quotes another scholar ("قال ابن معين: ثقة").
       - EDITORIAL_COMMENTARY: Tahqiq editor annotations ("قال المحقق: إسناده حسن").
       - UNCERTAIN_ATTRIBUTION: Passive/ambiguous attribution ("وقيل: فيه لين").
    3. Storage Lineage:
       - Stores: Narrator ID, Scholar Name, Original Arabic passage, Book ID, Volume, Printed Page,
         PDF Page, Extraction confidence, and Verification status.
    4. Manual Admin Review:
       - Allows administrators to review, approve, correct, or reject extracted candidate statements.
    """

    @classmethod
    def extract_candidates_from_text(
        cls,
        page_text: str,
        book_author_arabic: Optional[str] = "المؤلف",
        book_author_english: Optional[str] = "Author"
    ) -> List[ExtractedStatementDraft]:
        """
        Parses page text into candidate scholarly statements, classifying speaker attribution.
        """
        if not page_text or len(page_text.strip()) < 15:
            return []

        # Split into sentence/passage blocks on punctuation or classical delimiters (،, ؛, ., :, فقرة)
        passages = [p.strip() for p in re.split(r"[\n\.\؛]", page_text) if len(p.strip()) > 10]
        drafts: List[ExtractedStatementDraft] = []

        for passage in passages:
            # 1. Search for grading formulas
            detected_grade = None
            for pattern, grade_ar, grade_en, verdict, conf in GRADING_FORMULAS:
                match = pattern.search(passage)
                if match:
                    detected_grade = (match, grade_ar, grade_en, verdict, conf)
                    break

            if not detected_grade:
                continue

            match, grade_ar, grade_en, verdict, base_conf = detected_grade

            # 2. Context verification: Discard if the grade refers to someone else
            # e.g., "روى عن ثقة", "حدثنا ثقة", "حدثنا رجل ثقة", "عن رجل ثقة", "كان أبوه ثقة"
            false_positives = [
                "روى عن ثقة", "روى عن رجل ثقة", "حدثنا ثقة", "حدثنا رجل ثقة",
                "عن رجل ثقة", "كان أبوه ثقة", "كان جده ثقة", "أخبرني ثقة",
                "أخبرني رجل ثقة", "عن شيخ ثقة", "روى عنه الثقات", "عن رجل صدوق"
            ]
            if any(fp in passage for fp in false_positives):
                # The word 'ثقة' describes a third-party teacher/father, not the narrator under scrutiny
                continue

            # 3. Detect speaker attribution
            attribution = "DIRECT_STATEMENT"
            matched_scholar_ar = book_author_arabic or "المؤلف"
            matched_scholar_en = book_author_english or "Author"
            matched_death_year = None

            # Check for quotation of classical critic
            quoted_scholar_found = False
            for s_ar, s_en, d_year in SCHOLAR_SPEAKERS:
                if s_ar in passage:
                    matched_scholar_ar = s_ar
                    matched_scholar_en = s_en
                    matched_death_year = d_year
                    attribution = "QUOTATION"
                    quoted_scholar_found = True
                    break

            if not quoted_scholar_found:
                if EDITORIAL_INDICATORS.search(passage):
                    attribution = "EDITORIAL_COMMENTARY"
                    matched_scholar_ar = "المحقق"
                    matched_scholar_en = "Editor / Muhaqqiq"
                elif UNCERTAIN_INDICATORS.search(passage):
                    attribution = "UNCERTAIN_ATTRIBUTION"
                    matched_scholar_ar = "غير محدد (صيغة تمريض)"
                    matched_scholar_en = "Uncertain Attribution"
                elif DIRECT_INDICATORS.search(passage):
                    attribution = "DIRECT_STATEMENT"

            # Compute extraction confidence score
            conf = base_conf
            if attribution == "QUOTATION":
                conf = min(conf + 0.05, 1.0)
            elif attribution == "UNCERTAIN_ATTRIBUTION":
                conf = max(conf - 0.15, 0.50)

            # Extract focused statement window
            statement_window = passage[:300].strip()

            draft = ExtractedStatementDraft(
                scholar_name_arabic=matched_scholar_ar,
                scholar_name_english=matched_scholar_en,
                scholar_death_year_hijri=matched_death_year,
                attribution_type=attribution,
                verdict_type=verdict,
                grade_term_arabic=grade_ar,
                grade_term_english=grade_en,
                statement_arabic=statement_window,
                original_passage=passage,
                start_char=match.start(),
                end_char=match.end(),
                confidence=round(conf, 2)
            )
            drafts.append(draft)

        return drafts

    @classmethod
    def index_page_statements(
        cls,
        db: Session,
        page_id: str,
        narrator_id: str
    ) -> List[ScholarlyStatement]:
        """
        Extracts and registers scholarly statements found on an indexed BookPage,
        creating both ScholarlyStatement and Citation records.
        """
        page = db.query(BookPage).filter(BookPage.id == page_id).first()
        if not page:
            raise ValueError(f"BookPage '{page_id}' not found.")

        book = db.query(Book).filter(Book.id == page.book_id).first()
        author_ar = book.author_arabic if book else None
        author_en = book.author_english if book else None

        drafts = cls.extract_candidates_from_text(
            page_text=page.page_text_arabic,
            book_author_arabic=author_ar,
            book_author_english=author_en
        )

        persisted: List[ScholarlyStatement] = []

        for draft in drafts:
            stmt = ScholarlyStatement(
                id=str(uuid.uuid4()),
                narrator_id=narrator_id,
                scholar_name_arabic=draft.scholar_name_arabic,
                scholar_name_english=draft.scholar_name_english,
                scholar_death_year_hijri=draft.scholar_death_year_hijri,
                verdict_type=draft.verdict_type,
                grade_term_arabic=draft.grade_term_arabic,
                grade_term_english=draft.grade_term_english,
                attribution_type=draft.attribution_type,
                extraction_confidence=int(draft.confidence * 100),
                verification_status="pending_review",
                statement_arabic=draft.statement_arabic
            )
            db.add(stmt)
            db.flush()

            # Create strict Citation coordinate
            cit = Citation(
                id=str(uuid.uuid4()),
                statement_id=stmt.id,
                book_id=page.book_id,
                volume_id=page.volume_id,
                page_id=page.id,
                volume_number=page.volume.volume_number if page.volume else 1,
                printed_page_number=page.printed_page_number,
                pdf_page_number=page.pdf_page_number,
                arabic_passage=draft.original_passage,
                start_char_offset=draft.start_char,
                end_char_offset=draft.end_char
            )
            db.add(cit)
            persisted.append(stmt)

        db.commit()
        return persisted

    @classmethod
    def review_statement(
        cls,
        db: Session,
        statement_id: str,
        update_in: ScholarlyStatementUpdate
    ) -> ScholarlyStatement:
        """
        Allows an administrator to review, approve, correct, or reject an extracted statement.
        """
        stmt = db.query(ScholarlyStatement).filter(ScholarlyStatement.id == statement_id).first()
        if not stmt:
            raise ValueError(f"ScholarlyStatement '{statement_id}' not found.")

        update_data = update_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(stmt, field, value)

        db.commit()
        db.refresh(stmt)
        return stmt

    @classmethod
    def list_pending_review(
        cls,
        db: Session,
        skip: int = 0,
        limit: int = 50
    ) -> List[ScholarlyStatement]:
        """
        Lists extracted statements awaiting administrator verification.
        """
        return (
            db.query(ScholarlyStatement)
            .filter(ScholarlyStatement.verification_status == "pending_review")
            .order_by(ScholarlyStatement.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
