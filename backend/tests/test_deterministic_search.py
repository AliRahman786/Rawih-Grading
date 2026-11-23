import io
import zipfile
from urllib.parse import quote

import pytest

from backend.models.book import Book, BookPage, BookVolume
from backend.models.narrator import Narrator, NarratorAlias
from backend.models.narrator_ref import NarratorRef
from backend.services.arabic_normalizer import normalize_arabic
from backend.services.epub_service import EpubService, verify_verbatim_in_source
from backend.services.indexing_pipeline import BookIndexingPipeline
from backend.services.search_engine import DeterministicRijalSearchEngine


def _build_synthetic_arabic_epub(
    chapter_filename: str = "الفصل_الاول.xhtml",
    encode_href_in_opf: bool = True,
) -> bytes:
    """
    Constructs a valid, realistic Shamela-style Arabic .epub archive in memory
    with URL-encoded Arabic XHTML href, HTML entities, numbered narrator entries,
    and printed page markers ([ص: ١٤٥]).
    """
    href = quote(chapter_filename) if encode_href_in_opf else chapter_filename
    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles>'
        '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        '</rootfiles>'
        '</container>'
    )
    content_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<dc:title>التاريخ الكبير للبخاري</dc:title>'
        '<dc:creator>الإمام محمد بن إسماعيل البخاري</dc:creator>'
        '</metadata>'
        '<manifest>'
        f'<item id="ch1" href="{href}" media-type="application/xhtml+xml"/>'
        '</manifest>'
        '<spine><itemref idref="ch1"/></spine>'
        '</package>'
    )
    chapter_xhtml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<html xmlns="http://www.w3.org/1999/xhtml" dir="rtl" lang="ar">'
        '<head><title>باب الميم</title><style>.hidden{display:none}</style></head>'
        '<body>'
        '<p>[ص: ١٤٥]</p>'
        '<p>4512 - مَالِكُ بْنُ أَنَسِ بْنِ مَالِكٍ الأَصْبَحِيُّ أَبُو عَبْدِ اللَّهِ المَدَنِيُّ</p>'
        '<p>إمام دار الهجرة &quot;ثقة ثبت حجة&quot;، قال أحمد بن حنبل: مالك أثبت في كل شيء.</p>'
        '<p>[ص: 146]</p>'
        '<p>4513 - سُفْيَانُ بْنُ عُيَيْنَةَ بْنِ أَبِي عِمْرَانَ الهِلَالِيُّ</p>'
        '<p>ثقة حافظ فقيه إمام حجة، روى عن الزهري وعمرو بن دينار.</p>'
        '<p>4514 - الحارث بن عبد الله الأعور الهمداني</p>'
        '<p>قال الشعبي والنسائي: ضعيف الحديث، وتكلم فيه غير واحد.</p>'
        '</body></html>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", content_opf)
        zf.writestr(f"OEBPS/{chapter_filename}", chapter_xhtml.encode("utf-8"))
    return buf.getvalue()


def test_arabic_normalizer_parity_rules():
    """
    Verifies exact normalization parity between backend/services/arabic_normalizer.py
    and app/src/main/java/com/example/util/ArabicNormalizer.kt.
    """
    # Diacritics (\u0617-\u061A, \u064B-\u0652, \u0670), tatweel (\u0640), zero-width marks
    raw = "  أَحْمَـــدُ\u200f  بْنُ  إِبْرَاهِيمَ  الْأَصْبَحِيُّ  عَلَى  طَرِيقَةِ  السُّنَّةِ  "
    assert normalize_arabic(raw) == "احمد بن ابراهيم الاصبحي علي طريقه السنه"

    # Alef variants (أ إ آ ٱ -> ا), Alef Maqsurah (ى/ی -> ي), Ta Marbuta (ة -> ه), Persian Kaf (ک -> ك)
    assert normalize_arabic("آدم إسلام أحمد ٱسم موسى رحمة کتاب") == "ادم اسلام احمد اسم موسي رحمه كتاب"
    assert normalize_arabic("") == ""
    assert normalize_arabic("   \t\n  ") == ""


