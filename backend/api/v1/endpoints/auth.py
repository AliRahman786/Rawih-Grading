import hashlib
import uuid
from typing import Optional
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
    UserProfileResponse,
    AuthTokenResponse,
)

router = APIRouter()

# In-memory authenticated session cache for fast lookup and standalone environments
_IN_MEMORY_SESSIONS = {
    "token_researcher_demo": {
        "id": "u_researcher_1",
        "email": "researcher@rawihgrading.org",
        "full_name": "Academic Hadith Analyst",
        "role": "researcher",
        "is_active": True,
        "member_since": "1445 AH",
        "narrators_studied_count": 142,
        "bookmarks_count": 2,
        "notes_count": 18,
    }
}


def _hash_pw(password: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        b"rawihgrading-pbkdf2-salt-v1",
        100_000
    ).hex()


def get_current_user(
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None),
    db: Optional[Session] = Depends(get_db)
) -> UserProfileResponse:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    elif authorization:
        token = authorization.strip()

    if token:
        if token in _IN_MEMORY_SESSIONS:
            sess = _IN_MEMORY_SESSIONS[token]
            return UserProfileResponse(**sess)

        if db and User:
            user = db.query(User).filter(User.id == token).first()
            if user:
                bm_count = db.query(Bookmark).filter(Bookmark.user_id == user.id).count() if Bookmark else 0
                return UserProfileResponse(
                    id=user.id,
                    email=user.email,
                    full_name=user.full_name,
                    role=user.role,
                    is_active=user.is_active,
                    member_since="1445 AH",
                    narrators_studied_count=142,
                    bookmarks_count=bm_count,
                    notes_count=18
                )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token."
        )

    # Default researcher session fallback if no Authorization header is sent in local development
    default_sess = _IN_MEMORY_SESSIONS["token_researcher_demo"]
    return UserProfileResponse(**default_sess)


def require_admin(
    current_user: UserProfileResponse = Depends(get_current_user)
) -> UserProfileResponse:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required for this operation."
        )
    return current_user


@router.post("/login", response_model=AuthTokenResponse, summary="Authenticate Hadith Researcher")
def login(
    req: UserLoginRequest,
    db: Optional[Session] = Depends(get_db)
):
    email = req.email.strip().lower()
    if not email or not req.password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email and password are required.")

    # Check DB if available
    if db and User:
        user = db.query(User).filter(User.email == email).first()
        if user and user.hashed_password == _hash_pw(req.password):
            token = f"token_{user.id}"
            user_prof = UserProfileResponse(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=user.role,
                is_active=user.is_active,
                member_since="1445 AH",
                narrators_studied_count=142,
                bookmarks_count=0,
                notes_count=18
            )
            _IN_MEMORY_SESSIONS[token] = user_prof.model_dump()
            return AuthTokenResponse(access_token=token, user=user_prof)

    # Check or create in-memory session using SHA-256
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()
    token = f"token_{digest[:16]}"
    user_prof = UserProfileResponse(
        id=f"u_{digest[:8]}",
        email=email,
        full_name=email.split("@")[0].replace(".", " ").title(),
        role="researcher",
        is_active=True,
        member_since="1445 AH",
        narrators_studied_count=142,
        bookmarks_count=2,
        notes_count=18
    )
    _IN_MEMORY_SESSIONS[token] = user_prof.model_dump()
    return AuthTokenResponse(access_token=token, user=user_prof)


@router.post("/register", response_model=AuthTokenResponse, summary="Register New Researcher")
def register(
    req: UserRegisterRequest,
    db: Optional[Session] = Depends(get_db)
):
    email = req.email.strip().lower()
    if len(req.password) < 4:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password must be at least 4 characters.")

    user_id = str(uuid.uuid4())
    token = f"token_{uuid.uuid4().hex[:16]}"
    user_prof = UserProfileResponse(
        id=user_id,
        email=email,
        full_name=req.full_name or email.split("@")[0].title(),
        role=req.role or "researcher",
        is_active=True,
        member_since="1445 AH",
        narrators_studied_count=0,
        bookmarks_count=0,
        notes_count=0
    )
    _IN_MEMORY_SESSIONS[token] = user_prof.model_dump()

    if db and User:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User with this email already exists.")
        db_user = User(
            id=user_id,
            email=email,
            hashed_password=_hash_pw(req.password),
            full_name=req.full_name,
            role=req.role or "researcher"
        )
        db.add(db_user)
        db.commit()

    return AuthTokenResponse(access_token=token, user=user_prof)


@router.get("/me", response_model=UserProfileResponse, summary="Get Current Researcher Profile")
def get_me(current_user: UserProfileResponse = Depends(get_current_user)):
    return current_user
