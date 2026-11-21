import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath("."))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import Settings, normalize_database_url
from backend.database import Base
from backend.main import app, _bootstrap_admin_user
from backend.models.book import Book, BookVolume
from backend.models.user import User
from backend.services.google_drive_storage import GoogleDriveAdapter
from backend.services.storage_service import StorageService
from backend.tests.sample_pdf_factory import create_minimal_pdf_bytes


class _MockHttpResponse:
    def __init__(self, status_code: int, json_data=None, content: bytes = b""):
        self.status_code = status_code
        self._json_data = json_data
        self.content = content
        self.text = json.dumps(json_data) if json_data is not None else ""

    def json(self):
        return self._json_data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self) -> bytes:
        return self.content

    def iter_bytes(self, chunk_size: int = 65536):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i : i + chunk_size]


class _InMemoryGoogleDriveTransport:
    """
    Stateful in-memory mock for Google Drive OAuth2 + Drive v3 REST calls via httpx.
    Supports token refresh, folder lookup/create, multipart upload, resumable upload,
    GET metadata, alt=media download, PATCH overwrite, and DELETE.
    """

    def __init__(self):
        self.folders = {}  # (parent_id, name) -> folder_id
        self.files = {}    # file_id -> {"id": ..., "name": ..., "parents": [...], "bytes": b""}
        self._resumable_sessions = {}
        self._counter = 100

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}_{self._counter}"

    def make_client(self, **kwargs):
        transport = self

        class _Client:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def request(self, method: str, url: str, headers=None, params=None, data=None, json=None, content=None, **kw):
                return transport.handle(method, url, headers=headers, params=params, data=data, json_body=json, content=content)

            def get(self, url: str, headers=None, params=None, **kw):
                return self.request("GET", url, headers=headers, params=params)

            def post(self, url: str, headers=None, params=None, data=None, json=None, content=None, **kw):
                return self.request("POST", url, headers=headers, params=params, data=data, json=json, content=content)

            def patch(self, url: str, headers=None, params=None, data=None, json=None, content=None, **kw):
                return self.request("PATCH", url, headers=headers, params=params, data=data, json=json, content=content)

            def put(self, url: str, headers=None, params=None, data=None, json=None, content=None, **kw):
                return self.request("PUT", url, headers=headers, params=params, data=data, json=json, content=content)

            def delete(self, url: str, headers=None, params=None, **kw):
                return self.request("DELETE", url, headers=headers, params=params)

            def stream(self, method: str, url: str, headers=None, params=None, data=None, json=None, content=None, **kw):
                return self.request(method, url, headers=headers, params=params, data=data, json=json, content=content)

        return _Client()

    def handle(self, method, url, headers=None, params=None, data=None, json_body=None, content=None):
        headers = headers or {}
        params = params or {}

        # 1. OAuth2 token endpoint
        if "oauth2.googleapis.com/token" in url and method == "POST":
            return _MockHttpResponse(200, {"access_token": "mock_drive_access_token", "expires_in": 3600})

        # 2. Multipart upload (create or overwrite)
        if "upload/drive/v3/files" in url:
            upload_type = params.get("uploadType")
            if upload_type == "multipart":
                raw = content if isinstance(content, (bytes, bytearray)) else b""
                # Parse boundary to extract JSON metadata part and binary file part
                ct = headers.get("Content-Type", "")
                boundary = ct.split("boundary=")[-1].strip()
                parts = raw.split(("--" + boundary).encode("utf-8"))
                meta_json = {}
                payload_bytes = b""
                for p in parts:
                    if b"application/json" in p:
                        body = p.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                        meta_json = json.loads(body.decode("utf-8"))
                    elif b"Content-Type:" in p:
                        payload_bytes = p.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]

                if method == "PATCH":
                    file_id = url.rstrip("/").split("/")[-1]
                    if file_id in self.files:
                        self.files[file_id]["bytes"] = bytes(payload_bytes)
                        self.files[file_id]["size"] = str(len(payload_bytes))
                        return _MockHttpResponse(200, {"id": file_id, "name": self.files[file_id]["name"], "size": str(len(payload_bytes))})
                    return _MockHttpResponse(404, {"error": "not found"})

                file_id = self._next_id("gdf")
                self.files[file_id] = {
                    "id": file_id,
                    "name": meta_json.get("name", "unnamed"),
                    "parents": meta_json.get("parents", []),
                    "bytes": bytes(payload_bytes),
                    "size": str(len(payload_bytes)),
                }
                return _MockHttpResponse(200, {"id": file_id, "name": meta_json.get("name"), "size": str(len(payload_bytes))})

        # 3. Drive v3 metadata & search
        if url.endswith("/drive/v3/files") and method == "GET":
            q = params.get("q", "")
            matched = []
            # Check folder lookup vs file lookup
            if "mimeType = 'application/vnd.google-apps.folder'" in q:
                for (parent_id, name), fid in self.folders.items():
                    if f"'{parent_id}' in parents" in q and f"name = '{name}'" in q:
                        matched.append({"id": fid, "name": name})
            else:
                for fid, info in self.files.items():
                    parents = info.get("parents") or []
                    name = info.get("name", "")
                    if f"name = '{name}'" in q and any(f"'{p}' in parents" in q for p in parents):
                        matched.append({"id": fid, "name": name, "size": info["size"]})
            return _MockHttpResponse(200, {"files": matched})

        if url.endswith("/drive/v3/files") and method == "POST":
            body = json_body or {}
            if body.get("mimeType") == "application/vnd.google-apps.folder":
                parent_id = (body.get("parents") or ["root"])[0]
                name = body.get("name", "folder")
                fid = self._next_id("fld")
                self.folders[(parent_id, name)] = fid
                return _MockHttpResponse(200, {"id": fid, "name": name})

        if "/drive/v3/files/" in url:
            file_id = url.split("/drive/v3/files/")[-1].split("?")[0]
            if method == "GET":
                info = self.files.get(file_id)
                if not info:
                    return _MockHttpResponse(404, {"error": "File not found"})
                if params.get("alt") == "media":
                    return _MockHttpResponse(200, content=info["bytes"])
                return _MockHttpResponse(200, {"id": file_id, "name": info["name"], "size": info["size"], "trashed": False})
            if method == "DELETE":
                if file_id in self.files:
                    del self.files[file_id]
                    return _MockHttpResponse(204)
                return _MockHttpResponse(404, {"error": "File not found"})

        return _MockHttpResponse(400, {"error": f"Unhandled mock Drive call: {method} {url}"})


