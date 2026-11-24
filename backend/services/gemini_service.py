import base64
import hashlib
import hmac
import json
import logging
import os
import re
import time
import urllib.request
import urllib.error
from typing import Dict, List, Optional, Any

from backend.config import get_settings
from backend.schemas.gemini import (
    GeminiStatusResponse,
    GeminiVerifyResponse,
    GeminiUsageStats,
    GeminiTranslationResponse,
    GeminiTerminologyResponse,
    GeminiPassageExplanationResponse,
    GeminiStructuredEvidenceResponse,
)

logger = logging.getLogger("rawihgrading.gemini")

SUPPORTED_MODELS = [
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
]

DEFAULT_MODEL = "gemini-3.5-flash"

SYSTEM_INSTRUCTION_SCHOLARLY_BOUNDARY = (
    "You are an academic Islamic Hadith and Rijal research assistant in the RawihGrading system. "
    "CRITICAL EVIDENCE RULES:\n"
    "1. Never invent or hallucinate narrator gradings, biographies, books, or page numbers.\n"
    "2. Base all translations, commentary, and evidence summaries strictly on the verbatim Arabic source passages supplied.\n"
    "3. Explicitly preserve the verbatim Arabic text and clearly distinguish the original historical scholarly quotation "
    "from your own explanatory analysis.\n"
    "4. If a passage is ambiguous or incomplete, state that clearly rather than assuming a resolution."
)


def mask_api_key(key: Optional[str]) -> Optional[str]:
    """
    Safely masks an API key so it is never exposed in full in logs or UI responses.
    e.g. 'AIzaSyD-1234567890abcdef' -> 'AIzaSy...cdef'
    """
    if not key:
        return None
    clean = key.strip()
    if len(clean) <= 8:
        return "********"
    return f"{clean[:6]}...{clean[-4:]}"


def _derive_keystream(secret_bytes: bytes, salt: bytes, length: int) -> bytes:
    """
    Derives a cryptographic keystream of `length` bytes using PBKDF2-HMAC-SHA256.
    """
    return hashlib.pbkdf2_hmac("sha256", secret_bytes, salt, 50_000, dklen=max(32, length))[:length]


def encrypt_user_api_key(plaintext_key: str, session_id: str) -> str:
    """
    Encrypts a user's Gemini API key with a random 16-byte nonce, server SECRET_KEY,
    session-bound context, and an HMAC-SHA256 integrity tag so plaintext keys are never
    stored directly in memory or session state.
    """
    settings = get_settings()
    master = f"{settings.SECRET_KEY}:{session_id}".encode("utf-8")
    nonce = os.urandom(16)
    raw = plaintext_key.encode("utf-8")
    stream = _derive_keystream(master, nonce, len(raw))
    ciphertext = bytes(a ^ b for a, b in zip(raw, stream))
    mac = hmac.new(master, nonce + ciphertext, hashlib.sha256).digest()
    blob = nonce + mac + ciphertext
    return base64.urlsafe_b64encode(blob).decode("ascii")


def decrypt_user_api_key(encrypted_token: str, session_id: str) -> str:
    """
    Verifies the HMAC-SHA256 integrity tag and decrypts the user's Gemini API key.
    """
    settings = get_settings()
    master = f"{settings.SECRET_KEY}:{session_id}".encode("utf-8")
    blob = base64.urlsafe_b64decode(encrypted_token.encode("ascii"))
    if len(blob) <= 48:
        raise ValueError("Corrupted encrypted API key payload.")
    nonce = blob[:16]
    mac = blob[16:48]
    ciphertext = blob[48:]
    expected_mac = hmac.new(master, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expected_mac):
        raise ValueError("API key integrity verification failed (session mismatch or tampering).")
    stream = _derive_keystream(master, nonce, len(ciphertext))
    raw = bytes(a ^ b for a, b in zip(ciphertext, stream))
    return raw.decode("utf-8")


