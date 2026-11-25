package com.example.model

enum class ThemeMode {
  SYSTEM,
  LIGHT,
  DARK
}

enum class Language(val code: String, val displayName: String, val isRtl: Boolean) {
  ENGLISH("en", "English", false),
  ARABIC("ar", "العربية", true),
  ROMAN_URDU("ur_roman", "Roman Urdu", false)
}

enum class NavDestination(val route: String) {
  HOME("home"),
  SEARCH("search"),
  AI_CHAT("ai_chat"),
  LIBRARY("library"),
  BOOKMARKS("bookmarks"),
  HISTORY("history"),
  SETTINGS("settings"),
  PROFILE("profile"),
  METHODOLOGY("methodology")
}

enum class EvaluationType {
  PRAISE,       // Ta'dil (تعديل)
  CRITICISM,    // Jarh (جرح)
  NEUTRAL       // Tawqif / Bayan (توقف وبيان)
}

enum class SourceVerificationStatus {
  VERIFIED_SOURCE,
  UNVERIFIED_SOURCE,
  NEEDS_REVIEW
}

data class Evaluation(
  val id: String,
  val scholarNameArabic: String,
  val scholarNameEnglish: String,
  val type: EvaluationType,
  val statementArabic: String,
  val statementEnglish: String,
  val statementRomanUrdu: String,
  val bookTitleArabic: String,
  val bookTitleEnglish: String,
  val volume: Int,
  val page: Int,
  val verificationStatus: SourceVerificationStatus = SourceVerificationStatus.VERIFIED_SOURCE,
  val bookId: String = "",
  val chapterTitle: String = "",
  val printedPageNumber: Int? = null,
  val pdfPageMappingStatus: String = "EXACT_MATCH", // EXACT_MATCH, UNCERTAIN_MAPPING, NO_PDF_AVAILABLE
  val pdfViewAvailable: Boolean = true
)

data class CustomerLibraryBookVolume(
  val volumeId: String,
  val volumeNumber: Int,
  val volumeTitle: String,
  val totalPages: Int,
  val fileSizeFormatted: String,
  val pdfAvailable: Boolean,
  val processingStatus: String,
  val fileSizeBytes: Long? = null,
  val pdfUrl: String? = null,
  val originalFilename: String? = null,
  val pdfSha256: String? = null
)

data class CustomerLibraryBook(
  val bookId: String,
  val titleArabic: String,
  val titleEnglish: String,
  val authorArabic: String,
  val authorEnglish: String,
  val deathYearHijri: Int,
  val totalVolumes: Int,
  val availablePdfVolumesCount: Int,
  val volumes: List<CustomerLibraryBookVolume> = emptyList(),
  val descriptionEnglish: String = ""
)

data class DigitalLibraryVolumeItem(
  val id: String,
  val bookId: String,
  val titleArabic: String,
  val titleEnglish: String,
  val authorArabic: String,
  val authorEnglish: String,
  val deathYearHijri: Int,
  val volumeNumber: Int,
  val volumeTitle: String,
  val totalPages: Int,
  val fileSizeFormatted: String,
  val fileSizeBytes: Long? = null,
  val originalFilename: String? = null,
  val pdfUrl: String? = null,
  val pdfAvailable: Boolean = true,
  val processingStatus: String = "STORED_IN_LIBRARY"
)

data class ActivePdfDocument(
  val bookId: String,
  val bookTitleArabic: String,
  val bookTitleEnglish: String,
  val authorArabic: String = "",
  val authorEnglish: String = "",
  val volumeNumber: Int,
  val volumeTitle: String = "Volume $volumeNumber",
  val totalPagesHint: Int = 0,
  val initialPageNumber: Int = 1,
  val pdfUrl: String? = null,
  val originalFilename: String? = null
)

data class CitationResolution(
  val bookId: String,
  val bookTitleArabic: String,
  val volumeNumber: Int,
  val printedPageNumber: Int,
  val targetPdfPageNumber: Int,
  val mappingStatus: String, // EXACT_MATCH, UNCERTAIN_MAPPING, NO_PDF_AVAILABLE
  val pdfAvailable: Boolean,
  val totalPages: Int,
  val advisoryMessage: String,
  val viewUrl: String? = null
)

data class RelatedHadithEntry(
  val id: String,
  val collectionArabic: String,
  val collectionEnglish: String,
  val hadithNumber: String = "",
  val bookChapter: String = "",
  val chainRole: String = "",
  val matnArabic: String,
  val matnTranslation: String = "",
  val gradeLabel: String = "",
  val volume: String = "",
  val page: String = "",
  val sourceCitationId: Long? = null,
  val driveUrl: String? = null
)

