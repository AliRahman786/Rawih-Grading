package com.example.data.api

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class ApiUser(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "email") val email: String,
  @param:Json(name = "full_name") val fullName: String? = null,
  @param:Json(name = "role") val role: String = "researcher",
  @param:Json(name = "is_active") val isActive: Boolean = true,
  @param:Json(name = "member_since") val memberSince: String = "1445 AH",
  @param:Json(name = "narrators_studied_count") val narratorsStudiedCount: Int = 0,
  @param:Json(name = "bookmarks_count") val bookmarksCount: Int = 0,
  @param:Json(name = "notes_count") val notesCount: Int = 0
)

@JsonClass(generateAdapter = true)
data class AuthTokenDto(
  @param:Json(name = "access_token") val accessToken: String,
  @param:Json(name = "token_type") val tokenType: String = "bearer",
  @param:Json(name = "user") val user: ApiUser
)

@JsonClass(generateAdapter = true)
data class LoginRequestDto(
  @param:Json(name = "email") val email: String,
  @param:Json(name = "password") val password: String
)

@JsonClass(generateAdapter = true)
data class RegisterRequestDto(
  @param:Json(name = "email") val email: String,
  @param:Json(name = "password") val password: String,
  @param:Json(name = "full_name") val fullName: String? = null,
  @param:Json(name = "role") val role: String? = "researcher"
)

@JsonClass(generateAdapter = true)
data class FirebaseAuthRequestDto(
  @param:Json(name = "id_token") val idToken: String
)

@JsonClass(generateAdapter = true)
data class ApiHealthResponse(
  @param:Json(name = "status") val status: String,
  @param:Json(name = "service") val service: String = "RawihGrading API",
  @param:Json(name = "version") val version: String = "1.0.0",
  @param:Json(name = "environment") val environment: String = "production",
  @param:Json(name = "database") val database: String = "connected"
)

@JsonClass(generateAdapter = true)
data class ApiCitation(
  @param:Json(name = "id") val id: String? = null,
  @param:Json(name = "book_id") val bookId: String = "",
  @param:Json(name = "volume_number") val volumeNumber: Int = 1,
  @param:Json(name = "printed_page_number") val printedPageNumber: Int? = null,
  @param:Json(name = "pdf_page_number") val pdfPageNumber: Int = 1,
  @param:Json(name = "arabic_passage") val arabicPassage: String = "",
  @param:Json(name = "verification_status") val verificationStatus: String? = "UNVERIFIED",
  @param:Json(name = "pdf_page_url") val pdfPageUrl: String? = null
)

@JsonClass(generateAdapter = true)
data class ApiEvaluation(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "scholar_name_arabic") val scholarNameArabic: String,
  @param:Json(name = "scholar_name_english") val scholarNameEnglish: String,
  @param:Json(name = "verdict_type") val verdictType: String,
  @param:Json(name = "grade_term_arabic") val gradeTermArabic: String = "",
  @param:Json(name = "grade_term_english") val gradeTermEnglish: String = "",
  @param:Json(name = "attribution_type") val attributionType: String? = "DIRECT_STATEMENT",
  @param:Json(name = "verification_status") val verificationStatus: String? = "pending_review",
  @param:Json(name = "statement_arabic") val statementArabic: String,
  @param:Json(name = "statement_english") val statementEnglish: String? = null,
  @param:Json(name = "statement_roman_urdu") val statementRomanUrdu: String? = null,
  @param:Json(name = "citations") val citations: List<ApiCitation> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiNarratorAlias(
  @param:Json(name = "id") val id: String = "",
  @param:Json(name = "alias_arabic") val aliasArabic: String,
  @param:Json(name = "alias_english") val aliasEnglish: String? = null,
  @param:Json(name = "alias_type") val aliasType: String = "alternative_name"
)