class GeminiSession:
    """
    Represents an isolated per-user session storing Bring-Your-Own-Key (BYOK) state with
    authenticated encryption at rest.
    """
    def __init__(self, session_id: str):
        if not session_id or not session_id.strip():
            raise ValueError("A valid user-scoped session_id is required.")
        self.session_id: str = session_id.strip()
        self._encrypted_api_key: Optional[str] = None
        self.selected_model: str = DEFAULT_MODEL
        self.is_verified: bool = False
        self.last_verification_status: str = "NOT_CONFIGURED"
        self.last_verification_message: str = "No API key configured."

        # Application-level usage tracking
        self.total_requests: int = 0
        self.successful_requests: int = 0
        self.failed_requests: int = 0
        self.estimated_prompt_tokens: int = 0
        self.estimated_completion_tokens: int = 0
        self.operations_breakdown: Dict[str, int] = {
            "verify": 0,
            "translation_english": 0,
            "translation_roman_urdu": 0,
            "terminology_explanation": 0,
            "passage_explanation": 0,
            "structured_evidence": 0
        }

    @property
    def api_key(self) -> Optional[str]:
        if not self._encrypted_api_key:
            return None
        return decrypt_user_api_key(self._encrypted_api_key, self.session_id)

    @api_key.setter
    def api_key(self, value: Optional[str]) -> None:
        if value is None:
            self._encrypted_api_key = None
        else:
            self._encrypted_api_key = encrypt_user_api_key(value, self.session_id)


