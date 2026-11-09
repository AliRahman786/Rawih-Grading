import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.api.fastapi_compat import HTTPException
from backend.api.v1.endpoints.auth import (
    login,
    register,
    get_me,
    get_current_user,
    _IN_MEMORY_SESSIONS,
    _REGISTERED_USERS,
)
from backend.api.v1.endpoints.user_activity import (
    list_bookmarks,
    add_bookmark,
    remove_bookmark,
    list_history,
    record_search,
    clear_history,
    _IN_MEMORY_BOOKMARKS,
    _IN_MEMORY_SEARCH_HISTORY,
)
from backend.api.v1.endpoints.books import get_pdf_page_view
from backend.schemas.user import (
    UserLoginRequest,
    UserRegisterRequest,
    BookmarkRequest,
    SearchHistoryCreateRequest,
    UserProfileResponse,
)


class _MockEntity:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class _MockQuery:
    def __init__(self, items):
        self._items = items if isinstance(items, list) else ([items] if items is not None else [])

    def options(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._items[0] if self._items else None

    def all(self):
        return list(self._items)


class _MockDbSession:
    def __init__(self, store):
        self.store = store

    def query(self, *models):
        cls_name = getattr(models[0], "__name__", str(models[0])) if models else ""
        return _MockQuery(self.store.get(cls_name, []))


class TestRawihBackendIntegration(unittest.TestCase):
    """
    Automated unit tests validating the FastAPI backend integration endpoints:
    1. Authentication (register, login, invalid credentials rejection, role escalation prevention, /me).
    2. Bookmarks (user-isolated list, add, remove).
    3. Search History (user-isolated list, record, clear).
    4. PDF Page Viewer (verified BookPage lookup and 404 on missing page).
    """

    def setUp(self):
        _IN_MEMORY_SESSIONS.clear()
        _REGISTERED_USERS.clear()
        _IN_MEMORY_BOOKMARKS.clear()
        _IN_MEMORY_SEARCH_HISTORY.clear()
        self.test_user = UserProfileResponse(
            id="test_user_cuj",
            email="test_scholar@rawihgrading.org",
            full_name="Dr. Scholar",
            role="researcher",
            is_active=True,
            member_since="1446 AH",
            narrators_studied_count=0,
            bookmarks_count=0,
            notes_count=0
        )

    def test_auth_register_login_and_me(self):
        # 1. Register user (even if client sends role='admin', server must assign 'researcher')
        reg_req = UserRegisterRequest(
            email="scholar@rawih.org",
            password="validPassword123",
            full_name="Scholar Ahmad",
            role="admin"
        )
        reg_res = register(reg_req, db=None)
        self.assertTrue(reg_res.access_token.startswith("token_"))
        self.assertEqual(reg_res.user.email, "scholar@rawih.org")
        self.assertEqual(reg_res.user.role, "researcher")

        # 2. Login with valid password
        login_req = UserLoginRequest(email="scholar@rawih.org", password="validPassword123")
        res = login(login_req, db=None)
        self.assertTrue(res.access_token.startswith("token_"))
        self.assertEqual(res.user.email, "scholar@rawih.org")

        # 3. Login with wrong password must raise 401
        bad_req = UserLoginRequest(email="scholar@rawih.org", password="wrongPassword999")
        with self.assertRaises(HTTPException) as ctx:
            login(bad_req, db=None)
        self.assertEqual(ctx.exception.status_code, 401)

        # 4. Unauthenticated get_current_user must raise 401
        with self.assertRaises(HTTPException) as unauth_ctx:
            get_current_user(authorization=None, db=None)
        self.assertEqual(unauth_ctx.exception.status_code, 401)

        # 5. Authenticated get_me returns profile
        me_res = get_me(current_user=res.user)
        self.assertEqual(me_res.email, "scholar@rawih.org")
        self.assertEqual(me_res.role, "researcher")

    def test_bookmarks_lifecycle_and_user_isolation(self):
        other_user = UserProfileResponse(
            id="other_user_99",
            email="other@rawihgrading.org",
            full_name="Other Researcher",
            role="researcher",
            is_active=True
        )

        # 1. Add bookmark for test_user
        bm_req = BookmarkRequest(narrator_id="n_shubah", custom_notes="Pioneer critic in Iraq.")
        bm = add_bookmark(bm_req, user=self.test_user, db=None)
        self.assertEqual(bm.narrator_id, "n_shubah")

        # 2. List bookmarks for test_user -> present
        bms = list_bookmarks(user=self.test_user, db=None)
        self.assertEqual(len(bms), 1)
        self.assertEqual(bms[0].narrator_id, "n_shubah")

        # 3. List bookmarks for other_user -> strictly empty (no cross-user leakage)
        other_bms = list_bookmarks(user=other_user, db=None)
        self.assertEqual(len(other_bms), 0)

        # 4. Remove bookmark
        remove_bookmark("n_shubah", user=self.test_user, db=None)
        bms_after = list_bookmarks(user=self.test_user, db=None)
        self.assertEqual(len(bms_after), 0)

    def test_search_history_lifecycle(self):
        h_req = SearchHistoryCreateRequest(query_text="شعبة بن الحجاج", query_language="ar", results_count=1)
        item = record_search(h_req, user=self.test_user, db=None)
        self.assertEqual(item.query_text, "شعبة بن الحجاج")

        hist = list_history(user=self.test_user, db=None)
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0].query_text, "شعبة بن الحجاج")

        clear_history(user=self.test_user, db=None)
        hist_after = list_history(user=self.test_user, db=None)
        self.assertEqual(len(hist_after), 0)

    def test_pdf_page_viewer_verified_and_missing(self):
        book = _MockEntity(
            id="b_tahdhib",
            title_arabic="تهذيب التهذيب",
            title_english="Tahdhib al-Tahdhib",
            volumes=[]
        )
        vol = _MockEntity(
            id="vol_9",
            book_id="b_tahdhib",
            volume_number=9,
            pdf_storage_path="gs://rawih-books/b_tahdhib/vol_9.pdf"
        )
        page = _MockEntity(
            id="pg_448",
            book_id="b_tahdhib",
            volume_id="vol_9",
            pdf_page_number=448,
            printed_page_number=445,
            page_text_arabic="قال يحيى بن معين: محمد بن مسلم الزهري ثقة ثبت."
        )
        mock_db = _MockDbSession({
            "Book": [book],
            "_DummyBookModel": [book, vol, page],
            "BookVolume": [vol],
            "BookPage": [page],
        })

        view = get_pdf_page_view(book_id="b_tahdhib", volume_number=9, page_number=448, db=mock_db)
        self.assertEqual(view.book_id, "b_tahdhib")
        self.assertEqual(view.volume_number, 9)
        self.assertEqual(view.pdf_page_number, 448)
        self.assertEqual(view.printed_page_number, 445)
        self.assertIn("vol_9.pdf#page=448", view.pdf_page_url)
        self.assertIn("محمد بن مسلم الزهري", view.page_text_arabic)

        # Requesting a non-existent page must raise 404, never return fabricated text
        with self.assertRaises(HTTPException) as ctx_404:
            get_pdf_page_view(book_id="b_tahdhib", volume_number=9, page_number=9999, db=mock_db)
        self.assertEqual(ctx_404.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