@JsonClass(generateAdapter = true)
data class ApiNarrator(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "canonical_name_arabic") val nameArabic: String,
  @param:Json(name = "canonical_name_english") val nameEnglish: String,
  @param:Json(name = "kunya_arabic") val kunyaArabic: String? = null,
  @param:Json(name = "kunya_english") val kunyaEnglish: String? = null,
  @param:Json(name = "nasab_arabic") val nasabArabic: String? = null,
  @param:Json(name = "tabaqah") val generation: String? = null,
  @param:Json(name = "death_year_hijri") val deathYearHijri: Int? = null,
  @param:Json(name = "biography_summary") val biography: String? = null,
  @param:Json(name = "overall_grade_arabic") val overallGradeArabic: String? = null,
  @param:Json(name = "overall_grade_english") val overallGradeEnglish: String? = null,
  @param:Json(name = "aliases") val aliases: List<ApiNarratorAlias> = emptyList(),
  @param:Json(name = "statements") val statements: List<ApiEvaluation> = emptyList(),
  @param:Json(name = "evaluations") val evaluations: List<ApiEvaluation> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiBookVolume(
  @param:Json(name = "id") val id: String = "",
  @param:Json(name = "book_id") val bookId: String = "",
  @param:Json(name = "volume_number") val volumeNumber: Int = 1,
  @param:Json(name = "total_pages") val totalPages: Int = 0,
  @param:Json(name = "pdf_storage_path") val pdfStoragePath: String? = null,
  @param:Json(name = "gcs_bucket_name") val gcsBucketName: String? = null,
  @param:Json(name = "gcs_object_name") val gcsObjectName: String? = null,
  @param:Json(name = "original_filename") val originalFilename: String? = null,
  @param:Json(name = "content_type") val contentType: String? = "application/pdf",
  @param:Json(name = "storage_backend") val storageBackend: String? = null,
  @param:Json(name = "file_size_bytes") val fileSizeBytes: Int? = null,
  @param:Json(name = "pdf_sha256") val pdfSha256: String? = null,
  @param:Json(name = "processing_status") val processingStatus: String = "READY",
  @param:Json(name = "is_text_extractable") val isTextExtractable: Boolean = true
)

@JsonClass(generateAdapter = true)
data class ApiBook(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "title_arabic") val titleArabic: String,
  @param:Json(name = "title_english") val titleEnglish: String,
  @param:Json(name = "author_arabic") val authorArabic: String,
  @param:Json(name = "author_english") val authorEnglish: String,
  @param:Json(name = "author_death_year_hijri") val authorDeathYearHijri: Int? = null,
  @param:Json(name = "death_year_hijri") val deathYearHijri: Int? = null,
  @param:Json(name = "total_volumes") val totalVolumes: Int = 1,
  @param:Json(name = "is_verified") val isVerified: Boolean = false,
  @param:Json(name = "verified_text_pdf") val verifiedTextPdf: Boolean? = null,
  @param:Json(name = "description") val description: String? = null,
  @param:Json(name = "processing_status") val processingStatus: String? = "READY",
  @param:Json(name = "volumes") val volumes: List<ApiBookVolume> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiPdfUploadResponse(
  @param:Json(name = "book_id") val bookId: String? = null,
  @param:Json(name = "volume_id") val volumeId: String? = null,
  @param:Json(name = "job_id") val jobId: String? = null,
  @param:Json(name = "job_status") val jobStatus: String = "completed",
  @param:Json(name = "book_title_arabic") val bookTitleArabic: String = "",
  @param:Json(name = "title_arabic") val titleArabic: String = "",
  @param:Json(name = "title_english") val titleEnglish: String = "",
  @param:Json(name = "volume_number") val volumeNumber: Int = 1,
  @param:Json(name = "status") val status: String = "ACCEPTED",
  @param:Json(name = "processing_status") val processingStatus: String = "READY",
  @param:Json(name = "total_pages_inspected") val totalPagesInspected: Int = 0,
  @param:Json(name = "valid_arabic_pages_indexed") val validArabicPagesIndexed: Int = 0,
  @param:Json(name = "scanned_or_empty_pages_rejected") val scannedOrEmptyPagesRejected: Int = 0,
  @param:Json(name = "ocr_pages_processed") val ocrPagesProcessed: Int = 0,
  @param:Json(name = "pages_needing_manual_review") val pagesNeedingManualReview: Int = 0,
  @param:Json(name = "pages_saved") val pagesSaved: Int = 0,
  @param:Json(name = "statements_extracted") val statementsExtracted: Int = 0,
  @param:Json(name = "citations_verified") val citationsVerified: Int = 0,
  @param:Json(name = "sha256_hash") val sha256Hash: String = "",
  @param:Json(name = "storage_uri") val storageUri: String? = null,
  @param:Json(name = "gcs_bucket_name") val gcsBucketName: String? = null,
  @param:Json(name = "gcs_object_name") val gcsObjectName: String? = null,
  @param:Json(name = "message") val message: String = ""
)

