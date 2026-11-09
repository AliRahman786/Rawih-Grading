package com.example.data.api

import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass

@JsonClass(generateAdapter = true)
data class ApiUser(
  @Json(name = "id") val id: String,
  @Json(name = "email") val email: String,
  @Json(name = "full_name") val fullName: String?,
  @Json(name = "role") val role: String,
  @Json(name = "is_active") val isActive: Boolean = true,
  @Json(name = "member_since") val memberSince: String = "1445 AH",
  @Json(name = "narrators_studied_count") val narratorsStudiedCount: Int = 0,
  @Json(name = "bookmarks_count") val bookmarksCount: Int = 0,
  @Json(name = "notes_count") val notesCount: Int = 0
)

@JsonClass(generateAdapter = true)
data class AuthTokenDto(
  @Json(name = "access_token") val accessToken: String,
  @Json(name = "token_type") val tokenType: String = "bearer",
  @Json(name = "user") val user: ApiUser
)

@JsonClass(generateAdapter = true)
data class LoginRequestDto(
  @Json(name = "email") val email: String,
  @Json(name = "password") val password: String
)

@JsonClass(generateAdapter = true)
data class RegisterRequestDto(
  @Json(name = "email") val email: String,
  @Json(name = "password") val password: String,
  @Json(name = "full_name") val fullName: String?,
  @Json(name = "role") val role: String? = "researcher"
)

@JsonClass(generateAdapter = true)
data class ApiCitation(
  @Json(name = "id") val id: String?,
  @Json(name = "book_id") val bookId: String,
  @Json(name = "volume_number") val volumeNumber: Int,
  @Json(name = "printed_page_number") val printedPageNumber: Int?,
  @Json(name = "pdf_page_number") val pdfPageNumber: Int,
  @Json(name = "arabic_passage") val arabicPassage: String,
  @Json(name = "verification_status") val verificationStatus: String? = "UNVERIFIED",
  @Json(name = "pdf_page_url") val pdfPageUrl: String? = null
)

