import unittest
from backend.api.v1.endpoints.auth import _IN_MEMORY_SESSIONS
from backend.schemas.user import UserProfileResponse

try:
    from fastapi.testclient import TestClient
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False
    TestClient = None  # type: ignore


def _get_admin_headers() -> dict:
    token = "token_test_admin_v1"
    _IN_MEMORY_SESSIONS[token] = UserProfileResponse(
        id="admin_v1",
        email="admin@rawihgrading.org",
        full_name="Curator Admin",
        role="admin",
        is_active=True
    ).model_dump()
    return {"Authorization": f"Bearer {token}"}


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_create_and_get_book(client: TestClient) -> None:
    headers = _get_admin_headers()
    # 1. Create a canonical reference book (Admin required)
    book_payload = {
        "id": "b_tahdhib",
        "slug": "tahdhib-al-tahdhib-852",
        "title_arabic": "تهذيب التهذيب",
        "title_english": "Tahdhib al-Tahdhib",
        "author_arabic": "ابن حجر العسقلاني",
        "author_english": "Ibn Hajar al-Asqalani",
        "author_death_year_hijri": 852,
        "total_volumes": 12,
        "is_verified": True,
        "description": "Premier biographical dictionary of Hadith transmitters."
    }
    create_res = client.post("/api/v1/books", json=book_payload, headers=headers)
    assert create_res.status_code == 201
    created_data = create_res.json()
    assert created_data["id"] == "b_tahdhib"
    assert created_data["title_arabic"] == "تهذيب التهذيب"

    # 2. List books (public researcher endpoint)
    list_res = client.get("/api/v1/books")
    assert list_res.status_code == 200
    books = list_res.json()
    assert len(books) == 1
    assert books[0]["id"] == "b_tahdhib"

    # 3. Get book by ID
    get_res = client.get("/api/v1/books/b_tahdhib")
    assert get_res.status_code == 200
    assert get_res.json()["author_english"] == "Ibn Hajar al-Asqalani"


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_create_and_search_narrator(client: TestClient) -> None:
    headers = _get_admin_headers()
    # 1. Create a narrator (Admin required)
    narrator_payload = {
        "id": "n_zuhri",
        "canonical_name_arabic": "محمد بن مسلم بن شهاب الزهري",
        "canonical_name_english": "Muhammad ibn Shihab al-Zuhri",
        "kunya_arabic": "أبو بكر",
        "tabaqah": "Tabi'i",
        "death_year_hijri": 124,
        "biography_summary": "Imam and primary compiler of prophetic traditions."
    }
    create_res = client.post("/api/v1/narrators", json=narrator_payload, headers=headers)
    assert create_res.status_code == 201
    assert create_res.json()["id"] == "n_zuhri"

    # 2. Search narrator by English name
    search_res = client.get("/api/v1/narrators?q=Zuhri")
    assert search_res.status_code == 200
    results = search_res.json()
    assert len(results) == 1
    assert results[0]["id"] == "n_zuhri"

    # 3. Search narrator by Arabic name
    search_ar_res = client.get("/api/v1/narrators?q=الزهري")
    assert search_ar_res.status_code == 200
    assert len(search_ar_res.json()) == 1

    # 4. Get by ID
    detail_res = client.get("/api/v1/narrators/n_zuhri")
    assert detail_res.status_code == 200
    assert detail_res.json()["tabaqah"] == "Tabi'i"
    assert "statements" in detail_res.json()


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_not_found_error_handling(client: TestClient) -> None:
    res = client.get("/api/v1/narrators/non_existent_id")
    assert res.status_code == 404
    error_data = res.json()
    assert "error" in error_data
    assert error_data["error"]["code"] == "HTTP_404"
    assert "not found" in error_data["error"]["message"].lower()


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_validation_error_handling(client: TestClient) -> None:
    headers = _get_admin_headers()
    # Missing required fields (with valid admin token so request validation is reached)
    invalid_payload = {"id": "bad_id"}
    res = client.post("/api/v1/books", json=invalid_payload, headers=headers)
    assert res.status_code == 422
    error_data = res.json()
    assert "error" in error_data
    assert error_data["error"]["code"] == "VALIDATION_ERROR"
    assert "details" in error_data["error"]