@JsonClass(generateAdapter = true)
data class ApiEpubUploadResponse(
  @param:Json(name = "book_id") val bookId: String,
  @param:Json(name = "volume_id") val volumeId: String,
  @param:Json(name = "volume_number") val volumeNumber: Int = 1,
  @param:Json(name = "title_arabic") val titleArabic: String = "",
  @param:Json(name = "title_english") val titleEnglish: String = "",
  @param:Json(name = "author_arabic") val authorArabic: String = "",
  @param:Json(name = "author_english") val authorEnglish: String = "",
  @param:Json(name = "total_pages_indexed") val totalPagesIndexed: Int = 0,
  @param:Json(name = "chapters_indexed") val chaptersIndexed: Int = 0,
  @param:Json(name = "narrators_matched") val narratorsMatched: Int = 0,
  @param:Json(name = "statements_extracted") val statementsExtracted: Int = 0,
  @param:Json(name = "citations_recorded") val citationsRecorded: Int = 0,
  @param:Json(name = "epub_storage_uri") val epubStorageUri: String? = null,
  @param:Json(name = "epub_gcs_bucket_name") val epubGcsBucketName: String? = null,
  @param:Json(name = "epub_gcs_object_name") val epubGcsObjectName: String? = null,
  @param:Json(name = "epub_sha256") val epubSha256: String? = null,
  @param:Json(name = "epub_file_size_bytes") val epubFileSizeBytes: Long? = null,
  @param:Json(name = "epub_original_filename") val epubOriginalFilename: String? = null,
  @param:Json(name = "storage_backend") val storageBackend: String? = null,
  @param:Json(name = "status") val status: String = "INDEXED",
  @param:Json(name = "message") val message: String = ""
)

@JsonClass(generateAdapter = true)
data class ApiBookStatusResponse(
  @param:Json(name = "book_id") val bookId: String,
  @param:Json(name = "title_arabic") val titleArabic: String,
  @param:Json(name = "title_english") val titleEnglish: String,
  @param:Json(name = "is_verified") val isVerified: Boolean = false,
  @param:Json(name = "processing_status") val processingStatus: String = "READY",
  @param:Json(name = "total_volumes") val totalVolumes: Int = 1,
  @param:Json(name = "indexed_volumes_count") val indexedVolumesCount: Int = 0,
  @param:Json(name = "indexed_pages_count") val indexedPagesCount: Int = 0,
  @param:Json(name = "latest_job_id") val latestJobId: String? = null,
  @param:Json(name = "job_status") val jobStatus: String? = null,
  @param:Json(name = "retry_count") val retryCount: Int = 0,
  @param:Json(name = "ocr_pages_processed") val ocrPagesProcessed: Int = 0,
  @param:Json(name = "pages_needing_manual_review") val pagesNeedingManualReview: Int = 0,
  @param:Json(name = "error_message") val errorMessage: String? = null,
  @param:Json(name = "volumes") val volumes: List<ApiBookVolume> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiIndexJobStatus(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "book_id") val bookId: String,
  @param:Json(name = "volume_id") val volumeId: String? = null,
  @param:Json(name = "status") val status: String = "pending",
  @param:Json(name = "retry_count") val retryCount: Int = 0,
  @param:Json(name = "max_retries") val maxRetries: Int = 3,
  @param:Json(name = "total_pages_detected") val totalPagesDetected: Int = 0,
  @param:Json(name = "pages_processed") val pagesProcessed: Int = 0,
  @param:Json(name = "ocr_pages_processed") val ocrPagesProcessed: Int = 0,
  @param:Json(name = "pages_needing_manual_review") val pagesNeedingManualReview: Int = 0,
  @param:Json(name = "statements_extracted") val statementsExtracted: Int = 0,
  @param:Json(name = "overall_quality_score") val overallQualityScore: Int = 0,
  @param:Json(name = "error_log") val errorLog: String? = null,
  @param:Json(name = "processing_log") val processingLog: String? = null
)


