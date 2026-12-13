package com.example.data

import android.content.Context
import androidx.annotation.VisibleForTesting
import com.example.data.api.*
import com.example.data.local.DownloadState
import com.example.data.local.OfflineFts5SearchEngine
import com.example.data.local.OfflineIndexManager
import com.example.data.local.OfflineIndexStatus
import com.example.data.local.RawihDatabase
import com.example.data.local.SearchCacheDao
import com.example.data.local.SearchCacheEntity
import com.example.model.*
import com.example.service.GeminiService
import com.example.util.ArabicNormalizer
import com.example.util.NarratorSearchAccuracy
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody

object RawihRepository {

  private const val ALL_BOOKS_CACHE_KEY = "__ALL_BOOKS__"

  @Volatile
  private var searchCacheDao: SearchCacheDao? = null

  @Volatile
  private var offlineIndexManager: OfflineIndexManager? = null

  @Volatile
  private var offlineSearchEngine: OfflineFts5SearchEngine? = null

  private val searchResponseAdapter by lazy {
    ApiClient.moshi.adapter(ApiDeterministicSearchResponse::class.java)
  }

  private val geminiService = GeminiService()

  // Network & Loading State
  private val _isLoading = MutableStateFlow(false)
  val isLoading: StateFlow<Boolean> = _isLoading.asStateFlow()

  private val _networkError = MutableStateFlow<String?>(null)
  val networkError: StateFlow<String?> = _networkError.asStateFlow()

  private val _pdfViewerData = MutableStateFlow<PdfPageViewerData?>(null)
  val pdfViewerData: StateFlow<PdfPageViewerData?> = _pdfViewerData.asStateFlow()

  private val _apiBaseUrl = MutableStateFlow(ApiClient.getBaseUrl())
  val apiBaseUrl: StateFlow<String> = _apiBaseUrl.asStateFlow()

  // Production state starts empty and is populated exclusively from the FastAPI backend
  private val _books = MutableStateFlow<List<IslamicBook>>(emptyList())
  val books: StateFlow<List<IslamicBook>> = _books.asStateFlow()

  private val _narrators = MutableStateFlow<List<Narrator>>(emptyList())
  val narrators: StateFlow<List<Narrator>> = _narrators.asStateFlow()

  private val _searchHistory = MutableStateFlow<List<SearchHistoryItem>>(emptyList())
  val searchHistory: StateFlow<List<SearchHistoryItem>> = _searchHistory.asStateFlow()

  private val _userProfile = MutableStateFlow(
    UserProfile(
      email = null,
      name = "Unauthenticated Researcher",
      titleRole = "Sign in to sync bookmarks & history",
      institution = "RawihGrading Research Platform",
      memberSinceHijri = "-",
      narratorsStudiedCount = 0,
      bookmarksCount = 0,
      notesCount = 0,
      isPreviewSession = false,
      isLoggedIn = false
    )
  )
  val userProfile: StateFlow<UserProfile> = _userProfile.asStateFlow()

  private val _libraryStats = MutableStateFlow(
    LibraryStats(
      canonicalBooksCount = 0,
      totalVolumesCount = 0,
      indexedPagesCount = 0,
      verifiedCitationsCount = 0
    )
  )
  val libraryStatsFlow: StateFlow<LibraryStats> = _libraryStats.asStateFlow()
  val libraryStats: LibraryStats
    get() = _libraryStats.value

  private val _customerLibrary = MutableStateFlow<List<CustomerLibraryBook>>(emptyList())
  val customerLibrary: StateFlow<List<CustomerLibraryBook>> = _customerLibrary.asStateFlow()

  private val _digitalLibraryVolumes = MutableStateFlow<List<DigitalLibraryVolumeItem>>(emptyList())
  val digitalLibraryVolumes: StateFlow<List<DigitalLibraryVolumeItem>> = _digitalLibraryVolumes.asStateFlow()

  private val _isDigitalLibraryLoading = MutableStateFlow(false)
  val isDigitalLibraryLoading: StateFlow<Boolean> = _isDigitalLibraryLoading.asStateFlow()

  private val _digitalLibraryError = MutableStateFlow<String?>(null)
  val digitalLibraryError: StateFlow<String?> = _digitalLibraryError.asStateFlow()

  private val _activePdfDocument = MutableStateFlow<ActivePdfDocument?>(null)
  val activePdfDocument: StateFlow<ActivePdfDocument?> = _activePdfDocument.asStateFlow()

  // Dynamic Indexed Books from Neon PostgreSQL (ZERO hardcoded fallbacks)
  private val _indexedBooks = MutableStateFlow<List<IndexedBookInfo>>(emptyList())
  val indexedBooks: StateFlow<List<IndexedBookInfo>> = _indexedBooks.asStateFlow()

  // Deterministic Neon Citation Search State + Room Offline Cache
  private val _citationResults = MutableStateFlow<List<CitationResult>>(emptyList())
  val citationResults: StateFlow<List<CitationResult>> = _citationResults.asStateFlow()

  private val _primaryBiographies = MutableStateFlow<List<CitationResult>>(emptyList())
  val primaryBiographies: StateFlow<List<CitationResult>> = _primaryBiographies.asStateFlow()

  private val _scholarlyMentions = MutableStateFlow<List<CitationResult>>(emptyList())
  val scholarlyMentions: StateFlow<List<CitationResult>> = _scholarlyMentions.asStateFlow()

  private val _citationSearchSummary = MutableStateFlow<CitationSearchSummary?>(null)
  val citationSearchSummary: StateFlow<CitationSearchSummary?> = _citationSearchSummary.asStateFlow()

  private val _isWakingServer = MutableStateFlow(false)
  val isWakingServer: StateFlow<Boolean> = _isWakingServer.asStateFlow()

  private val _isSearchLoading = MutableStateFlow(false)
  val isSearchLoading: StateFlow<Boolean> = _isSearchLoading.asStateFlow()

  // Standalone Offline SQLite FTS5 Index State
  private val _offlineIndexStatus = MutableStateFlow(OfflineIndexStatus())
  val offlineIndexStatus: StateFlow<OfflineIndexStatus> = _offlineIndexStatus.asStateFlow()

  private val _offlineDownloadState = MutableStateFlow<DownloadState>(DownloadState.Idle)
  val offlineDownloadState: StateFlow<DownloadState> = _offlineDownloadState.asStateFlow()

  fun initialize(context: Context) {
    val appCtx = context.applicationContext
    ApiClient.initialize(appCtx)
    _apiBaseUrl.value = ApiClient.getBaseUrl()
    searchCacheDao = runCatching {
      RawihDatabase.getInstance(appCtx).searchCacheDao()
    }.getOrNull()

    val manager = OfflineIndexManager(appCtx)
    offlineIndexManager = manager
    offlineSearchEngine = OfflineFts5SearchEngine { manager.getDatabaseFile() }
    _offlineIndexStatus.value = manager.getInstalledStatus()
  }

  fun isOfflineIndexReady(): Boolean =
    offlineIndexManager?.isIndexInstalled() == true && offlineSearchEngine?.isAvailable() == true

  suspend fun downloadOrUpdateOfflineIndex(forceRedownload: Boolean = false) {
    val manager = offlineIndexManager
    if (manager == null) {
      _offlineDownloadState.value = DownloadState.Error("Offline manager is not initialized.")
      return
    }
    manager.downloadAndInstallIndex(
      forceRedownload = forceRedownload,
      onBeforeReplaceDb = { offlineSearchEngine?.close() }
    ).collect { state ->
      _offlineDownloadState.value = state
      if (state is DownloadState.Completed || state is DownloadState.UpToDate) {
        _offlineIndexStatus.value = manager.getInstalledStatus()
        _networkError.value = null
        fetchIndexedBooksFromApi()
        fetchBooksFromApi()
      }
    }
  }

  init {
    ApiClient.onUnauthorizedCallback = {
      _userProfile.update {
        it.copy(
          isLoggedIn = false,
          email = null,
          name = "Unauthenticated Researcher",
          titleRole = "Session expired — please sign in again"
        )
      }
      _networkError.value = "Authentication session expired (HTTP 401). Please sign in again."
    }
  }

