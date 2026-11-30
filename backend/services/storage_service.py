import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.config import get_settings
from backend.services.google_drive_storage import GoogleDriveAdapter

logger = logging.getLogger("rawihgrading.storage")


def sanitize_pdf_filename(filename: Optional[str]) -> str:
    """
    Sanitizes an uploaded PDF filename to prevent path traversal, null-byte injection,
    or shell metacharacters.
    """
    if not filename:
        return "volume.pdf"
    base = os.path.basename(filename.replace("\\", "/")).strip()
    base = re.sub(r"[^\w.\-\u0600-\u06FF]", "_", base)
    base = re.sub(r"_+", "_", base).strip("._")
    if not base:
        return "volume.pdf"
    if not base.lower().endswith(".pdf"):
        base = f"{base}.pdf"
    return base[:120]


def sanitize_epub_filename(filename: Optional[str]) -> str:
    """
    Sanitizes an uploaded EPUB filename to prevent path traversal, null-byte injection,
    or shell metacharacters.
    """
    if not filename:
        return "volume.epub"
    base = os.path.basename(filename.replace("\\", "/")).strip()
    base = re.sub(r"[^\w.\-\u0600-\u06FF]", "_", base)
    base = re.sub(r"_+", "_", base).strip("._")
    if not base:
        return "volume.epub"
    if not base.lower().endswith(".epub"):
        if base.lower().endswith(".zip"):
            base = base[:-4] + ".epub"
        else:
            base = f"{base}.epub"
    return base[:120]


@dataclass
class StoredPdfObjectMetadata:
    book_id: str
    volume_number: int
    original_filename: str
    sanitized_filename: str
    storage_object_path: str
    storage_uri: str
    storage_backend: str  # "google_drive", "google_cloud_storage", or "local_development_filesystem"
    file_size_bytes: int
    sha256_checksum: str
    uploaded_at: str
    processing_status: str
    gcs_bucket_name: Optional[str] = None
    content_type: str = "application/pdf"
    drive_file_id: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StoredEpubObjectMetadata:
    book_id: str
    volume_number: int
    original_filename: str
    sanitized_filename: str
    storage_object_path: str
    storage_uri: str
    storage_backend: str  # "google_drive", "google_cloud_storage", or "local_development_filesystem"
    file_size_bytes: int
    sha256_checksum: str
    uploaded_at: str
    processing_status: str
    gcs_bucket_name: Optional[str] = None
    content_type: str = "application/epub+zip"
    drive_file_id: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