@JsonClass(generateAdapter = true)
data class ApiBookmark(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "narrator_id") val narratorId: String,
  @param:Json(name = "narrator_name_arabic") val narratorNameArabic: String? = null,
  @param:Json(name = "narrator_name_english") val narratorNameEnglish: String? = null,
  @param:Json(name = "custom_notes") val customNotes: String? = null
)

@JsonClass(generateAdapter = true)
data class BookmarkCreateDto(
  @param:Json(name = "narrator_id") val narratorId: String,
  @param:Json(name = "custom_notes") val customNotes: String? = null
)

@JsonClass(generateAdapter = true)
data class ApiSearchHistoryItem(
  @param:Json(name = "id") val id: String,
  @param:Json(name = "query_text") val queryText: String,
  @param:Json(name = "query_language") val queryLanguage: String = "ar",
  @param:Json(name = "results_count") val resultsCount: Int = 0
)

@JsonClass(generateAdapter = true)
data class SearchHistoryCreateDto(
  @param:Json(name = "query_text") val queryText: String,
  @param:Json(name = "query_language") val queryLanguage: String = "ar",
  @param:Json(name = "results_count") val resultsCount: Int = 0
)

@JsonClass(generateAdapter = true)
data class ApiBookReferenceItem(
  @param:Json(name = "page_id") val pageId: String = "",
  @param:Json(name = "book_id") val bookId: String = "",
  @param:Json(name = "book_title_arabic") val bookTitleArabic: String = "",
  @param:Json(name = "book_title_english") val bookTitleEnglish: String = "",
  @param:Json(name = "volume_id") val volumeId: String = "",
  @param:Json(name = "volume_number") val volumeNumber: Int = 1,
  @param:Json(name = "pdf_page_number") val pdfPageNumber: Int = 1,
  @param:Json(name = "printed_page_number") val printedPageNumber: Int? = null,
  @param:Json(name = "original_arabic_passage") val originalArabicPassage: String = "",
  @param:Json(name = "highlighted_snippet") val highlightedSnippet: String = "",
  @param:Json(name = "relevance_score") val relevanceScore: Double = 1.0,
  @param:Json(name = "match_type") val matchType: String = "EXACT_PHRASE",
  @param:Json(name = "scholar_name_arabic") val scholarNameArabic: String? = null,
  @param:Json(name = "scholar_name_english") val scholarNameEnglish: String? = null,
  @param:Json(name = "verdict_type") val verdictType: String? = null,
  @param:Json(name = "grade_term_arabic") val gradeTermArabic: String? = null,
  @param:Json(name = "grade_term_english") val gradeTermEnglish: String? = null,
  @param:Json(name = "chapter_title") val chapterTitle: String? = null,
  @param:Json(name = "pdf_page_mapping_status") val pdfPageMappingStatus: String = "EXACT_MATCH",
  @param:Json(name = "pdf_page_url") val pdfPageUrl: String? = null,
  @param:Json(name = "pdf_view_available") val pdfViewAvailable: Boolean = true
)