  // Classical Jarh wa Ta'dil reference glossary (static methodology documentation)
  val methodologyTiers = listOf(
    MethodologyTier(
      rank = 1,
      termArabic = "أوثق الناس / ثقة ثبت حجة",
      termEnglish = "Highest Tier: Thiqah Thabt Hujjah (Peak Precision)",
      termRomanUrdu = "Darja Awwal: Awthaq an-Naas / Thabt Hujjah",
      rulingArabic = "حديثه في أعلى درجات الصحة ويُحتج به انفراداً واجتماعاً.",
      rulingEnglish = "Narrations occupy the highest echelon of Sahih; independently authoritative.",
      rulingRomanUrdu = "Inki hadith aala darje ki Sahih hai aur baghair kisi shuba qubool hoti hai.",
      exampleScholars = "Imam Malik, Sufyan al-Thawri, Shu'bah ibn al-Hajjaj"
    ),
    MethodologyTier(
      rank = 2,
      termArabic = "ثقة / متقن",
      termEnglish = "Second Tier: Thiqah / Mutqin (Reliable & Precise)",
      termRomanUrdu = "Darja Dom: Thiqah (Qabil-e-Aitemad)",
      rulingArabic = "يُحتج به وحديثه صحيح لذاته.",
      rulingEnglish = "Authoritative; their reports constitute Sahih li-Dhatihi.",
      rulingRomanUrdu = "Inka hadith Sahih li-Dhatihi hai.",
      exampleScholars = "Al-Awza'i, Al-Layth ibn Sa'd"
    ),
    MethodologyTier(
      rank = 3,
      termArabic = "صدوق / لا بأس به",
      termEnglish = "Third Tier: Saduq / La Ba'sa Bihi (Truthful, Good)",
      termRomanUrdu = "Darja Som: Saduq (Sacha, Hasan Hadith)",
      rulingArabic = "حديثه في مرتبة الحسن لذاته، ويُقوّى بالمتابعات.",
      rulingEnglish = "Reports are Hasan li-Dhatihi; elevated to Sahih when corroborated.",
      rulingRomanUrdu = "Hadith Hasan darje ki hoti hai aur mutabi'at se mazboot hoti hai.",
      exampleScholars = "Muhammad ibn Ishaq (in history), Ibn Lahi'ah (prior to books burning)"
    ),
    MethodologyTier(
      rank = 4,
      termArabic = "صدوق يهم / فيه لين",
      termEnglish = "Fourth Tier: Saduq Yahim / Lin al-Hadith (Slight Laxity)",
      termRomanUrdu = "Darja Chahrum: Saduq Yahim / Lin (Mamooli Kamzori)",
      rulingArabic = "لا يُحتج بحديثه منفرداً، بل يُكتب للاعتبار والاستشهاد.",
      rulingEnglish = "Not independently decisive; recorded solely for corroboration (I'tibar).",
      rulingRomanUrdu = "Tanha daleel nahi banti balke shawahid o i'tibar ke liye likhi jati hai.",
      exampleScholars = "Ata ibn al-Sa'ib (after memory change)"
    ),
    MethodologyTier(
      rank = 5,
      termArabic = "ضعيف / واهٍ",
      termEnglish = "Fifth Tier: Da'if / Wahi (Weak)",
      termRomanUrdu = "Darja Panjum: Da'if (Zaeef)",
      rulingArabic = "حديثه ضعيف، لا تقوم به حجة في الأحكام.",
      rulingEnglish = "Reports are weak; inadmissible for establishing core legal rulings.",
      rulingRomanUrdu = "Riwayat zaeef hai, ahkaam me hujjat nahi banti.",
      exampleScholars = "Al-Harith al-A'war, Farqad al-Sabakhi"
    ),
    MethodologyTier(
      rank = 6,
      termArabic = "متروك / كذاب / وضاع",
      termEnglish = "Lowest Tier: Matruk / Kadhdhab (Abandoned / Fabricator)",
      termRomanUrdu = "Darja Shashum: Matruk / Kadhdhab (Mardood)",
      rulingArabic = "ساقط العدالة، حديثه مردود ومطروح ولا يُعتبر به بتاتاً.",
      rulingEnglish = "Completely disqualified; narrations are deemed fabricated or entirely void.",
      rulingRomanUrdu = "Riwayat bilkul mardood aur qabil-e-tark hai.",
      exampleScholars = "Muhammad ibn Sa'id al-Maslub, Nuh ibn Abi Maryam"
    )
  )

  // Gemini Config
  private val _geminiConfig = MutableStateFlow(GeminiConfig())
  val geminiConfig: StateFlow<GeminiConfig> = _geminiConfig.asStateFlow()

  // -------------------------------------------------------------
  // Error Formatting Helpers
  // -------------------------------------------------------------
  @VisibleForTesting
  internal fun formatHttpError(code: Int, context: String): String {
    return when (code) {
      400 -> "Invalid request or rejected PDF file (HTTP 400) during $context."
      401 -> "Session expired or unauthenticated (HTTP 401) during $context. Please sign in."
      403 -> "Access denied (HTTP 403) during $context. Administrator permissions required."
      404 -> "$context not found on server (HTTP 404)."
      413 -> "File too large (HTTP 413) during $context. Maximum supported volume size is 100 MB."
      422 -> "Validation error: missing or invalid metadata fields (HTTP 422) during $context."
      429 -> "Rate limit exceeded (HTTP 429). Please wait a moment and try again."
      in 500..599 -> "Backend server error (HTTP $code) during $context. Please try again later."
      else -> "$context failed (HTTP $code)."
    }
  }

  private fun formatNetworkException(e: Throwable, context: String): String {
    return when (e) {
      is SocketTimeoutException -> "Request timed out while contacting ${ApiClient.getBaseUrl()} ($context)."
      is UnknownHostException, is ConnectException ->
        "Backend unreachable at ${ApiClient.getBaseUrl()} ($context). Verify network connection or API URL in Settings."
      is IOException -> "Network I/O error during $context: ${e.localizedMessage ?: "Connection interrupted"}"
      else -> "Error during $context: ${e.localizedMessage ?: "Unexpected error"}"
    }
  }

  private fun recalculateLibraryStats() {
    val currentBooks = _books.value
    val currentNarrators = _narrators.value
    val totalVolumes = currentBooks.sumOf { it.totalVolumes }
    val totalCitations = currentNarrators.sumOf { it.evaluations.size }
    _libraryStats.value = LibraryStats(
      canonicalBooksCount = currentBooks.size,
      totalVolumesCount = totalVolumes,
      indexedPagesCount = _libraryStats.value.indexedPagesCount,
      verifiedCitationsCount = totalCitations
    )
  }

  // -------------------------------------------------------------
  // Backend Base URL Configuration
  // -------------------------------------------------------------
  fun updateBaseUrl(newUrl: String, enforceProductionRules: Boolean = false): Result<String> {
    val res = ApiClient.setBaseUrl(newUrl, enforceProductionRules = enforceProductionRules)
    res.onSuccess { validUrl ->
      _apiBaseUrl.value = validUrl
      _networkError.value = null
    }.onFailure { err ->
      _networkError.value = err.message ?: "Invalid API Base URL"
    }
    return res
  }

  fun clearNetworkError() {
    _networkError.value = null
  }

  @VisibleForTesting
  fun resetStateForTesting(
    books: List<IslamicBook> = emptyList(),
    narrators: List<Narrator> = emptyList(),
    history: List<SearchHistoryItem> = emptyList(),
    customerLibrary: List<CustomerLibraryBook> = emptyList(),
    indexedBooks: List<IndexedBookInfo> = emptyList()
  ) {
    _books.value = books
    _narrators.value = narrators
    _searchHistory.value = history
    _customerLibrary.value = customerLibrary
    _digitalLibraryVolumes.value = flattenDigitalLibraryVolumes(customerLibrary)
    _indexedBooks.value = indexedBooks
    _citationResults.value = emptyList()
    _primaryBiographies.value = emptyList()
    _scholarlyMentions.value = emptyList()
    _citationSearchSummary.value = null
    _isWakingServer.value = false
    _isSearchLoading.value = false
    _isDigitalLibraryLoading.value = false
    _digitalLibraryError.value = null
    _activePdfDocument.value = null
    _networkError.value = null
    _isLoading.value = false
    recalculateLibraryStats()
  }

  internal fun formatFileSize(bytes: Long?): String {
    if (bytes == null || bytes <= 0L) return "PDF"
    val kb = bytes / 1024.0
    val mb = kb / 1024.0
    return when {
      mb >= 1.0 -> String.format(java.util.Locale.US, "%.1f MB", mb)
      kb >= 1.0 -> String.format(java.util.Locale.US, "%.0f KB", kb)
      else -> "$bytes B"
    }
  }

  internal fun flattenDigitalLibraryVolumes(
    books: List<CustomerLibraryBook>
  ): List<DigitalLibraryVolumeItem> {
    return books.flatMap { book ->
      book.volumes
        .filter { it.pdfAvailable }
        .sortedBy { it.volumeNumber }
        .map { vol ->
          DigitalLibraryVolumeItem(
            id = "${book.bookId}_vol_${vol.volumeNumber}",
            bookId = book.bookId,
            titleArabic = book.titleArabic,
            titleEnglish = book.titleEnglish,
            authorArabic = book.authorArabic,
            authorEnglish = book.authorEnglish,
            deathYearHijri = book.deathYearHijri,
            volumeNumber = vol.volumeNumber,
            volumeTitle = vol.volumeTitle,
            totalPages = vol.totalPages,
            fileSizeFormatted = vol.fileSizeFormatted,
            fileSizeBytes = vol.fileSizeBytes,
            originalFilename = vol.originalFilename,
            pdfUrl = vol.pdfUrl,
            pdfAvailable = vol.pdfAvailable,
            processingStatus = vol.processingStatus
          )
        }
    }
  }

