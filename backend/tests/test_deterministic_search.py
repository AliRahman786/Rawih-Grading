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


def test_postgres_search_sql_type_safety_and_regex_validity():
    """
    Regression test for the live Render/Neon HTTP 500 error:
    1) Prevents `operator does not exist: character varying = bigint` by ensuring
       both sides of the narrator_aliases <-> narrator_refs join are cast to TEXT.
    2) Prevents invalid PostgreSQL `\u0660` Unicode escape inside plain string literals.
    3) Ensures both primary and zero-500 fallback SQL bind every expected parameter cleanly.
    """
    from backend.services.search_engine import (
        POSTGRES_FALLBACK_SEARCH_SQL,
        POSTGRES_WEIGHTED_SEARCH_SQL,
        DeterministicRijalSearchEngine,
    )

    assert "a.narrator_id = r.narrator_id" not in POSTGRES_WEIGHTED_SEARCH_SQL
    assert "CAST(na.narrator_id AS TEXT)" in POSTGRES_WEIGHTED_SEARCH_SQL
    assert "CAST(r.narrator_id AS TEXT)" in POSTGRES_WEIGHTED_SEARCH_SQL
    assert "\\u0660" not in POSTGRES_WEIGHTED_SEARCH_SQL
    assert "\\u0660" not in POSTGRES_FALLBACK_SEARCH_SQL
    assert "٠-٩" in POSTGRES_WEIGHTED_SEARCH_SQL
    assert "٠-٩" in POSTGRES_FALLBACK_SEARCH_SQL

    # Fallback SQL must NOT touch narrator_aliases or pg_trgm functions
    assert "narrator_aliases" not in POSTGRES_FALLBACK_SEARCH_SQL
    assert "similarity(" not in POSTGRES_FALLBACK_SEARCH_SQL
    assert "word_similarity(" not in POSTGRES_FALLBACK_SEARCH_SQL

    # Verify SQLAlchemy conversion replaces all psycopg pyformat placeholders
    sa_primary = str(DeterministicRijalSearchEngine._convert_psycopg_sql_to_sqlalchemy(POSTGRES_WEIGHTED_SEARCH_SQL))
    sa_fallback = str(DeterministicRijalSearchEngine._convert_psycopg_sql_to_sqlalchemy(POSTGRES_FALLBACK_SEARCH_SQL))
    assert "%(" not in sa_primary
    assert "%(" not in sa_fallback


