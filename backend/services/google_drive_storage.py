from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore

logger = logging.getLogger("rawihgrading.google_drive")

DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files"
DRIVE_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
RESUMABLE_THRESHOLD_BYTES = 4 * 1024 * 1024  # 4 MB
RESUMABLE_CHUNK_BYTES = 2 * 1024 * 1024  # 2 MB chunks for 512 MB RAM safety


def _escape_drive_query(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


class GoogleDriveAdapter:
    """
    Lightweight Google Drive OAuth2 storage adapter built on `httpx` (zero heavy Google SDK).
    Designed for Render 512 MB RAM environments:
    - Refreshes short-lived OAuth2 access tokens using client ID, client secret, and refresh token.
    - Auto-creates nested folders under `GOOGLE_DRIVE_ROOT_FOLDER_ID` mirroring
      `<prefix>/<book_id>/vol_<volume_number>/<filename>`.
    - Supports creating or overwriting existing files by name in the target folder,
      chunked resumable uploads for larger PDFs, streaming downloads, existence checks, and deletion.
    """

    _token_lock = threading.Lock()
    _cached_access_token: Optional[str] = None
    _token_expires_at: float = 0.0
    _token_cred_fingerprint: Optional[str] = None
    _folder_cache: Dict[Tuple[str, str], str] = {}
    _http_client_factory = None  # Injectable factory for tests

    @classmethod
    def reset_cache(cls) -> None:
        with cls._token_lock:
            cls._cached_access_token = None
            cls._token_expires_at = 0.0
            cls._token_cred_fingerprint = None
            cls._folder_cache.clear()

    @classmethod
    def _get_credentials(cls) -> Tuple[str, str, str, str]:
        client_id = os.getenv("GOOGLE_DRIVE_CLIENT_ID", "").strip()
        client_secret = os.getenv("GOOGLE_DRIVE_CLIENT_SECRET", "").strip()
        refresh_token = os.getenv("GOOGLE_DRIVE_REFRESH_TOKEN", "").strip()
        root_folder_id = os.getenv("GOOGLE_DRIVE_ROOT_FOLDER_ID", "").strip()
        return client_id, client_secret, refresh_token, root_folder_id

    @classmethod
    def get_root_folder_id(cls) -> str:
        return os.getenv("GOOGLE_DRIVE_ROOT_FOLDER_ID", "").strip() or "root"

    @classmethod
    def is_configured(cls) -> bool:
        """
        Returns True when Google Drive OAuth2 credentials are present in the environment
        (unless STORAGE_BACKEND explicitly forces another backend such as 'gcs' or 'local').
        """
        backend_override = os.getenv("STORAGE_BACKEND", "").strip().lower()
        if backend_override in ("gcs", "google_cloud_storage", "local", "local_development_filesystem"):
            return False
        client_id, client_secret, refresh_token, _ = cls._get_credentials()
        return bool(client_id and client_secret and refresh_token)

    @classmethod
    def _create_client(cls, timeout: float = 60.0) -> Any:
        if cls._http_client_factory is not None:
            return cls._http_client_factory()
        if httpx is None:
            raise RuntimeError("httpx is required for Google Drive storage operations.")
        return httpx.Client(timeout=timeout)

    @classmethod
    def get_access_token(cls, force_refresh: bool = False) -> str:
        client_id, client_secret, refresh_token, _ = cls._get_credentials()
        if not (client_id and client_secret and refresh_token):
            raise RuntimeError(
                "Google Drive OAuth2 credentials are incomplete. Set GOOGLE_DRIVE_CLIENT_ID, "
                "GOOGLE_DRIVE_CLIENT_SECRET, and GOOGLE_DRIVE_REFRESH_TOKEN."
            )

        fingerprint = f"{client_id}:{refresh_token[:12]}"
        now = time.monotonic()

        with cls._token_lock:
            if (
                not force_refresh
                and cls._cached_access_token
                and cls._token_cred_fingerprint == fingerprint
                and now < cls._token_expires_at
            ):
                return cls._cached_access_token

            with cls._create_client(timeout=20.0) as client:
                resp = client.post(
                    OAUTH_TOKEN_URL,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                )
            if resp.status_code >= 400:
                raise RuntimeError(
                    f"Google Drive OAuth2 token refresh failed (HTTP {resp.status_code}): {resp.text}"
                )
            payload = resp.json()
            access_token = payload.get("access_token")
            if not access_token:
                raise RuntimeError("Google Drive OAuth2 response omitted 'access_token'.")
            expires_in = int(payload.get("expires_in", 3600) or 3600)
            cls._cached_access_token = access_token
            cls._token_expires_at = time.monotonic() + max(30, expires_in - 60)
            cls._token_cred_fingerprint = fingerprint
            return access_token

    @classmethod
    def _auth_headers(cls, force_refresh: bool = False) -> Dict[str, str]:
        return {"Authorization": f"Bearer {cls.get_access_token(force_refresh=force_refresh)}"}

    @classmethod
    def _find_child_id(
        cls,
        client: httpx.Client,
        headers: Dict[str, str],
        parent_id: str,
        name: str,
        is_folder: bool,
    ) -> Optional[str]:
        escaped_name = _escape_drive_query(name)
        escaped_parent = _escape_drive_query(parent_id or "root")
        mime_clause = (
            f"mimeType = '{FOLDER_MIME_TYPE}'"
            if is_folder
            else f"mimeType != '{FOLDER_MIME_TYPE}'"
        )
        query = (
            f"name = '{escaped_name}' and '{escaped_parent}' in parents "
            f"and {mime_clause} and trashed = false"
        )
        resp = client.get(
            DRIVE_FILES_URL,
            headers=headers,
            params={
                "q": query,
                "fields": "files(id,name)",
                "pageSize": 5,
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            },
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Google Drive folder/file lookup failed (HTTP {resp.status_code}): {resp.text}")
        files = resp.json().get("files", [])
        if files:
            return files[0].get("id")
        return None

    @classmethod
    def _ensure_folder(cls, client: httpx.Client, headers: Dict[str, str], parent_id: str, folder_name: str) -> str:
        cache_key = (parent_id, folder_name)
        cached = cls._folder_cache.get(cache_key)
        if cached:
            return cached

        existing_id = cls._find_child_id(client, headers, parent_id, folder_name, is_folder=True)
        if existing_id:
            cls._folder_cache[cache_key] = existing_id
            return existing_id

        body: Dict[str, object] = {
            "name": folder_name,
            "mimeType": FOLDER_MIME_TYPE,
        }
        if parent_id and parent_id != "root":
            body["parents"] = [parent_id]

        resp = client.post(
            DRIVE_FILES_URL,
            headers={**headers, "Content-Type": "application/json"},
            params={"fields": "id", "supportsAllDrives": "true"},
            json=body,
        )
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Failed to create Google Drive folder '{folder_name}' (HTTP {resp.status_code}): {resp.text}"
            )
        folder_id = resp.json().get("id")
        if not folder_id:
            raise RuntimeError(f"Google Drive folder creation returned no 'id' for '{folder_name}'.")
        cls._folder_cache[cache_key] = folder_id
        return folder_id

    @classmethod
    def ensure_folder_path(cls, folder_parts: List[str]) -> str:
        """
        Ensures the nested folder hierarchy exists under GOOGLE_DRIVE_ROOT_FOLDER_ID
        and returns the leaf folder ID.
        """
        parent_id = cls.get_root_folder_id()
        clean_parts = [part.strip() for part in folder_parts if part and part.strip()]
        if not clean_parts:
            return parent_id

        headers = cls._auth_headers()
        with cls._create_client(timeout=30.0) as client:
            for part in clean_parts:
                parent_id = cls._ensure_folder(client, headers, parent_id, part)
        return parent_id

    @classmethod
    def _build_multipart_body(
        cls,
        metadata_json: Dict[str, object],
        data: bytes,
        content_type: str,
        boundary: str,
    ) -> bytes:
        meta_bytes = json.dumps(metadata_json, ensure_ascii=False).encode("utf-8")
        parts = [
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode("utf-8"),
            meta_bytes,
            f"\r\n--{boundary}\r\nContent-Type: {content_type}\r\n\r\n".encode("utf-8"),
            data,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
        return b"".join(parts)

    @classmethod
    def _upload_resumable(
        cls,
        client: httpx.Client,
        headers: Dict[str, str],
        existing_file_id: Optional[str],
        metadata_json: Dict[str, object],
        data: bytes,
        content_type: str,
    ) -> str:
        total_size = len(data)
        init_headers = {
            **headers,
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": content_type,
            "X-Upload-Content-Length": str(total_size),
        }
        if existing_file_id:
            init_resp = client.patch(
                f"{DRIVE_UPLOAD_URL}/{existing_file_id}",
                headers=init_headers,
                params={"uploadType": "resumable", "fields": "id", "supportsAllDrives": "true"},
                json=metadata_json,
            )
        else:
            init_resp = client.post(
                DRIVE_UPLOAD_URL,
                headers=init_headers,
                params={"uploadType": "resumable", "fields": "id", "supportsAllDrives": "true"},
                json=metadata_json,
            )

        if init_resp.status_code >= 400:
            raise RuntimeError(
                f"Failed to initiate Google Drive resumable upload (HTTP {init_resp.status_code}): {init_resp.text}"
            )
        upload_uri = init_resp.headers.get("Location") or init_resp.headers.get("location")
        if not upload_uri:
            raise RuntimeError("Google Drive resumable upload did not return a 'Location' session URI.")

        view = memoryview(data)
        offset = 0
        final_resp = None
        while offset < total_size:
            end = min(offset + RESUMABLE_CHUNK_BYTES, total_size)
            chunk = bytes(view[offset:end])
            chunk_headers = {
                "Content-Length": str(len(chunk)),
                "Content-Type": content_type,
                "Content-Range": f"bytes {offset}-{end - 1}/{total_size}",
            }
            final_resp = client.put(upload_uri, headers=chunk_headers, content=chunk)
            if final_resp.status_code in (200, 201):
                file_id = final_resp.json().get("id")
                if not file_id:
                    raise RuntimeError("Google Drive resumable upload completed without returning a file ID.")
                return file_id
            if final_resp.status_code != 308:
                raise RuntimeError(
                    f"Google Drive chunk upload failed (HTTP {final_resp.status_code}): {final_resp.text}"
                )
            offset = end

        raise RuntimeError(
            f"Google Drive resumable upload did not finalize cleanly (last status: {getattr(final_resp, 'status_code', None)})."
        )

    @classmethod
    def upload_bytes(
        cls,
        object_path: str,
        data: bytes,
        content_type: str = "application/pdf",
        metadata: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Uploads `data` to Google Drive mirroring `<prefix>/<book_id>/vol_<volume_number>/<filename>`
        inside `GOOGLE_DRIVE_ROOT_FOLDER_ID`. Overwrites an existing file of the same name in the
        resolved folder if present; otherwise creates a new file. Returns the Google Drive `file_id`.
        """
        if not data:
            raise ValueError("Cannot upload empty byte stream to Google Drive.")

        segments = [seg.strip() for seg in object_path.replace("\\", "/").split("/") if seg.strip()]
        if not segments:
            raise ValueError(f"Invalid Google Drive object_path: '{object_path}'")

        folder_parts = segments[:-1]
        filename = segments[-1]
        headers = cls._auth_headers()

        with cls._create_client(timeout=90.0) as client:
            parent_id = cls.get_root_folder_id()
            for part in folder_parts:
                parent_id = cls._ensure_folder(client, headers, parent_id, part)

            existing_file_id = cls._find_child_id(client, headers, parent_id, filename, is_folder=False)

            meta_payload: Dict[str, object] = {
                "name": filename,
                "mimeType": content_type,
            }
            if metadata:
                # Google Drive appProperties values must be strings
                meta_payload["appProperties"] = {str(k): str(v)[:120] for k, v in metadata.items() if v is not None}

            if not existing_file_id and parent_id and parent_id != "root":
                meta_payload["parents"] = [parent_id]

            if len(data) > RESUMABLE_THRESHOLD_BYTES:
                return cls._upload_resumable(
                    client=client,
                    headers=headers,
                    existing_file_id=existing_file_id,
                    metadata_json=meta_payload,
                    data=data,
                    content_type=content_type,
                )

            boundary = f"rawih_drive_{uuid.uuid4().hex}"
            body = cls._build_multipart_body(meta_payload, data, content_type, boundary)
            upload_headers = {
                **headers,
                "Content-Type": f"multipart/related; boundary={boundary}",
            }
            if existing_file_id:
                resp = client.patch(
                    f"{DRIVE_UPLOAD_URL}/{existing_file_id}",
                    headers=upload_headers,
                    params={"uploadType": "multipart", "fields": "id", "supportsAllDrives": "true"},
                    content=body,
                )
            else:
                resp = client.post(
                    DRIVE_UPLOAD_URL,
                    headers=upload_headers,
                    params={"uploadType": "multipart", "fields": "id", "supportsAllDrives": "true"},
                    content=body,
                )

            if resp.status_code >= 400:
                raise RuntimeError(
                    f"Google Drive upload failed for '{object_path}' (HTTP {resp.status_code}): {resp.text}"
                )
            file_id = resp.json().get("id")
            if not file_id:
                raise RuntimeError(f"Google Drive upload response did not contain 'id' for '{object_path}'.")
            return file_id

    @classmethod
    def _upload_resumable_file(
        cls,
        client: httpx.Client,
        headers: Dict[str, str],
        existing_file_id: Optional[str],
        metadata_json: Dict[str, object],
        file_path: str,
        total_size: int,
        content_type: str,
    ) -> str:
        init_headers = {
            **headers,
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": content_type,
            "X-Upload-Content-Length": str(total_size),
        }
        if existing_file_id:
            init_resp = client.patch(
                f"{DRIVE_UPLOAD_URL}/{existing_file_id}",
                headers=init_headers,
                params={"uploadType": "resumable", "fields": "id", "supportsAllDrives": "true"},
                json=metadata_json,
            )
        else:
            init_resp = client.post(
                DRIVE_UPLOAD_URL,
                headers=init_headers,
                params={"uploadType": "resumable", "fields": "id", "supportsAllDrives": "true"},
                json=metadata_json,
            )

        if init_resp.status_code >= 400:
            raise RuntimeError(
                f"Failed to initiate Google Drive resumable file upload (HTTP {init_resp.status_code}): {init_resp.text}"
            )
        upload_uri = init_resp.headers.get("Location") or init_resp.headers.get("location")
        if not upload_uri:
            raise RuntimeError("Google Drive resumable upload did not return a 'Location' session URI.")

        offset = 0
        final_resp = None
        with open(file_path, "rb") as fh:
            while offset < total_size:
                chunk = fh.read(RESUMABLE_CHUNK_BYTES)
                if not chunk:
                    break
                end = offset + len(chunk)
                chunk_headers = {
                    "Content-Length": str(len(chunk)),
                    "Content-Type": content_type,
                    "Content-Range": f"bytes {offset}-{end - 1}/{total_size}",
                }
                final_resp = client.put(upload_uri, headers=chunk_headers, content=chunk)
                if final_resp.status_code in (200, 201):
                    file_id = final_resp.json().get("id")
                    if not file_id:
                        raise RuntimeError("Google Drive resumable file upload completed without returning a file ID.")
                    return file_id
                if final_resp.status_code != 308:
                    raise RuntimeError(
                        f"Google Drive file chunk upload failed (HTTP {final_resp.status_code}): {final_resp.text}"
                    )
                offset = end

        raise RuntimeError(
            f"Google Drive resumable file upload did not finalize cleanly (last status: {getattr(final_resp, 'status_code', None)})."
        )

    @classmethod
    def upload_file_path(
        cls,
        object_path: str,
        file_path: str,
        content_type: str = "application/epub+zip",
        metadata: Optional[Dict[str, str]] = None,
    ) -> str:
        """
        Streams a file directly from disk to Google Drive in bounded 2 MB chunks without
        loading the full file into memory.
        """
        if not file_path or not os.path.isfile(file_path):
            raise FileNotFoundError(f"Source file for Google Drive upload not found: '{file_path}'")
        total_size = os.path.getsize(file_path)
        if total_size <= 0:
            raise ValueError("Cannot upload empty file to Google Drive.")

        if total_size <= RESUMABLE_THRESHOLD_BYTES:
            with open(file_path, "rb") as fh:
                return cls.upload_bytes(
                    object_path=object_path,
                    data=fh.read(),
                    content_type=content_type,
                    metadata=metadata,
                )

        segments = [seg.strip() for seg in object_path.replace("\\", "/").split("/") if seg.strip()]
        if not segments:
            raise ValueError(f"Invalid Google Drive object_path: '{object_path}'")

        folder_parts = segments[:-1]
        filename = segments[-1]
        headers = cls._auth_headers()

        with cls._create_client(timeout=120.0) as client:
            parent_id = cls.get_root_folder_id()
            for part in folder_parts:
                parent_id = cls._ensure_folder(client, headers, parent_id, part)

            existing_file_id = cls._find_child_id(client, headers, parent_id, filename, is_folder=False)
            meta_payload: Dict[str, object] = {
                "name": filename,
                "mimeType": content_type,
            }
            if metadata:
                meta_payload["appProperties"] = {str(k): str(v)[:120] for k, v in metadata.items() if v is not None}
            if not existing_file_id and parent_id and parent_id != "root":
                meta_payload["parents"] = [parent_id]

            return cls._upload_resumable_file(
                client=client,
                headers=headers,
                existing_file_id=existing_file_id,
                metadata_json=meta_payload,
                file_path=file_path,
                total_size=total_size,
                content_type=content_type,
            )

    @classmethod
    def download_bytes(cls, file_id: str) -> bytes:
        """
        Streams file content from Google Drive by `file_id`.
        """
        if not file_id or not file_id.strip():
            raise ValueError("Google Drive file_id cannot be empty.")

        headers = cls._auth_headers()
        with cls._create_client(timeout=90.0) as client:
            with client.stream(
                "GET",
                f"{DRIVE_FILES_URL}/{file_id}",
                headers=headers,
                params={"alt": "media", "supportsAllDrives": "true"},
            ) as resp:
                if resp.status_code == 404:
                    raise FileNotFoundError(f"Google Drive file '{file_id}' was not found.")
                if resp.status_code >= 400:
                    body_text = resp.read().decode("utf-8", errors="ignore")
                    raise RuntimeError(
                        f"Google Drive download failed for '{file_id}' (HTTP {resp.status_code}): {body_text}"
                    )
                buf = bytearray()
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if chunk:
                        buf.extend(chunk)
                return bytes(buf)

    @classmethod
    def exists(cls, file_id: str) -> bool:
        """
        Checks whether `file_id` exists in Google Drive and is not trashed.
        """
        if not file_id or not file_id.strip():
            return False

        headers = cls._auth_headers()
        with cls._create_client(timeout=20.0) as client:
            resp = client.get(
                f"{DRIVE_FILES_URL}/{file_id}",
                headers=headers,
                params={"fields": "id,trashed", "supportsAllDrives": "true"},
            )
            if resp.status_code == 404:
                return False
            if resp.status_code >= 400:
                logger.warning("Google Drive exists check returned HTTP %s for '%s'", resp.status_code, file_id)
                return False
            data = resp.json()
            return bool(data.get("id")) and not bool(data.get("trashed", False))

    @classmethod
    def delete_file(cls, file_id: str) -> bool:
        """
        Permanently deletes a file from Google Drive by `file_id`.
        """
        if not file_id or not file_id.strip():
            return False

        headers = cls._auth_headers()
        with cls._create_client(timeout=30.0) as client:
            resp = client.delete(
                f"{DRIVE_FILES_URL}/{file_id}",
                headers=headers,
                params={"supportsAllDrives": "true"},
            )
            if resp.status_code in (200, 204, 404):
                return True
            raise RuntimeError(
                f"Google Drive delete failed for '{file_id}' (HTTP {resp.status_code}): {resp.text}"
            )

    @staticmethod
    def parse_gdrive_uri(storage_uri: str) -> Tuple[Optional[str], str]:
        """
        Parses `gdrive://<file_id>/<object_path>` into `(file_id, object_path)`.
        """
        if not storage_uri or not storage_uri.startswith("gdrive://"):
            return None, ""
        without_scheme = storage_uri[len("gdrive://"):].split("#", 1)[0]
        parts = without_scheme.split("/", 1)
        file_id = parts[0].strip() if parts and parts[0].strip() else None
        object_path = parts[1].strip("/") if len(parts) > 1 else ""
        return file_id, object_path
