import hashlib
import hmac
import os
import secrets
import uuid
from typing import Dict, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, Header, status

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.user import User
    from backend.models.user_activity import Bookmark, SearchHistory
except ImportError:
    Session = None
    get_db = lambda: None
    User = None
    Bookmark = SearchHistory = None

from backend.schemas.user import (
    UserLoginRequest,
    UserRegisterRequest,
    FirebaseLoginRequest,
    UserProfileResponse,
    AuthTokenResponse,
)

router = APIRouter()

# Authenticated session token store (maps opaque bearer token -> UserProfileResponse dict)
# No hardcoded demo tokens are pre-populated in production.
_IN_MEMORY_SESSIONS: Dict[str, dict] = {}

# Registered user credential store for standalone / unit-test environments without PostgreSQL
_REGISTERED_USERS: Dict[str, dict] = {}

# Optional test hook for deterministic Firebase ID token verification in offline test suites
_mock_firebase_verifier = None


def _hash_pw(password: str, salt_hex: Optional[str] = None) -> str:
    """
    Hashes a password using PBKDF2-HMAC-SHA256 with a unique 16-byte cryptographic random salt.
    Format: pbkdf2_sha256$<salt_hex>$<derived_key_hex>
    """
    if not salt_hex:
        salt_hex = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        100_000
    ).hex()
    return f"pbkdf2_sha256${salt_hex}${dk}"


def _verify_pw(password: str, stored_hash: str) -> bool:
    """
    Constant-time verification of a password against a stored PBKDF2 hash.
    """
    if not stored_hash or not password:
        return False
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        _, salt_hex, _ = parts
        candidate = _hash_pw(password, salt_hex=salt_hex)
        return hmac.compare_digest(candidate, stored_hash)
    # Fallback for legacy unsalted hex hashes in pre-existing rows
    legacy = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        b"rawihgrading-pbkdf2-salt-v1",
        100_000
    ).hex()
    return hmac.compare_digest(legacy, stored_hash)


def _ensure_firebase_initialized() -> bool:
    """
    Lazily initializes the Firebase Admin SDK if not already initialized, supporting
    service account JSON credentials (FIREBASE_CREDENTIALS_PATH / GOOGLE_APPLICATION_CREDENTIALS)
    or Application Default Credentials with GCP_PROJECT_ID / FIREBASE_PROJECT_ID.
    """
    try:
        import firebase_admin
        from firebase_admin import credentials
        if firebase_admin._apps:
            return True

        cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        project_id = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GCP_PROJECT_ID")
        options = {"projectId": project_id} if project_id else None

        if cred_path and os.path.isfile(cred_path):
            cred = credentials.Certificate(cred_path)
            firebase_admin.initialize_app(cred, options=options)
            return True

        if project_id or os.getenv("K_SERVICE"):
            firebase_admin.initialize_app(options=options)
            return True

        return False
    except Exception:
        return False


def verify_firebase_id_token(id_token: str) -> Optional[dict]:
    """
    Verifies a Firebase Authentication ID token using firebase_admin.auth.verify_id_token
    (with revocation checking enabled) or the configured test verifier hook.
    Returns decoded claims dict or None if verification fails.
    """
    if not id_token or not id_token.strip():
        return None

    clean_token = id_token.strip()
    if _mock_firebase_verifier is not None:
        try:
            return _mock_firebase_verifier(clean_token)
        except Exception:
            return None

    try:
        import firebase_admin
        from firebase_admin import auth as firebase_auth
        if not firebase_admin._apps and not _ensure_firebase_initialized():
            return None
        decoded = firebase_auth.verify_id_token(clean_token, check_revoked=True)
        return decoded
    except Exception:
        return None