@JsonClass(generateAdapter = true)
data class ApiEvaluation(
  @Json(name = "id") val id: String,
  @Json(name = "scholar_name_arabic") val scholarNameArabic: String,
  @Json(name = "scholar_name_english") val scholarNameEnglish: String,
  @Json(name = "verdict_type") val verdictType: String,
  @Json(name = "grade_term_arabic") val gradeTermArabic: String,
  @Json(name = "grade_term_english") val gradeTermEnglish: String,
  @Json(name = "statement_arabic") val statementArabic: String,
  @Json(name = "statement_english") val statementEnglish: String?,
  @Json(name = "statement_roman_urdu") val statementRomanUrdu: String?,
  @Json(name = "citations") val citations: List<ApiCitation> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiNarrator(
  @Json(name = "id") val id: String,
  @Json(name = "canonical_name_arabic") val nameArabic: String,
  @Json(name = "canonical_name_english") val nameEnglish: String,
  @Json(name = "kunya_arabic") val kunyaArabic: String?,
  @Json(name = "kunya_english") val kunyaEnglish: String?,
  @Json(name = "tabaqah") val generation: String?,
  @Json(name = "death_year_hijri") val deathYearHijri: Int?,
  @Json(name = "biography_summary") val biography: String?,
  @Json(name = "overall_grade_arabic") val overallGradeArabic: String? = "ثقة ثبت",
  @Json(name = "overall_grade_english") val overallGradeEnglish: String? = "Thiqah Thabt",
  @Json(name = "evaluations") val evaluations: List<ApiEvaluation> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiBook(
  @Json(name = "id") val id: String,
  @Json(name = "title_arabic") val titleArabic: String,
  @Json(name = "title_english") val titleEnglish: String,
  @Json(name = "author_arabic") val authorArabic: String,
  @Json(name = "author_english") val authorEnglish: String,
  @Json(name = "death_year_hijri") val deathYearHijri: Int,
  @Json(name = "total_volumes") val totalVolumes: Int,
  @Json(name = "verified_text_pdf") val verifiedTextPdf: Boolean,
  @Json(name = "description") val description: String?
)

@JsonClass(generateAdapter = true)
data class ApiBookmark(
  @Json(name = "id") val id: String,
  @Json(name = "narrator_id") val narratorId: String,
  @Json(name = "narrator_name_arabic") val narratorNameArabic: String?,
  @Json(name = "narrator_name_english") val narratorNameEnglish: String?,
  @Json(name = "custom_notes") val customNotes: String?
)

@JsonClass(generateAdapter = true)
data class BookmarkCreateDto(
  @Json(name = "narrator_id") val narratorId: String,
  @Json(name = "custom_notes") val customNotes: String? = null
)

@JsonClass(generateAdapter = true)
data class ApiSearchHistoryItem(
  @Json(name = "id") val id: String,
  @Json(name = "query_text") val queryText: String,
  @Json(name = "query_language") val queryLanguage: String,
  @Json(name = "results_count") val resultsCount: Int
)

@JsonClass(generateAdapter = true)
data class SearchHistoryCreateDto(
  @Json(name = "query_text") val queryText: String,
  @Json(name = "query_language") val queryLanguage: String = "ar",
  @Json(name = "results_count") val resultsCount: Int = 0
)

@JsonClass(generateAdapter = true)
data class ApiSearchResponse(
  @Json(name = "query") val query: String,
  @Json(name = "total_matches") val totalMatches: Int,
  @Json(name = "page") val page: Int,
  @Json(name = "page_size") val pageSize: Int,
  @Json(name = "narrator_candidates") val narratorCandidates: List<ApiNarrator> = emptyList()
)

@JsonClass(generateAdapter = true)
data class ApiPdfPageView(
  @Json(name = "book_id") val bookId: String,
  @Json(name = "book_title_arabic") val bookTitleArabic: String,
  @Json(name = "book_title_english") val bookTitleEnglish: String,
  @Json(name = "volume_number") val volumeNumber: Int,
  @Json(name = "pdf_page_number") val pdfPageNumber: Int,
  @Json(name = "printed_page_number") val printedPageNumber: Int?,
  @Json(name = "page_text_arabic") val pageTextArabic: String,
  @Json(name = "pdf_page_url") val pdfPageUrl: String
)

@JsonClass(generateAdapter = true)
data class GeminiConnectDto(
  @Json(name = "api_key") val apiKey: String,
  @Json(name = "model_name") val modelName: String? = "gemini-2.5-flash"
)

@JsonClass(generateAdapter = true)
data class GeminiModelSelectDto(
  @Json(name = "model_name") val modelName: String
)

@JsonClass(generateAdapter = true)
data class GeminiStatusDto(
  @Json(name = "is_connected") val isConnected: Boolean,
  @Json(name = "is_verified") val isVerified: Boolean,
  @Json(name = "masked_key") val maskedKey: String?,
  @Json(name = "selected_model") val selectedModel: String,
  @Json(name = "supported_models") val supportedModels: List<String>,
  @Json(name = "total_requests") val totalRequests: Int,
  @Json(name = "total_tokens") val totalTokens: Int
)

@JsonClass(generateAdapter = true)
data class GeminiVerifyDto(
  @Json(name = "success") val success: Boolean,
  @Json(name = "status") val status: String,
  @Json(name = "message") val message: String,
  @Json(name = "model_used") val modelUsed: String? = null
)

@JsonClass(generateAdapter = true)
data class GeminiTranslateReqDto(
  @Json(name = "arabic_text") val arabicText: String,
  @Json(name = "target_language") val targetLanguage: String = "english",
  @Json(name = "context_notes") val contextNotes: String? = null
)

@JsonClass(generateAdapter = true)
data class GeminiTranslateResDto(
  @Json(name = "original_arabic") val originalArabic: String,
  @Json(name = "translated_text") val translatedText: String,
  @Json(name = "target_language") val targetLanguage: String,
  @Json(name = "model_used") val modelUsed: String,
  @Json(name = "ai_boundary_disclaimer") val disclaimer: String
)