  // -------------------------------------------------------------
  // Authentication Network Operations
  // -------------------------------------------------------------
  suspend fun login(email: String, pass: String): Result<UserProfile> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.login(LoginRequestDto(email = email.trim(), password = pass))
      if (response.isSuccessful && response.body() != null) {
        val authDto = response.body()!!
        ApiClient.setAuthToken(authDto.accessToken)
        val profile = UserProfile(
          email = authDto.user.email,
          name = authDto.user.fullName ?: authDto.user.email.substringBefore("@"),
          titleRole = if (authDto.user.role.equals("admin", ignoreCase = true)) {
            "Administrator • Hadith Library Curator"
          } else {
            "Academic Rijal & Isnad Researcher"
          },
          institution = "RawihGrading Research Platform",
          memberSinceHijri = authDto.user.memberSince,
          narratorsStudiedCount = authDto.user.narratorsStudiedCount,
          bookmarksCount = authDto.user.bookmarksCount,
          notesCount = authDto.user.notesCount,
          isPreviewSession = false,
          isLoggedIn = true
        )
        _userProfile.value = profile
        refreshBookmarksFromApi()
        refreshSearchHistoryFromApi()
        Result.success(profile)
      } else {
        val msg = formatHttpError(response.code(), "Authentication")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Authentication")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun register(email: String, pass: String, fullName: String): Result<UserProfile> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.register(
        RegisterRequestDto(email = email.trim(), password = pass, fullName = fullName.trim())
      )
      if (response.isSuccessful && response.body() != null) {
        val authDto = response.body()!!
        ApiClient.setAuthToken(authDto.accessToken)
        val profile = UserProfile(
          email = authDto.user.email,
          name = authDto.user.fullName ?: fullName,
          titleRole = "Academic Rijal & Isnad Researcher",
          institution = "RawihGrading Research Platform",
          memberSinceHijri = authDto.user.memberSince,
          narratorsStudiedCount = authDto.user.narratorsStudiedCount,
          bookmarksCount = authDto.user.bookmarksCount,
          notesCount = authDto.user.notesCount,
          isPreviewSession = false,
          isLoggedIn = true
        )
        _userProfile.value = profile
        Result.success(profile)
      } else {
        val msg = formatHttpError(response.code(), "Registration")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Registration")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun loginWithFirebaseIdToken(idToken: String): Result<UserProfile> = withContext(Dispatchers.IO) {
    val cleanToken = idToken.trim()
    if (cleanToken.isEmpty()) {
      val msg = "Firebase ID token cannot be empty."
      _networkError.value = msg
      return@withContext Result.failure(IllegalArgumentException(msg))
    }
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.loginWithFirebase(FirebaseAuthRequestDto(idToken = cleanToken))
      if (response.isSuccessful && response.body() != null) {
        val authDto = response.body()!!
        ApiClient.setAuthToken(authDto.accessToken)
        val profile = UserProfile(
          email = authDto.user.email,
          name = authDto.user.fullName ?: authDto.user.email.substringBefore("@"),
          titleRole = if (authDto.user.role.equals("admin", ignoreCase = true)) {
            "Administrator • Hadith Library Curator"
          } else {
            "Academic Rijal & Isnad Researcher"
          },
          institution = "RawihGrading Research Platform",
          memberSinceHijri = authDto.user.memberSince,
          narratorsStudiedCount = authDto.user.narratorsStudiedCount,
          bookmarksCount = authDto.user.bookmarksCount,
          notesCount = authDto.user.notesCount,
          isPreviewSession = false,
          isLoggedIn = true
        )
        _userProfile.value = profile
        refreshBookmarksFromApi()
        refreshSearchHistoryFromApi()
        Result.success(profile)
      } else {
        val msg = formatHttpError(response.code(), "Firebase Authentication")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Firebase Authentication")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun verifyBackendConnectivity(): Result<String> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.checkHealth()
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        val statusMsg = "Connected to ${body.service} v${body.version} (${body.status}, DB: ${body.database})"
        _networkError.value = null
        Result.success(statusMsg)
      } else {
        val msg = formatHttpError(response.code(), "Backend health check")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Backend health check")
      _networkError.value = msg
      Result.failure(e)
    }
  }

  /**
   * Silent non-blocking Render + Neon wake-up call fired on MainActivity startup.
   * Skipped automatically when the local offline SQLite FTS5 index is already installed.
   */
  suspend fun warmUpServer() = withContext(Dispatchers.IO) {
    if (isOfflineIndexReady()) return@withContext
    runCatching { ApiClient.service.pingRootHealth() }
  }