def _resolve_user_from_firebase_claims(
    firebase_claims: dict,
    db: Optional[Session] = None
) -> UserProfileResponse:
    """
    Maps verified Firebase ID token claims to a UserProfileResponse and synchronizes
    the user record in PostgreSQL (or standalone registry) while strictly enforcing
    server-side RBAC role determination.
    """
    uid = str(firebase_claims.get("uid") or firebase_claims.get("sub") or "").strip()
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Firebase token: missing subject/uid claim."
        )
    email = (firebase_claims.get("email") or f"{uid}@firebase.rawihgrading.org").strip().lower()
    name = (firebase_claims.get("name") or email.split("@")[0].replace(".", " ").title()).strip()
    # Role is strictly determined by server-side custom claims or DB record, never client input
    claim_is_admin = bool(
        firebase_claims.get("admin") is True
        or firebase_claims.get("role") == "admin"
    )
    role = "admin" if claim_is_admin else "researcher"
    bm_count = 0

    if db and User and hasattr(db, "query"):
        db_user = db.query(User).filter((User.id == uid) | (User.email == email)).first()
        if db_user:
            if not getattr(db_user, "is_active", True):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is disabled."
                )
            role = db_user.role if not claim_is_admin else "admin"
            uid = db_user.id
            name = db_user.full_name or name
            if Bookmark:
                bm_count = db.query(Bookmark).filter(Bookmark.user_id == db_user.id).count()
        else:
            db_user = User(
                id=uid,
                email=email,
                hashed_password=_hash_pw(secrets.token_urlsafe(32)),
                full_name=name,
                role=role,
                is_active=True,
                is_verified=bool(firebase_claims.get("email_verified", True)),
            )
            db.add(db_user)
            db.commit()
    else:
        existing_reg = _REGISTERED_USERS.get(email)
        if existing_reg:
            if not existing_reg.get("is_active", True):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is disabled."
                )
            role = existing_reg.get("role", role) if not claim_is_admin else "admin"
            uid = existing_reg.get("id", uid)
        else:
            _REGISTERED_USERS[email] = {
                "id": uid,
                "email": email,
                "hashed_password": _hash_pw(secrets.token_urlsafe(32)),
                "full_name": name,
                "role": role,
                "is_active": True,
            }

    return UserProfileResponse(
        id=uid,
        email=email,
        full_name=name,
        role=role,
        is_active=True,
        member_since="1446 AH",
        narrators_studied_count=0,
        bookmarks_count=bm_count,
        notes_count=0
    )


def get_current_user(
    authorization: Optional[str] = Header(None),
    db: Optional[Session] = Depends(get_db)
) -> UserProfileResponse:
    """
    Validates Bearer token and resolves the authenticated UserProfileResponse.
    Strictly rejects missing, malformed, or expired tokens with HTTP 401.
    Never falls back to a shared or unauthenticated demo user.
    """
    if not authorization or not isinstance(authorization, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token in the Authorization header."
        )

    auth_str = authorization.strip()
    if auth_str.lower().startswith("bearer "):
        token = auth_str[7:].strip()
    else:
        token = auth_str

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is empty."
        )

    # 1. Check active in-memory session tokens
    if token in _IN_MEMORY_SESSIONS:
        sess = _IN_MEMORY_SESSIONS[token]
        if not sess.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled."
            )
        return UserProfileResponse(**sess)

    # 2. Check Firebase ID token verification if configured
    firebase_claims = verify_firebase_id_token(token)
    if firebase_claims and (firebase_claims.get("uid") or firebase_claims.get("sub")):
        return _resolve_user_from_firebase_claims(firebase_claims, db=db)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token."
    )


