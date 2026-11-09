import logging
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status

from backend.api.v1.endpoints.auth import get_current_user
from backend.schemas.gemini import (
    GeminiConnectRequest,
    GeminiModelSelectRequest,
    GeminiStatusResponse,
    GeminiVerifyResponse,
    GeminiUsageStats,
    GeminiTranslationRequest,
    GeminiTranslationResponse,
    GeminiTerminologyRequest,
    GeminiTerminologyResponse,
    GeminiPassageExplanationRequest,
    GeminiPassageExplanationResponse,
    GeminiStructuredEvidenceRequest,
    GeminiStructuredEvidenceResponse,
)
from backend.schemas.user import UserProfileResponse
from backend.services.gemini_service import GeminiIntegrationService

logger = logging.getLogger("rawihgrading.api.gemini")

router = APIRouter()


def _user_session_id(user: UserProfileResponse) -> str:
    """
    Returns a strictly isolated session identifier bound to the authenticated user's ID.
    Never falls back to a shared 'default' session.
    """
    if not user or not user.id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user session is required for Gemini BYOK operations."
        )
    return f"user_{user.id}"


@router.post("/connect", response_model=GeminiStatusResponse, summary="Connect user-provided Gemini API key")
def connect_api_key(
    request: GeminiConnectRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    """
    Connects a user's personal Google AI Studio / Gemini Developer API key.
    Strictly isolated to current_user.id and encrypted in memory.
    """
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.connect(
            api_key=request.api_key,
            model_name=request.model_name,
            session_id=session_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/verify", response_model=GeminiVerifyResponse, summary="Verify connection to Gemini API")
def verify_api_key(
    current_user: UserProfileResponse = Depends(get_current_user)
):
    """
    Tests the connected API key against Google Gemini to verify active quota and authenticity.
    Returns explicit diagnostics if the key is invalid or quota is exhausted.
    """
    session_id = _user_session_id(current_user)
    return GeminiIntegrationService.verify_connection(session_id=session_id)


@router.post("/disconnect", response_model=GeminiStatusResponse, summary="Disconnect Gemini API key")
def disconnect_api_key(
    current_user: UserProfileResponse = Depends(get_current_user)
):
    """
    Wipes the connected API key from the user's active session.
    """
    session_id = _user_session_id(current_user)
    return GeminiIntegrationService.disconnect(session_id=session_id)


@router.get("/status", response_model=GeminiStatusResponse, summary="Get BYOK connection status")
def get_connection_status(
    current_user: UserProfileResponse = Depends(get_current_user)
):
    """
    Returns current connection state, active model, and masked key for the authenticated user.
    """
    session_id = _user_session_id(current_user)
    return GeminiIntegrationService.get_status(session_id=session_id)


@router.post("/model", response_model=GeminiStatusResponse, summary="Select active Gemini model")
def select_active_model(
    request: GeminiModelSelectRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    """
    Switches the active model for subsequent AI operations (e.g. gemini-2.5-flash vs gemini-1.5-pro).
    """
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.select_model(request.model_name, session_id=session_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/usage", response_model=GeminiUsageStats, summary="Track application-level Gemini usage")
def get_usage_metrics(
    current_user: UserProfileResponse = Depends(get_current_user)
):
    """
    Provides application-level telemetry: total requests, estimated tokens, and per-feature breakdown.
    """
    session_id = _user_session_id(current_user)
    return GeminiIntegrationService.get_usage(session_id=session_id)


@router.post("/translate/english", response_model=GeminiTranslationResponse, summary="Translate Arabic passage to English")
def translate_to_english(
    request: GeminiTranslationRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.translate_to_english(
            arabic_text=request.arabic_text,
            context_notes=request.context_notes,
            session_id=session_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.post("/translate/roman-urdu", response_model=GeminiTranslationResponse, summary="Translate Arabic passage to Roman Urdu")
def translate_to_roman_urdu(
    request: GeminiTranslationRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.translate_to_roman_urdu(
            arabic_text=request.arabic_text,
            context_notes=request.context_notes,
            session_id=session_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.post("/explain/terminology", response_model=GeminiTerminologyResponse, summary="Explain Jarh wa Ta'dil terminology")
def explain_hadith_terminology(
    request: GeminiTerminologyRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.explain_terminology(
            term_arabic=request.term_arabic,
            term_english=request.term_english,
            session_id=session_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.post("/explain/passage", response_model=GeminiPassageExplanationResponse, summary="Explain retrieved scholarly passage")
def explain_scholarly_passage(
    request: GeminiPassageExplanationRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.explain_passage(
            passage_arabic=request.passage_arabic,
            scholar_name=request.scholar_name,
            book_title=request.book_title,
            volume=request.volume,
            page=request.page,
            session_id=session_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.post("/evidence/structured", response_model=GeminiStructuredEvidenceResponse, summary="Structure retrieved evidence without inventing citations")
def structure_narrator_evidence(
    request: GeminiStructuredEvidenceRequest,
    current_user: UserProfileResponse = Depends(get_current_user)
):
    try:
        session_id = _user_session_id(current_user)
        return GeminiIntegrationService.structured_evidence_presentation(
            narrator_name_arabic=request.narrator_name_arabic,
            narrator_name_english=request.narrator_name_english,
            retrieved_passages=request.retrieved_passages,
            session_id=session_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