data class Narrator(
  val id: String,
  val nameArabic: String,
  val nameEnglish: String,
  val canonicalName: String = nameEnglish,
  val kunya: String,
  val nasab: String = "",
  val alternativeNames: List<String> = emptyList(),
  val verifiedTeachers: List<String> = emptyList(),
  val verifiedStudents: List<String> = emptyList(),
  val generation: String, // Tabi'i, Tabi' al-Tabi'in, Sahabi, etc.
  val generationArabic: String,
  val overallGradeArabic: String,
  val overallGradeEnglish: String,
  val overallGradeRomanUrdu: String,
  val deathYearHijri: Int?,
  val biographyEnglish: String,
  val biographyArabic: String,
  val biographyRomanUrdu: String,
  val evaluations: List<Evaluation>,
  val isBookmarked: Boolean = false,
  val relatedHadithEntries: List<RelatedHadithEntry> = emptyList()
)

data class IslamicBook(
  val id: String,
  val titleArabic: String,
  val titleEnglish: String,
  val titleRomanUrdu: String,
  val authorArabic: String,
  val authorEnglish: String,
  val deathYearHijri: Int,
  val totalVolumes: Int,
  val verifiedTextPdf: Boolean,
  val descriptionEnglish: String,
  val descriptionArabic: String,
  val descriptionRomanUrdu: String,
  val processingStatus: String = "READY"
)

data class MethodologyTier(
  val rank: Int,
  val termArabic: String,
  val termEnglish: String,
  val termRomanUrdu: String,
  val rulingArabic: String,
  val rulingEnglish: String,
  val rulingRomanUrdu: String,
  val exampleScholars: String
)

// Search History record with query term and timestamp
data class SearchHistoryItem(
  val id: String,
  val query: String,
  val timestamp: String,
  val resultCount: Int
)

data class UserProfile(
  val email: String? = null,
  val name: String,
  val titleRole: String,
  val institution: String,
  val memberSinceHijri: String,
  val narratorsStudiedCount: Int,
  val bookmarksCount: Int,
  val notesCount: Int,
  val isPreviewSession: Boolean = false,
  val isLoggedIn: Boolean = false
)

data class LibraryStats(
  val canonicalBooksCount: Int,
  val totalVolumesCount: Int,
  val indexedPagesCount: Int,
  val verifiedCitationsCount: Int
)

data class GeminiConfig(
  val apiKey: String = "",
  val maskedKey: String? = null,
  val isConnected: Boolean = false,
  val isVerified: Boolean = false,
  val selectedModel: String = "gemini-3.5-flash",
  val supportedModels: List<String> = listOf("gemini-3.5-flash", "gemini-3.5-flash-lite"),
  val verificationStatus: String = "NOT_CONFIGURED",
  val verificationMessage: String = "No API key configured. Bring your own key from Google AI Studio.",
  val totalRequests: Int = 0,
  val estimatedTokens: Int = 0,
  val isVerifying: Boolean = false
)

data class AiFeatureResult(
  val title: String,
  val originalArabicQuote: String,
  val aiContent: String,
  val targetLanguage: String = "English",
  val modelUsed: String = "gemini-3.5-flash",
  val disclaimer: String = "Critical Research Rule: AI-generated explanation based solely on retrieved source passage. Gemini cannot invent narrator gradings or citations."
)

data class PdfPageViewerData(
  val bookId: String,
  val bookTitleArabic: String,
  val bookTitleEnglish: String,
  val volumeNumber: Int,
  val pdfPageNumber: Int,
  val printedPageNumber: Int?,
  val pageTextArabic: String,
  val pdfPageUrl: String
)

data class IndexedBookInfo(
  val bookTitle: String,
  val volumes: List<String> = emptyList(),
  val totalEntries: Int = 0
)

data class ExtractedGrading(
  val keywordVerbatim: String,
  val canonicalTerm: String,
  val category: String, // "tadil", "jarh", "neutral"
  val startIndex: Int,
  val endIndex: Int
)

data class CitationResult(
  val id: Long,
  val narratorId: Long? = null,
  val bookTitle: String,
  val edition: String? = null,
  val volume: String,
  val page: String,
  val printedPage: String? = null,
  val epubPage: String? = null,
  val entryNo: String? = null,
  val headingDisplay: String,
  val bodyDisplay: String,
  val matchedExcerpt: String? = null,
  val matchedQueryTerm: String? = null,
  val driveUrl: String? = null,
  val matchScore: Double = 0.0,
  val matchScope: String = "primary_biography",
  val extractedGradings: List<ExtractedGrading> = emptyList()
)

data class CitationSearchSummary(
  val query: String,
  val normalizedQuery: String,
  val totalCount: Int,
  val primaryCount: Int = 0,
  val mentionsCount: Int = 0,
  val executionTimeMs: Double,
  val fromOfflineCache: Boolean,
  val bookTitleFilter: String? = null
)
