# Lazy imports for service modules to avoid unnecessary heavy dependencies during isolated testing
def get_narrator_service():
    from backend.services.narrator_service import NarratorService
    return NarratorService

def get_book_service():
    from backend.services.book_service import BookService
    return BookService

def get_pdf_validation_service():
    from backend.services.pdf_validator import PdfValidationService
    return PdfValidationService

def get_indexing_pipeline():
    from backend.services.indexing_pipeline import BookIndexingPipeline
    return BookIndexingPipeline

def get_arabic_normalizer():
    from backend.services.arabic_normalizer import ArabicTextNormalizer
    return ArabicTextNormalizer

def get_narrator_identity_service():
    from backend.services.narrator_identity_service import NarratorIdentityService
    return NarratorIdentityService

def get_search_engine():
    from backend.services.search_engine import NarratorSearchEngine
    return NarratorSearchEngine

def get_statement_extractor():
    from backend.services.statement_extractor import ScholarlyStatementExtractionService
    return ScholarlyStatementExtractionService

def get_citation_verifier():
    from backend.services.citation_verifier import CitationVerificationService
    return CitationVerificationService

def get_gemini_service():
    from backend.services.gemini_service import GeminiIntegrationService
    return GeminiIntegrationService

__all__ = [
    "get_narrator_service",
    "get_book_service",
    "get_pdf_validation_service",
    "get_indexing_pipeline",
    "get_arabic_normalizer",
    "get_narrator_identity_service",
    "get_search_engine",
    "get_statement_extractor",
    "get_citation_verifier",
    "get_gemini_service",
]
