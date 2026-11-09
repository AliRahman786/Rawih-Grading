import unittest
try:
    from fastapi.testclient import TestClient
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False
    TestClient = None  # type: ignore


@unittest.skipUnless(HAS_FASTAPI, "FastAPI not installed in container")
def test_create_and_get_book(client: TestClient) -> None:
    # 1. Create a canonical reference book
    book_payload = {
        "id": "b_tahdhib",
        "title_arabic": "تهذيب التهذيب",
        "title_english": "Tahdhib al-Tahdhib",
        "author_arabic": "ابن حجر العسقلاني",
        "author_english": "Ibn Hajar al-Asqalani",
        "death_year_hijri": 852,
        "total_volumes": 12,
        "verified_text_pdf": True,
        "description": "Premier biographical dictionary of Hadith transmitters."
    }
    create_res = client.post("/api/v1/books", json=book_payload)
    assert create_res.status_code == 201
    created_data = create_res.json()
    assert created_data["id"] == "b_tahdhib"
    assert created_data["title_arabic"] == "تهذيب التهذيب"

    # 2. List books
    list_res = client.get("/api/v1/books")
    assert list_res.status_code == 200
    books = list_res.json()
    assert len(books) == 1
    assert books[0]["id"] == "b_tahdhib"

    # 3. Get book by ID
    get_res = client.get("/api/v1/books/b_tahdhib")
    assert get_res.status_code == 200
    assert get_res.json()["author_english"] == "Ibn Hajar al-Asqalani"


def test_create_and_search_narrator(client: TestClient) -> None:
    # 1. Create a narrator
    narrator_payload = {
        "id": "n_zuhri",
        "name_arabic": "محمد بن مسلم بن شهاب الزهري",
        "name_english": "Muhammad ibn Shihab al-Zuhri",
        "kunya": "أبو بكر",
        "generation": "Tabi'i",
        "overall_grade_arabic": "ثقة ثبت إمام",
        "overall_grade_english": "Siqah Thabt",
        "death_year_hijri": 124,
        "biography": "Imam and primary compiler of prophetic traditions."
    }
    create_res = client.post("/api/v1/narrators", json=narrator_payload)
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
    assert detail_res.json()["generation"] == "Tabi'i"
    assert "evaluations" in detail_res.json()


def test_not_found_error_handling(client: TestClient) -> None:
    res = client.get("/api/v1/narrators/non_existent_id")
    assert res.status_code == 404
    error_data = res.json()
    assert "error" in error_data
    assert error_data["error"]["code"] == "HTTP_404"
    assert "not found" in error_data["error"]["message"].lower()


def test_validation_error_handling(client: TestClient) -> None:
    # Missing required fields
    invalid_payload = {"id": "bad_id"}
    res = client.post("/api/v1/books", json=invalid_payload)
    assert res.status_code == 422
    error_data = res.json()
    assert "error" in error_data
    assert error_data["error"]["code"] == "VALIDATION_ERROR"
    assert "details" in error_data["error"]