def require_admin(
    current_user: UserProfileResponse = Depends(get_current_user)
) -> UserProfileResponse:
    """
    Enforces administrator RBAC for sensitive ingestion, indexing, and moderation endpoints.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required for this operation."
        )
    return current_user


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED, summary="Register New Researcher")
def register(
    req: UserRegisterRequest,
    db: Optional[Session] = Depends(get_db)
):
    email = req.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A valid email address is required.")
    if not req.password or len(req.password) < 8:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password must be at least 8 characters.")

    # Security: Public registration ALWAYS assigns 'researcher' role.
    # Client-supplied role values are ignored to prevent privilege escalation to 'admin'.
    assigned_role = "researcher"
    hashed_password = _hash_pw(req.password)
    user_id = str(uuid.uuid4())
    full_name = (req.full_name or email.split("@")[0].replace(".", " ").title()).strip()

    if db and User and hasattr(db, "query"):
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists.")
        db_user = User(
            id=user_id,
            email=email,
            hashed_password=hashed_password,
            full_name=full_name,
            role=assigned_role,
            is_active=True,
            is_verified=False,
        )
        db.add(db_user)
        db.commit()
    else:
        if email in _REGISTERED_USERS:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists.")

    _REGISTERED_USERS[email] = {
        "id": user_id,
        "email": email,
        "hashed_password": hashed_password,
        "full_name": full_name,
        "role": assigned_role,
        "is_active": True,
    }

    token = f"token_{secrets.token_hex(24)}"
    user_prof = UserProfileResponse(
        id=user_id,
        email=email,
        full_name=full_name,
        role=assigned_role,
        is_active=True,
        member_since="1446 AH",
        narrators_studied_count=0,
        bookmarks_count=0,
        notes_count=0
    )
    _IN_MEMORY_SESSIONS[token] = user_prof.model_dump()
    return AuthTokenResponse(access_token=token, user=user_prof)


@router.post("/login", response_model=AuthTokenResponse, summary="Authenticate Hadith Researcher")
def login(
    req: UserLoginRequest,
    db: Optional[Session] = Depends(get_db)
):
    email = req.email.strip().lower()
    if not email or not req.password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email and password are required.")

    matched_user = None

    # 1. Check PostgreSQL database when available
    if db and User and hasattr(db, "query"):
        db_user = db.query(User).filter(User.email == email).first()
        if db_user:
            if not _verify_pw(req.password, db_user.hashed_password):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password."
                )
            if not getattr(db_user, "is_active", True):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is disabled."
                )
            bm_count = db.query(Bookmark).filter(Bookmark.user_id == db_user.id).count() if Bookmark else 0
            matched_user = UserProfileResponse(
                id=db_user.id,
                email=db_user.email,
                full_name=db_user.full_name or email.split("@")[0].title(),
                role=db_user.role,
                is_active=db_user.is_active,
                member_since="1446 AH",
                narrators_studied_count=0,
                bookmarks_count=bm_count,
                notes_count=0
            )

    # 2. Check registered accounts store (standalone / test mode)
    if matched_user is None and email in _REGISTERED_USERS:
        reg = _REGISTERED_USERS[email]
        if not _verify_pw(req.password, reg["hashed_password"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password."
            )
        if not reg.get("is_active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled."
            )
        matched_user = UserProfileResponse(
            id=reg["id"],
            email=reg["email"],
            full_name=reg["full_name"],
            role=reg["role"],
            is_active=reg["is_active"],
            member_since="1446 AH",
            narrators_studied_count=0,
            bookmarks_count=0,
            notes_count=0
        )

    if matched_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password."
        )

    token = f"token_{secrets.token_hex(24)}"
    _IN_MEMORY_SESSIONS[token] = matched_user.model_dump()
    return AuthTokenResponse(access_token=token, user=matched_user)


@router.post("/firebase", response_model=AuthTokenResponse, summary="Authenticate via Firebase ID Token")
def firebase_login(
    req: FirebaseLoginRequest,
    db: Optional[Session] = Depends(get_db)
):
    """
    Verifies a Firebase Authentication ID token, synchronizes the researcher's profile
    in PostgreSQL with server-enforced RBAC role determination, and issues an authenticated session token.
    """
    claims = verify_firebase_id_token(req.id_token)
    if not claims or not (claims.get("uid") or claims.get("sub")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or revoked Firebase ID token."
        )
    user_prof = _resolve_user_from_firebase_claims(claims, db=db)
    token = f"token_{secrets.token_hex(24)}"
    _IN_MEMORY_SESSIONS[token] = user_prof.model_dump()
    return AuthTokenResponse(access_token=token, user=user_prof)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke Current Session Token")
def logout(
    authorization: Optional[str] = Header(None),
    current_user: UserProfileResponse = Depends(get_current_user)
):
    if authorization:
        token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else authorization.strip()
        _IN_MEMORY_SESSIONS.pop(token, None)
    return None


@router.get("/me", response_model=UserProfileResponse, summary="Get Current Researcher Profile")
def get_me(current_user: UserProfileResponse = Depends(get_current_user)):
    return current_user


def bootstrap_initial_admin(db: Optional[Session] = None) -> bool:
    """
    Idempotently creates or promotes the initial administrator account configured via
    INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD environment variables.
    Returns True if an admin account was created or ensured, False if env vars are unset.
    """
    email = (os.getenv("INITIAL_ADMIN_EMAIL") or "").strip().lower()
    password = (os.getenv("INITIAL_ADMIN_PASSWORD") or "").strip()
    full_name = (os.getenv("INITIAL_ADMIN_NAME") or "RawihGrading Admin").strip()

    if not email or "@" not in email or len(password) < 8:
        return False

    hashed = _hash_pw(password)

    if db is not None and User is not None and hasattr(db, "query"):
        existing = db.query(User).filter(User.email == email).first()
        if existing is not None:
            changed = False
            if existing.role != "admin":
                existing.role = "admin"
                changed = True
            if not getattr(existing, "is_active", True):
                existing.is_active = True
                changed = True
            if changed:
                db.commit()
            return True

        admin_user = User(
            id=str(uuid.uuid4()),
            email=email,
            hashed_password=hashed,
            full_name=full_name,
            role="admin",
            is_active=True,
            is_verified=True,
        )
        db.add(admin_user)
        db.commit()
        return True

    # Standalone/in-memory fallback
    existing_mem = _REGISTERED_USERS.get(email)
    if existing_mem is not None:
        existing_mem["role"] = "admin"
        existing_mem["is_active"] = True
        return True

    _REGISTERED_USERS[email] = {
        "id": str(uuid.uuid4()),
        "email": email,
        "hashed_password": hashed,
        "full_name": full_name,
        "role": "admin",
        "is_active": True,
    }
    return True

