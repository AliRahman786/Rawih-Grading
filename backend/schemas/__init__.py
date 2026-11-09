# Safe schema loader avoiding module-level hard dependency on pydantic when running in isolated test environments

def __getattr__(name):
    import backend.schemas.health as health
    import backend.schemas.error as error
    import backend.schemas.book as book
    import backend.schemas.statement as statement
    import backend.schemas.narrator as narrator
    import backend.schemas.pdf_upload as pdf_upload
    import backend.schemas.index_job as index_job
    import backend.schemas.search as search
    import backend.schemas.gemini as gemini
    import backend.schemas.user as user

    for mod in (health, error, book, statement, narrator, pdf_upload, index_job, search, gemini, user):
        if hasattr(mod, name):
            return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    "HealthResponse",
    "ErrorResponse",
    "ErrorDetail",
    "BookBase",
    "BookCreate",
    "BookRead",
    "BookDetailRead",
    "BookVolumeBase",
    "BookVolumeRead",
    "BookPageBase",
    "BookPageRead",
    "ScholarlyStatementBase",
    "ScholarlyStatementCreate",
    "ScholarlyStatementUpdate",
    "ScholarlyStatementRead",
    "CitationBase",
    "CitationCreate",
    "CitationRead",
    "CitationVerificationReport",
    "NarratorBase",
    "NarratorCreate",
    "NarratorUpdate",
    "NarratorRead",
    "NarratorDetailRead",
    "NarratorAliasBase",
    "NarratorAliasCreate",
    "NarratorAliasRead",
    "NarratorRelationshipBase",
    "NarratorRelationshipRead",
    "NarratorMatchResult",
    "DuplicateCandidate",
    "PageValidationResult",
    "PdfValidationReport",
    "PdfUploadMetadata",
    "PdfUploadResponse",
    "IndexJobBase",
    "IndexJobRead",
    "IndexJobDashboardStats",
    "IndexDashboardResponse",
    "BookReferenceItem",
    "NarratorSearchResult",
    "SearchEngineResponse",
]