@JsonClass(generateAdapter = true)
data class ApiNarratorSearchResult(
  @param:Json(name = "narrator") val narrator: ApiNarrator,
  @param:Json(name = "confidence_score") val confidenceScore: Double = 1.0,
  @param:Json(name = "matched_term") val matchedTerm: String = "",
  @param:Json(name = "matched_type") val matchedType: String = "EXACT_CANONICAL",
  @param:Json(name = "references_count") val referencesCount: Int = 0,
  @param:Json(name = "references") val references: List<ApiBookReferenceItem> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiSearchResponse(
  @param:Json(name = "query") val query: String,
  @param:Json(name = "total_narrators_matched") val totalNarratorsMatched: Int = 0,
  @param:Json(name = "total_references_found") val totalReferencesFound: Int = 0,
  @param:Json(name = "total_matches") val totalMatches: Int = 0,
  @param:Json(name = "page") val page: Int = 1,
  @param:Json(name = "limit") val limit: Int = 20,
  @param:Json(name = "page_size") val pageSize: Int = 20,
  @param:Json(name = "results") val results: List<ApiNarratorSearchResult> = emptyList(),
  @param:Json(name = "narrator_candidates") val narratorCandidates: List<ApiNarrator> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiPdfPageView(
  @param:Json(name = "book_id") val bookId: String,
  @param:Json(name = "book_title_arabic") val bookTitleArabic: String,
  @param:Json(name = "book_title_english") val bookTitleEnglish: String,
  @param:Json(name = "volume_number") val volumeNumber: Int,
  @param:Json(name = "pdf_page_number") val pdfPageNumber: Int,
  @param:Json(name = "printed_page_number") val printedPageNumber: Int? = null,
  @param:Json(name = "page_text_arabic") val pageTextArabic: String,
  @param:Json(name = "pdf_page_url") val pdfPageUrl: String
)

@JsonClass(generateAdapter = true)
data class GeminiConnectDto(
  @param:Json(name = "api_key") val apiKey: String,
  @param:Json(name = "model_name") val modelName: String? = "gemini-3.5-flash"
)

@JsonClass(generateAdapter = true)
data class GeminiModelSelectDto(
  @param:Json(name = "model_name") val modelName: String
)

@JsonClass(generateAdapter = true)
data class GeminiStatusDto(
  @param:Json(name = "is_connected") val isConnected: Boolean,
  @param:Json(name = "is_verified") val isVerified: Boolean,
  @param:Json(name = "masked_key") val maskedKey: String? = null,
  @param:Json(name = "selected_model") val selectedModel: String,
  @param:Json(name = "supported_models") val supportedModels: List<String> = emptyList(),
  @param:Json(name = "total_requests") val totalRequests: Int = 0,
  @param:Json(name = "total_tokens") val totalTokens: Int = 0
)

@JsonClass(generateAdapter = true)
data class GeminiVerifyDto(
  @param:Json(name = "success") val success: Boolean,
  @param:Json(name = "status") val status: String,
  @param:Json(name = "message") val message: String,
  @param:Json(name = "model_used") val modelUsed: String? = null
)

@JsonClass(generateAdapter = true)
data class GeminiTranslateReqDto(
  @param:Json(name = "arabic_text") val arabicText: String,
  @param:Json(name = "target_language") val targetLanguage: String = "english",
  @param:Json(name = "context_notes") val contextNotes: String? = null
)

@JsonClass(generateAdapter = true)
data class GeminiTranslateResDto(
  @param:Json(name = "original_arabic") val originalArabic: String,
  @param:Json(name = "translated_text") val translatedText: String,
  @param:Json(name = "target_language") val targetLanguage: String,
  @param:Json(name = "model_used") val modelUsed: String,
  @param:Json(name = "ai_boundary_disclaimer") val disclaimer: String = ""
)

@JsonClass(generateAdapter = true)
data class GeminiTerminologyReqDto(
  @param:Json(name = "term_arabic") val termArabic: String,
  @param:Json(name = "term_english") val termEnglish: String? = null
)

@JsonClass(generateAdapter = true)
data class GeminiTerminologyResDto(
  @param:Json(name = "term_arabic") val termArabic: String,
  @param:Json(name = "scholarly_level") val scholarlyLevel: String,
  @param:Json(name = "definition_english") val definitionEnglish: String,
  @param:Json(name = "definition_roman_urdu") val definitionRomanUrdu: String,
  @param:Json(name = "typical_application") val typicalApplication: String,
  @param:Json(name = "classical_sources_cited") val classicalSourcesCited: List<String> = emptyList(),
  @param:Json(name = "model_used") val modelUsed: String,
  @param:Json(name = "ai_boundary_disclaimer") val disclaimer: String = ""
)

@JsonClass(generateAdapter = true)
data class GeminiPassageExplainReqDto(
  @param:Json(name = "passage_arabic") val passageArabic: String,
  @param:Json(name = "scholar_name") val scholarName: String,
  @param:Json(name = "book_title") val bookTitle: String,
  @param:Json(name = "volume") val volume: Int? = null,
  @param:Json(name = "page") val page: Int? = null
)

@JsonClass(generateAdapter = true)
data class GeminiPassageExplainResDto(
  @param:Json(name = "verbatim_passage_arabic") val verbatimPassageArabic: String,
  @param:Json(name = "scholar_attribution") val scholarAttribution: String,
  @param:Json(name = "source_reference") val sourceReference: String,
  @param:Json(name = "historical_context") val historicalContext: String,
  @param:Json(name = "detailed_explanation") val detailedExplanation: String,
  @param:Json(name = "model_used") val modelUsed: String,
  @param:Json(name = "ai_boundary_disclaimer") val disclaimer: String = ""
)

@JsonClass(generateAdapter = true)
data class GeminiStructuredEvidenceReqDto(
  @param:Json(name = "narrator_name_arabic") val narratorNameArabic: String,
  @param:Json(name = "narrator_name_english") val narratorNameEnglish: String,
  @param:Json(name = "retrieved_passages") val retrievedPassages: List<Map<String, String>>
)

@JsonClass(generateAdapter = true)
data class GeminiStructuredEvidenceResDto(
  @param:Json(name = "narrator_name") val narratorName: String,
  @param:Json(name = "total_sources_analyzed") val totalSourcesAnalyzed: Int,
  @param:Json(name = "praise_evidence") val praiseEvidence: List<Map<String, String>> = emptyList(),
  @param:Json(name = "criticism_evidence") val criticismEvidence: List<Map<String, String>> = emptyList(),
  @param:Json(name = "neutral_evidence") val neutralEvidence: List<Map<String, String>> = emptyList(),
  @param:Json(name = "synthesis_summary") val synthesisSummary: String,
  @param:Json(name = "model_used") val modelUsed: String,
  @param:Json(name = "ai_boundary_disclaimer") val disclaimer: String = ""
)

@JsonClass(generateAdapter = true)
data class ApiCustomerVolume(
  @param:Json(name = "volume_id") val volumeId: String? = null,
  @param:Json(name = "volume_number") val volumeNumber: Int = 1,
  @param:Json(name = "volume_title") val volumeTitle: String? = null,
  @param:Json(name = "total_pages") val totalPages: Int = 0,
  @param:Json(name = "file_size_bytes") val fileSizeBytes: Long? = null,
  @param:Json(name = "file_size_formatted") val fileSizeFormatted: String? = null,
  @param:Json(name = "pdf_sha256") val pdfSha256: String? = null,
  @param:Json(name = "original_filename") val originalFilename: String? = null,
  @param:Json(name = "gcs_object_name") val gcsObjectName: String? = null,
  @param:Json(name = "pdf_url") val pdfUrl: String? = null,
  @param:Json(name = "has_pdf") val hasPdf: Boolean? = null,
  @param:Json(name = "pdf_available") val pdfAvailable: Boolean? = null,
  @param:Json(name = "processing_status") val processingStatus: String = "STORED_IN_LIBRARY"
)

@JsonClass(generateAdapter = true)
data class ApiCustomerBook(
  @param:Json(name = "book_id") val bookId: String,
  @param:Json(name = "title_arabic") val titleArabic: String,
  @param:Json(name = "title_english") val titleEnglish: String,
  @param:Json(name = "author_arabic") val authorArabic: String = "",
  @param:Json(name = "author_english") val authorEnglish: String = "",
  @param:Json(name = "death_year_hijri") val deathYearHijri: Int? = null,
  @param:Json(name = "total_volumes") val totalVolumes: Int = 1,
  @param:Json(name = "available_pdf_volumes_count") val availablePdfVolumesCount: Int? = null,
  @param:Json(name = "available_volumes") val availableVolumes: List<ApiCustomerVolume> = emptyList(),
  @param:Json(name = "volumes") val volumes: List<ApiCustomerVolume> = emptyList(),
  @param:Json(name = "has_pdf_copies") val hasPdfCopies: Boolean = true,
  @param:Json(name = "description") val description: String? = null,
  @param:Json(name = "description_english") val descriptionEnglish: String? = null
)

@JsonClass(generateAdapter = true)
data class ApiCitationResolution(
  @param:Json(name = "book_id") val bookId: String,
  @param:Json(name = "book_title_arabic") val bookTitleArabic: String,
  @param:Json(name = "volume_number") val volumeNumber: Int,
  @param:Json(name = "printed_page_number") val printedPageNumber: Int,
  @param:Json(name = "target_pdf_page_number") val targetPdfPageNumber: Int,
  @param:Json(name = "mapping_status") val mappingStatus: String,
  @param:Json(name = "pdf_available") val pdfAvailable: Boolean,
  @param:Json(name = "total_pages") val totalPages: Int,
  @param:Json(name = "advisory_message") val advisoryMessage: String,
  @param:Json(name = "view_url") val viewUrl: String? = null
)

@JsonClass(generateAdapter = true)
data class ApiIndexedBook(
  @param:Json(name = "book_title") val bookTitle: String,
  @param:Json(name = "volumes") val volumes: List<String> = emptyList(),
  @param:Json(name = "total_entries") val totalEntries: Int = 0
)

@JsonClass(generateAdapter = true)
data class ApiExtractedGrading(
  @param:Json(name = "keyword_verbatim") val keywordVerbatim: String,
  @param:Json(name = "canonical_term") val canonicalTerm: String,
  @param:Json(name = "category") val category: String,
  @param:Json(name = "start_index") val startIndex: Int,
  @param:Json(name = "end_index") val endIndex: Int
)

@JsonClass(generateAdapter = true)
data class ApiCitationSearchItem(
  @param:Json(name = "id") val id: Long,
  @param:Json(name = "narrator_id") val narratorId: Long? = null,
  @param:Json(name = "book_title") val bookTitle: String,
  @param:Json(name = "edition") val edition: String? = null,
  @param:Json(name = "volume") val volume: String,
  @param:Json(name = "page") val page: String,
  @param:Json(name = "page_number") val pageNumber: String? = null,
  @param:Json(name = "printed_page") val printedPage: String? = null,
  @param:Json(name = "epub_page") val epubPage: String? = null,
  @param:Json(name = "entry_no") val entryNo: String? = null,
  @param:Json(name = "entry_number") val entryNumber: String? = null,
  @param:Json(name = "heading_display") val headingDisplay: String,
  @param:Json(name = "header_display") val headerDisplay: String? = null,
  @param:Json(name = "body_display") val bodyDisplay: String,
  @param:Json(name = "matched_excerpt") val matchedExcerpt: String? = null,
  @param:Json(name = "matched_query_term") val matchedQueryTerm: String? = null,
  @param:Json(name = "drive_url") val driveUrl: String? = null,
  @param:Json(name = "match_score") val matchScore: Double = 0.0,
  @param:Json(name = "match_scope") val matchScope: String = "primary_biography",
  @param:Json(name = "extracted_gradings") val extractedGradings: List<ApiExtractedGrading> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiDeterministicSearchResponse(
  @param:Json(name = "query") val query: String = "",
  @param:Json(name = "normalized_query") val normalizedQuery: String = "",
  @param:Json(name = "book_title") val bookTitle: String? = null,
  @param:Json(name = "volume") val volume: String? = null,
  @param:Json(name = "total_count") val totalCount: Int = 0,
  @param:Json(name = "primary_count") val primaryCount: Int = 0,
  @param:Json(name = "mentions_count") val mentionsCount: Int = 0,
  @param:Json(name = "execution_time_ms") val executionTimeMs: Double = 0.0,
  @param:Json(name = "limit") val limit: Int = 25,
  @param:Json(name = "offset") val offset: Int = 0,
  @param:Json(name = "primary_biographies") val primaryBiographies: List<ApiCitationSearchItem> = emptyList(),
  @param:Json(name = "scholarly_mentions") val scholarlyMentions: List<ApiCitationSearchItem> = emptyList(),
  @param:Json(name = "citations") val citations: List<ApiCitationSearchItem> = emptyList()
)