  /**
   * Loads indexed books directly from local `rawih_index.sqlite` (zero network calls)
   * when installed, falling back to FastAPI `/api/v1/books/indexed` otherwise.
   */
  suspend fun fetchIndexedBooksFromApi(): Result<List<IndexedBookInfo>> = withContext(Dispatchers.IO) {
    val engine = offlineSearchEngine
    val manager = offlineIndexManager
    if (engine != null && isOfflineIndexReady()) {
      val localResult = runCatching {
        val books = engine.getInstalledIndexedBooks()
        val meta = runCatching { engine.readDbMeta() }.getOrDefault(emptyMap())
        val baseStatus = manager?.getInstalledStatus() ?: OfflineIndexStatus(isInstalled = true)
        _offlineIndexStatus.value = baseStatus.copy(
          isInstalled = true,
          installedVersion = meta["version"]?.takeIf { it.isNotBlank() } ?: baseStatus.installedVersion,
          bookCount = books.size.coerceAtLeast(baseStatus.bookCount),
          totalEntries = books.sumOf { it.totalEntries }.coerceAtLeast(baseStatus.totalEntries)
        )
        books
      }
      if (localResult.isSuccess) {
        val mapped = localResult.getOrDefault(emptyList())
        _indexedBooks.value = mapped
        _networkError.value = null
        return@withContext Result.success(mapped)
      }
    }

    try {
      val response = ApiClient.service.getIndexedBooks()
      if (response.isSuccessful) {
        val mapped = response.body().orEmpty().map { item ->
          IndexedBookInfo(
            bookTitle = item.bookTitle,
            volumes = item.volumes,
            totalEntries = item.totalEntries
          )
        }
        _indexedBooks.value = mapped
        Result.success(mapped)
      } else {
        val msg = formatHttpError(response.code(), "Loading indexed books")
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      Result.failure(e)
    }
  }

  /**
   * Executes deterministic narrator citation search:
   * 1. If `rawih_index.sqlite` is installed locally, queries `OfflineFts5SearchEngine` directly
   *    on `Dispatchers.IO` with zero Render/FastAPI network calls.
   * 2. Otherwise falls back to Room cache + live FastAPI `/api/v1/search`.
   */
  suspend fun searchDeterministicCitations(
    query: String,
    bookTitleFilter: String? = null,
    forceRefresh: Boolean = false
  ): Result<List<CitationResult>> = withContext(Dispatchers.IO) {
    val cleanQuery = query.trim()
    val normalizedQuery = OfflineFts5SearchEngine.normalizeArabic(cleanQuery)
      .ifBlank { ArabicNormalizer.normalize(cleanQuery) }
    if (normalizedQuery.isEmpty()) {
      _citationResults.value = emptyList()
      _primaryBiographies.value = emptyList()
      _scholarlyMentions.value = emptyList()
      _citationSearchSummary.value = null
      return@withContext Result.success(emptyList())
    }

    // 0. Route directly to Offline SQLite FTS5 when installed locally (zero network calls)
    val engine = offlineSearchEngine
    if (engine != null && isOfflineIndexReady()) {
      _isSearchLoading.value = true
      _isWakingServer.value = false
      _networkError.value = null
      return@withContext try {
        val offlineRes = engine.searchNarrators(
          query = cleanQuery,
          bookTitle = bookTitleFilter?.takeIf { it.isNotBlank() },
          limit = 100,
          offset = 0
        )
        _citationResults.value = offlineRes.allCitations
        _primaryBiographies.value = offlineRes.primaryBiographies
        _scholarlyMentions.value = offlineRes.scholarlyMentions
        _citationSearchSummary.value = CitationSearchSummary(
          query = cleanQuery,
          normalizedQuery = offlineRes.normalizedQuery.ifBlank { normalizedQuery },
          totalCount = offlineRes.totalCount,
          primaryCount = offlineRes.primaryBiographies.size,
          mentionsCount = offlineRes.scholarlyMentions.size,
          executionTimeMs = offlineRes.executionTimeMs,
          fromOfflineCache = true,
          bookTitleFilter = bookTitleFilter
        )
        Result.success(offlineRes.allCitations)
      } catch (e: Exception) {
        val msg = "Offline FTS5 search failed: ${e.localizedMessage ?: "Database read error"}"
        _networkError.value = msg
        Result.failure(e)
      } finally {
        _isSearchLoading.value = false
      }
    }

    val cacheBookKey = bookTitleFilter?.trim().takeIf { !it.isNullOrEmpty() } ?: ALL_BOOKS_CACHE_KEY
    val cacheQueryKey = "v2|$normalizedQuery"

    // 1. Check Room SQLite offline cache first for instant repeat lookups
    if (!forceRefresh) {
      val startNs = System.nanoTime()
      val cached = runCatching { searchCacheDao?.getCache(cacheQueryKey, cacheBookKey) }.getOrNull()
      if (cached != null) {
        val parsed = runCatching { searchResponseAdapter.fromJson(cached.responseJson) }.getOrNull()
        if (parsed != null) {
          val elapsedMs = (System.nanoTime() - startNs) / 1_000_000.0
          val rawCombined = buildList {
            if (parsed.primaryBiographies.isNotEmpty() || parsed.scholarlyMentions.isNotEmpty()) {
              addAll(parsed.primaryBiographies.map { mapApiCitationItem(it) })
              addAll(parsed.scholarlyMentions.map { mapApiCitationItem(it) })
            } else {
              addAll(parsed.citations.map { mapApiCitationItem(it) })
            }
          }
          val effectiveNorm = parsed.normalizedQuery.ifBlank { normalizedQuery }
          val filtered = NarratorSearchAccuracy.filterAndRankCitations(
            citations = rawCombined,
            rawQuery = cleanQuery,
            backendNormalizedQuery = effectiveNorm
          )
          val droppedFalsePositives = rawCombined.size > filtered.allCitations.size
          val effectiveTotal = if (droppedFalsePositives) filtered.allCitations.size else parsed.totalCount.coerceAtLeast(filtered.allCitations.size)
          val effectivePrimaryCount = if (droppedFalsePositives) filtered.primaryBiographies.size else parsed.primaryCount.takeIf { it > 0 || filtered.primaryBiographies.isEmpty() } ?: filtered.primaryBiographies.size
          val effectiveMentionsCount = if (droppedFalsePositives) filtered.scholarlyMentions.size else parsed.mentionsCount.takeIf { it > 0 || filtered.scholarlyMentions.isEmpty() } ?: filtered.scholarlyMentions.size

          _citationResults.value = filtered.allCitations
          _primaryBiographies.value = filtered.primaryBiographies
          _scholarlyMentions.value = filtered.scholarlyMentions
          _citationSearchSummary.value = CitationSearchSummary(
            query = cleanQuery,
            normalizedQuery = effectiveNorm,
            totalCount = effectiveTotal,
            primaryCount = effectivePrimaryCount,
            mentionsCount = effectiveMentionsCount,
            executionTimeMs = elapsedMs,
            fromOfflineCache = true,
            bookTitleFilter = bookTitleFilter
          )
          _networkError.value = null
          return@withContext Result.success(filtered.allCitations)
        }
      }
    }

    // 2. Query live Neon PostgreSQL via FastAPI with 3-second Render cold-start watchdog
    _isSearchLoading.value = true
    _isWakingServer.value = false
    _networkError.value = null

    try {
      coroutineScope {
        val watchdog = launch {
          delay(3_000L)
          _isWakingServer.value = true
        }
        try {
          val response = ApiClient.service.searchDeterministicCitations(
            query = cleanQuery,
            bookTitle = bookTitleFilter?.takeIf { it.isNotBlank() },
            limit = 100,
            offset = 0
          )
          if (response.isSuccessful && response.body() != null) {
            val body = response.body()!!
            val rawCombined = buildList {
              if (body.primaryBiographies.isNotEmpty() || body.scholarlyMentions.isNotEmpty()) {
                addAll(body.primaryBiographies.map { mapApiCitationItem(it) })
                addAll(body.scholarlyMentions.map { mapApiCitationItem(it) })
              } else {
                addAll(body.citations.map { mapApiCitationItem(it) })
              }
            }
            val effectiveNorm = body.normalizedQuery.ifBlank { normalizedQuery }
            val filtered = NarratorSearchAccuracy.filterAndRankCitations(
              citations = rawCombined,
              rawQuery = cleanQuery,
              backendNormalizedQuery = effectiveNorm
            )
            val droppedFalsePositives = rawCombined.size > filtered.allCitations.size
            val effectiveTotal = if (droppedFalsePositives) filtered.allCitations.size else body.totalCount.coerceAtLeast(filtered.allCitations.size)
            val effectivePrimaryCount = if (droppedFalsePositives) filtered.primaryBiographies.size else body.primaryCount.takeIf { it > 0 || filtered.primaryBiographies.isEmpty() } ?: filtered.primaryBiographies.size
            val effectiveMentionsCount = if (droppedFalsePositives) filtered.scholarlyMentions.size else body.mentionsCount.takeIf { it > 0 || filtered.scholarlyMentions.isEmpty() } ?: filtered.scholarlyMentions.size

            _citationResults.value = filtered.allCitations
            _primaryBiographies.value = filtered.primaryBiographies
            _scholarlyMentions.value = filtered.scholarlyMentions
            _citationSearchSummary.value = CitationSearchSummary(
              query = body.query.ifBlank { cleanQuery },
              normalizedQuery = effectiveNorm,
              totalCount = effectiveTotal,
              primaryCount = effectivePrimaryCount,
              mentionsCount = effectiveMentionsCount,
              executionTimeMs = body.executionTimeMs,
              fromOfflineCache = false,
              bookTitleFilter = bookTitleFilter
            )

            // Save deterministic response into Room offline cache under v2 key
            runCatching {
              val json = searchResponseAdapter.toJson(body)
              searchCacheDao?.upsertCache(
                SearchCacheEntity(
                  normalizedQuery = cacheQueryKey,
                  bookFilter = cacheBookKey,
                  responseJson = json,
                  totalCount = effectiveTotal,
                  executionTimeMs = body.executionTimeMs,
                  cachedAtEpochMs = System.currentTimeMillis()
                )
              )
            }

            Result.success(filtered.allCitations)
          } else {
            val msg = formatHttpError(response.code(), "Narrator citation search")
            _networkError.value = msg
            Result.failure(Exception(msg))
          }
        } finally {
          watchdog.cancel()
        }
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Narrator citation search")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isWakingServer.value = false
      _isSearchLoading.value = false
    }
  }

  private fun mapApiCitationItem(item: ApiCitationSearchItem): CitationResult {
    val rawPage = item.page.ifBlank { item.pageNumber.orEmpty() }
    val dual = NarratorSearchAccuracy.resolveDualPages(
      page = rawPage,
      bodyDisplay = item.bodyDisplay,
      explicitPrintedPage = item.printedPage,
      explicitEpubPage = item.epubPage
    )
    return CitationResult(
      id = item.id,
      narratorId = item.narratorId,
      bookTitle = item.bookTitle,
      edition = item.edition,
      volume = item.volume,
      page = rawPage,
      printedPage = dual.printedPage,
      epubPage = dual.epubPage,
      entryNo = item.entryNo ?: item.entryNumber,
      headingDisplay = item.headingDisplay.ifBlank { item.headerDisplay.orEmpty() },
      bodyDisplay = item.bodyDisplay,
      matchedExcerpt = item.matchedExcerpt,
      matchedQueryTerm = item.matchedQueryTerm,
      driveUrl = item.driveUrl,
      matchScore = item.matchScore,
      matchScope = item.matchScope,
      extractedGradings = item.extractedGradings.map { g ->
        ExtractedGrading(
          keywordVerbatim = g.keywordVerbatim,
          canonicalTerm = g.canonicalTerm,
          category = g.category,
          startIndex = g.startIndex,
          endIndex = g.endIndex
        )
      }
    )
  }

  fun logout() {
    ApiClient.setAuthToken(null)
    _userProfile.value = UserProfile(
      email = null,
      name = "Unauthenticated Researcher",
      titleRole = "Sign in to sync bookmarks & history",
      institution = "RawihGrading Research Platform",
      memberSinceHijri = "-",
      narratorsStudiedCount = 0,
      bookmarksCount = 0,
      notesCount = 0,
      isPreviewSession = false,
      isLoggedIn = false
    )
    _searchHistory.value = emptyList()
    _narrators.update { list -> list.map { it.copy(isBookmarked = false) } }
  }

  // -------------------------------------------------------------
  // Narrators & Multi-parameter Search Network Operations
  // -------------------------------------------------------------
  suspend fun fetchNarratorsFromApi(query: String? = null, tabaqah: String? = null): Result<List<Narrator>> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.listNarrators(query = query, tabaqah = tabaqah)
      if (response.isSuccessful) {
        val body = response.body().orEmpty()
        val mapped = body.map { mapApiNarrator(it) }
        _narrators.value = mapped
        recalculateLibraryStats()
        Result.success(mapped)
      } else {
        val msg = formatHttpError(response.code(), "Loading narrators")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Loading narrators")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun searchNarratorsApi(query: String): Result<List<Narrator>> = withContext(Dispatchers.IO) {
    val cleanQuery = query.trim()
    if (cleanQuery.isEmpty()) {
      return@withContext fetchNarratorsFromApi()
    }
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.searchNarrators(query = cleanQuery)
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        val mapped = if (body.results.isNotEmpty()) {
          body.results.map { searchResult ->
            mapApiNarratorWithReferences(searchResult.narrator, searchResult.references)
          }
        } else {
          body.narratorCandidates.map { mapApiNarrator(it) }
        }
        _narrators.value = mapped
        recalculateLibraryStats()
        Result.success(mapped)
      } else {
        val msg = formatHttpError(response.code(), "Narrator search")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Narrator search")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun fetchBooksFromApi(): Result<List<IslamicBook>> = withContext(Dispatchers.IO) {
    val engine = offlineSearchEngine
    if (engine != null && isOfflineIndexReady()) {
      val localBooks = runCatching {
        engine.getInstalledBooks().map { rec ->
          IslamicBook(
            id = rec.slug.ifBlank { rec.id.toString() },
            titleArabic = rec.title,
            titleEnglish = rec.title,
            titleRomanUrdu = rec.title,
            authorArabic = rec.author ?: "",
            authorEnglish = rec.author ?: "",
            deathYearHijri = 0,
            totalVolumes = rec.totalVolumes,
            verifiedTextPdf = false,
            descriptionEnglish = rec.edition ?: "Offline SQLite FTS5 Index (${rec.totalEntries} entries)",
            descriptionArabic = rec.edition ?: "فهرس محلي دون اتصال (${rec.totalEntries} ترجمة)",
            descriptionRomanUrdu = rec.edition ?: "",
            processingStatus = "READY"
          )
        }
      }
      if (localBooks.isSuccess) {
        val mapped = localBooks.getOrDefault(emptyList())
        _books.value = mapped
        recalculateLibraryStats()
        _networkError.value = null
        return@withContext Result.success(mapped)
      }
    }

    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.listBooks()
      if (response.isSuccessful) {
        val apiBooks = response.body().orEmpty()
        val mapped = apiBooks.map { b ->
          IslamicBook(
            id = b.id,
            titleArabic = b.titleArabic,
            titleEnglish = b.titleEnglish,
            titleRomanUrdu = b.titleEnglish,
            authorArabic = b.authorArabic,
            authorEnglish = b.authorEnglish,
            deathYearHijri = b.authorDeathYearHijri ?: b.deathYearHijri ?: 0,
            totalVolumes = b.totalVolumes,
            verifiedTextPdf = b.verifiedTextPdf ?: b.isVerified,
            descriptionEnglish = b.description ?: "",
            descriptionArabic = b.description ?: "",
            descriptionRomanUrdu = b.description ?: "",
            processingStatus = b.processingStatus ?: "READY"
          )
        }
        _books.value = mapped
        recalculateLibraryStats()
        Result.success(mapped)
      } else {
        val msg = formatHttpError(response.code(), "Loading books")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Loading books")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun refreshBookProcessingStatus(bookId: String): Result<ApiBookStatusResponse> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.getBookProcessingStatus(bookId)
      if (response.isSuccessful && response.body() != null) {
        val statusDto = response.body()!!
        _books.update { currentList ->
          currentList.map { book ->
            if (book.id == bookId) {
              book.copy(
                processingStatus = statusDto.processingStatus,
                verifiedTextPdf = statusDto.isVerified,
                totalVolumes = statusDto.totalVolumes
              )
            } else {
              book
            }
          }
        }
        recalculateLibraryStats()
        Result.success(statusDto)
      } else {
        val msg = formatHttpError(response.code(), "Checking book processing status")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Checking book processing status")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun fetchIndexingJobStatus(jobId: String): Result<ApiIndexJobStatus> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.getIndexingJobStatus(jobId)
      if (response.isSuccessful && response.body() != null) {
        val jobDto = response.body()!!
        if (jobDto.bookId.isNotBlank()) {
          refreshBookProcessingStatus(jobDto.bookId)
        }
        Result.success(jobDto)
      } else {
        val msg = formatHttpError(response.code(), "Checking indexing job status")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Checking indexing job status")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun retryIndexingJob(jobId: String): Result<ApiIndexJobStatus> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.retryIndexingJob(jobId)
      if (response.isSuccessful && response.body() != null) {
        val jobDto = response.body()!!
        if (jobDto.bookId.isNotBlank()) {
          refreshBookProcessingStatus(jobDto.bookId)
        }
        Result.success(jobDto)
      } else {
        val msg = formatHttpError(response.code(), "Retrying indexing job")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Retrying indexing job")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun fetchCustomerLibrary(): Result<List<CustomerLibraryBook>> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _isDigitalLibraryLoading.value = true
    _digitalLibraryError.value = null
    _networkError.value = null
    try {
      val response = ApiClient.service.getCustomerLibrary()
      if (response.isSuccessful) {
        val list = response.body().orEmpty().map { b ->
          val rawVolumes = b.availableVolumes.ifEmpty { b.volumes }
          val mappedVolumes = rawVolumes.map { v ->
            val hasPdfCopy = v.hasPdf ?: v.pdfAvailable ?: !v.pdfUrl.isNullOrBlank()
            val formattedSize = v.fileSizeFormatted?.takeIf { it.isNotBlank() }
              ?: formatFileSize(v.fileSizeBytes)
            CustomerLibraryBookVolume(
              volumeId = v.volumeId ?: "${b.bookId}_vol_${v.volumeNumber}",
              volumeNumber = v.volumeNumber,
              volumeTitle = v.volumeTitle?.takeIf { it.isNotBlank() } ?: "Volume ${v.volumeNumber}",
              totalPages = v.totalPages,
              fileSizeFormatted = formattedSize,
              pdfAvailable = hasPdfCopy,
              processingStatus = v.processingStatus,
              fileSizeBytes = v.fileSizeBytes,
              pdfUrl = v.pdfUrl,
              originalFilename = v.originalFilename,
              pdfSha256 = v.pdfSha256
            )
          }
          val pdfCount = b.availablePdfVolumesCount ?: mappedVolumes.count { it.pdfAvailable }
          CustomerLibraryBook(
            bookId = b.bookId,
            titleArabic = b.titleArabic,
            titleEnglish = b.titleEnglish,
            authorArabic = b.authorArabic,
            authorEnglish = b.authorEnglish,
            deathYearHijri = b.deathYearHijri ?: 0,
            totalVolumes = b.totalVolumes.coerceAtLeast(mappedVolumes.size.coerceAtLeast(1)),
            availablePdfVolumesCount = pdfCount,
            volumes = mappedVolumes,
            descriptionEnglish = b.descriptionEnglish ?: b.description ?: ""
          )
        }
        _customerLibrary.value = list
        _digitalLibraryVolumes.value = flattenDigitalLibraryVolumes(list)
        Result.success(list)
      } else {
        val msg = formatHttpError(response.code(), "Loading customer reading library")
        _digitalLibraryError.value = msg
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Loading customer reading library")
      _digitalLibraryError.value = msg
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
      _isDigitalLibraryLoading.value = false
    }
  }

  suspend fun resolveCitation(
    bookId: String,
    volumeNumber: Int,
    printedPageNumber: Int,
    chapterTitle: String? = null
  ): Result<CitationResolution> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.resolveCitation(
        bookId = bookId,
        volumeNumber = volumeNumber,
        printedPageNumber = printedPageNumber,
        chapterTitle = chapterTitle
      )
      if (response.isSuccessful && response.body() != null) {
        val res = response.body()!!
        val model = CitationResolution(
          bookId = res.bookId,
          bookTitleArabic = res.bookTitleArabic,
          volumeNumber = res.volumeNumber,
          printedPageNumber = res.printedPageNumber,
          targetPdfPageNumber = res.targetPdfPageNumber,
          mappingStatus = res.mappingStatus,
          pdfAvailable = res.pdfAvailable,
          totalPages = res.totalPages,
          advisoryMessage = res.advisoryMessage,
          viewUrl = res.viewUrl
        )
        Result.success(model)
      } else {
        val msg = formatHttpError(response.code(), "Resolving citation to PDF page")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Resolving citation to PDF page")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }


  suspend fun uploadPdfVolume(
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    pdfBytes: ByteArray
  ): Result<ApiPdfUploadResponse> {
    if (pdfBytes.isEmpty()) {
      val msg = "Selected PDF file is empty."
      _networkError.value = msg
      return Result.failure(IllegalArgumentException(msg))
    }
    return withContext(Dispatchers.IO) {
      _isLoading.value = true
      _networkError.value = null
      try {
      val textMediaType = "text/plain".toMediaTypeOrNull()
      val pdfMediaType = "application/pdf".toMediaTypeOrNull()
      val safeFilename = if (filename.lowercase().endsWith(".pdf")) filename else "$filename.pdf"

      val bookIdBody = bookId.trim().toRequestBody(textMediaType)
      val volumeBody = volumeNumber.toString().toRequestBody(textMediaType)
      val totalVolumesCount = (_books.value.find { it.id == bookId }?.totalVolumes ?: volumeNumber).coerceAtLeast(volumeNumber)
      val numberOfVolumesBody = totalVolumesCount.toString().toRequestBody(textMediaType)
      val titleArBody = titleArabic.trim().toRequestBody(textMediaType)
      val titleEnBody = titleEnglish.trim().toRequestBody(textMediaType)
      val authorArBody = authorArabic.trim().toRequestBody(textMediaType)
      val authorEnBody = authorEnglish.trim().toRequestBody(textMediaType)

      val fileRequestBody = pdfBytes.toRequestBody(pdfMediaType)
      val filePart = MultipartBody.Part.createFormData("file", safeFilename, fileRequestBody)

      val response = ApiClient.service.uploadBookPdf(
        bookId = bookIdBody,
        volumeNumber = volumeBody,
        numberOfVolumes = numberOfVolumesBody,
        titleArabic = titleArBody,
        bookTitleArabic = titleArBody,
        titleEnglish = titleEnBody,
        bookTitleEnglish = titleEnBody,
        authorArabic = authorArBody,
        authorEnglish = authorEnBody,
        file = filePart
      )

      if (response.isSuccessful && response.body() != null) {
        val uploadDto = response.body()!!
        fetchBooksFromApi()
        val resolvedBookId = uploadDto.bookId ?: bookId
        if (resolvedBookId.isNotBlank()) {
          refreshBookProcessingStatus(resolvedBookId)
        }
        Result.success(uploadDto)
      } else {
        val msg = formatHttpError(response.code(), "Uploading PDF volume")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Uploading PDF volume")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
    }
  }

  suspend fun uploadEpubForSearch(
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    epubBytes: ByteArray
  ): Result<ApiEpubUploadResponse> {
    if (epubBytes.isEmpty()) {
      val msg = "Selected EPUB file is empty."
      _networkError.value = msg
      return Result.failure(IllegalArgumentException(msg))
    }
    return withContext(Dispatchers.IO) {
      _isLoading.value = true
      _networkError.value = null
      try {
        val textMediaType = "text/plain".toMediaTypeOrNull()
        val epubMediaType = "application/epub+zip".toMediaTypeOrNull()
        val lower = filename.lowercase()
        val safeFilename = if (lower.endsWith(".epub") || lower.endsWith(".zip")) filename else "$filename.epub"

        val bookIdBody = bookId.trim().takeIf { it.isNotEmpty() }?.toRequestBody(textMediaType)
        val volumeBody = volumeNumber.coerceAtLeast(1).toString().toRequestBody(textMediaType)
        val titleArBody = titleArabic.trim().toRequestBody(textMediaType)
        val titleEnBody = titleEnglish.trim().toRequestBody(textMediaType)
        val authorArBody = authorArabic.trim().toRequestBody(textMediaType)
        val authorEnBody = authorEnglish.trim().toRequestBody(textMediaType)

        val fileRequestBody = epubBytes.toRequestBody(epubMediaType)
        val filePart = MultipartBody.Part.createFormData("file", safeFilename, fileRequestBody)

        val response = ApiClient.service.uploadBookEpub(
          bookId = bookIdBody,
          volumeNumber = volumeBody,
          titleArabic = titleArBody,
          titleEnglish = titleEnBody,
          authorArabic = authorArBody,
          authorEnglish = authorEnBody,
          file = filePart
        )

        if (response.isSuccessful && response.body() != null) {
          val uploadDto = response.body()!!
          fetchBooksFromApi()
          fetchIndexedBooksFromApi()
          fetchNarratorsFromApi()
          Result.success(uploadDto)
        } else {
          val msg = formatHttpError(response.code(), "Uploading Search EPUB")
          _networkError.value = msg
          Result.failure(Exception(msg))
        }
      } catch (e: Exception) {
        val msg = formatNetworkException(e, "Uploading Search EPUB")
        _networkError.value = msg
        Result.failure(e)
      } finally {
        _isLoading.value = false
      }
    }
  }

  suspend fun uploadLibraryPdfVolume(
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    pdfBytes: ByteArray
  ): Result<ApiBookVolume> {
    if (pdfBytes.isEmpty()) {
      val msg = "Selected PDF file is empty."
      _networkError.value = msg
      return Result.failure(IllegalArgumentException(msg))
    }
    return withContext(Dispatchers.IO) {
      _isLoading.value = true
      _networkError.value = null
      try {
        val textMediaType = "text/plain".toMediaTypeOrNull()
        val pdfMediaType = "application/pdf".toMediaTypeOrNull()
        val safeFilename = if (filename.lowercase().endsWith(".pdf")) filename else "$filename.pdf"

        val bookIdBody = bookId.trim().takeIf { it.isNotEmpty() }?.toRequestBody(textMediaType)
        val volumeBody = volumeNumber.coerceAtLeast(1).toString().toRequestBody(textMediaType)
        val titleArBody = titleArabic.trim().toRequestBody(textMediaType)
        val titleEnBody = titleEnglish.trim().toRequestBody(textMediaType)
        val authorArBody = authorArabic.trim().toRequestBody(textMediaType)
        val authorEnBody = authorEnglish.trim().toRequestBody(textMediaType)

        val fileRequestBody = pdfBytes.toRequestBody(pdfMediaType)
        val filePart = MultipartBody.Part.createFormData("file", safeFilename, fileRequestBody)

        val response = ApiClient.service.uploadCustomerLibraryPdf(
          bookId = bookIdBody,
          volumeNumber = volumeBody,
          titleArabic = titleArBody,
          titleEnglish = titleEnBody,
          authorArabic = authorArBody,
          authorEnglish = authorEnBody,
          file = filePart
        )

        if (response.isSuccessful && response.body() != null) {
          val volDto = response.body()!!
          fetchCustomerLibrary()
          Result.success(volDto)
        } else {
          val msg = formatHttpError(response.code(), "Uploading Customer Library PDF")
          _networkError.value = msg
          Result.failure(Exception(msg))
        }
      } catch (e: Exception) {
        val msg = formatNetworkException(e, "Uploading Customer Library PDF")
        _networkError.value = msg
        Result.failure(e)
      } finally {
        _isLoading.value = false
      }
    }
  }

  // -------------------------------------------------------------
  // Bookmarks Network Operations
  // -------------------------------------------------------------
  suspend fun refreshBookmarksFromApi(): Result<Set<String>> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.listBookmarks()
      if (response.isSuccessful) {
        val bookmarkedIds = response.body().orEmpty().map { it.narratorId }.toSet()
        _narrators.update { list ->
          list.map { it.copy(isBookmarked = bookmarkedIds.contains(it.id)) }
        }
        _userProfile.update { it.copy(bookmarksCount = bookmarkedIds.size) }
        Result.success(bookmarkedIds)
      } else {
        Result.failure(Exception(formatHttpError(response.code(), "Fetching bookmarks")))
      }
    } catch (e: Exception) {
      Result.failure(e)
    }
  }

  suspend fun toggleBookmarkApi(narratorId: String, willBeBookmarked: Boolean? = null) = withContext(Dispatchers.IO) {
    val current = _narrators.value.find { it.id == narratorId } ?: return@withContext
    val targetBookmarked = willBeBookmarked ?: !current.isBookmarked

    if (willBeBookmarked == null) {
      toggleBookmark(narratorId)
    }

    try {
      val response = if (targetBookmarked) {
        ApiClient.service.addBookmark(BookmarkCreateDto(narratorId = narratorId))
      } else {
        ApiClient.service.removeBookmark(narratorId = narratorId)
      }
      if (!response.isSuccessful) {
        // Revert optimistic update if server rejected it
        toggleBookmark(narratorId)
        _networkError.value = formatHttpError(response.code(), "Updating bookmark")
      }
    } catch (e: Exception) {
      _networkError.value = formatNetworkException(e, "Updating bookmark")
    }
  }

  fun toggleBookmark(narratorId: String): Boolean {
    var nowBookmarked = false
    _narrators.update { list ->
      list.map { narrator ->
        if (narrator.id == narratorId) {
          nowBookmarked = !narrator.isBookmarked
          narrator.copy(isBookmarked = nowBookmarked)
        } else {
          narrator
        }
      }
    }
    val count = _narrators.value.count { it.isBookmarked }
    _userProfile.update { it.copy(bookmarksCount = count) }
    return nowBookmarked
  }

  /**
   * Synchronizes per-user Firestore Favorites into repository state so bookmarked narrators
   * are always immediately retrievable across restarts and devices.
   */
  fun syncFirestoreFavorites(favorites: List<com.example.data.firebase.FavoriteNarratorRecord>) {
    val favIdSet = favorites.map { it.narratorId.ifBlank { it.docId } }.toSet()
    _narrators.update { currentList ->
      val updatedExisting = currentList.map { narrator ->
        val safeId = com.example.data.firebase.UserSyncRepository.sanitizeFavoriteDocId(narrator.id)
        val isFav = favIdSet.contains(narrator.id) || favIdSet.contains(safeId)
        if (narrator.isBookmarked != isFav) narrator.copy(isBookmarked = isFav) else narrator
      }
      val existingIds = updatedExisting.flatMap { n ->
        listOf(n.id, com.example.data.firebase.UserSyncRepository.sanitizeFavoriteDocId(n.id))
      }.toSet()
      val missingStubs = favorites
        .filter { fav ->
          val fid = fav.narratorId.ifBlank { fav.docId }
          fid.isNotBlank() && fid !in existingIds
        }
        .map { it.toLightweightNarrator() }
      updatedExisting + missingStubs
    }
    val count = _narrators.value.count { it.isBookmarked }
    _userProfile.update { it.copy(bookmarksCount = count) }
  }

  // -------------------------------------------------------------
  // Search History Network Operations
  // -------------------------------------------------------------
  suspend fun refreshSearchHistoryFromApi(): Result<List<SearchHistoryItem>> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.listSearchHistory()
      if (response.isSuccessful) {
        val mapped = response.body().orEmpty().map { item ->
          SearchHistoryItem(
            id = item.id,
            query = item.queryText,
            timestamp = "Synced",
            resultCount = item.resultsCount
          )
        }
        _searchHistory.value = mapped
        Result.success(mapped)
      } else {
        Result.failure(Exception(formatHttpError(response.code(), "Fetching search history")))
      }
    } catch (e: Exception) {
      Result.failure(e)
    }
  }

  suspend fun recordSearchHistoryApi(query: String, resultCount: Int) = withContext(Dispatchers.IO) {
    if (query.isBlank()) return@withContext
    addSearchHistory(query, resultCount)
    try {
      ApiClient.service.recordSearchHistory(
        SearchHistoryCreateDto(
          queryText = query.trim(),
          queryLanguage = if (query.any { it in '\u0600'..'\u06FF' }) "ar" else "en",
          resultsCount = resultCount
        )
      )
    } catch (_: Exception) {
      // Retain local session search entry if offline
    }
  }

  fun addSearchHistory(query: String, resultCount: Int) {
    if (query.isBlank()) return
    val newItem = SearchHistoryItem(
      id = "h_${System.currentTimeMillis()}",
      query = query.trim(),
      timestamp = "Just now",
      resultCount = resultCount
    )
    _searchHistory.update { existing ->
      listOf(newItem) + existing.filterNot { it.query.equals(query.trim(), ignoreCase = true) }
    }
  }

  suspend fun clearSearchHistoryApi() = withContext(Dispatchers.IO) {
    clearSearchHistory()
    try {
      val response = ApiClient.service.clearSearchHistory()
      if (!response.isSuccessful) {
        _networkError.value = formatHttpError(response.code(), "Clearing search history")
      }
    } catch (e: Exception) {
      _networkError.value = formatNetworkException(e, "Clearing search history")
    }
  }

  fun clearSearchHistory() {
    _searchHistory.value = emptyList()
  }

  // -------------------------------------------------------------
  // PDF Page Viewer Network Operations (No Fake Fallbacks)
  // -------------------------------------------------------------
  suspend fun fetchPdfPageView(bookId: String, volumeNumber: Int, pageNumber: Int): Result<PdfPageViewerData> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.getPdfPageView(bookId, volumeNumber, pageNumber)
      if (response.isSuccessful && response.body() != null) {
        val p = response.body()!!
        val data = PdfPageViewerData(
          bookId = p.bookId,
          bookTitleArabic = p.bookTitleArabic,
          bookTitleEnglish = p.bookTitleEnglish,
          volumeNumber = p.volumeNumber,
          pdfPageNumber = p.pdfPageNumber,
          printedPageNumber = p.printedPageNumber,
          pageTextArabic = p.pageTextArabic,
          pdfPageUrl = p.pdfPageUrl
        )
        _pdfViewerData.value = data
        Result.success(data)
      } else {
        val msg = formatHttpError(response.code(), "Loading PDF page $pageNumber")
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = formatNetworkException(e, "Loading PDF page $pageNumber")
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  fun dismissPdfViewer() {
    _pdfViewerData.value = null
  }

  fun openDigitalLibraryPdf(document: ActivePdfDocument) {
    _activePdfDocument.value = document
  }

  fun dismissDigitalLibraryPdf() {
    _activePdfDocument.value = null
  }

  /**
   * Downloads an image-based PDF volume from GCS signed URL or backend stream endpoint into
   * the app's private cache directory for rendering with [android.graphics.pdf.PdfRenderer].
   */
  suspend fun downloadDigitalLibraryPdf(
    cacheDir: java.io.File,
    document: ActivePdfDocument,
    forceRefresh: Boolean = false
  ): Result<java.io.File> = withContext(Dispatchers.IO) {
    val safeBookId = document.bookId.replace(Regex("[^A-Za-z0-9._-]"), "_")
    val pdfCacheDir = java.io.File(cacheDir, "digital_library_pdfs")
    val targetFile = java.io.File(pdfCacheDir, "${safeBookId}_vol_${document.volumeNumber}.pdf")

    if (!forceRefresh && ApiClient.isValidPdfFile(targetFile)) {
      return@withContext Result.success(targetFile)
    }

    val urlResult = ApiClient.resolvePdfDownloadUrl(
      bookId = document.bookId,
      volumeNumber = document.volumeNumber,
      rawPdfUrl = document.pdfUrl
    )
    val resolvedUrl = urlResult.getOrElse { err ->
      return@withContext Result.failure(err)
    }

    val downloadResult = ApiClient.downloadPdfToFile(resolvedUrl, targetFile)
    if (downloadResult.isSuccess) {
      return@withContext downloadResult
    }

    // Fallback: if a signed URL expired, retry via backend stream endpoint
    if (!document.pdfUrl.isNullOrBlank() && document.pdfUrl.startsWith("http")) {
      val fallbackUrl = ApiClient.resolvePdfDownloadUrl(
        bookId = document.bookId,
        volumeNumber = document.volumeNumber,
        rawPdfUrl = null
      ).getOrNull()
      if (fallbackUrl != null && fallbackUrl != resolvedUrl) {
        val fallbackResult = ApiClient.downloadPdfToFile(fallbackUrl, targetFile)
        if (fallbackResult.isSuccess) {
          return@withContext fallbackResult
        }
      }
    }

    downloadResult
  }

  fun getNarratorById(id: String): Narrator? {
    return _narrators.value.find { it.id == id }
  }

  // -------------------------------------------------------------
  // Gemini BYOK Network Operations (gemini-3.5-flash & gemini-3.5-flash-lite)
  // -------------------------------------------------------------
  suspend fun connectGeminiApi(
    apiKey: String,
    model: String = GeminiService.DEFAULT_MODEL
  ) = withContext(Dispatchers.IO) {
    val clean = apiKey.trim()
    if (clean.isEmpty()) return@withContext
    val resolvedModel = runCatching { GeminiService.resolveModel(model) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    connectGemini(clean, resolvedModel)
    try {
      val response = ApiClient.service.connectGeminiKey(
        GeminiConnectDto(apiKey = clean, modelName = resolvedModel)
      )
      if (response.isSuccessful && response.body() != null) {
        val status = response.body()!!
        val activeModel = status.selectedModel.takeIf { it in GeminiService.SUPPORTED_MODELS }
          ?: resolvedModel
        _geminiConfig.update {
          it.copy(
            maskedKey = status.maskedKey ?: it.maskedKey,
            isConnected = status.isConnected,
            isVerified = status.isVerified,
            selectedModel = activeModel,
            supportedModels = GeminiService.SUPPORTED_MODELS,
            totalRequests = status.totalRequests,
            estimatedTokens = status.totalTokens
          )
        }
      } else {
        // Keep local BYOK connection active so direct GeminiService verification can run
        _geminiConfig.update {
          it.copy(
            isConnected = true,
            selectedModel = resolvedModel,
            supportedModels = GeminiService.SUPPORTED_MODELS,
            verificationStatus = "UNVERIFIED",
            verificationMessage = "Key saved for direct BYOK verification on $resolvedModel."
          )
        }
      }
    } catch (_: Exception) {
      _geminiConfig.update {
        it.copy(
          isConnected = true,
          selectedModel = resolvedModel,
          supportedModels = GeminiService.SUPPORTED_MODELS,
          verificationStatus = "UNVERIFIED",
          verificationMessage = "Key saved for direct BYOK verification on $resolvedModel."
        )
      }
    }
  }

  suspend fun verifyGeminiApi() = withContext(Dispatchers.IO) {
    val current = _geminiConfig.value
    if (!current.isConnected || current.apiKey.isBlank()) return@withContext
    _geminiConfig.update { it.copy(isVerifying = true) }
    val targetModel = runCatching { GeminiService.resolveModel(current.selectedModel) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    try {
      // Sync selected model (e.g. gemini-3.5-flash or gemini-3.5-flash-lite) to backend session before verifying
      runCatching {
        ApiClient.service.connectGeminiKey(
          GeminiConnectDto(apiKey = current.apiKey, modelName = targetModel)
        )
      }
      val response = ApiClient.service.verifyGeminiKey()
      if (response.isSuccessful && response.body() != null) {
        val v = response.body()!!
        val needsDirectFallback = !v.success && (
          v.message.contains("empty response", ignoreCase = true) ||
            v.status.equals("INVALID_MODEL", ignoreCase = true) ||
            v.status.equals("ERROR", ignoreCase = true)
          )
        if (!needsDirectFallback) {
          _geminiConfig.update {
            it.copy(
              isVerifying = false,
              isVerified = v.success,
              selectedModel = targetModel,
              supportedModels = GeminiService.SUPPORTED_MODELS,
              verificationStatus = v.status,
              verificationMessage = v.message,
              totalRequests = it.totalRequests + 1
            )
          }
          return@withContext
        }
      }
    } catch (_: Exception) {
      // Fallback to direct BYOK GeminiService verification below
    }

    val directResult = geminiService.verifyConnection(
      apiKey = current.apiKey,
      modelName = targetModel
    )
    _geminiConfig.update {
      it.copy(
        isVerifying = false,
        isVerified = directResult.success,
        selectedModel = directResult.modelUsed,
        supportedModels = GeminiService.SUPPORTED_MODELS,
        verificationStatus = directResult.status,
        verificationMessage = directResult.message,
        totalRequests = it.totalRequests + 1
      )
    }
  }

  suspend fun disconnectGeminiApi() = withContext(Dispatchers.IO) {
    disconnectGemini()
    try {
      ApiClient.service.disconnectGeminiKey()
    } catch (_: Exception) {
      // Local key already wiped
    }
  }

  fun connectGemini(apiKey: String, model: String = GeminiService.DEFAULT_MODEL) {
    val clean = apiKey.trim()
    if (clean.isEmpty()) return
    val resolvedModel = runCatching { GeminiService.resolveModel(model) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    val masked = GeminiService.maskApiKey(clean)
    _geminiConfig.update {
      it.copy(
        apiKey = clean,
        maskedKey = masked,
        isConnected = true,
        isVerified = false,
        selectedModel = resolvedModel,
        supportedModels = GeminiService.SUPPORTED_MODELS,
        verificationStatus = "UNVERIFIED",
        verificationMessage = "API key connected for $resolvedModel. Verifying..."
      )
    }
  }

  fun disconnectGemini() {
    _geminiConfig.update {
      GeminiConfig(
        selectedModel = GeminiService.DEFAULT_MODEL,
        supportedModels = GeminiService.SUPPORTED_MODELS,
        verificationStatus = "NOT_CONFIGURED",
        verificationMessage = "No API key configured. Bring your own key from Google AI Studio."
      )
    }
  }

  fun selectGeminiModel(model: String) {
    if (model in GeminiService.SUPPORTED_MODELS) {
      _geminiConfig.update {
        it.copy(
          selectedModel = model,
          supportedModels = GeminiService.SUPPORTED_MODELS
        )
      }
    }
  }

  suspend fun translateToEnglishApi(evaluation: Evaluation): Result<AiFeatureResult> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.translateEnglish(
        GeminiTranslateReqDto(
          arabicText = evaluation.statementArabic,
          targetLanguage = "english",
          contextNotes = "Scholar: ${evaluation.scholarNameEnglish}, Source: ${evaluation.bookTitleEnglish}"
        )
      )
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        recordAiRequest(45)
        return@withContext Result.success(
          AiFeatureResult(
            title = "English Translation • ${evaluation.scholarNameEnglish}",
            originalArabicQuote = body.originalArabic,
            aiContent = body.translatedText,
            targetLanguage = "English",
            modelUsed = body.modelUsed,
            disclaimer = body.disclaimer
          )
        )
      }
    } catch (_: Exception) {
      // Fall through to direct BYOK GeminiService when user key is present
    }

    val byokKey = _geminiConfig.value.apiKey
    val activeModel = runCatching { GeminiService.resolveModel(_geminiConfig.value.selectedModel) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    if (byokKey.isNotBlank()) {
      val direct = geminiService.translatePassage(
        apiKey = byokKey,
        evaluation = evaluation,
        targetLanguage = "english",
        modelName = activeModel
      )
      if (direct.isSuccess) recordAiRequest(45)
      return@withContext direct
    }

    Result.failure(Exception("Connect a Gemini API key in Settings (or use 100% Offline ML Kit Translation directly on the card)."))
  }

  suspend fun translateToRomanUrduApi(evaluation: Evaluation): Result<AiFeatureResult> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.translateRomanUrdu(
        GeminiTranslateReqDto(
          arabicText = evaluation.statementArabic,
          targetLanguage = "roman_urdu",
          contextNotes = "Scholar: ${evaluation.scholarNameEnglish}, Source: ${evaluation.bookTitleEnglish}"
        )
      )
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        recordAiRequest(45)
        return@withContext Result.success(
          AiFeatureResult(
            title = "Roman Urdu Translation • ${evaluation.scholarNameEnglish}",
            originalArabicQuote = body.originalArabic,
            aiContent = body.translatedText,
            targetLanguage = "Roman Urdu",
            modelUsed = body.modelUsed,
            disclaimer = body.disclaimer
          )
        )
      }
    } catch (_: Exception) {
      // Fall through to direct BYOK GeminiService when user key is present
    }

    val byokKey = _geminiConfig.value.apiKey
    val activeModel = runCatching { GeminiService.resolveModel(_geminiConfig.value.selectedModel) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    if (byokKey.isNotBlank()) {
      val direct = geminiService.translatePassage(
        apiKey = byokKey,
        evaluation = evaluation,
        targetLanguage = "roman_urdu",
        modelName = activeModel
      )
      if (direct.isSuccess) recordAiRequest(45)
      return@withContext direct
    }

    Result.failure(Exception("Connect a Gemini API key in Settings (or use 100% Offline ML Kit Translation directly on the card)."))
  }

  suspend fun explainTerminologyApi(termArabic: String, termEnglish: String): Result<AiFeatureResult> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.explainTerminology(
        GeminiTerminologyReqDto(termArabic = termArabic, termEnglish = termEnglish)
      )
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        recordAiRequest(60)
        val formatted = buildString {
          appendLine("Scholarly Level: ${body.scholarlyLevel}")
          appendLine("English Definition: ${body.definitionEnglish}")
          if (body.definitionRomanUrdu.isNotBlank()) {
            appendLine("Roman Urdu: ${body.definitionRomanUrdu}")
          }
          if (body.typicalApplication.isNotBlank()) {
            appendLine("Application: ${body.typicalApplication}")
          }
          if (body.classicalSourcesCited.isNotEmpty()) {
            append("Classical Sources: ${body.classicalSourcesCited.joinToString(", ")}")
          }
        }
        return@withContext Result.success(
          AiFeatureResult(
            title = "Terminology Analysis • $termArabic ($termEnglish)",
            originalArabicQuote = body.termArabic,
            aiContent = formatted,
            targetLanguage = "Academic English & Roman Urdu",
            modelUsed = body.modelUsed,
            disclaimer = body.disclaimer
          )
        )
      }
    } catch (_: Exception) {
      // Fall through to direct BYOK GeminiService
    }

    val byokKey = _geminiConfig.value.apiKey
    val activeModel = runCatching { GeminiService.resolveModel(_geminiConfig.value.selectedModel) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    if (byokKey.isNotBlank()) {
      val direct = geminiService.explainTerminology(
        apiKey = byokKey,
        termArabic = termArabic,
        termEnglish = termEnglish,
        modelName = activeModel
      )
      if (direct.isSuccess) recordAiRequest(60)
      return@withContext direct
    }

    Result.failure(Exception("Connect a Gemini API key in Settings to run terminology analysis on $activeModel."))
  }

  suspend fun explainPassageApi(evaluation: Evaluation): Result<AiFeatureResult> = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.explainPassage(
        GeminiPassageExplainReqDto(
          passageArabic = evaluation.statementArabic,
          scholarName = evaluation.scholarNameEnglish,
          bookTitle = evaluation.bookTitleEnglish,
          volume = evaluation.volume,
          page = evaluation.page
        )
      )
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        recordAiRequest(80)
        val formatted = buildString {
          if (body.historicalContext.isNotBlank()) {
            appendLine("Historical Context:")
            appendLine(body.historicalContext)
            appendLine()
          }
          appendLine("Detailed Explanation:")
          append(body.detailedExplanation)
        }
        return@withContext Result.success(
          AiFeatureResult(
            title = "Passage Explanation • ${evaluation.scholarNameEnglish}",
            originalArabicQuote = body.verbatimPassageArabic,
            aiContent = formatted,
            targetLanguage = "Scholarly English",
            modelUsed = body.modelUsed,
            disclaimer = body.disclaimer
          )
        )
      }
    } catch (_: Exception) {
      // Fall through to direct BYOK GeminiService
    }

    val byokKey = _geminiConfig.value.apiKey
    val activeModel = runCatching { GeminiService.resolveModel(_geminiConfig.value.selectedModel) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    if (byokKey.isNotBlank()) {
      val direct = geminiService.explainPassage(
        apiKey = byokKey,
        evaluation = evaluation,
        modelName = activeModel
      )
      if (direct.isSuccess) recordAiRequest(80)
      return@withContext direct
    }

    Result.failure(Exception("Connect a Gemini API key in Settings to run passage analysis on $activeModel."))
  }

  suspend fun structureEvidenceApi(narrator: Narrator): Result<AiFeatureResult> = withContext(Dispatchers.IO) {
    if (narrator.evaluations.isEmpty()) {
      return@withContext Result.failure(
        Exception("INSUFFICIENT VERIFIED EVIDENCE: No retrieved scholarly statements exist for ${narrator.nameEnglish}.")
      )
    }
    try {
      val passages = narrator.evaluations.map { ev ->
        mapOf(
          "scholar_name" to ev.scholarNameEnglish,
          "verdict_type" to ev.type.name,
          "passage_arabic" to ev.statementArabic,
          "book_title" to ev.bookTitleEnglish,
          "volume" to ev.volume.toString(),
          "page" to ev.page.toString()
        )
      }
      val response = ApiClient.service.structureEvidence(
        GeminiStructuredEvidenceReqDto(
          narratorNameArabic = narrator.nameArabic,
          narratorNameEnglish = narrator.nameEnglish,
          retrievedPassages = passages
        )
      )
      if (response.isSuccessful && response.body() != null) {
        val body = response.body()!!
        recordAiRequest(120)
        return@withContext Result.success(
          AiFeatureResult(
            title = "Structured Evidence Synthesis • ${narrator.nameEnglish}",
            originalArabicQuote = narrator.nameArabic,
            aiContent = body.synthesisSummary,
            targetLanguage = "Structured Academic Summary",
            modelUsed = body.modelUsed,
            disclaimer = body.disclaimer
          )
        )
      }
    } catch (_: Exception) {
      // Fall through to direct BYOK GeminiService
    }

    val byokKey = _geminiConfig.value.apiKey
    val activeModel = runCatching { GeminiService.resolveModel(_geminiConfig.value.selectedModel) }
      .getOrDefault(GeminiService.DEFAULT_MODEL)
    if (byokKey.isNotBlank()) {
      val direct = geminiService.structureEvidence(
        apiKey = byokKey,
        narrator = narrator,
        modelName = activeModel
      )
      if (direct.isSuccess) recordAiRequest(120)
      return@withContext direct
    }

    Result.failure(Exception("Connect a Gemini API key in Settings to run evidence synthesis on $activeModel."))
  }

  fun recordAiRequest(tokens: Int) {
    _geminiConfig.update {
      it.copy(
        totalRequests = it.totalRequests + 1,
        estimatedTokens = it.estimatedTokens + tokens
      )
    }
  }

  // -------------------------------------------------------------
  // DTO -> Domain Mappers (Preserves Individual Opinions Without Single Grade Fabrication)
  // -------------------------------------------------------------
  private fun mapApiNarrator(api: ApiNarrator): Narrator {
    val rawStatements = api.statements.ifEmpty { api.evaluations }
    val mappedEvals = rawStatements.map { ev ->
      val firstCit = ev.citations.firstOrNull()
      Evaluation(
        id = ev.id,
        scholarNameArabic = ev.scholarNameArabic,
        scholarNameEnglish = ev.scholarNameEnglish,
        type = when (ev.verdictType.uppercase()) {
          "CRITICISM", "JARH" -> EvaluationType.CRITICISM
          "NEUTRAL", "DISPUTED" -> EvaluationType.NEUTRAL
          else -> EvaluationType.PRAISE
        },
        statementArabic = ev.statementArabic,
        statementEnglish = ev.statementEnglish ?: "",
        statementRomanUrdu = ev.statementRomanUrdu ?: "",
        bookTitleArabic = firstCit?.bookId ?: "",
        bookTitleEnglish = firstCit?.bookId ?: "Indexed Classical Source",
        volume = firstCit?.volumeNumber ?: 1,
        page = firstCit?.printedPageNumber ?: firstCit?.pdfPageNumber ?: 1,
        verificationStatus = when ((firstCit?.verificationStatus ?: ev.verificationStatus)?.uppercase()) {
          "VERIFIED", "VERIFIED_SOURCE" -> SourceVerificationStatus.VERIFIED_SOURCE
          "NEEDS_REVIEW", "PENDING_REVIEW" -> SourceVerificationStatus.NEEDS_REVIEW
          else -> SourceVerificationStatus.UNVERIFIED_SOURCE
        },
        bookId = firstCit?.bookId ?: "",
        chapterTitle = "",
        printedPageNumber = firstCit?.printedPageNumber,
        pdfPageMappingStatus = if (firstCit?.printedPageNumber != null) "EXACT_MATCH" else "UNCERTAIN_MAPPING",
        pdfViewAvailable = true
      )
    }

    return Narrator(
      id = api.id,
      nameArabic = api.nameArabic,
      nameEnglish = api.nameEnglish,
      canonicalName = api.nameEnglish,
      kunya = api.kunyaArabic ?: api.kunyaEnglish ?: "",
      nasab = api.nasabArabic ?: "",
      alternativeNames = api.aliases.map { it.aliasArabic },
      generation = api.generation ?: "Classical Narrator",
      generationArabic = api.generation ?: "راوٍ في كتب التراجم",
      overallGradeArabic = api.overallGradeArabic ?: "تُراجع أقوال النقاد تفصيلاً",
      overallGradeEnglish = api.overallGradeEnglish ?: "See Individual Scholarly Assessments",
      overallGradeRomanUrdu = api.overallGradeEnglish ?: "Aimma ke aqwal dekhein",
      deathYearHijri = api.deathYearHijri,
      biographyEnglish = api.biography ?: "No biographical summary recorded in database.",
      biographyArabic = api.biography ?: "لم يُسجل ملخص ترجمة إضافي في قاعدة البيانات.",
      biographyRomanUrdu = api.biography ?: "Database me izafi tarjuma darj nahi.",
      isBookmarked = false,
      evaluations = mappedEvals
    )
  }

  private fun mapApiNarratorWithReferences(
    api: ApiNarrator,
    references: List<ApiBookReferenceItem>
  ): Narrator {
    val base = mapApiNarrator(api)
    if (base.evaluations.isNotEmpty() || references.isEmpty()) {
      return base
    }
    val refEvals = references.mapIndexed { index, ref ->
      Evaluation(
        id = "${api.id}_ref_$index",
        scholarNameArabic = ref.scholarNameArabic ?: "مؤلف المصدر",
        scholarNameEnglish = ref.scholarNameEnglish ?: "Source Author",
        type = when (ref.verdictType?.uppercase()) {
          "CRITICISM", "JARH" -> EvaluationType.CRITICISM
          "NEUTRAL", "DISPUTED" -> EvaluationType.NEUTRAL
          else -> EvaluationType.PRAISE
        },
        statementArabic = ref.originalArabicPassage,
        statementEnglish = ref.highlightedSnippet,
        statementRomanUrdu = "",
        bookTitleArabic = ref.bookTitleArabic,
        bookTitleEnglish = ref.bookTitleEnglish,
        volume = ref.volumeNumber,
        page = ref.printedPageNumber ?: ref.pdfPageNumber,
        verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE,
        bookId = ref.bookId,
        chapterTitle = ref.chapterTitle ?: "",
        printedPageNumber = ref.printedPageNumber,
        pdfPageMappingStatus = ref.pdfPageMappingStatus,
        pdfViewAvailable = ref.pdfViewAvailable
      )
    }
    return base.copy(evaluations = refEvals)
  }
}