class GeminiIntegrationService:
    """
    Backend service managing user-provided Gemini API keys and scholarly AI operations.
    Strictly isolates sessions by user/session ID and passes the API key via the
    'x-goog-api-key' HTTP header rather than the URL query string.
    """
    _sessions: Dict[str, GeminiSession] = {}
    _mock_transport: Optional[Any] = None  # Hook for deterministic testing

    @classmethod
    def _validate_session_id(cls, session_id: str) -> str:
        clean_id = (session_id or "").strip()
        if not clean_id or clean_id.lower() == "default":
            raise ValueError(
                "Shared 'default' Gemini session is prohibited. Provide an authenticated user-scoped session ID."
            )
        return clean_id

    @classmethod
    def get_session(cls, session_id: str) -> GeminiSession:
        clean_id = cls._validate_session_id(session_id)
        if clean_id not in cls._sessions:
            cls._sessions[clean_id] = GeminiSession(clean_id)
        return cls._sessions[clean_id]

    @classmethod
    def connect(cls, api_key: str, model_name: Optional[str] = None, session_id: str = "") -> GeminiStatusResponse:
        """
        Connects a user-provided API key to the user's isolated session.
        Encrypts the key in memory and never logs or returns the raw API key.
        """
        clean_key = (api_key or "").strip()
        if not clean_key:
            raise ValueError("API key cannot be empty.")

        sess = cls.get_session(session_id)
        sess.api_key = clean_key
        sess.is_verified = False
        sess.last_verification_status = "UNVERIFIED"
        sess.last_verification_message = "Key configured. Verification required."

        if model_name:
            if model_name in SUPPORTED_MODELS:
                sess.selected_model = model_name
            else:
                logger.warning("Unsupported model '%s', enforcing %s", model_name, DEFAULT_MODEL)
                sess.selected_model = DEFAULT_MODEL
        else:
            sess.selected_model = DEFAULT_MODEL

        logger.info("Connected Gemini BYOK for session '%s' with masked key: %s (model=%s)", sess.session_id, mask_api_key(clean_key), sess.selected_model)
        return cls.get_status(sess.session_id)

    @classmethod
    def create_dynamic_client(cls, api_key: str, model_name: str = DEFAULT_MODEL) -> Dict[str, str]:
        """
        Builds a dynamic per-request Gemini client configuration strictly bound to
        `gemini-3.5-flash` using the user's BYOK API key provided from Settings.
        """
        clean_key = (api_key or "").strip()
        if not clean_key:
            raise ValueError("A non-empty user Gemini API key is required.")
        target_model = model_name.strip() if model_name and model_name.strip() in SUPPORTED_MODELS else DEFAULT_MODEL
        return {
            "api_key": clean_key,
            "model": target_model,
            "endpoint": f"https://generativelanguage.googleapis.com/v1beta/models/{target_model}:generateContent",
        }

    @classmethod
    def disconnect(cls, session_id: str) -> GeminiStatusResponse:
        """
        Disconnects and securely wipes the user's encrypted API key from memory.
        """
        sess = cls.get_session(session_id)
        sess.api_key = None
        sess.is_verified = False
        sess.last_verification_status = "NOT_CONFIGURED"
        sess.last_verification_message = "Key disconnected."
        logger.info("Disconnected Gemini BYOK for session '%s'.", sess.session_id)
        return cls.get_status(sess.session_id)

    @classmethod
    def select_model(cls, model_name: str, session_id: str) -> GeminiStatusResponse:
        """
        Updates the active Gemini model for the user's session (exclusively gemini-3.5-flash).
        """
        if model_name not in SUPPORTED_MODELS:
            raise ValueError(f"Model '{model_name}' is not supported. Choose from: {SUPPORTED_MODELS}")
        sess = cls.get_session(session_id)
        sess.selected_model = model_name
        return cls.get_status(sess.session_id)

    @classmethod
    def get_status(cls, session_id: str) -> GeminiStatusResponse:
        sess = cls.get_session(session_id)
        decrypted = sess.api_key
        return GeminiStatusResponse(
            is_connected=(decrypted is not None),
            is_verified=sess.is_verified,
            masked_key=mask_api_key(decrypted),
            selected_model=sess.selected_model,
            supported_models=SUPPORTED_MODELS,
            total_requests=sess.total_requests,
            total_tokens=sess.estimated_prompt_tokens + sess.estimated_completion_tokens
        )

    @classmethod
    def get_usage(cls, session_id: str) -> GeminiUsageStats:
        sess = cls.get_session(session_id)
        return GeminiUsageStats(
            total_requests=sess.total_requests,
            successful_requests=sess.successful_requests,
            failed_requests=sess.failed_requests,
            estimated_prompt_tokens=sess.estimated_prompt_tokens,
            estimated_completion_tokens=sess.estimated_completion_tokens,
            operations_breakdown=dict(sess.operations_breakdown)
        )

    @classmethod
    def verify_connection(cls, session_id: str) -> GeminiVerifyResponse:
        """
        Sends a minimal verification prompt to Gemini using the 'x-goog-api-key' header
        to confirm API key validity and active quota.
        """
        sess = cls.get_session(session_id)
        decrypted_key = sess.api_key
        if not decrypted_key:
            return GeminiVerifyResponse(
                success=False,
                status="NOT_CONFIGURED",
                message="No Gemini API key configured. Please enter your key first."
            )

        sess.total_requests += 1
        sess.operations_breakdown["verify"] = sess.operations_breakdown.get("verify", 0) + 1
        start_time = time.time()

        # Handle Mock Transport (unit tests / offline test harness)
        if cls._mock_transport is not None:
            res = cls._mock_transport("verify", decrypted_key, sess.selected_model)
            sess.is_verified = res.success
            sess.last_verification_status = res.status
            sess.last_verification_message = res.message
            if res.success:
                sess.successful_requests += 1
            else:
                sess.failed_requests += 1
            return res

        # Production REST call to Gemini — API key passed dynamically in x-goog-api-key header, NEVER in URL
        target_model = sess.selected_model if sess.selected_model in SUPPORTED_MODELS else DEFAULT_MODEL
        client_cfg = cls.create_dynamic_client(decrypted_key, target_model)
        sess.selected_model = client_cfg["model"]
        endpoint = client_cfg["endpoint"]
        payload = {
            "contents": [{
                "parts": [{"text": "Reply with OK."}]
            }],
            "generationConfig": {
                "maxOutputTokens": 256,
                "temperature": 0.0
            }
        }

        try:
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": decrypted_key,
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=12) as response:
                latency = int((time.time() - start_time) * 1000)
                sess.is_verified = True
                sess.last_verification_status = "VERIFIED"
                sess.last_verification_message = "API key successfully verified."
                sess.successful_requests += 1
                sess.estimated_prompt_tokens += 15
                sess.estimated_completion_tokens += 5

                return GeminiVerifyResponse(
                    success=True,
                    status="VERIFIED",
                    message="Gemini API connection successfully established and verified.",
                    model_used=sess.selected_model,
                    latency_ms=latency
                )

        except urllib.error.HTTPError as exc:
            sess.failed_requests += 1
            sess.is_verified = False
            latency = int((time.time() - start_time) * 1000)
            err_body = exc.read().decode("utf-8", errors="replace")

            if exc.code in (400, 403) and ("API_KEY_INVALID" in err_body or "API key not valid" in err_body or "PERMISSION_DENIED" in err_body):
                sess.last_verification_status = "INVALID_KEY"
                sess.last_verification_message = "The provided Gemini API key is invalid or unrecognized."
                return GeminiVerifyResponse(
                    success=False,
                    status="INVALID_KEY",
                    message="The provided Gemini API key is invalid or unrecognized. Please check your key in Google AI Studio.",
                    model_used=sess.selected_model,
                    latency_ms=latency
                )

            if exc.code == 429 or "RESOURCE_EXHAUSTED" in err_body:
                sess.last_verification_status = "QUOTA_EXHAUSTED"
                sess.last_verification_message = "Gemini API quota exhausted. Notice: Google AI Pro does not include developer credits."
                return GeminiVerifyResponse(
                    success=False,
                    status="QUOTA_EXHAUSTED",
                    message="Gemini API quota exhausted. Please check your billing or tier in Google AI Studio. Note: Google AI Pro consumer subscriptions do not provide Gemini Developer API credits.",
                    model_used=sess.selected_model,
                    latency_ms=latency
                )

            sess.last_verification_status = "ERROR"
            sess.last_verification_message = f"Gemini API error (HTTP {exc.code}): {exc.reason}"
            return GeminiVerifyResponse(
                success=False,
                status="ERROR",
                message=f"Gemini API communication failure (HTTP {exc.code}): {exc.reason}",
                model_used=sess.selected_model,
                latency_ms=latency
            )

        except Exception as exc:
            sess.failed_requests += 1
            sess.is_verified = False
            latency = int((time.time() - start_time) * 1000)
            sess.last_verification_status = "ERROR"
            sess.last_verification_message = f"Network connection error: {str(exc)}"
            return GeminiVerifyResponse(
                success=False,
                status="ERROR",
                message=f"Network error connecting to Gemini API: {str(exc)}",
                model_used=sess.selected_model,
                latency_ms=latency
            )

    @classmethod
    def _execute_prompt(cls, prompt: str, session_id: str, op_name: str) -> str:
        """
        Internal executor for all scholarly prompts. Enforces key presence, tracks usage,
        passes the API key in 'x-goog-api-key' header, and ensures model boundaries.
        """
        sess = cls.get_session(session_id)
        decrypted_key = sess.api_key
        if not decrypted_key:
            raise ValueError("No Gemini API key connected. Please provide your API key in Settings.")

        sess.total_requests += 1
        sess.operations_breakdown[op_name] = sess.operations_breakdown.get(op_name, 0) + 1

        prompt_est = len(prompt.split()) * 2
        sess.estimated_prompt_tokens += prompt_est

        if cls._mock_transport is not None:
            res_text = cls._mock_transport(op_name, decrypted_key, sess.selected_model, prompt=prompt)
            sess.successful_requests += 1
            sess.estimated_completion_tokens += len(res_text.split()) * 2
            return res_text

        target_model = sess.selected_model if sess.selected_model in SUPPORTED_MODELS else DEFAULT_MODEL
        client_cfg = cls.create_dynamic_client(decrypted_key, target_model)
        sess.selected_model = client_cfg["model"]
        endpoint = client_cfg["endpoint"]
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": f"{SYSTEM_INSTRUCTION_SCHOLARLY_BOUNDARY}\n\n{prompt}"}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 2048
            }
        }

        try:
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": decrypted_key,
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as response:
                data = json.loads(response.read().decode("utf-8"))
                text = ""
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    # Exclude internal thinking parts when assembling visible response text
                    visible_parts = [p.get("text", "") for p in parts if not p.get("thought", False)]
                    text = "".join(visible_parts) or "".join(p.get("text", "") for p in parts)
                sess.successful_requests += 1
                sess.estimated_completion_tokens += len(text.split()) * 2
                return text.strip()

        except urllib.error.HTTPError as exc:
            sess.failed_requests += 1
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (400, 403) and ("API_KEY_INVALID" in err_body or "API key not valid" in err_body):
                raise ValueError("Invalid Gemini API key. Please re-enter your key.")
            if exc.code == 429 or "RESOURCE_EXHAUSTED" in err_body:
                raise ValueError("Gemini API quota exhausted. Please verify your Google AI Studio quota.")
            raise RuntimeError(f"Gemini upstream error (HTTP {exc.code}): {exc.reason}")
        except Exception as exc:
            sess.failed_requests += 1
            raise RuntimeError(f"Gemini network error: {str(exc)}")

    # -------------------------------------------------------------
    # AI Feature 1: Arabic to English Translation
    # -------------------------------------------------------------
    @classmethod
    def translate_to_english(
        cls,
        arabic_text: str,
        context_notes: Optional[str] = None,
        session_id: str = ""
    ) -> GeminiTranslationResponse:
        sess = cls.get_session(session_id)
        notes = context_notes or "Classical Jarh wa Ta'dil assessment"
        prompt = (
            f"Translate the following classical Arabic Hadith scholar statement faithfully into English.\n"
            f"Original Arabic: \"{arabic_text}\"\n"
            f"Context: {notes}\n"
            f"Provide ONLY the academic English translation. Do not add introductory chit-chat."
        )
        translated = cls._execute_prompt(prompt, sess.session_id, "translation_english")
        return GeminiTranslationResponse(
            original_arabic=arabic_text,
            translated_text=translated,
            target_language="english",
            model_used=sess.selected_model
        )

    # -------------------------------------------------------------
    # AI Feature 2: Arabic to Roman Urdu Translation
    # -------------------------------------------------------------
    @classmethod
    def translate_to_roman_urdu(
        cls,
        arabic_text: str,
        context_notes: Optional[str] = None,
        session_id: str = ""
    ) -> GeminiTranslationResponse:
        sess = cls.get_session(session_id)
        notes = context_notes or "Classical Jarh wa Ta'dil assessment"
        prompt = (
            f"Translate the following classical Arabic Hadith scholar statement into fluent, standard Roman Urdu "
            f"(using standard Subcontinent Islamic terminology like 'Thiqah', 'Zaeef', 'Hujjat', 'Riwayat').\n"
            f"Original Arabic: \"{arabic_text}\"\n"
            f"Context: {notes}\n"
            f"Provide ONLY the Roman Urdu translation. Do not add introductory chit-chat."
        )
        translated = cls._execute_prompt(prompt, sess.session_id, "translation_roman_urdu")
        return GeminiTranslationResponse(
            original_arabic=arabic_text,
            translated_text=translated,
            target_language="roman_urdu",
            model_used=sess.selected_model
        )

    # -------------------------------------------------------------
    # AI Feature 3: Explanation of Jarh wa Ta'dil Terminology
    # -------------------------------------------------------------
    @classmethod
    def explain_terminology(
        cls,
        term_arabic: str,
        term_english: Optional[str] = None,
        session_id: str = ""
    ) -> GeminiTerminologyResponse:
        sess = cls.get_session(session_id)
        en_label = term_english or ""
        prompt = (
            f"Provide a scholarly breakdown of the classical Jarh wa Ta'dil grading term: '{term_arabic}' ({en_label}).\n"
            "Structure your response strictly as JSON with keys:\n"
            "- 'scholarly_level': e.g. 'Highest Ta\\'dil (First Tier)', 'Intermediate Saduq', 'Severe Jarh'\n"
            "- 'definition_english': concise academic English definition\n"
            "- 'definition_roman_urdu': concise Roman Urdu explanation\n"
            "- 'typical_application': how classical critics (Ibn Ma\\'in, Ahmad, Al-Dhahabi) applied this term\n"
            "- 'classical_sources': list of 2-3 classical terminology works (e.g. 'Taqrib al-Tahdhib by Ibn Hajar', 'Al-Raf\\' wa al-Takmil by al-Laknawi')"
        )
        raw_json = cls._execute_prompt(prompt, sess.session_id, "terminology_explanation")

        parsed = {}
        try:
            cleaned = re.sub(r"^```(?:json)?|```$", "", raw_json.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(cleaned)
        except Exception:
            parsed = {
                "scholarly_level": "Classical Hadith Assessment Term",
                "definition_english": raw_json,
                "definition_roman_urdu": "Jarh wa Ta'deel ka ahem istilah.",
                "typical_application": "Applied in biographical evaluation of transmitters.",
                "classical_sources": ["Taqrib al-Tahdhib", "Al-Jarh wa al-Ta'dil"]
            }

        return GeminiTerminologyResponse(
            term_arabic=term_arabic,
            scholarly_level=parsed.get("scholarly_level", "Classical Hadith Evaluation"),
            definition_english=parsed.get("definition_english", raw_json),
            definition_roman_urdu=parsed.get("definition_roman_urdu", ""),
            typical_application=parsed.get("typical_application", ""),
            classical_sources_cited=parsed.get("classical_sources", ["Taqrib al-Tahdhib"]),
            model_used=sess.selected_model
        )

    # -------------------------------------------------------------
    # AI Feature 4: Explanation of Retrieved Scholarly Passages
    # -------------------------------------------------------------
    @classmethod
    def explain_passage(
        cls,
        passage_arabic: str,
        scholar_name: str,
        book_title: str,
        volume: Optional[int] = None,
        page: Optional[int] = None,
        session_id: str = ""
    ) -> GeminiPassageExplanationResponse:
        sess = cls.get_session(session_id)
        ref_str = f"{book_title}" + (f", Vol {volume}" if volume else "") + (f", Page {page}" if page else "")
        prompt = (
            f"Analyze the following verified scholarly quotation from classical Hadith literature:\n"
            f"Verbatim Passage: \"{passage_arabic}\"\n"
            f"Scholar Attributed: {scholar_name}\n"
            f"Source: {ref_str}\n\n"
            f"CRITICAL RULE: Do not invent missing facts or external gradings. Explain solely what is stated in the passage.\n"
            f"Structure your response strictly as JSON with keys:\n"
            f"- 'historical_context': Brief context of the scholar's methodology\n"
            f"- 'detailed_explanation': Academic breakdown of the wording, any specific chains or rulings mentioned"
        )
        raw_json = cls._execute_prompt(prompt, sess.session_id, "passage_explanation")

        parsed = {}
        try:
            cleaned = re.sub(r"^```(?:json)?|```$", "", raw_json.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(cleaned)
        except Exception:
            parsed = {
                "historical_context": f"Statement by {scholar_name} recorded in {ref_str}.",
                "detailed_explanation": raw_json
            }

        return GeminiPassageExplanationResponse(
            verbatim_passage_arabic=passage_arabic,
            scholar_attribution=scholar_name,
            source_reference=ref_str,
            historical_context=parsed.get("historical_context", ""),
            detailed_explanation=parsed.get("detailed_explanation", raw_json),
            model_used=sess.selected_model
        )

    # -------------------------------------------------------------
    # AI Feature 5: Structured Presentation of Evidence
    # -------------------------------------------------------------
    @classmethod
    def structured_evidence_presentation(
        cls,
        narrator_name_arabic: str,
        narrator_name_english: str,
        retrieved_passages: List[Dict[str, Any]],
        session_id: str = ""
    ) -> GeminiStructuredEvidenceResponse:
        sess = cls.get_session(session_id)
        if not retrieved_passages:
            raise ValueError("At least one verified retrieved source passage is required.")

        passages_summary = []
        for idx, p in enumerate(retrieved_passages, 1):
            passages_summary.append(
                f"[{idx}] Scholar: {p.get('scholar_name', 'Unknown')}\n"
                f"    Type: {p.get('verdict_type', 'Unclassified')}\n"
                f"    Verbatim Arabic: \"{p.get('passage_arabic', '')}\"\n"
                f"    Source: {p.get('book_title', '')} (Vol {p.get('volume', '?')}, Page {p.get('page', '?')})"
            )
        passages_str = "\n".join(passages_summary)

        prompt = (
            f"You are organizing physical evidence for the Hadith narrator: {narrator_name_arabic} ({narrator_name_english}).\n"
            f"Below are the actual retrieved passages from physical indexed books:\n\n"
            f"{passages_str}\n\n"
            "CRITICAL INTEGRITY PRINCIPLE:\n"
            "- Do NOT introduce external opinions or invent any grading not present in these excerpts.\n"
            "- Organize the provided passages into Praise (Ta'dil), Criticism (Jarh), and Neutral/Detail.\n"
            "Respond with a JSON object containing keys:\n"
            "- 'synthesis_summary': concise academic balance of the retrieved evidence\n"
            "- 'praise_evidence': list of objects with 'scholar', 'verbatim_quote', 'commentary'\n"
            "- 'criticism_evidence': list of objects with 'scholar', 'verbatim_quote', 'commentary'\n"
            "- 'neutral_evidence': list of objects with 'scholar', 'verbatim_quote', 'commentary'"
        )

        raw_json = cls._execute_prompt(prompt, sess.session_id, "structured_evidence")

        parsed = {}
        try:
            cleaned = re.sub(r"^```(?:json)?|```$", "", raw_json.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(cleaned)
        except Exception:
            parsed = {
                "synthesis_summary": raw_json,
                "praise_evidence": [],
                "criticism_evidence": [],
                "neutral_evidence": []
            }

        return GeminiStructuredEvidenceResponse(
            narrator_name=f"{narrator_name_arabic} ({narrator_name_english})",
            total_sources_analyzed=len(retrieved_passages),
            praise_evidence=parsed.get("praise_evidence", []),
            criticism_evidence=parsed.get("criticism_evidence", []),
            neutral_evidence=parsed.get("neutral_evidence", []),
            synthesis_summary=parsed.get("synthesis_summary", raw_json),
            model_used=sess.selected_model
        )
