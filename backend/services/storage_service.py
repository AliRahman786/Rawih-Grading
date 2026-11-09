import hashlib
import logging
import os
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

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

    def to_dict(self) -> dict:
        return asdict(self)


class StorageService:
    """
    Production storage service for classical Arabic PDF volumes.
    Uses Google Cloud Storage (google-cloud-storage SDK) when GCS credentials and bucket
    are configured, or explicitly uses a local development filesystem adapter when running
    offline/locally without cloud credentials.
    Never pretends local storage is Google Cloud Storage.
    """

    _metadata_registry: Dict[str, StoredPdfObjectMetadata] = {}
    _local_root_dir: Path = Path(os.getenv("RAWIH_LOCAL_STORAGE_DIR", "/tmp/rawih_local_storage"))

    @classmethod
    def _is_gcs_available(cls) -> Tuple[bool, Optional[object], str]:
        """
        Checks whether google-cloud-storage SDK is installed and GCS_BUCKET_NAME is configured
        with valid credentials in the environment.
        """
        settings = get_settings()
        bucket_name = os.getenv("GCS_BUCKET_NAME", settings.GCS_BUCKET_NAME)
        use_gcs = os.getenv("RAWIH_USE_GCS", "false").lower() in ("1", "true", "yes")
        has_creds = bool(os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or os.getenv("K_SERVICE"))

        if not (use_gcs or has_creds):
            return False, None, bucket_name

        try:
            from google.cloud import storage  # type: ignore
            client = storage.Client(project=settings.GCP_PROJECT_ID or None)
            bucket = client.bucket(bucket_name)
            return True, bucket, bucket_name
        except Exception as exc:
            logger.warning("GCS client unavailable (%s); falling back to local development storage adapter.", exc)
            return False, None, bucket_name

    @classmethod
    def upload_pdf_volume(
        cls,
        book_id: str,
        volume_number: int,
        pdf_bytes: bytes,
        original_filename: Optional[str] = "volume.pdf",
        processing_status: str = "STORED"
    ) -> StoredPdfObjectMetadata:
        """
        Uploads a validated PDF volume to Google Cloud Storage (or the local development
        storage adapter if GCS is not configured) and records full provenance metadata.
        """
        if not pdf_bytes:
            raise ValueError("Cannot upload empty PDF byte stream.")

        sanitized_name = sanitize_pdf_filename(original_filename)
        sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()
        size_bytes = len(pdf_bytes)
        now_iso = datetime.now(timezone.utc).isoformat()
        object_path = f"books/{book_id}/vol_{volume_number}/{sanitized_name}"

        gcs_ready, bucket, bucket_name = cls._is_gcs_available()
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
            storage_uri = f"gs://{bucket_name}/{object_path}"
            backend_type = "google_cloud_storage"
        else:
            target_file = cls._local_root_dir / object_path
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_bytes(pdf_bytes)
            storage_uri = f"local://{target_file.as_posix()}"
            backend_type = "local_development_filesystem"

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
        )
        cls._metadata_registry[f"{book_id}:vol_{volume_number}"] = meta
        cls._metadata_registry[storage_uri] = meta
        return meta

    @classmethod
    def verify_stored_object(cls, book_id: str, volume_number: int, expected_sha256: Optional[str] = None) -> bool:
        """
        Verifies that the stored PDF object exists and matches its recorded SHA-256 checksum.
        """
        key = f"{book_id}:vol_{volume_number}"
        meta = cls._metadata_registry.get(key)
        if not meta:
            return False

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available()
            if not gcs_ready or bucket is None:
                return False
            blob = bucket.blob(meta.storage_object_path)
            if not blob.exists():
                return False
            if expected_sha256 and meta.sha256_checksum != expected_sha256:
                return False
            return True

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists():
            return False
        actual_bytes = target_file.read_bytes()
        actual_sha = hashlib.sha256(actual_bytes).hexdigest()
        if expected_sha256 and actual_sha != expected_sha256:
            return False
        return actual_sha == meta.sha256_checksum

    @classmethod
    def read_pdf_bytes(cls, book_id: str, volume_number: int) -> bytes:
        """
        Streams/reads raw PDF bytes for backend PDF viewer streaming or re-indexing.
        """
        key = f"{book_id}:vol_{volume_number}"
        meta = cls._metadata_registry.get(key)
        if not meta:
            raise FileNotFoundError(f"No stored PDF found for book '{book_id}' volume {volume_number}.")

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available()
            if not gcs_ready or bucket is None:
                raise RuntimeError("GCS backend is unreachable.")
            blob = bucket.blob(meta.storage_object_path)
            return blob.download_as_bytes()

        target_file = cls._local_root_dir / meta.storage_object_path
        if not target_file.exists():
            raise FileNotFoundError(f"Local storage file missing at {target_file}")
        return target_file.read_bytes()

    @classmethod
    def get_page_deep_link(
        cls,
        book_id: str,
        volume_number: int,
        pdf_page_number: int,
        pdf_storage_path: Optional[str] = None
    ) -> str:
        """
        Generates a signed GCS URL (when GCS credentials are active) or a backend streaming
        endpoint URL anchored to #page=<pdf_page_number>.
        """
        key = f"{book_id}:vol_{volume_number}"
        meta = cls._metadata_registry.get(key)
        if meta and meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available()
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
            base = pdf_storage_path.split("#")[0]
            return f"{base}#page={pdf_page_number}"

        return f"/api/v1/books/{book_id}/volumes/{volume_number}/stream.pdf#page={pdf_page_number}"

    @classmethod
    def update_processing_status(cls, book_id: str, volume_number: int, status: str) -> Optional[StoredPdfObjectMetadata]:
        key = f"{book_id}:vol_{volume_number}"
        meta = cls._metadata_registry.get(key)
        if meta:
            meta.processing_status = status
        return meta

    @classmethod
    def delete_pdf_volume(cls, book_id: str, volume_number: int) -> bool:
        """
        Deletes a stored PDF volume from GCS or local development storage.
        """
        key = f"{book_id}:vol_{volume_number}"
        meta = cls._metadata_registry.pop(key, None)
        if not meta:
            return False
        cls._metadata_registry.pop(meta.storage_uri, None)

        if meta.storage_backend == "google_cloud_storage":
            gcs_ready, bucket, _ = cls._is_gcs_available()
            if gcs_ready and bucket is not None:
                blob = bucket.blob(meta.storage_object_path)
                if blob.exists():
                    blob.delete()
            return True

        target_file = cls._local_root_dir / meta.storage_object_path
        if target_file.exists():
            target_file.unlink()
        return True