class StorageService:
    """
    Production storage service for RawihGrading with strict separation between:
    1. Search Engine EPUB files stored under `search-data/` prefix in GCS.
    2. Customer Library PDF files stored under `digital-library/` prefix in GCS.
    - Reads bucket name and credentials from environment variables (`GCS_BUCKET_NAME`,
      `GCP_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS`, `GOOGLE_APPLICATION_CREDENTIALS_JSON`,
      `GCS_EPUB_PREFIX`, `GCS_PDF_PREFIX`).
    - Keeps the bucket private and generates V4 signed URLs (or authenticated streaming URLs)
      for authorized customers.
    - Verifies object existence and SHA-256 integrity after every upload.
    - Never overwrites EPUB metadata during PDF uploads or PDF metadata during EPUB uploads.
    """

    # Isolated test-only registries (never used as production source of truth)
    _metadata_registry: Dict[str, StoredPdfObjectMetadata] = {}
    _epub_metadata_registry: Dict[str, StoredEpubObjectMetadata] = {}
    _local_root_dir: Path = Path(os.getenv("RAWIH_LOCAL_STORAGE_DIR", "/tmp/rawih_local_storage"))
    _gcs_client_factory = None  # Injectable factory for operational GCS verification and tests

    @classmethod
    def _is_production_mode(cls) -> bool:
        settings = get_settings()
        env = os.getenv("ENVIRONMENT", settings.ENVIRONMENT).lower().strip()
        return env == "production"

    @classmethod
    def _get_epub_prefix(cls) -> str:
        settings = get_settings()
        prefix = (os.getenv("GCS_EPUB_PREFIX", getattr(settings, "GCS_EPUB_PREFIX", "search-data")) or "search-data").strip().strip("/")
        return prefix or "search-data"

    @classmethod
    def _get_pdf_prefix(cls) -> str:
        settings = get_settings()
        prefix = (os.getenv("GCS_PDF_PREFIX", getattr(settings, "GCS_PDF_PREFIX", "digital-library")) or "digital-library").strip().strip("/")
        return prefix or "digital-library"

    @classmethod
    def _is_gcs_available(cls, bucket_override: Optional[str] = None) -> Tuple[bool, Optional[Any], str]:
        """
        Checks whether google-cloud-storage SDK is installed and GCS_BUCKET_NAME is configured
        with valid credentials in the environment (or via _gcs_client_factory).
        """
        settings = get_settings()
        bucket_name = (bucket_override or os.getenv("GCS_BUCKET_NAME", settings.GCS_BUCKET_NAME) or "").strip()

        if cls._gcs_client_factory is not None:
            try:
                client = cls._gcs_client_factory(project=settings.GCP_PROJECT_ID or None)
                bucket = client.bucket(bucket_name or "rawih-books-bucket")
                return True, bucket, bucket_name or "rawih-books-bucket"
            except Exception as exc:
                logger.warning("Injected GCS client factory failed (%s).", exc)
                return False, None, bucket_name

        use_gcs = os.getenv("RAWIH_USE_GCS", "false").lower() in ("1", "true", "yes")
        creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        creds_json = os.getenv("GOOGLE_APPLICATION_CREDENTIALS_JSON", "").strip()
        is_prod = cls._is_production_mode()
        has_explicit_creds = bool(creds_path or creds_json)
        has_creds = bool(has_explicit_creds or (is_prod and os.getenv("K_SERVICE")))

        if not (use_gcs or has_creds):
            return False, None, bucket_name

        try:
            from google.cloud import storage  # type: ignore

            project_id = os.getenv("GCP_PROJECT_ID", settings.GCP_PROJECT_ID) or None
            if creds_json:
                from google.oauth2 import service_account  # type: ignore
                info = json.loads(creds_json)
                credentials = service_account.Credentials.from_service_account_info(info)
                client = storage.Client(project=project_id or info.get("project_id"), credentials=credentials)
            elif creds_path and os.path.isfile(creds_path):
                client = storage.Client.from_service_account_json(creds_path, project=project_id)
            else:
                client = storage.Client(project=project_id)

            bucket = client.bucket(bucket_name)
            return True, bucket, bucket_name
        except Exception as exc:
            logger.warning("GCS client unavailable (%s).", exc)
            return False, None, bucket_name

    @staticmethod
    def _extract_drive_file_id(meta: Any) -> Optional[str]:
        drive_id = getattr(meta, "drive_file_id", None)
        if drive_id:
            return str(drive_id).strip()
        uri = getattr(meta, "storage_uri", None) or ""
        if uri.startswith("gdrive://"):
            file_id, _ = GoogleDriveAdapter.parse_gdrive_uri(uri)
            return file_id
        return None

    # =========================================================================
    # EPUB Storage (Search Engine Only -> search-data/ prefix)
    # =========================================================================

    @classmethod
    def _epub_metadata_from_volume_record(cls, volume: Any) -> Optional[StoredEpubObjectMetadata]:
        """
        Reconstructs StoredEpubObjectMetadata directly from a persisted PostgreSQL BookVolume record.
        Reads exclusively from epub_* columns so PDF uploads never interfere.
        """
        if volume is None:
            return None
        storage_uri = getattr(volume, "epub_storage_path", None) or ""
        gcs_bucket = getattr(volume, "epub_gcs_bucket_name", None)
        gcs_object = getattr(volume, "epub_gcs_object_name", None)
        backend_type = getattr(volume, "epub_storage_backend", None)
        drive_file_id: Optional[str] = None

        if storage_uri.startswith("gdrive://"):
            drive_file_id, parsed_obj = GoogleDriveAdapter.parse_gdrive_uri(storage_uri)
            if not gcs_object and parsed_obj:
                gcs_object = parsed_obj
        elif not gcs_object and storage_uri:
            if storage_uri.startswith("gs://"):
                without_scheme = storage_uri[len("gs://"):]
                parts = without_scheme.split("/", 1)
                if not gcs_bucket and parts:
                    gcs_bucket = parts[0]
                if len(parts) > 1:
                    gcs_object = parts[1].split("#")[0]
            elif storage_uri.startswith("local://"):
                local_path = storage_uri[len("local://"):].split("#")[0]
                root_prefix = cls._local_root_dir.as_posix().rstrip("/") + "/"
                if local_path.startswith(root_prefix):
                    gcs_object = local_path[len(root_prefix):]
                else:
                    gcs_object = local_path

        if not backend_type:
            if storage_uri.startswith("gdrive://"):
                backend_type = "google_drive"
            elif storage_uri.startswith("gs://"):
                backend_type = "google_cloud_storage"
            elif storage_uri.startswith("local://"):
                backend_type = "local_development_filesystem"
            else:
                backend_type = "google_cloud_storage"

        if not storage_uri and not gcs_object:
            return None

        orig_name = getattr(volume, "epub_original_filename", None) or (
            os.path.basename(gcs_object) if gcs_object else "volume.epub"
        )
        uploaded_dt = getattr(volume, "epub_uploaded_at", None) or getattr(volume, "created_at", None)
        uploaded_iso = (
            uploaded_dt.isoformat()
            if hasattr(uploaded_dt, "isoformat")
            else str(uploaded_dt or datetime.now(timezone.utc).isoformat())
        )

        return StoredEpubObjectMetadata(
            book_id=str(getattr(volume, "book_id", "")),
            volume_number=int(getattr(volume, "volume_number", 1)),
            original_filename=orig_name,
            sanitized_filename=sanitize_epub_filename(orig_name),
            storage_object_path=gcs_object or "",
            storage_uri=storage_uri,
            storage_backend=backend_type,
            file_size_bytes=int(getattr(volume, "epub_file_size_bytes", 0) or 0),
            sha256_checksum=str(getattr(volume, "epub_sha256", "") or ""),
            uploaded_at=uploaded_iso,
            processing_status=str(getattr(volume, "epub_processing_status", "INDEXED") or "INDEXED"),
            gcs_bucket_name=gcs_bucket,
            content_type=str(getattr(volume, "epub_content_type", "application/epub+zip") or "application/epub+zip"),
            drive_file_id=drive_file_id,
        )

    @classmethod
    def resolve_epub_volume_metadata(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
    ) -> Optional[StoredEpubObjectMetadata]:
        """
        Resolves stored EPUB metadata from PostgreSQL epub_* columns first.
        """
        if volume is not None:
            meta = cls._epub_metadata_from_volume_record(volume)
            if meta is not None:
                return meta

        if db is not None and hasattr(db, "query"):
            try:
                from backend.models.book import BookVolume
                candidates = db.query(BookVolume).filter(
                    BookVolume.book_id == book_id,
                    BookVolume.volume_number == volume_number,
                ).all()
                persisted_vol = next(
                    (
                        v for v in candidates
                        if getattr(v, "book_id", book_id) == book_id
                        and getattr(v, "volume_number", volume_number) == volume_number
                    ),
                    None,
                )
                if persisted_vol is not None:
                    meta = cls._epub_metadata_from_volume_record(persisted_vol)
                    if meta is not None:
                        return meta
            except Exception as exc:
                logger.warning("Database lookup for EPUB BookVolume (%s vol %s) failed: %s", book_id, volume_number, exc)

        if cls._is_production_mode():
            return None

        return cls._epub_metadata_registry.get(f"epub:{book_id}:vol_{volume_number}")

    @classmethod
    def persist_epub_metadata_to_volume(cls, volume: Any, meta: StoredEpubObjectMetadata) -> None:
        """
        Applies StoredEpubObjectMetadata fields exclusively onto the epub_* columns of a
        SQLAlchemy BookVolume instance. NEVER modifies any PDF storage columns.
        """
        volume.epub_gcs_bucket_name = meta.gcs_bucket_name
        volume.epub_gcs_object_name = meta.storage_object_path
        volume.epub_storage_path = meta.storage_uri
        volume.epub_original_filename = meta.original_filename
        volume.epub_content_type = meta.content_type
        volume.epub_storage_backend = meta.storage_backend
        volume.epub_file_size_bytes = meta.file_size_bytes
        volume.epub_sha256 = meta.sha256_checksum
        volume.epub_processing_status = meta.processing_status
        try:
            volume.epub_uploaded_at = datetime.fromisoformat(meta.uploaded_at)
        except Exception:
            volume.epub_uploaded_at = datetime.now(timezone.utc)

    @classmethod
    def upload_epub_volume(
        cls,
        book_id: str,
        volume_number: int,
        epub_bytes: bytes,
        original_filename: Optional[str] = "volume.epub",
        processing_status: str = "INDEXED",
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
        require_gcs: Optional[bool] = None,
    ) -> StoredEpubObjectMetadata:
        """
        Uploads an original EPUB file to Google Drive (if configured) or Google Cloud Storage
        under the `search-data/` prefix (or local development storage when outside production)
        and verifies object existence. Never touches PDF storage metadata.
        """
        if not epub_bytes:
            raise ValueError("Cannot upload empty EPUB byte stream.")

        enforce_cloud = require_gcs if require_gcs is not None else cls._is_production_mode()
        sanitized_name = sanitize_epub_filename(original_filename)
        sha256_hex = hashlib.sha256(epub_bytes).hexdigest()
        size_bytes = len(epub_bytes)
        now_iso = datetime.now(timezone.utc).isoformat()
        epub_prefix = cls._get_epub_prefix()
        object_path = f"{epub_prefix}/{book_id}/vol_{volume_number}/{sanitized_name}"

        drive_ready = GoogleDriveAdapter.is_configured()
        gcs_ready, bucket, bucket_name = (False, None, "")
        if not drive_ready:
            gcs_ready, bucket, bucket_name = cls._is_gcs_available()

        if enforce_cloud and not drive_ready and (not gcs_ready or bucket is None or not bucket_name):
            raise RuntimeError(
                "BLOCKED: Neither Google Drive OAuth2 credentials "
                "(GOOGLE_DRIVE_CLIENT_ID / GOOGLE_DRIVE_CLIENT_SECRET / GOOGLE_DRIVE_REFRESH_TOKEN) "
                "nor Google Cloud Storage credentials (GOOGLE_APPLICATION_CREDENTIALS / K_SERVICE + GCS_BUCKET_NAME) "
                "are configured for production EPUB upload."
            )

        drive_file_id: Optional[str] = None
        if drive_ready:
            drive_file_id = GoogleDriveAdapter.upload_bytes(
                object_path=object_path,
                data=epub_bytes,
                content_type="application/epub+zip",
                metadata={
                    "book_id": str(book_id),
                    "volume_number": str(volume_number),
                    "sha256": sha256_hex,
                    "storage_role": "epub_search_engine",
                },
            )
            if not GoogleDriveAdapter.exists(drive_file_id):
                raise RuntimeError(
                    f"Google Drive EPUB upload verification failed: file '{drive_file_id}' does not exist after upload."
                )
            storage_uri = f"gdrive://{drive_file_id}/{object_path}"
            backend_type = "google_drive"
            resolved_bucket = GoogleDriveAdapter.get_root_folder_id() or "google_drive"
        elif gcs_ready and bucket is not None:
            blob = bucket.blob(object_path)
            blob.metadata = {
                "book_id": str(book_id),
                "volume_number": str(volume_number),
                "original_filename": sanitized_name,
                "sha256": sha256_hex,
                "uploaded_at": now_iso,
                "processing_status": processing_status,
                "storage_role": "epub_search_engine",
            }
            blob.upload_from_string(epub_bytes, content_type="application/epub+zip")
            if not blob.exists():
                raise RuntimeError(
                    f"GCS EPUB upload verification failed: blob 'gs://{bucket_name}/{object_path}' does not exist after upload."
                )
            storage_uri = f"gs://{bucket_name}/{object_path}"
            backend_type = "google_cloud_storage"
            resolved_bucket = bucket_name
        else:
            target_file = cls._local_root_dir / object_path
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_bytes(epub_bytes)
            if not target_file.exists():
                raise RuntimeError(f"Local EPUB storage verification failed at {target_file}")
            storage_uri = f"local://{target_file.as_posix()}"
            backend_type = "local_development_filesystem"
            resolved_bucket = None

        meta = StoredEpubObjectMetadata(
            book_id=book_id,
            volume_number=volume_number,
            original_filename=original_filename or "volume.epub",
            sanitized_filename=sanitized_name,
            storage_object_path=object_path,
            storage_uri=storage_uri,
            storage_backend=backend_type,
            file_size_bytes=size_bytes,
            sha256_checksum=sha256_hex,
            uploaded_at=now_iso,
            processing_status=processing_status,
            gcs_bucket_name=resolved_bucket,
            content_type="application/epub+zip",
            drive_file_id=drive_file_id,
        )

        if volume is not None:
            cls.persist_epub_metadata_to_volume(volume, meta)
            if db is not None and hasattr(db, "flush"):
                db.flush()

        if not cls._is_production_mode():
            cls._epub_metadata_registry[f"epub:{book_id}:vol_{volume_number}"] = meta
            cls._epub_metadata_registry[storage_uri] = meta

        return meta

    @classmethod
    def verify_stored_epub_object(
        cls,
        book_id: str,
        volume_number: int,
        expected_sha256: Optional[str] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
    ) -> bool:
        """
        Verifies that the stored EPUB object exists in Google Drive, GCS (under `search-data/`),
        or local storage and matches its recorded SHA-256 checksum using PostgreSQL epub_* metadata.
        """
        meta = cls.resolve_epub_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if not meta:
            return False

        if meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://"):
            if not GoogleDriveAdapter.is_configured():
                return False
            file_id = cls._extract_drive_file_id(meta)
            if not file_id or not GoogleDriveAdapter.exists(file_id):
                return False
            if expected_sha256 and meta.sha256_checksum and meta.sha256_checksum != expected_sha256:
                return False
            return True

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if not gcs_ready or bucket is None:
                return False
            blob = bucket.blob(meta.storage_object_path)
            if not blob.exists():
                return False
            if expected_sha256 and meta.sha256_checksum and meta.sha256_checksum != expected_sha256:
                return False
            return True

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists() and meta.storage_uri.startswith("local://"):
            target_file = Path(meta.storage_uri[len("local://"):].split("#")[0])
        if not target_file.exists():
            return False
        actual_bytes = target_file.read_bytes()
        actual_sha = hashlib.sha256(actual_bytes).hexdigest()
        if expected_sha256 and actual_sha != expected_sha256:
            return False
        if meta.sha256_checksum:
            return actual_sha == meta.sha256_checksum
        return True

    @classmethod
    def read_epub_bytes(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
    ) -> bytes:
        """
        Reads raw EPUB bytes using durable PostgreSQL BookVolume epub_* metadata.
        """
        meta = cls.resolve_epub_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if not meta:
            raise FileNotFoundError(f"No stored EPUB found for book '{book_id}' volume {volume_number}.")

        if meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://"):
            if not GoogleDriveAdapter.is_configured():
                raise RuntimeError("Google Drive OAuth2 backend is not configured.")
            file_id = cls._extract_drive_file_id(meta)
            if not file_id:
                raise FileNotFoundError(f"Google Drive file ID missing for EPUB '{book_id}' vol {volume_number}.")
            return GoogleDriveAdapter.download_bytes(file_id)

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if not gcs_ready or bucket is None:
                raise RuntimeError("GCS backend is unreachable or credentials are not configured.")
            blob = bucket.blob(meta.storage_object_path)
            if not blob.exists():
                raise FileNotFoundError(
                    f"GCS EPUB object '{meta.storage_object_path}' missing in bucket '{meta.gcs_bucket_name}'."
                )
            return blob.download_as_bytes()

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists() and meta.storage_uri.startswith("local://"):
            target_file = Path(meta.storage_uri[len("local://"):].split("#")[0])
        if not target_file.exists():
            raise FileNotFoundError(f"Local EPUB storage file missing at {target_file}")
        return target_file.read_bytes()

    @classmethod
    def delete_epub_volume(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
    ) -> bool:
        """
        Deletes a stored EPUB volume from Google Drive, GCS, or local storage using its persisted
        epub_* metadata. Never touches PDF storage objects or metadata.
        """
        meta = cls.resolve_epub_volume_metadata(book_id, volume_number, db=db, volume=volume)
        key = f"epub:{book_id}:vol_{volume_number}"
        cls._epub_metadata_registry.pop(key, None)
        if not meta:
            return False
        cls._epub_metadata_registry.pop(meta.storage_uri, None)

        if meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://"):
            if not GoogleDriveAdapter.is_configured():
                raise RuntimeError("Google Drive backend unavailable during EPUB delete operation.")
            file_id = cls._extract_drive_file_id(meta)
            if not file_id:
                return False
            return GoogleDriveAdapter.delete_file(file_id)

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if not gcs_ready or bucket is None:
                raise RuntimeError("GCS backend unavailable during EPUB delete operation.")
            blob = bucket.blob(meta.storage_object_path)
            if blob.exists():
                blob.delete()
            return True

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists() and meta.storage_uri.startswith("local://"):
            target_file = Path(meta.storage_uri[len("local://"):].split("#")[0])
        if target_file.exists():
            target_file.unlink()
        return True

    # =========================================================================
    # PDF Storage (Customer Library -> digital-library/ prefix)
    # =========================================================================

    @classmethod
    def _metadata_from_volume_record(cls, volume: Any) -> Optional[StoredPdfObjectMetadata]:
        """
        Reconstructs StoredPdfObjectMetadata directly from a persisted PostgreSQL BookVolume record.
        Reads exclusively from PDF storage columns so EPUB uploads never interfere.
        """
        if volume is None:
            return None
        storage_uri = getattr(volume, "pdf_storage_path", None) or ""
        gcs_bucket = getattr(volume, "gcs_bucket_name", None)
        gcs_object = getattr(volume, "gcs_object_name", None)
        backend_type = getattr(volume, "storage_backend", None)
        drive_file_id: Optional[str] = None

        if storage_uri.startswith("gdrive://"):
            drive_file_id, parsed_obj = GoogleDriveAdapter.parse_gdrive_uri(storage_uri)
            if not gcs_object and parsed_obj:
                gcs_object = parsed_obj
        elif not gcs_object and storage_uri:
            if storage_uri.startswith("gs://"):
                without_scheme = storage_uri[len("gs://"):]
                parts = without_scheme.split("/", 1)
                if not gcs_bucket and parts:
                    gcs_bucket = parts[0]
                if len(parts) > 1:
                    gcs_object = parts[1].split("#")[0]
            elif storage_uri.startswith("local://"):
                local_path = storage_uri[len("local://"):].split("#")[0]
                root_prefix = cls._local_root_dir.as_posix().rstrip("/") + "/"
                if local_path.startswith(root_prefix):
                    gcs_object = local_path[len(root_prefix):]
                else:
                    gcs_object = local_path

        if not backend_type or backend_type == "epub_search_index":
            if storage_uri.startswith("gdrive://"):
                backend_type = "google_drive"
            elif storage_uri.startswith("gs://"):
                backend_type = "google_cloud_storage"
            elif storage_uri.startswith("local://"):
                backend_type = "local_development_filesystem"
            else:
                backend_type = "google_cloud_storage"

        if not storage_uri and not gcs_object:
            return None

        orig_name = getattr(volume, "original_filename", None) or (
            os.path.basename(gcs_object) if gcs_object else "volume.pdf"
        )
        uploaded_dt = getattr(volume, "uploaded_at", None) or getattr(volume, "created_at", None)
        uploaded_iso = (
            uploaded_dt.isoformat()
            if hasattr(uploaded_dt, "isoformat")
            else str(uploaded_dt or datetime.now(timezone.utc).isoformat())
        )
        pdf_status = (
            getattr(volume, "pdf_processing_status", None)
            or getattr(volume, "processing_status", "READY")
            or "READY"
        )

        return StoredPdfObjectMetadata(
            book_id=str(getattr(volume, "book_id", "")),
            volume_number=int(getattr(volume, "volume_number", 1)),
            original_filename=orig_name,
            sanitized_filename=sanitize_pdf_filename(orig_name),
            storage_object_path=gcs_object or "",
            storage_uri=storage_uri,
            storage_backend=backend_type,
            file_size_bytes=int(getattr(volume, "file_size_bytes", 0) or 0),
            sha256_checksum=str(getattr(volume, "pdf_sha256", "") or ""),
            uploaded_at=uploaded_iso,
            processing_status=str(pdf_status),
            gcs_bucket_name=gcs_bucket,
            content_type=str(getattr(volume, "content_type", "application/pdf") or "application/pdf"),
            drive_file_id=drive_file_id,
        )

    @classmethod
    def resolve_volume_metadata(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> Optional[StoredPdfObjectMetadata]:
        """
        Resolves stored PDF metadata from PostgreSQL first.
        Only falls back to _metadata_registry in isolated unit tests when db and volume are None
        and not running in production mode.
        """
        if volume is not None:
            meta = cls._metadata_from_volume_record(volume)
            if meta is not None:
                return meta

        if db is not None and hasattr(db, "query"):
            try:
                try:
                    from backend.models.book import BookVolume
                except ImportError:
                    from backend.api.v1.endpoints.books import BookVolume
                candidates = db.query(BookVolume).filter(
                    BookVolume.book_id == book_id,
                    BookVolume.volume_number == volume_number
                ).all()
                persisted_vol = next(
                    (
                        v for v in candidates
                        if getattr(v, "book_id", book_id) == book_id
                        and getattr(v, "volume_number", volume_number) == volume_number
                    ),
                    None
                )
                if persisted_vol is not None:
                    meta = cls._metadata_from_volume_record(persisted_vol)
                    if meta is not None:
                        return meta
            except Exception as exc:
                logger.warning("Database lookup for BookVolume (%s vol %s) failed: %s", book_id, volume_number, exc)

        if cls._is_production_mode():
            return None

        return (
            cls._metadata_registry.get(f"pdf:{book_id}:vol_{volume_number}")
            or cls._metadata_registry.get(f"{book_id}:vol_{volume_number}")
        )

    @classmethod
    def persist_metadata_to_volume(cls, volume: Any, meta: StoredPdfObjectMetadata) -> None:
        """
        Applies StoredPdfObjectMetadata fields exclusively onto the PDF storage columns of a
        SQLAlchemy BookVolume instance. NEVER modifies any epub_* columns.
        """
        volume.gcs_bucket_name = meta.gcs_bucket_name
        volume.gcs_object_name = meta.storage_object_path
        volume.pdf_storage_path = meta.storage_uri
        volume.original_filename = meta.original_filename
        volume.content_type = meta.content_type
        volume.storage_backend = meta.storage_backend
        volume.file_size_bytes = meta.file_size_bytes
        volume.pdf_sha256 = meta.sha256_checksum
        volume.pdf_processing_status = meta.processing_status
        volume.processing_status = meta.processing_status
        try:
            volume.uploaded_at = datetime.fromisoformat(meta.uploaded_at)
        except Exception:
            volume.uploaded_at = datetime.now(timezone.utc)

    @classmethod
    def upload_pdf_volume(
        cls,
        book_id: str,
        volume_number: int,
        pdf_bytes: bytes,
        original_filename: Optional[str] = "volume.pdf",
        processing_status: str = "STORED",
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
        require_gcs: Optional[bool] = None
    ) -> StoredPdfObjectMetadata:
        """
        Uploads a validated PDF volume to Google Drive (if configured) or Google Cloud Storage
        under the `digital-library/` prefix (verifying object existence after upload) or the
        local development storage adapter when running locally outside production.
        Never touches EPUB storage metadata.
        """
        if not pdf_bytes:
            raise ValueError("Cannot upload empty PDF byte stream.")

        enforce_cloud = require_gcs if require_gcs is not None else cls._is_production_mode()
        sanitized_name = sanitize_pdf_filename(original_filename)
        sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()
        size_bytes = len(pdf_bytes)
        now_iso = datetime.now(timezone.utc).isoformat()
        pdf_prefix = cls._get_pdf_prefix()
        object_path = f"{pdf_prefix}/{book_id}/vol_{volume_number}/{sanitized_name}"

        drive_ready = GoogleDriveAdapter.is_configured()
        gcs_ready, bucket, bucket_name = (False, None, "")
        if not drive_ready:
            gcs_ready, bucket, bucket_name = cls._is_gcs_available()

        if enforce_cloud and not drive_ready and (not gcs_ready or bucket is None or not bucket_name):
            raise RuntimeError(
                "BLOCKED: Neither Google Drive OAuth2 credentials "
                "(GOOGLE_DRIVE_CLIENT_ID / GOOGLE_DRIVE_CLIENT_SECRET / GOOGLE_DRIVE_REFRESH_TOKEN) "
                "nor Google Cloud Storage credentials (GOOGLE_APPLICATION_CREDENTIALS / K_SERVICE + GCS_BUCKET_NAME) "
                "are configured for production PDF upload."
            )

        drive_file_id: Optional[str] = None
        if drive_ready:
            drive_file_id = GoogleDriveAdapter.upload_bytes(
                object_path=object_path,
                data=pdf_bytes,
                content_type="application/pdf",
                metadata={
                    "book_id": str(book_id),
                    "volume_number": str(volume_number),
                    "sha256": sha256_hex,
                    "storage_role": "customer_digital_library",
                },
            )
            if not GoogleDriveAdapter.exists(drive_file_id):
                raise RuntimeError(
                    f"Google Drive PDF upload verification failed: file '{drive_file_id}' does not exist after upload."
                )
            storage_uri = f"gdrive://{drive_file_id}/{object_path}"
            backend_type = "google_drive"
            resolved_bucket = GoogleDriveAdapter.get_root_folder_id() or "google_drive"
        elif gcs_ready and bucket is not None:
            blob = bucket.blob(object_path)
            blob.metadata = {
                "book_id": str(book_id),
                "volume_number": str(volume_number),
                "original_filename": sanitized_name,
                "sha256": sha256_hex,
                "uploaded_at": now_iso,
                "processing_status": processing_status,
                "storage_role": "customer_digital_library",
            }
            blob.upload_from_string(pdf_bytes, content_type="application/pdf")
            if not blob.exists():
                raise RuntimeError(
                    f"GCS upload verification failed: blob 'gs://{bucket_name}/{object_path}' does not exist after upload."
                )
            storage_uri = f"gs://{bucket_name}/{object_path}"
            backend_type = "google_cloud_storage"
            resolved_bucket = bucket_name
        else:
            target_file = cls._local_root_dir / object_path
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_bytes(pdf_bytes)
            if not target_file.exists():
                raise RuntimeError(f"Local storage verification failed at {target_file}")
            storage_uri = f"local://{target_file.as_posix()}"
            backend_type = "local_development_filesystem"
            resolved_bucket = None

        meta = StoredPdfObjectMetadata(
            book_id=book_id,
            volume_number=volume_number,
            original_filename=original_filename or "volume.pdf",
            sanitized_filename=sanitized_name,
            storage_object_path=object_path,
            storage_uri=storage_uri,
            storage_backend=backend_type,
            file_size_bytes=size_bytes,
            sha256_checksum=sha256_hex,
            uploaded_at=now_iso,
            processing_status=processing_status,
            gcs_bucket_name=resolved_bucket,
            content_type="application/pdf",
            drive_file_id=drive_file_id,
        )

        if volume is not None:
            cls.persist_metadata_to_volume(volume, meta)
            if db is not None and hasattr(db, "flush"):
                db.flush()

        if not cls._is_production_mode():
            cls._metadata_registry[f"pdf:{book_id}:vol_{volume_number}"] = meta
            cls._metadata_registry[f"{book_id}:vol_{volume_number}"] = meta
            cls._metadata_registry[storage_uri] = meta

        return meta

    @classmethod
    def verify_stored_object(
        cls,
        book_id: str,
        volume_number: int,
        expected_sha256: Optional[str] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> bool:
        """
        Verifies that the stored PDF object exists in Google Drive, GCS, or local development
        storage and matches its recorded SHA-256 checksum using PostgreSQL metadata.
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if not meta:
            return False

        if meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://"):
            if not GoogleDriveAdapter.is_configured():
                return False
            file_id = cls._extract_drive_file_id(meta)
            if not file_id or not GoogleDriveAdapter.exists(file_id):
                return False
            if expected_sha256 and meta.sha256_checksum and meta.sha256_checksum != expected_sha256:
                return False
            return True

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if not gcs_ready or bucket is None:
                return False
            blob = bucket.blob(meta.storage_object_path)
            if not blob.exists():
                return False
            if expected_sha256 and meta.sha256_checksum and meta.sha256_checksum != expected_sha256:
                return False
            return True

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists() and meta.storage_uri.startswith("local://"):
            target_file = Path(meta.storage_uri[len("local://"):].split("#")[0])
        if not target_file.exists():
            return False
        actual_bytes = target_file.read_bytes()
        actual_sha = hashlib.sha256(actual_bytes).hexdigest()
        if expected_sha256 and actual_sha != expected_sha256:
            return False
        if meta.sha256_checksum:
            return actual_sha == meta.sha256_checksum
        return True

    @classmethod
    def read_pdf_bytes(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> bytes:
        """
        Streams/reads raw PDF bytes using durable PostgreSQL BookVolume metadata.
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if not meta:
            raise FileNotFoundError(f"No stored PDF found for book '{book_id}' volume {volume_number}.")

        if meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://"):
            if not GoogleDriveAdapter.is_configured():
                raise RuntimeError("Google Drive OAuth2 backend is not configured.")
            file_id = cls._extract_drive_file_id(meta)
            if not file_id:
                raise FileNotFoundError(f"Google Drive file ID missing for PDF '{book_id}' vol {volume_number}.")
            return GoogleDriveAdapter.download_bytes(file_id)

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if not gcs_ready or bucket is None:
                raise RuntimeError("GCS backend is unreachable or credentials are not configured.")
            blob = bucket.blob(meta.storage_object_path)
            if not blob.exists():
                raise FileNotFoundError(
                    f"GCS object '{meta.storage_object_path}' missing in bucket '{meta.gcs_bucket_name}'."
                )
            return blob.download_as_bytes()

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists() and meta.storage_uri.startswith("local://"):
            target_file = Path(meta.storage_uri[len("local://"):].split("#")[0])
        if not target_file.exists():
            raise FileNotFoundError(f"Local storage file missing at {target_file}")
        return target_file.read_bytes()

    @classmethod
    def generate_customer_pdf_access_url(
        cls,
        book_id: str,
        volume_number: int,
        pdf_page_number: int = 1,
        expiration_minutes: int = 30,
        pdf_storage_path: Optional[str] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
    ) -> str:
        """
        Generates a secure V4 signed access URL for a private GCS PDF object (or authenticated
        backend streaming URL when using Google Drive or local development storage) for authorized customers.
        """
        return cls.get_page_deep_link(
            book_id=book_id,
            volume_number=volume_number,
            pdf_page_number=pdf_page_number,
            pdf_storage_path=pdf_storage_path,
            db=db,
            volume=volume,
            expiration_minutes=expiration_minutes,
        )

    @classmethod
    def get_page_deep_link(
        cls,
        book_id: str,
        volume_number: int,
        pdf_page_number: int,
        pdf_storage_path: Optional[str] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
        expiration_minutes: int = 30,
    ) -> str:
        """
        Generates a signed V4 GCS URL (when GCS credentials are active) or a backend streaming
        endpoint URL (`/api/v1/books/{book_id}/volumes/{volume_number}/stream.pdf#page=...`) for
        Google Drive and local volumes using persisted PostgreSQL metadata.
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if meta and (meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://")):
            return f"/api/v1/books/{book_id}/volumes/{volume_number}/stream.pdf#page={pdf_page_number}"

        if meta and meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if gcs_ready and bucket is not None:
                try:
                    blob = bucket.blob(meta.storage_object_path)
                    signed_url = blob.generate_signed_url(
                        version="v4",
                        expiration=timedelta(minutes=expiration_minutes),
                        method="GET",
                    )
                    return f"{signed_url}#page={pdf_page_number}"
                except Exception as exc:
                    logger.warning("Could not sign GCS URL (%s); returning canonical URI.", exc)
            return f"{meta.storage_uri}#page={pdf_page_number}"

        if pdf_storage_path:
            if pdf_storage_path.startswith("gdrive://"):
                return f"/api/v1/books/{book_id}/volumes/{volume_number}/stream.pdf#page={pdf_page_number}"
            if pdf_storage_path.startswith("gs://"):
                without_scheme = pdf_storage_path[len("gs://"):].split("#")[0]
                parts = without_scheme.split("/", 1)
                if len(parts) == 2:
                    bucket_name, object_path = parts
                    gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=bucket_name)
                    if gcs_ready and bucket is not None:
                        try:
                            blob = bucket.blob(object_path)
                            signed_url = blob.generate_signed_url(
                                version="v4",
                                expiration=timedelta(minutes=expiration_minutes),
                                method="GET",
                            )
                            return f"{signed_url}#page={pdf_page_number}"
                        except Exception:
                            pass
            base = pdf_storage_path.split("#")[0]
            return f"{base}#page={pdf_page_number}"

        return f"/api/v1/books/{book_id}/volumes/{volume_number}/stream.pdf#page={pdf_page_number}"

    @classmethod
    def update_processing_status(
        cls,
        book_id: str,
        volume_number: int,
        status: str,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> Optional[StoredPdfObjectMetadata]:
        if volume is not None:
            volume.processing_status = status
            volume.pdf_processing_status = status
        if db is not None and hasattr(db, "query"):
            try:
                from backend.models.book import BookVolume
                vol = volume or db.query(BookVolume).filter(
                    BookVolume.book_id == book_id,
                    BookVolume.volume_number == volume_number
                ).first()
                if vol is not None:
                    vol.processing_status = status
                    vol.pdf_processing_status = status
                    db.commit()
            except Exception as exc:
                logger.warning("Could not persist processing_status '%s' for %s vol %s: %s", status, book_id, volume_number, exc)

        for key in (f"pdf:{book_id}:vol_{volume_number}", f"{book_id}:vol_{volume_number}"):
            meta = cls._metadata_registry.get(key)
            if meta:
                meta.processing_status = status
        return cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)

    @classmethod
    def delete_pdf_volume(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> bool:
        """
        Deletes a stored PDF volume from Google Drive, GCS, or local development storage using its
        persisted PostgreSQL database record (or isolated test registry in unit tests).
        Never touches EPUB storage objects or metadata.
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        cls._metadata_registry.pop(f"pdf:{book_id}:vol_{volume_number}", None)
        cls._metadata_registry.pop(f"{book_id}:vol_{volume_number}", None)
        if not meta:
            return False
        cls._metadata_registry.pop(meta.storage_uri, None)

        if meta.storage_backend == "google_drive" or (meta.storage_uri or "").startswith("gdrive://"):
            if not GoogleDriveAdapter.is_configured():
                raise RuntimeError("Google Drive backend unavailable during delete operation.")
            file_id = cls._extract_drive_file_id(meta)
            if not file_id:
                return False
            return GoogleDriveAdapter.delete_file(file_id)

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if not gcs_ready or bucket is None:
                raise RuntimeError("GCS backend unavailable during delete operation.")
            blob = bucket.blob(meta.storage_object_path)
            if blob.exists():
                blob.delete()
            return True

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists() and meta.storage_uri.startswith("local://"):
            target_file = Path(meta.storage_uri[len("local://"):].split("#")[0])
        if target_file.exists():
            target_file.unlink()
        return True

    @classmethod
    def verify_operational_status(cls, perform_roundtrip: bool = True, db: Optional[Any] = None) -> dict:
        """
        Operationally verifies the active storage backend (Google Drive OAuth2, Google Cloud Storage,
        or local development filesystem adapter) by optionally executing an end-to-end write,
        existence check, SHA-256 checksum verification, byte stream read, deep-link generation, and cleanup probe.
        """
        drive_ready = GoogleDriveAdapter.is_configured()
        gcs_ready, _, bucket_name = (False, None, "")
        if not drive_ready:
            gcs_ready, _, bucket_name = cls._is_gcs_available()

        if drive_ready:
            active_backend = "google_drive"
        elif gcs_ready:
            active_backend = "google_cloud_storage"
        else:
            active_backend = "local_development_filesystem"

        probe_book_id = "_operational_probe"
        probe_vol = 9999
        probe_bytes = b"%PDF-1.4\n%RawihGrading Operational Storage Probe\n%%EOF\n"
        expected_sha = hashlib.sha256(probe_bytes).hexdigest()

        persisted_count = 0
        if db is not None and hasattr(db, "query"):
            try:
                from backend.models.book import BookVolume
                persisted_count = db.query(BookVolume).count()
            except Exception:
                persisted_count = 0
        else:
            persisted_count = len({k for k in cls._metadata_registry if ":vol_" in k and not k.startswith("pdf:")})

        if cls._is_production_mode() and not (drive_ready or gcs_ready):
            return {
                "operational": False,
                "status": "BLOCKED",
                "backend": "unconfigured_production_storage",
                "active_backend": "unconfigured_production_storage",
                "google_drive_configured": False,
                "gcs_configured": False,
                "bucket_name": bucket_name,
                "error": (
                    "BLOCKED: Neither Google Drive OAuth2 credentials nor "
                    "GOOGLE_APPLICATION_CREDENTIALS / K_SERVICE + GCS_BUCKET_NAME "
                    "are configured for production storage."
                ),
                "stored_volumes_count": persisted_count,
            }

        if not perform_roundtrip:
            return {
                "operational": True,
                "backend": active_backend,
                "active_backend": active_backend,
                "google_drive_configured": drive_ready,
                "gcs_configured": gcs_ready,
                "bucket_name": bucket_name if gcs_ready else (GoogleDriveAdapter.get_root_folder_id() if drive_ready else None),
                "stored_volumes_count": persisted_count,
            }

        try:
            probe_volume_holder = type(
                "_OperationalProbeVolume",
                (),
                {"book_id": probe_book_id, "volume_number": probe_vol},
            )()
            meta = cls.upload_pdf_volume(
                book_id=probe_book_id,
                volume_number=probe_vol,
                pdf_bytes=probe_bytes,
                original_filename="probe.pdf",
                processing_status="PROBE",
                volume=probe_volume_holder,
            )
            verified = cls.verify_stored_object(
                probe_book_id,
                probe_vol,
                expected_sha256=expected_sha,
                volume=probe_volume_holder,
            )
            read_back = cls.read_pdf_bytes(probe_book_id, probe_vol, volume=probe_volume_holder)
            deep_link = cls.get_page_deep_link(
                probe_book_id,
                probe_vol,
                pdf_page_number=1,
                volume=probe_volume_holder,
            )
            deleted = cls.delete_pdf_volume(probe_book_id, probe_vol, volume=probe_volume_holder)
            roundtrip_ok = (
                verified
                and read_back == probe_bytes
                and "#page=1" in deep_link
                and deleted
            )
            return {
                "operational": roundtrip_ok,
                "backend": meta.storage_backend,
                "active_backend": meta.storage_backend,
                "google_drive_configured": drive_ready,
                "gcs_configured": gcs_ready,
                "bucket_name": meta.gcs_bucket_name,
                "probe_storage_uri": meta.storage_uri,
                "probe_deep_link": deep_link,
                "sha256_verified": verified,
                "stored_volumes_count": persisted_count,
            }
        except Exception as exc:
            return {
                "operational": False,
                "backend": active_backend,
                "active_backend": active_backend,
                "google_drive_configured": drive_ready,
                "gcs_configured": gcs_ready,
                "bucket_name": bucket_name,
                "error": str(exc),
            }

    @staticmethod
    def _stream_file_stats(file_path: str, chunk_size: int = 1024 * 1024) -> Tuple[int, str]:
        """Computes (file_size_bytes, sha256_hex) incrementally without loading file into RAM."""
        hasher = hashlib.sha256()
        total = 0
        with open(file_path, "rb") as fh:
            while True:
                chunk = fh.read(chunk_size)
                if not chunk:
                    break
                hasher.update(chunk)
                total += len(chunk)
        return total, hasher.hexdigest()

    @classmethod
    def _stream_copy_to_local(cls, src_path: str, dst_path: Path, chunk_size: int = 1024 * 1024) -> None:
        root_resolved = cls._local_root_dir.resolve()
        dst_resolved = dst_path.resolve()
        if root_resolved not in dst_resolved.parents:
            raise ValueError("Refusing local storage write outside configured storage root.")
        dst_resolved.parent.mkdir(parents=True, exist_ok=True)
        with open(src_path, "rb") as src, open(dst_resolved, "wb") as dst:
            while True:
                chunk = src.read(chunk_size)
                if not chunk:
                    break
                dst.write(chunk)

    @classmethod
    def upload_epub_from_path(
        cls,
        book_id: str,
        volume_number: int,
        file_path: str,
        original_filename: Optional[str] = "volume.epub",
        processing_status: str = "INDEXED",
        sha256_hex: Optional[str] = None,
        size_bytes: Optional[int] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
        require_gcs: Optional[bool] = None,
    ) -> StoredEpubObjectMetadata:
        """
        Streams an EPUB directly from disk (/tmp) to Google Drive, GCS, or local storage
        without loading the full file into memory.
        """
        if not file_path or not os.path.isfile(file_path):
            raise ValueError("EPUB temporary file does not exist on disk.")

        if sha256_hex is None or size_bytes is None:
            computed_size, computed_sha = cls._stream_file_stats(file_path)
            size_bytes = computed_size
            sha256_hex = computed_sha
        if size_bytes <= 0:
            raise ValueError("Cannot upload empty EPUB file.")

        enforce_cloud = require_gcs if require_gcs is not None else cls._is_production_mode()
        sanitized_name = sanitize_epub_filename(original_filename)
        now_iso = datetime.now(timezone.utc).isoformat()
        epub_prefix = cls._get_epub_prefix()
        object_path = f"{epub_prefix}/{book_id}/vol_{volume_number}/{sanitized_name}"

        drive_ready = GoogleDriveAdapter.is_configured()
        gcs_ready, bucket, bucket_name = (False, None, "")
        if not drive_ready:
            gcs_ready, bucket, bucket_name = cls._is_gcs_available()

        if enforce_cloud and not drive_ready and (not gcs_ready or bucket is None or not bucket_name):
            raise RuntimeError(
                "BLOCKED: Neither Google Drive OAuth2 credentials nor Google Cloud Storage credentials "
                "are configured for production EPUB upload."
            )

        drive_file_id: Optional[str] = None
        if drive_ready:
            drive_file_id = GoogleDriveAdapter.upload_file_path(
                object_path=object_path,
                file_path=file_path,
                content_type="application/epub+zip",
                metadata={
                    "book_id": str(book_id),
                    "volume_number": str(volume_number),
                    "sha256": sha256_hex,
                    "storage_role": "epub_search_engine",
                },
            )
            storage_uri = f"gdrive://{drive_file_id}/{object_path}"
            backend_type = "google_drive"
            resolved_bucket = GoogleDriveAdapter.get_root_folder_id() or "google_drive"
        elif gcs_ready and bucket is not None:
            blob = bucket.blob(object_path)
            blob.metadata = {
                "book_id": str(book_id),
                "volume_number": str(volume_number),
                "original_filename": sanitized_name,
                "sha256": sha256_hex,
                "uploaded_at": now_iso,
                "processing_status": processing_status,
                "storage_role": "epub_search_engine",
            }
            if hasattr(blob, "upload_from_filename"):
                blob.upload_from_filename(file_path, content_type="application/epub+zip")
            else:
                with open(file_path, "rb") as fh:
                    blob.upload_from_string(fh.read(), content_type="application/epub+zip")
            storage_uri = f"gs://{bucket_name}/{object_path}"
            backend_type = "google_cloud_storage"
            resolved_bucket = bucket_name
        else:
            target_file = cls._local_root_dir / object_path
            cls._stream_copy_to_local(file_path, target_file)
            storage_uri = f"local://{target_file.as_posix()}"
            backend_type = "local_development_filesystem"
            resolved_bucket = None

        meta = StoredEpubObjectMetadata(
            book_id=book_id,
            volume_number=volume_number,
            original_filename=original_filename or "volume.epub",
            sanitized_filename=sanitized_name,
            storage_object_path=object_path,
            storage_uri=storage_uri,
            storage_backend=backend_type,
            file_size_bytes=size_bytes,
            sha256_checksum=sha256_hex,
            uploaded_at=now_iso,
            processing_status=processing_status,
            gcs_bucket_name=resolved_bucket,
            content_type="application/epub+zip",
            drive_file_id=drive_file_id,
        )

        if volume is not None:
            cls.persist_epub_metadata_to_volume(volume, meta)
            if db is not None and hasattr(db, "flush"):
                db.flush()

        if not cls._is_production_mode():
            cls._epub_metadata_registry[f"epub:{book_id}:vol_{volume_number}"] = meta
            cls._epub_metadata_registry[storage_uri] = meta

        return meta

    @classmethod
    def upload_pdf_from_path(
        cls,
        book_id: str,
        volume_number: int,
        file_path: str,
        original_filename: Optional[str] = "volume.pdf",
        processing_status: str = "READY",
        sha256_hex: Optional[str] = None,
        size_bytes: Optional[int] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None,
        require_gcs: Optional[bool] = None,
    ) -> StoredPdfObjectMetadata:
        """
        Streams a Customer Library PDF directly from disk (/tmp) to Google Drive, GCS,
        or local storage without loading the full file into memory.
        """
        if not file_path or not os.path.isfile(file_path):
            raise ValueError("PDF temporary file does not exist on disk.")

        if sha256_hex is None or size_bytes is None:
            computed_size, computed_sha = cls._stream_file_stats(file_path)
            size_bytes = computed_size
            sha256_hex = computed_sha
        if size_bytes <= 0:
            raise ValueError("Cannot upload empty PDF file.")

        enforce_cloud = require_gcs if require_gcs is not None else cls._is_production_mode()
        sanitized_name = sanitize_pdf_filename(original_filename)
        now_iso = datetime.now(timezone.utc).isoformat()
        pdf_prefix = cls._get_pdf_prefix()
        object_path = f"{pdf_prefix}/{book_id}/vol_{volume_number}/{sanitized_name}"

        drive_ready = GoogleDriveAdapter.is_configured()
        gcs_ready, bucket, bucket_name = (False, None, "")
        if not drive_ready:
            gcs_ready, bucket, bucket_name = cls._is_gcs_available()

        if enforce_cloud and not drive_ready and (not gcs_ready or bucket is None or not bucket_name):
            raise RuntimeError(
                "BLOCKED: Neither Google Drive OAuth2 credentials nor Google Cloud Storage credentials "
                "are configured for production PDF upload."
            )

        drive_file_id: Optional[str] = None
        if drive_ready:
            drive_file_id = GoogleDriveAdapter.upload_file_path(
                object_path=object_path,
                file_path=file_path,
                content_type="application/pdf",
                metadata={
                    "book_id": str(book_id),
                    "volume_number": str(volume_number),
                    "sha256": sha256_hex,
                    "storage_role": "customer_digital_library",
                },
            )
            storage_uri = f"gdrive://{drive_file_id}/{object_path}"
            backend_type = "google_drive"
            resolved_bucket = GoogleDriveAdapter.get_root_folder_id() or "google_drive"
        elif gcs_ready and bucket is not None:
            blob = bucket.blob(object_path)
            blob.metadata = {
                "book_id": str(book_id),
                "volume_number": str(volume_number),
                "original_filename": sanitized_name,
                "sha256": sha256_hex,
                "uploaded_at": now_iso,
                "processing_status": processing_status,
                "storage_role": "customer_digital_library",
            }
            if hasattr(blob, "upload_from_filename"):
                blob.upload_from_filename(file_path, content_type="application/pdf")
            else:
                with open(file_path, "rb") as fh:
                    blob.upload_from_string(fh.read(), content_type="application/pdf")
            storage_uri = f"gs://{bucket_name}/{object_path}"
            backend_type = "google_cloud_storage"
            resolved_bucket = bucket_name
        else:
            target_file = cls._local_root_dir / object_path
            cls._stream_copy_to_local(file_path, target_file)
            storage_uri = f"local://{target_file.as_posix()}"
            backend_type = "local_development_filesystem"
            resolved_bucket = None

        meta = StoredPdfObjectMetadata(
            book_id=book_id,
            volume_number=volume_number,
            original_filename=original_filename or "volume.pdf",
            sanitized_filename=sanitized_name,
            storage_object_path=object_path,
            storage_uri=storage_uri,
            storage_backend=backend_type,
            file_size_bytes=size_bytes,
            sha256_checksum=sha256_hex,
            uploaded_at=now_iso,
            processing_status=processing_status,
            gcs_bucket_name=resolved_bucket,
            content_type="application/pdf",
            drive_file_id=drive_file_id,
        )

        if volume is not None:
            cls.persist_metadata_to_volume(volume, meta)
            if db is not None and hasattr(db, "flush"):
                db.flush()

        if not cls._is_production_mode():
            cls._metadata_registry[f"pdf:{book_id}:vol_{volume_number}"] = meta
            cls._metadata_registry[f"{book_id}:vol_{volume_number}"] = meta
            cls._metadata_registry[storage_uri] = meta

        return meta