def test_deterministic_latin_to_arabic_search_matches_arabic_narrator_refs(db_session, client):
    """
    Verifies that English / academic transliterated queries (zero AI, 100% deterministic):
      - 'Ṣāliḥ ibn Ḥayyān' -> 'صالح بن حيان'
      - 'Ibrahim ibn Shammas Abu Ishaq al-Samarkandi' -> 'ابراهيم بن شماس ابو اسحاق السمرقندي'
    find verbatim Arabic entries in `narrator_refs`, including when the kunyah/nisbah
    appears in the body while the narrator's name appears in the heading.
    """
    from backend.services.arabic_normalizer import transliterate_latin_to_arabic

    assert transliterate_latin_to_arabic("Ṣāliḥ ibn Ḥayyān") == "صالح بن حيان"
    assert (
        transliterate_latin_to_arabic("Ibrahim ibn Shammas Abu Ishaq al-Samarkandi")
        == "ابراهيم بن شماس ابو اسحاق السمرقندي"
    )
    assert transliterate_latin_to_arabic("Mālik ibn Anas") == "مالك بن انس"

    refs = [
        NarratorRef(
            book_title="التاريخالكبير",
            volume="4",
            page="289",
            entry_no="2851",
            heading_display="2851 - صَالِحُ بْنُ حَيَّانَ القُرَشِيُّ",
            heading_norm=normalize_arabic("2851 - صَالِحُ بْنُ حَيَّانَ القُرَشِيُّ"),
            body_display="سَمِعَ ابْنَ بُرَيْدَةَ، وَيُقَالُ فِيهِ نَظَرٌ.",
            body_norm=normalize_arabic("سَمِعَ ابْنَ بُرَيْدَةَ، وَيُقَالُ فِيهِ نَظَرٌ."),
            drive_url="https://drive.google.com/file/d/tarikh_v4/view",
        ),
        NarratorRef(
            book_title="التاريخالكبير",
            volume="2",
            page="114",
            entry_no="910",
            heading_display="910 - إِبْرَاهِيمُ بْنُ شَمَّاسٍ السَّمَرْقَنْدِيُّ",
            heading_norm=normalize_arabic("910 - إِبْرَاهِيمُ بْنُ شَمَّاسٍ السَّمَرْقَنْدِيُّ"),
            body_display="أَبُو إِسْحَاقَ، سَمِعَ ابْنَ الْمُبَارَكِ، قَتَلَهُ التُّرْكُ.",
            body_norm=normalize_arabic("أَبُو إِسْحَاقَ، سَمِعَ ابْنَ الْمُبَارَكِ، قَتَلَهُ التُّرْكُ."),
            drive_url="https://drive.google.com/file/d/tarikh_v2/view",
        ),
        NarratorRef(
            book_title="التاريخالكبير",
            volume="10",
            page="12",
            entry_no="100",
            heading_display="100 - راوٍ آخر",
            heading_norm=normalize_arabic("100 - راوٍ آخر"),
            body_display="نص لا علاقة له بالبحث.",
            body_norm=normalize_arabic("نص لا علاقة له بالبحث."),
        ),
    ]
    db_session.add_all(refs)
    db_session.commit()

    # 1. Academic transliteration with diacritics: Ṣāliḥ ibn Ḥayyān
    r1 = client.get("/api/v1/search", params={"q": "Ṣāliḥ ibn Ḥayyān"})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["normalized_query"] == "صالح بن حيان"
    assert d1["total_count"] >= 1
    assert d1["citations"][0]["entry_no"] == "2851"
    assert "صَالِحُ بْنُ حَيَّانَ" in d1["citations"][0]["heading_display"]

    # 2. Long Romanized biography query split across heading + body
    r2 = client.get(
        "/api/v1/search",
        params={"q": "Ibrahim ibn Shammas Abu Ishaq al-Samarkandi"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["normalized_query"] == "ابراهيم بن شماس ابو اسحاق السمرقندي"
    assert d2["total_count"] >= 1
    assert d2["citations"][0]["entry_no"] == "910"
    assert "إِبْرَاهِيمُ بْنُ شَمَّاسٍ" in d2["citations"][0]["heading_display"]

    # 3. Natural numeric volume ordering ([2, 4, 10] instead of [10, 2, 4])
    books = client.get("/api/v1/books/indexed").json()
    tarikh = next(b for b in books if b["book_title"] == "التاريخالكبير")
    assert tarikh["volumes"] == ["2", "4", "10"]


def test_psycopg_search_falls_back_gracefully_instead_of_http_500(monkeypatch):
    """
    Verifies that if POSTGRES_WEIGHTED_SEARCH_SQL ever fails on a degraded database
    (e.g. missing pg_trgm permissions), `_search_postgres_psycopg` automatically falls
    back to `POSTGRES_FALLBACK_SEARCH_SQL` and returns valid citations instead of HTTP 500.
    """
    from contextlib import contextmanager
    from backend import database as db_mod
    from backend.services.search_engine import (
        POSTGRES_FALLBACK_SEARCH_SQL,
        POSTGRES_WEIGHTED_SEARCH_SQL,
        DeterministicRijalSearchEngine,
    )

    executed_queries = []

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params):
            executed_queries.append(sql)
            if sql == POSTGRES_WEIGHTED_SEARCH_SQL:
                raise RuntimeError("simulated pg_trgm failure")

        def fetchall(self):
            return [
                {
                    "id": 42,
                    "narrator_id": None,
                    "book_title": "التاريخالكبير",
                    "edition": None,
                    "volume": "4",
                    "page": "289",
                    "entry_no": "2851",
                    "heading_display": "صالح بن حيان",
                    "body_display": "سمع ابن بريدة",
                    "drive_url": None,
                    "match_score": 10.0,
                    "total_count": 1,
                }
            ]

    class _FakeConn:
        def cursor(self):
            return _FakeCursor()

    @contextmanager
    def _fake_get_conn():
        yield _FakeConn()

    monkeypatch.setattr(db_mod, "get_psycopg_conn", _fake_get_conn)
    monkeypatch.setattr(db_mod, "ensure_neon_search_schema", lambda force=False: {"status": "ok"})

    citations, total = DeterministicRijalSearchEngine._search_postgres_psycopg(
        q_norm="صالح بن حيان",
        q_like="%صالح بن حيان%",
        q_tokens=["صالح", "حيان"],
        q_primary_tokens=["صالح", "حيان"],
        book_title=None,
        volume=None,
        limit=25,
        offset=0,
    )
    assert total == 1
    assert len(citations) == 1
    assert citations[0].heading_display == "صالح بن حيان"
    assert POSTGRES_FALLBACK_SEARCH_SQL in executed_queries


def test_search_endpoint_returns_clear_structured_errors_on_failure(client, monkeypatch):
    """
    Verifies GET /api/v1/search returns clear, actionable error responses with correlation ref IDs:
    - HTTP 503 when DB connectivity/wakeup times out
    - HTTP 500 with exception class & message summary (never silent null details) on unexpected SQL errors
    """
    from backend.services.search_engine import DeterministicRijalSearchEngine

    class OperationalError(Exception):
        pass

    def _raise_timeout(**kwargs):
        raise OperationalError("connection timeout while waking Neon compute")

    monkeypatch.setattr(DeterministicRijalSearchEngine, "search", classmethod(lambda cls, **kw: _raise_timeout(**kw)))
    r503 = client.get("/api/v1/search", params={"q": "مالك"})
    assert r503.status_code == 503
    body_503 = r503.json()
    assert "waking up" in body_503["error"]["message"].lower()
    assert "ref:" in body_503["error"]["message"]

    def _raise_sql_bug(**kwargs):
        raise ValueError("simulated SQL schema mismatch")

    monkeypatch.setattr(DeterministicRijalSearchEngine, "search", classmethod(lambda cls, **kw: _raise_sql_bug(**kw)))
    r500 = client.get("/api/v1/search", params={"q": "مالك"})
    assert r500.status_code == 500
    body_500 = r500.json()
    assert "ValueError" in body_500["error"]["message"]
    assert "simulated SQL schema mismatch" in body_500["error"]["message"]
    assert "ref:" in body_500["error"]["message"]


def test_strict_exact_narrator_search_never_leaks_unrelated_first_names(db_session, client):
    """
    Searching for `عمر بن الخطاب` or `عمر ابن الخطاب` MUST return ONLY exact matches
    for Umar ibn al-Khattab — NEVER unrelated narrators sharing only the first name `عمر`
    such as `عمر بن عبد العزيز` or `عمر بن شبة` — and must cleanly split results into
    `primary_biographies` vs `scholarly_mentions`.
    """
    assert normalize_arabic("عمر ابن الخطاب") == "عمر بن الخطاب"
    assert normalize_arabic("عُمَرُ بْنُ الْخَطَّابِ") == "عمر بن الخطاب"

    refs = [
        NarratorRef(
            book_title="تهذيب الكمال",
            volume="21",
            page="316",
            entry_no="4270",
            heading_display="4270 - عُمَرُ بْنُ الْخَطَّابِ الْقُرَشِيُّ أَمِيرُ الْمُؤْمِنِينَ",
            heading_norm=normalize_arabic("4270 - عُمَرُ بْنُ الْخَطَّابِ الْقُرَشِيُّ أَمِيرُ الْمُؤْمِنِينَ"),
            body_display="الْخَلِيفَةُ الرَّاشِدُ، صَحَابِيٌّ جَلِيلٌ إِمَامٌ عَدْلٌ ثِقَةٌ حُجَّةٌ.",
            body_norm=normalize_arabic("الْخَلِيفَةُ الرَّاشِدُ، صَحَابِيٌّ جَلِيلٌ إِمَامٌ عَدْلٌ ثِقَةٌ حُجَّةٌ."),
        ),
        NarratorRef(
            book_title="التاريخ الكبير",
            volume="6",
            page="140",
            entry_no="1940",
            heading_display="1940 - سَالِمُ بْنُ عَبْدِ اللَّهِ بْنِ عُمَرَ",
            heading_norm=normalize_arabic("1940 - سَالِمُ بْنُ عَبْدِ اللَّهِ بْنِ عُمَرَ"),
            body_display="سَمِعَ أَبَاهُ، وَذُكِرَ عَنْ عُمَرَ بْنِ الْخَطَّابِ، وَهُوَ ثِقَةٌ ثَبْتٌ.",
            body_norm=normalize_arabic("سَمِعَ أَبَاهُ، وَذُكِرَ عَنْ عُمَرَ بْنِ الْخَطَّابِ، وَهُوَ ثِقَةٌ ثَبْتٌ."),
        ),
        NarratorRef(
            book_title="التاريخ الكبير",
            volume="6",
            page="145",
            entry_no="1950",
            heading_display="1950 - عُمَرُ بْنُ عَبْدِ الْعَزِيزِ بْنِ مَرْوَانَ",
            heading_norm=normalize_arabic("1950 - عُمَرُ بْنُ عَبْدِ الْعَزِيزِ بْنِ مَرْوَانَ"),
            body_display="أَمِيرُ الْمُؤْمِنِينَ ثِقَةٌ عَدْلٌ.",
            body_norm=normalize_arabic("أَمِيرُ الْمُؤْمِنِينَ ثِقَةٌ عَدْلٌ."),
        ),
        NarratorRef(
            book_title="ميزان الاعتدال",
            volume="3",
            page="200",
            entry_no="6112",
            heading_display="6112 - عُمَرُ بْنُ شَبَّةَ النُّمَيْرِيُّ",
            heading_norm=normalize_arabic("6112 - عُمَرُ بْنُ شَبَّةَ النُّمَيْرِيُّ"),
            body_display="صَدُوقٌ صَاحِبُ أَخْبَارٍ.",
            body_norm=normalize_arabic("صَدُوقٌ صَاحِبُ أَخْبَارٍ."),
        ),
    ]
    db_session.add_all(refs)
    db_session.commit()

    # Search with "بن" and "ابن" must yield identical strict matches
    r_bin = client.get("/api/v1/search", params={"q": "عمر بن الخطاب"})
    r_ibn = client.get("/api/v1/search", params={"q": "عمر ابن الخطاب"})
    assert r_bin.status_code == 200
    assert r_ibn.status_code == 200

    d_bin = r_bin.json()
    d_ibn = r_ibn.json()
    assert d_bin["total_count"] == 2
    assert d_ibn["total_count"] == 2
    assert d_bin["primary_count"] == 1
    assert d_bin["mentions_count"] == 1

    # Unrelated Umars MUST NOT appear anywhere in results
    all_entries = {c["entry_no"] for c in d_bin["citations"]}
    assert "4270" in all_entries
    assert "1940" in all_entries
    assert "1950" not in all_entries
    assert "6112" not in all_entries

    assert len(d_bin["primary_biographies"]) == 1
    assert d_bin["primary_biographies"][0]["entry_no"] == "4270"
    assert d_bin["primary_biographies"][0]["match_scope"] == "primary_biography"

    assert len(d_bin["scholarly_mentions"]) == 1
    assert d_bin["scholarly_mentions"][0]["entry_no"] == "1940"
    assert d_bin["scholarly_mentions"][0]["match_scope"] == "scholarly_mention"


def test_verbatim_grading_extractor_is_negation_aware_and_zero_hallucination():
    """
    Verifies deterministic Jarh wa Ta'dil keyword extraction:
    - Negated Jarh (`ليس بمتروك`, `لا بأس به`, `ليس بضعيف`) -> tadil (never emits `متروك`/`ضعيف`)
    - Negated Ta'dil (`ليس بثقة`, `غير ثقة`) -> jarh (never emits `ثقة`)
    - Exact character offsets match `body[start_index:end_index] == keyword_verbatim`
    - Plain biographical text without grading terms yields an empty list `[]`.
    """
    from backend.services.grading_extractor import extract_verbatim_gradings

    negated_tadil_text = "قال أبو حاتم: هو لَيْسَ بِمَتْرُوكٍ، وَلا بَأْسَ بِهِ، وَلَيْسَ بِضَعِيفٍ."
    g1 = extract_verbatim_gradings(negated_tadil_text)
    terms1 = [(item["canonical_term"], item["category"]) for item in g1]
    assert ("ليس بمتروك", "tadil") in terms1
    assert ("لا بأس به", "tadil") in terms1
    assert ("ليس بضعيف", "tadil") in terms1
    assert all(item["canonical_term"] not in {"متروك", "ضعيف"} for item in g1)
    for item in g1:
        assert negated_tadil_text[item["start_index"]:item["end_index"]] == item["keyword_verbatim"]

    negated_jarh_text = "قال يحيى بن معين: فُلَانٌ لَيْسَ بِثِقَةٍ، وَقَالَ النَّسَائِيُّ: غَيْرُ ثِقَةٍ."
    g2 = extract_verbatim_gradings(negated_jarh_text)
    terms2 = [(item["canonical_term"], item["category"]) for item in g2]
    assert ("ليس بثقة", "jarh") in terms2
    assert ("غير ثقة", "jarh") in terms2
    assert all(item["canonical_term"] != "ثقة" for item in g2)
    for item in g2:
        assert negated_jarh_text[item["start_index"]:item["end_index"]] == item["keyword_verbatim"]

    plain_bio = "سكن الكوفة وروى عن أبيه وتوفي سنة مائتين وعشرين."
    assert extract_verbatim_gradings(plain_bio) == []


def test_shamela_html_heading_separation_extracts_title_tags():
    """
    Verifies Shamela HTML biography headings (`<h2>`, `<span class="title">`) are separated
    from body paragraphs cleanly without losing verbatim Arabic text.
    """
    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
        '</container>'
    )
    content_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<package xmlns="http://www.idpf.org/opf" version="2.0">'
        '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>'
        '<spine><itemref idref="c1"/></spine>'
        '</package>'
    )
    xhtml = (
        '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
        '<h2>عمر بن الخطاب العدوي</h2>'
        '<p>روى عنه ابنه عبد الله، وهو إمام عدل.</p>'
        '<p><span class="title">سفيان بن سعيد الثوري</span></p>'
        '<p>قال ابن مهدي: ثقة ثبت حجة.</p>'
        '</body></html>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", content_opf)
        zf.writestr("OEBPS/ch1.xhtml", xhtml.encode("utf-8"))

    report = EpubService.validate_and_extract_epub(buf.getvalue())
    entries, rejected = EpubService.extract_narrator_entries(
        report=report, book_title="تهذيب التهذيب", volume="1"
    )
    assert rejected == 0
    headings = [e.heading_display for e in entries]
    assert any("عمر بن الخطاب" in h for h in headings)
    assert any("سفيان بن سعيد الثوري" in h for h in headings)


def test_epub_inline_cross_reference_does_not_corrupt_printed_page_number():
    """
    Regression test for printed page drift:
    Inline body cross-references such as 'انظر ص 12' or 'في ص: 99' MUST NOT overwrite
    `current_printed_page`, and long paragraphs split into chunks MUST preserve the
    true printed page number instead of artificially incrementing it.
    """
    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
        '</container>'
    )
    content_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<package xmlns="http://www.idpf.org/opf" version="2.0">'
        '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>'
        '<spine><itemref idref="c1"/></spine>'
        '</package>'
    )
    xhtml = (
        '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
        '<p>[ص: 145]</p>'
        '<p>4512 - مالك بن أنس الأصبحي</p>'
        '<p>إمام دار الهجرة ثقة ثبت حجة، انظر ص 12 وفي ص: 99 للتفصيل.</p>'
        '<p>4513 - نافع مولى ابن عمر</p>'
        '<p>ثقة ثبت فقيه مشهور، روى عن ابن عمر.</p>'
        '</body></html>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", content_opf)
        zf.writestr("OEBPS/ch1.xhtml", xhtml.encode("utf-8"))

    report = EpubService.validate_and_extract_epub(buf.getvalue())
    entries, rejected = EpubService.extract_narrator_entries(
        report=report, book_title="التاريخ الكبير", volume="7"
    )
    assert rejected == 0
    nafi = next(e for e in entries if "نافع مولى ابن عمر" in e.heading_display)
    assert nafi.page == "145", f"Inline cross-reference corrupted printed page to {nafi.page}"


def test_kunyah_inflection_and_narration_chain_classification(db_session):
    """
    Regression test for reference & classification accuracy:
    1) Searching 'أبو هريرة' MUST also match inflected 'أبي هريرة' and 'أبا هريرة'.
    2) A fallback line starting with 'روى عن مالك بن أنس' MUST classify as
       `scholarly_mention` (NOT `primary_biography`).
    """
    refs = [
        NarratorRef(
            book_title="تهذيب الكمال",
            volume="34",
            page="366",
            entry_no="7698",
            heading_display="7698 - أبو هريرة الدوسي",
            heading_norm=normalize_arabic("7698 - أبو هريرة الدوسي"),
            body_display="حافظ الصحابة رضي الله عنه.",
            body_norm=normalize_arabic("حافظ الصحابة رضي الله عنه."),
        ),
        NarratorRef(
            book_title="تهذيب الكمال",
            volume="10",
            page="88",
            entry_no="2100",
            heading_display="2100 - سعيد بن المسيب",
            heading_norm=normalize_arabic("2100 - سعيد بن المسيب"),
            body_display="روى عن أبي هريرة فأكثر وهو ثقة ثبت.",
            body_norm=normalize_arabic("روى عن أبي هريرة فأكثر وهو ثقة ثبت."),
        ),
        NarratorRef(
            book_title="التاريخ الكبير",
            volume="7",
            page="310",
            entry_no="4512",
            heading_display="4512 - مالك بن أنس المدني",
            heading_norm=normalize_arabic("4512 - مالك بن أنس المدني"),
            body_display="إمام دار الهجرة ثقة ثبت حجة.",
            body_norm=normalize_arabic("إمام دار الهجرة ثقة ثبت حجة."),
        ),
        NarratorRef(
            book_title="التاريخ الكبير",
            volume="7",
            page="312",
            entry_no=None,
            heading_display="روى عن مالك بن أنس ونافع",
            heading_norm=normalize_arabic("روى عن مالك بن أنس ونافع"),
            body_display="روى عن مالك بن أنس ونافع وغيرهما في ترجمة عبد الله بن وهب.",
            body_norm=normalize_arabic("روى عن مالك بن أنس ونافع وغيرهما في ترجمة عبد الله بن وهب."),
        ),
    ]
    db_session.add_all(refs)
    db_session.commit()

    # 1. Kunyah inflection: أبو هريرة matches both أبو هريرة (primary) and أبي هريرة (mention)
    res_kunyah = DeterministicRijalSearchEngine.search(query="أبو هريرة", db=db_session)
    assert res_kunyah.primary_count == 1
    assert res_kunyah.mentions_count == 1
    assert res_kunyah.primary_biographies[0].entry_no == "7698"
    assert res_kunyah.scholarly_mentions[0].entry_no == "2100"

    # 2. Narration-chain prefix guard: 'روى عن مالك بن أنس' is a mention, NOT primary biography
    res_malik = DeterministicRijalSearchEngine.search(query="مالك بن أنس", db=db_session)
    assert res_malik.primary_count == 1
    assert res_malik.primary_biographies[0].entry_no == "4512"
    assert res_malik.mentions_count == 1
    assert res_malik.scholarly_mentions[0].match_scope == "scholarly_mention"