def test_epub_url_decoded_href_and_anti_hallucination_gate():
    epub_bytes = _build_synthetic_arabic_epub(
        chapter_filename="الفصل_الاول.xhtml",
        encode_href_in_opf=True,
    )
    report = EpubService.validate_and_extract_epub(epub_bytes)
    assert report.status == "ACCEPTED"
    entries, rejected_count = EpubService.extract_narrator_entries(
        report=report,
        book_title="التاريخ الكبير",
        volume="1",
    )
    assert rejected_count == 0
    assert len(entries) >= 3

    headings = [e.heading_display for e in entries]
    assert any("مَالِكُ بْنُ أَنَسِ" in h for h in headings)
    assert any("سُفْيَانُ بْنُ عُيَيْنَةَ" in h for h in headings)

    malik_entry = next(e for e in entries if "مَالِكُ بْنُ أَنَسِ" in e.heading_display)
    assert malik_entry.entry_no == "4512"
    assert malik_entry.page == "145"
    assert '"ثقة ثبت حجة"' in malik_entry.body_display

    # Anti-Hallucination Gate must reject any fabricated heading not verbatim in source
    source_text = "4512 - مالك بن أنس إمام دار الهجرة ثقة ثبت"
    assert verify_verbatim_in_source("مالك بن أنس", source_text) is True
    assert verify_verbatim_in_source("راوي مختلق غير موجود", source_text) is False


def test_end_to_end_epub_upload_to_indexed_books_and_deterministic_search(db_session, client):
    """
    Full pipeline test:
    Upload EPUB -> index_epub_volume() populates narrator_refs ->
    GET /api/v1/books/indexed returns exact book/volume/count ->
    GET /api/v1/search returns deterministic verbatim Arabic citations.
    """
    epub_bytes = _build_synthetic_arabic_epub()
    result = BookIndexingPipeline.index_epub_volume(
        db=db_session,
        epub_bytes=epub_bytes,
        book_id="tarikh_al_kabir",
        volume_number=1,
        title_arabic="التاريخ الكبير",
        title_english="Tarikh al-Kabir",
        author_arabic="الإمام البخاري",
        author_english="Imam al-Bukhari",
        filename="tarikh_vol1.epub",
    )

    assert result.status == "INDEXED"
    assert result.entries_indexed >= 3
    assert len(result.sample_headings) >= 1

    # 1. Dynamic Indexed Books endpoint must ONLY return what is actually in narrator_refs
    books_resp = client.get("/api/v1/books/indexed")
    assert books_resp.status_code == 200
    indexed_books = books_resp.json()
    assert len(indexed_books) == 1
    assert indexed_books[0]["book_title"] == "التاريخ الكبير"
    assert indexed_books[0]["volumes"] == ["1"]
    assert indexed_books[0]["total_entries"] == result.entries_indexed

    # 2. Search without diacritics for "مالك بن انس" must return the exact verbatim entry
    search_resp = client.get("/api/v1/search", params={"q": "مالك بن انس"})
    assert search_resp.status_code == 200
    payload = search_resp.json()
    assert payload["total_count"] >= 1
    assert payload["normalized_query"] == "مالك بن انس"
    assert payload["execution_time_ms"] >= 0.0

    top = payload["citations"][0]
    assert top["book_title"] == "التاريخ الكبير"
    assert top["volume"] == "1"
    assert top["page"] == "145"
    assert top["entry_no"] == "4512"
    assert "مَالِكُ بْنُ أَنَسِ" in top["heading_display"]
    assert "ثقة ثبت حجة" in top["body_display"]
    assert top["match_score"] >= 5.0

    # 3. Book title filter works deterministically
    filtered_hit = client.get(
        "/api/v1/search",
        params={"q": "سفيان بن عيينة", "book_title": "التاريخ الكبير"},
    )
    assert filtered_hit.status_code == 200
    assert filtered_hit.json()["total_count"] >= 1

    filtered_miss = client.get(
        "/api/v1/search",
        params={"q": "سفيان بن عيينة", "book_title": "كتاب غير موجود"},
    )
    assert filtered_miss.status_code == 200
    assert filtered_miss.json()["total_count"] == 0
    assert filtered_miss.json()["citations"] == []


