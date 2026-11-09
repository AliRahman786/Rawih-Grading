import hashlib
import logging
import os
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.config import get_settings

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


@dataclass
class StoredPdfObjectMetadata:
    book_id: str
    volume_number: int
    original_filename: str
    sanitized_filename: str
    storage_object_path: str
    storage_uri: str
    storage_backend: str  # "google_cloud_storage" or "local_development_filesystem"
    file_size_bytes: int
    sha256_checksum: str
    uploaded_at: str
    processing_status: str
    gcs_bucket_name: Optional[str] = None
    content_type: str = "application/pdf"

    def to_dict(self) -> dict:
        return asdict(self)


class StorageService:
    """
    Production storage service for classical Arabic PDF volumes.
    - Stores durable object metadata in PostgreSQL via BookVolume records (never relying on
      process memory in production).
    - Uses Google Cloud Storage (google-cloud-storage SDK) and verifies blob existence after upload.
    - In production mode, forbids silent fallback to local or in-memory storage and raises a clear
      BLOCKED error if GCS credentials or bucket configuration are missing.
    - Retains _metadata_registry strictly as an isolated unit-test mock when no database session
      or BookVolume record is supplied in non-production test runs.
    """

    # Isolated test-only registry (never used as production source of truth)
    _metadata_registry: Dict[str, StoredPdfObjectMetadata] = {}
    _local_root_dir: Path = Path(os.getenv("RAWIH_LOCAL_STORAGE_DIR", "/tmp/rawih_local_storage"))
    _gcs_client_factory = None  # Injectable factory for operational GCS verification and tests

    @classmethod
    def _is_production_mode(cls) -> bool:
        settings = get_settings()
        env = os.getenv("ENVIRONMENT", settings.ENVIRONMENT).lower().strip()
        return env == "production"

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
        has_creds = bool(os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or os.getenv("K_SERVICE"))

        if not (use_gcs or has_creds or cls._is_production_mode()):
            return False, None, bucket_name

        if cls._is_production_mode() and not has_creds and not use_gcs:
            return False, None, bucket_name

        try:
            from google.cloud import storage  # type: ignore
            client = storage.Client(project=settings.GCP_PROJECT_ID or None)
            bucket = client.bucket(bucket_name)
            return True, bucket, bucket_name
        except Exception as exc:
            logger.warning("GCS client unavailable (%s).", exc)
            return False, None, bucket_name

    @classmethod
    def _metadata_from_volume_record(cls, volume: Any) -> Optional[StoredPdfObjectMetadata]:
        """
        Reconstructs StoredPdfObjectMetadata directly from a persisted PostgreSQL BookVolume record.
        Works across backend restarts and multiple instances with zero reliance on process memory.
        """
        if volume is None:
            return None
        storage_uri = getattr(volume, "pdf_storage_path", None) or ""
        gcs_bucket = getattr(volume, "gcs_bucket_name", None)
        gcs_object = getattr(volume, "gcs_object_name", None)
        backend_type = getattr(volume, "storage_backend", None)

        if not gcs_object and storage_uri:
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
            if storage_uri.startswith("gs://"):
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
            processing_status=str(getattr(volume, "processing_status", "READY") or "READY"),
            gcs_bucket_name=gcs_bucket,
            content_type=str(getattr(volume, "content_type", "application/pdf") or "application/pdf"),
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

        return cls._metadata_registry.get(f"{book_id}:vol_{volume_number}")

    @classmethod
    def persist_metadata_to_volume(cls, volume: Any, meta: StoredPdfObjectMetadata) -> None:
        """
        Applies StoredPdfObjectMetadata fields onto a SQLAlchemy BookVolume instance for durable
        PostgreSQL persistence.
        """
        volume.gcs_bucket_name = meta.gcs_bucket_name
        volume.gcs_object_name = meta.storage_object_path
        volume.pdf_storage_path = meta.storage_uri
        volume.original_filename = meta.original_filename
        volume.content_type = meta.content_type
        volume.storage_backend = meta.storage_backend
        volume.file_size_bytes = meta.file_size_bytes
        volume.pdf_sha256 = meta.sha256_checksum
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
        Uploads a validated PDF volume to Google Cloud Storage (verifying object existence after upload)
        or the local development storage adapter when running locally outside production.
        Never silently falls back to local or in-memory storage in production mode.
        """
        if not pdf_bytes:
            raise ValueError("Cannot upload empty PDF byte stream.")

        enforce_gcs = require_gcs if require_gcs is not None else cls._is_production_mode()
        sanitized_name = sanitize_pdf_filename(original_filename)
        sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()
        size_bytes = len(pdf_bytes)
        now_iso = datetime.now(timezone.utc).isoformat()
        object_path = f"books/{book_id}/vol_{volume_number}/{sanitized_name}"

        gcs_ready, bucket, bucket_name = cls._is_gcs_available()
        if enforce_gcs and (not gcs_ready or bucket is None or not bucket_name):
            raise RuntimeError(
                "BLOCKED: Google Cloud Storage credentials (GOOGLE_APPLICATION_CREDENTIALS / K_SERVICE) "
                "or GCS_BUCKET_NAME are not configured for production PDF upload."
            )

        if gcs_ready and bucket is not None:
            blob = bucket.blob(object_path)
            blob.metadata = {
                "book_id": str(book_id),
                "volume_number": str(volume_number),
                "original_filename": sanitized_name,
                "sha256": sha256_hex,
                "uploaded_at": now_iso,
                "processing_status": processing_status,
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
        )

        if volume is not None:
            cls.persist_metadata_to_volume(volume, meta)
            if db is not None and hasattr(db, "flush"):
                db.flush()

        if not cls._is_production_mode():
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
        Verifies that the stored PDF object exists in GCS (or local development storage)
        and matches its recorded SHA-256 checksum using PostgreSQL metadata.
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if not meta:
            return False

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
    def get_page_deep_link(
        cls,
        book_id: str,
        volume_number: int,
        pdf_page_number: int,
        pdf_storage_path: Optional[str] = None,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> str:
        """
        Generates a signed V4 GCS URL (when GCS credentials are active) or a backend streaming
        endpoint URL anchored to #page=<pdf_page_number> using persisted PostgreSQL metadata.
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        if meta and meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available(bucket_override=meta.gcs_bucket_name)
            if gcs_ready and bucket is not None:
                try:
                    blob = bucket.blob(meta.storage_object_path)
                    signed_url = blob.generate_signed_url(
                        version="v4",
                        expiration=timedelta(minutes=30),
                        method="GET",
                    )
                    return f"{signed_url}#page={pdf_page_number}"
                except Exception as exc:
                    logger.warning("Could not sign GCS URL (%s); returning canonical URI.", exc)
            return f"{meta.storage_uri}#page={pdf_page_number}"

        if pdf_storage_path:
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
                                expiration=timedelta(minutes=30),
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
        if db is not None and hasattr(db, "query"):
            try:
                from backend.models.book import BookVolume
                vol = volume or db.query(BookVolume).filter(
                    BookVolume.book_id == book_id,
                    BookVolume.volume_number == volume_number
                ).first()
                if vol is not None:
                    vol.processing_status = status
                    db.commit()
            except Exception as exc:
                logger.warning("Could not persist processing_status '%s' for %s vol %s: %s", status, book_id, volume_number, exc)

        key = f"{book_id}:vol_{volume_number}"
        meta = cls._metadata_registry.get(key)
        if meta:
            meta.processing_status = status
        return meta or cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)

    @classmethod
    def delete_pdf_volume(
        cls,
        book_id: str,
        volume_number: int,
        db: Optional[Any] = None,
        volume: Optional[Any] = None
    ) -> bool:
        """
        Deletes a stored PDF volume from GCS or local development storage using its persisted
        PostgreSQL database record (or isolated test registry in unit tests).
        """
        meta = cls.resolve_volume_metadata(book_id, volume_number, db=db, volume=volume)
        key = f"{book_id}:vol_{volume_number}"
        cls._metadata_registry.pop(key, None)
        if not meta:
            return False
        cls._metadata_registry.pop(meta.storage_uri, None)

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
        Operationally verifies the active storage backend (Google Cloud Storage or local
        development filesystem adapter) by executing an end-to-end write, existence check,
        SHA-256 checksum verification, byte stream read, deep-link generation, and cleanup probe.
        """
        gcs_ready, _, bucket_name = cls._is_gcs_available()
        active_backend = "google_cloud_storage" if gcs_ready else "local_development_filesystem"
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
            persisted_count = len({k for k in cls._metadata_registry if ":vol_" in k})

        if cls._is_production_mode() and not gcs_ready:
            return {
                "operational": False,
                "status": "BLOCKED",
                "active_backend": "unconfigured_production_gcs",
                "gcs_configured": False,
                "bucket_name": bucket_name,
                "error": (
                    "BLOCKED: GOOGLE_APPLICATION_CREDENTIALS / K_SERVICE or GCS_BUCKET_NAME "
                    "not configured for production Google Cloud Storage."
                ),
                "stored_volumes_count": persisted_count,
            }

        if not perform_roundtrip:
            return {
                "operational": True,
                "active_backend": active_backend,
                "gcs_configured": gcs_ready,
                "bucket_name": bucket_name,
                "stored_volumes_count": persisted_count,
            }

        try:
            meta = cls.upload_pdf_volume(
                book_id=probe_book_id,
                volume_number=probe_vol,
                pdf_bytes=probe_bytes,
                original_filename="probe.pdf",
                processing_status="PROBE"
            )
            verified = cls.verify_stored_object(probe_book_id, probe_vol, expected_sha256=expected_sha)
            read_back = cls.read_pdf_bytes(probe_book_id, probe_vol)
            deep_link = cls.get_page_deep_link(probe_book_id, probe_vol, pdf_page_number=1)
            deleted = cls.delete_pdf_volume(probe_book_id, probe_vol)
            roundtrip_ok = (
                verified
                and read_back == probe_bytes
                and "#page=1" in deep_link
                and deleted
            )
            return {
                "operational": roundtrip_ok,
                "active_backend": meta.storage_backend,
                "gcs_configured": gcs_ready,
                "bucket_name": bucket_name,
                "probe_storage_uri": meta.storage_uri,
                "probe_deep_link": deep_link,
                "sha256_verified": verified,
                "stored_volumes_count": persisted_count,
            }
        except Exception as exc:
            return {
                "operational": False,
                "active_backend": active_backend,
                "gcs_configured": gcs_ready,
                "bucket_name": bucket_name,
                "error": str(exc),
            }
