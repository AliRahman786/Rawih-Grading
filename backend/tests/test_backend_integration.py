import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.api.v1.endpoints.auth import login, register, get_me, _IN_MEMORY_SESSIONS
from backend.api.v1.endpoints.user_activity import (
    list_bookmarks,
    add_bookmark,
    remove_bookmark,
    list_history,
    record_search,
    clear_history,
)
from backend.api.v1.endpoints.books import get_pdf_page_view
from backend.schemas.user import (
    UserLoginRequest,
    UserRegisterRequest,
    BookmarkRequest,
    SearchHistoryCreateRequest,
    UserProfileResponse,
)


class TestRawihBackendIntegration(unittest.TestCase):
    """
    Automated unit tests validating the FastAPI backend integration endpoints:
    1. Authentication (login, register, user profile /me).
    2. Bookmarks (list, add, remove).
    3. Search History (list, record, clear).
    4. PDF Page Viewer (physical volume and page Arabic text and deep link).
    """

    def setUp(self):
        self.test_user = UserProfileResponse(
            id="test_user_cuj",
            email="test_scholar@rawihgrading.org",
            full_name="Dr. Scholar",
            role="researcher",
            is_active=True,
            member_since="1445 AH",
            narrators_studied_count=10,
            bookmarks_count=1,
            notes_count=3
        )

    def test_auth_login_and_me(self):
        # Test login
        req = UserLoginRequest(email="scholar@rawih.org", password="validPassword123")
        res = login(req, db=None)
        self.assertTrue(res.access_token.startswith("token_"))
        self.assertEqual(res.user.email, "scholar@rawih.org")

        # Test get_me
        me_res = get_me(current_user=res.user)
        self.assertEqual(me_res.email, "scholar@rawih.org")
        self.assertEqual(me_res.role, "researcher")

    def test_auth_register(self):
        req = UserRegisterRequest(email="new_student@rawih.org", password="secretPassword", full_name="Student Ahmad")
        res = register(req, db=None)
        self.assertTrue(res.access_token.startswith("token_"))
        self.assertEqual(res.user.full_name, "Student Ahmad")

    def test_bookmarks_lifecycle(self):
        # 1. Add bookmark
        bm_req = BookmarkRequest(narrator_id="n_shubah", custom_notes="Pioneer critic in Iraq.")
        bm = add_bookmark(bm_req, user=self.test_user)
        self.assertEqual(bm.narrator_id, "n_shubah")

        # 2. List bookmarks
        bms = list_bookmarks(user=self.test_user)
        self.assertTrue(any(b.narrator_id == "n_shubah" for b in bms))

        # 3. Remove bookmark
        remove_bookmark("n_shubah", user=self.test_user)
        bms_after = list_bookmarks(user=self.test_user)
        self.assertFalse(any(b.narrator_id == "n_shubah" and b.id == bm.id for b in bms_after))

    def test_search_history_lifecycle(self):
        # 1. Record search
        h_req = SearchHistoryCreateRequest(query_text="شعبة بن الحجاج", query_language="ar", results_count=1)
        item = record_search(h_req, user=self.test_user)
        self.assertEqual(item.query_text, "شعبة بن الحجاج")

        # 2. List history
        hist = list_history(user=self.test_user)
        self.assertTrue(any(h.query_text == "شعبة بن الحجاج" for h in hist))

        # 3. Clear history
        clear_history(user=self.test_user)
        hist_after = list_history(user=self.test_user)
        self.assertFalse(any(h.query_text == "شعبة بن الحجاج" for h in hist_after))

    def test_pdf_page_viewer(self):
        # Get physical page view
        view = get_pdf_page_view(book_id="b_tahdhib", volume_number=9, page_number=448, db=None)
        self.assertEqual(view.book_id, "b_tahdhib")
        self.assertEqual(view.volume_number, 9)
        self.assertEqual(view.pdf_page_number, 448)
        self.assertIn("gs://rawih-books/b_tahdhib/vol_9.pdf#page=448", view.pdf_page_url)
        self.assertTrue(len(view.page_text_arabic) > 10)


if __name__ == "__main__":
    unittest.main()
