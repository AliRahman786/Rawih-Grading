from typing import Optional, List, Dict, Any

try:
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:
    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        def model_dump(self, **kwargs):
            return self.__dict__

    def Field(default=None, **kwargs):
        return default

    def ConfigDict(**kwargs):
        return {}


class GeminiConnectRequest(BaseModel):
    api_key: str = Field(..., description="User-provided Gemini API key (BYOK)")
    model_name: Optional[str] = Field(default="gemini-2.5-flash", description="Preferred Gemini model")


class GeminiModelSelectRequest(BaseModel):
    model_name: str = Field(..., description="Gemini model to set as active default")


class GeminiStatusResponse(BaseModel):
    is_connected: bool
    is_verified: bool
    masked_key: Optional[str] = None
    selected_model: str
    supported_models: List[str]
    total_requests: int
    total_tokens: int
    disclaimer: str = (
        "Google AI Studio / Gemini Developer API key is required. "
        "Notice: A personal Google AI Pro consumer subscription does not include Gemini Developer API credits."
    )


class GeminiVerifyResponse(BaseModel):
    success: bool
    status: str  # "VERIFIED", "INVALID_KEY", "QUOTA_EXHAUSTED", "ERROR"
    message: str
    model_used: Optional[str] = None
    latency_ms: Optional[int] = None


class GeminiUsageStats(BaseModel):
    total_requests: int
    successful_requests: int
    failed_requests: int
    estimated_prompt_tokens: int
    estimated_completion_tokens: int
    operations_breakdown: Dict[str, int]


class GeminiTranslationRequest(BaseModel):
    arabic_text: str = Field(..., description="Retrieved verbatim Arabic passage to translate")
    target_language: str = Field(default="english", description="'english' or 'roman_urdu'")
    context_notes: Optional[str] = None


class GeminiTranslationResponse(BaseModel):
    original_arabic: str
    translated_text: str
    target_language: str
    model_used: str
    ai_boundary_disclaimer: str = (
        "AI-Generated Translation: Based strictly on the provided Arabic scholarly passage. "
        "Does not constitute an independent Hadith verdict or theological ruling."
    )


class GeminiTerminologyRequest(BaseModel):
    term_arabic: str = Field(..., description="Arabic Hadith grading term, e.g. ثقة, صدوق, ضعيف")
    term_english: Optional[str] = None


class GeminiTerminologyResponse(BaseModel):
    term_arabic: str
    scholarly_level: str  # e.g. "Highest Ta'dil", "Intermediate", "Jarh"
    definition_english: str
    definition_roman_urdu: str
    typical_application: str
    classical_sources_cited: List[str]
    model_used: str
    ai_boundary_disclaimer: str = (
        "AI-Generated Terminology Analysis: Derived strictly from classical Ilm al-Rijal lexicons. "
        "Consult original works (e.g. Al-Dhahabi, Ibn Hajar) for primary reference."
    )


class GeminiPassageExplanationRequest(BaseModel):
    passage_arabic: str = Field(..., description="Retrieved source passage from indexed book page")
    scholar_name: str = Field(..., description="Attributed scholar name")
    book_title: str = Field(..., description="Source book title")
    volume: Optional[int] = None
    page: Optional[int] = None


class GeminiPassageExplanationResponse(BaseModel):
    verbatim_passage_arabic: str
    scholar_attribution: str
    source_reference: str
    historical_context: str
    detailed_explanation: str
    model_used: str
    ai_boundary_disclaimer: str = (
        "AI-Generated Passage Context: Explains the supplied passage only. "
        "Gemini does not infer missing grades or invent citations."
    )


class GeminiStructuredEvidenceRequest(BaseModel):
    narrator_name_arabic: str
    narrator_name_english: str
    retrieved_passages: List[Dict[str, Any]] = Field(
        ...,
        description="List of verified retrieved evaluation passages from indexed books"
    )


class GeminiStructuredEvidenceResponse(BaseModel):
    narrator_name: str
    total_sources_analyzed: int
    praise_evidence: List[Dict[str, str]]
    criticism_evidence: List[Dict[str, str]]
    neutral_evidence: List[Dict[str, str]]
    synthesis_summary: str
    model_used: str
    ai_boundary_disclaimer: str = (
        "Critical Research Rule: AI-generated synthesis based solely on supplied retrieved citations. "
        "Gemini cannot invent narrator gradings or citations."
    )