class TestGoogleDriveAndAdminWeb(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        self._orig_drive_factory = GoogleDriveAdapter._http_client_factory
        self._orig_drive_cache = (GoogleDriveAdapter._cached_access_token, GoogleDriveAdapter._token_expires_at)
        StorageService._gcs_client_factory = None
        GoogleDriveAdapter.reset_cache()

        self.transport = _InMemoryGoogleDriveTransport()
        GoogleDriveAdapter._http_client_factory = self.transport.make_client

        os.environ["ENVIRONMENT"] = "production"
        os.environ["SECRET_KEY"] = ""
        os.environ["JWT_SECRET_KEY"] = "super_strong_render_jwt_secret_key_2026"
        os.environ["STORAGE_BACKEND"] = "google_drive"
        os.environ["GOOGLE_DRIVE_CLIENT_ID"] = "mock-client-id"
        os.environ["GOOGLE_DRIVE_CLIENT_SECRET"] = "mock-client-secret"
        os.environ["GOOGLE_DRIVE_REFRESH_TOKEN"] = "mock-refresh-token"
        os.environ["GOOGLE_DRIVE_ROOT_FOLDER_ID"] = "root_folder_rawih"

    def tearDown(self):
        GoogleDriveAdapter._http_client_factory = self._orig_drive_factory
        GoogleDriveAdapter.reset_cache()
        GoogleDriveAdapter._cached_access_token, GoogleDriveAdapter._token_expires_at = self._orig_drive_cache
        StorageService._gcs_client_factory = None
        os.environ.clear()
        os.environ.update(self._env_backup)

    def test_01_google_drive_epub_and_pdf_roundtrip_in_production_mode(self):
        self.assertTrue(GoogleDriveAdapter.is_configured())

        # Operational probe must succeed in production mode with Google Drive (no GCS creds)
        status_report = StorageService.verify_operational_status(perform_roundtrip=True)
        self.assertEqual(status_report["backend"], "google_drive")
        self.assertTrue(status_report["operational"], f"Operational probe failed: {status_report}")

        # 1. EPUB upload -> exists -> read -> delete
        epub_bytes = b"PK\x03\x04mock-epub-content-for-search"
        epub_meta = StorageService.upload_epub_volume(
            book_id="tahdhib_gdrive",
            volume_number=1,
            epub_bytes=epub_bytes,
            original_filename="tahdhib_v1.epub",
        )
        self.assertEqual(epub_meta.storage_backend, "google_drive")
        self.assertTrue(epub_meta.storage_uri.startswith("gdrive://"))
        self.assertIsNotNone(epub_meta.drive_file_id)

        class _VolStub:
            pass

        vol_epub = _VolStub()
        vol_epub.book_id = "tahdhib_gdrive"
        vol_epub.volume_number = 1
        vol_epub.epub_storage_path = epub_meta.storage_uri
        vol_epub.epub_gcs_bucket_name = epub_meta.gcs_bucket_name
        vol_epub.epub_gcs_object_name = epub_meta.storage_object_path
        vol_epub.storage_backend = epub_meta.storage_backend
        vol_epub.epub_file_size_bytes = epub_meta.file_size_bytes
        vol_epub.epub_sha256 = epub_meta.sha256_checksum
        vol_epub.epub_original_filename = epub_meta.original_filename

        self.assertTrue(StorageService.verify_stored_epub_object("tahdhib_gdrive", 1, volume=vol_epub))
        self.assertEqual(StorageService.read_epub_bytes("tahdhib_gdrive", 1, volume=vol_epub), epub_bytes)
        self.assertTrue(StorageService.delete_epub_volume("tahdhib_gdrive", 1, volume=vol_epub))
        self.assertFalse(StorageService.verify_stored_epub_object("tahdhib_gdrive", 1, volume=vol_epub))

        # 2. PDF upload -> exists -> read -> deep link -> delete
        pdf_bytes = create_minimal_pdf_bytes(["صفحة 1\nقال مالك بن أنس"])
        pdf_meta = StorageService.upload_pdf_volume(
            book_id="tahdhib_gdrive",
            volume_number=2,
            pdf_bytes=pdf_bytes,
            original_filename="tahdhib_v2.pdf",
        )
        self.assertEqual(pdf_meta.storage_backend, "google_drive")
        self.assertTrue(pdf_meta.storage_uri.startswith("gdrive://"))
        self.assertIsNotNone(pdf_meta.drive_file_id)

        vol_pdf = _VolStub()
        vol_pdf.book_id = "tahdhib_gdrive"
        vol_pdf.volume_number = 2
        vol_pdf.pdf_storage_path = pdf_meta.storage_uri
        vol_pdf.gcs_bucket_name = pdf_meta.gcs_bucket_name
        vol_pdf.gcs_object_name = pdf_meta.storage_object_path
        vol_pdf.storage_backend = pdf_meta.storage_backend
        vol_pdf.file_size_bytes = pdf_meta.file_size_bytes
        vol_pdf.pdf_sha256 = pdf_meta.sha256_checksum
        vol_pdf.original_filename = pdf_meta.original_filename

        self.assertTrue(StorageService.verify_stored_object("tahdhib_gdrive", 2, volume=vol_pdf))
        self.assertEqual(StorageService.read_pdf_bytes("tahdhib_gdrive", 2, volume=vol_pdf), pdf_bytes)
        deep_link = StorageService.get_page_deep_link(
            book_id="tahdhib_gdrive",
            volume_number=2,
            pdf_page_number=7,
            pdf_storage_path=pdf_meta.storage_uri,
            volume=vol_pdf,
        )
        self.assertEqual(deep_link, "/api/v1/books/tahdhib_gdrive/volumes/2/stream.pdf#page=7")
        self.assertTrue(StorageService.delete_pdf_volume("tahdhib_gdrive", 2, volume=vol_pdf))
        self.assertFalse(StorageService.verify_stored_object("tahdhib_gdrive", 2, volume=vol_pdf))

    def test_02_root_and_admin_web_routes_and_config_normalization(self):
        # Verify config normalization for Neon & JWT_SECRET_KEY & ALLOWED_ORIGINS="*"
        self.assertEqual(
            normalize_database_url("postgres://user:pass@ep-cool.neon.tech/neondb?sslmode=require"),
            "postgresql+psycopg2://user:pass@ep-cool.neon.tech/neondb?sslmode=require",
        )
        self.assertEqual(
            normalize_database_url("postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require"),
            "postgresql+psycopg2://user:pass@ep-cool.neon.tech/neondb?sslmode=require",
        )
        prod_settings = Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="jwt_secret_key_for_render_deployment",
            ALLOWED_ORIGINS="*",
        )
        self.assertEqual(prod_settings.SECRET_KEY, "jwt_secret_key_for_render_deployment")
        self.assertEqual(prod_settings.ALLOWED_ORIGINS, ["*"])

        client = TestClient(app)
        root_res = client.get("/")
        self.assertEqual(root_res.status_code, 200)
        root_json = root_res.json()
        self.assertEqual(root_json["status"], "running")
        self.assertEqual(root_json["admin"], "/admin")

        admin_res = client.get("/admin")
        self.assertEqual(admin_res.status_code, 200)
        html = admin_res.text
        self.assertIn("Search Index EPUB (.epub)", html)
        self.assertIn("Customer Library PDF (.pdf)", html)
        self.assertIn("/api/v1/admin/pdf/epub/upload", html)
        self.assertIn("/api/v1/admin/pdf/library", html)
        self.assertIn('dir="rtl"', html)

    def test_03_admin_bootstrap_idempotent_creation(self):
        import backend.main as main_mod

        with tempfile.TemporaryDirectory() as tmpdir:
            db_url = f"sqlite:///{os.path.join(tmpdir, 'bootstrap.sqlite')}"
            engine = create_engine(db_url, connect_args={"check_same_thread": False})
            Base.metadata.create_all(engine)
            SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)

            orig_session_local = main_mod.SessionLocal
            main_mod.SessionLocal = SessionTesting
            os.environ["BOOTSTRAP_ADMIN_EMAIL"] = "curator@rawihgrading.org"
            os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "StrongPass!2026"
            try:
                _bootstrap_admin_user()
                # Run a second time to confirm idempotency
                _bootstrap_admin_user()

                db = SessionTesting()
                try:
                    users = db.query(User).filter(User.email == "curator@rawihgrading.org").all()
                    self.assertEqual(len(users), 1)
                    self.assertEqual(users[0].role, "admin")
                    self.assertTrue(users[0].is_active)
                finally:
                    db.close()
            finally:
                main_mod.SessionLocal = orig_session_local
                engine.dispose()


if __name__ == "__main__":
    unittest.main()