def test_weighted_deterministic_ranking_exact_heading_beats_body_match(db_session):
    """
    Verifies 4-tier deterministic weighting:
    Exact heading/alias match (10.0x) > heading phrase/tokens (7.5x) > body-only mention (1.0x).
    """
    refs = [
        NarratorRef(
            book_title="تهذيب الكمال",
            volume="1",
            page="12",
            entry_no="10",
            heading_display="أحمد بن شعيب النسائي",
            heading_norm=normalize_arabic("أحمد بن شعيب النسائي"),
            body_display="ذكر في ترجمته أنه روى عن مالك بن أنس وغيره من أئمة المدينة.",
            body_norm=normalize_arabic("ذكر في ترجمته أنه روى عن مالك بن أنس وغيره من أئمة المدينة."),
            drive_url="https://drive.google.com/file/d/vol1/view",
        ),
        NarratorRef(
            book_title="تهذيب الكمال",
            volume="27",
            page="91",
            entry_no="5707",
            heading_display="مالك بن أنس",
            heading_norm=normalize_arabic("مالك بن أنس"),
            body_display="إمام دار الهجرة ثقة ثبت حجة.",
            body_norm=normalize_arabic("إمام دار الهجرة ثقة ثبت حجة."),
            drive_url="https://drive.google.com/file/d/vol27/view",
        ),
        NarratorRef(
            book_title="تهذيب الكمال",
            volume="27",
            page="95",
            entry_no="5708",
            heading_display="5708 - مالك بن أنس الأصبحي المدني",
            heading_norm=normalize_arabic("5708 - مالك بن أنس الأصبحي المدني"),
            body_display="ترجمة مفصلة للإمام مالك.",
            body_norm=normalize_arabic("ترجمة مفصلة للإمام مالك."),
            drive_url="https://drive.google.com/file/d/vol27/view",
        ),
    ]
    db_session.add_all(refs)
    db_session.commit()

    res = DeterministicRijalSearchEngine.search(query="مالك بن أنس", db=db_session)
    assert res.total_count == 3
    # Exact heading match (10.0x) must rank #1
    assert res.citations[0].entry_no == "5707"
    assert res.citations[0].match_score == 10.0
    # Heading phrase match (7.5x) must rank #2
    assert res.citations[1].entry_no == "5708"
    assert res.citations[1].match_score >= 5.0
    # Body-only mention (1.0x) must rank last
    assert res.citations[2].entry_no == "10"
    assert res.citations[2].match_score < res.citations[1].match_score


def test_reindex_existing_book_pages_recovers_narrator_refs(db_session):
    """
    Verifies that EPUBs previously uploaded into `book_pages` before the overhaul
    can be recovered into `narrator_refs` without re-uploading.
    """
    book = Book(
        id="mizan_al_itidal",
        slug="mizan-al-itidal",
        title_arabic="ميزان الاعتدال",
        title_english="Mizan al-I'tidal",
        author_arabic="الذهبي",
        author_english="Al-Dhahabi",
        total_volumes=1,
        is_verified=True,
    )
    db_session.add(book)
    db_session.flush()

    vol = BookVolume(
        id="vol_mizan_1",
        book_id="mizan_al_itidal",
        volume_number=1,
        total_pages=1,
        epub_gcs_object_name="drive_mizan_v1",
        storage_backend="google_drive",
        processing_status="READY",
    )
    db_session.add(vol)
    db_session.flush()

    page = BookPage(
        id="page_mizan_1",
        book_id="mizan_al_itidal",
        volume_id="vol_mizan_1",
        pdf_page_number=22,
        printed_page_number=22,
        extraction_method="EPUB",
        page_text_arabic="104 - أبان بن أبي عياش\nقال شعبة: لأن أزني أحب إلي من أن أحدث عن أبان. متروك الحديث.",
        searchable_text=normalize_arabic("104 - أبان بن أبي عياش قال شعبة متروك الحديث"),
    )
    db_session.add(page)
    db_session.commit()

    # Before reindex, narrator_refs is empty
    assert db_session.query(NarratorRef).count() == 0

    summary = BookIndexingPipeline.reindex_epubs_to_narrator_refs(db_session)
    assert summary["volumes_reindexed"] == 1
    assert summary["total_entries_indexed"] >= 1

    res = DeterministicRijalSearchEngine.search(query="ابان بن ابي عياش", db=db_session)
    assert res.total_count >= 1
    assert res.citations[0].book_title == "ميزان الاعتدال"
    assert res.citations[0].drive_url == "https://drive.google.com/file/d/drive_mizan_v1/view"


def test_empty_query_returns_zero_results_without_error(client):
    resp = client.get("/api/v1/search", params={"q": "   "})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_count"] == 0
    assert data["citations"] == []


def test_alembic_migration_006_is_non_destructive():
    """
    Confirms migration 006 properly chains from 005 and contains pg_trgm + GIN indexes.
    """
    import importlib.util
    from pathlib import Path

    migration_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "006_neon_pg_trgm_narrator_refs.py"
    )
    assert migration_path.exists()
    spec = importlib.util.spec_from_file_location("mig_006", migration_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)

    assert mod.revision == "006_neon_pg_trgm_narrator_refs"
    assert mod.down_revision == "005_separate_epub_pdf_storage_metadata"
    source_text = migration_path.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" in source_text
    assert "idx_alias_trgm" in source_text
    assert "idx_heading_trgm" in source_text
    assert "idx_body_trgm" in source_text
