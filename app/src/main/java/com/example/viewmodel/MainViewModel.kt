package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.data.RawihRepository
import com.example.data.local.DownloadState
import com.example.data.local.OfflineIndexStatus
import com.example.model.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class MainUiState(
  val currentTab: NavDestination = NavDestination.HOME,
  val currentLanguage: Language = Language.ENGLISH,
  val themeMode: ThemeMode = ThemeMode.DARK,
  val searchQuery: String = "",
  val selectedNarratorId: String? = null,
  val allNarrators: List<Narrator> = emptyList(),
  val filteredNarrators: List<Narrator> = emptyList(),
  val bookmarkedNarrators: List<Narrator> = emptyList(),
  val books: List<IslamicBook> = emptyList(),
  val searchHistory: List<SearchHistoryItem> = emptyList(),
  val userProfile: UserProfile? = null,
  val libraryStats: LibraryStats = RawihRepository.libraryStats,
  val methodologyTiers: List<MethodologyTier> = emptyList(),
  val selectedGenerationFilter: String? = null,
  val geminiConfig: GeminiConfig = GeminiConfig(),
  val activeAiResult: AiFeatureResult? = null,
  val isAiLoading: Boolean = false,
  val aiErrorMessage: String? = null,
  // Network and Backend State
  val isLoading: Boolean = false,
  val networkError: String? = null,
  val apiBaseUrl: String = RawihRepository.apiBaseUrl.value,
  val pdfViewerData: PdfPageViewerData? = null,
  val uploadStatusMessage: String? = null,
  val customerLibrary: List<CustomerLibraryBook> = emptyList(),
  val digitalLibraryVolumes: List<DigitalLibraryVolumeItem> = emptyList(),
  val isDigitalLibraryLoading: Boolean = false,
  val digitalLibraryError: String? = null,
  val activePdfDocument: ActivePdfDocument? = null,
  // Deterministic Neon Search Engine State (Zero Hardcoded Books)
  val indexedBooks: List<IndexedBookInfo> = emptyList(),
  val selectedBookTitleFilter: String? = null,
  val citationResults: List<CitationResult> = emptyList(),
  val primaryBiographies: List<CitationResult> = emptyList(),
  val scholarlyMentions: List<CitationResult> = emptyList(),
  val citationSearchSummary: CitationSearchSummary? = null,
  val isWakingServer: Boolean = false,
  val isSearchLoading: Boolean = false,
  // Standalone Offline SQLite FTS5 Library State
  val offlineIndexStatus: OfflineIndexStatus = OfflineIndexStatus(),
  val offlineDownloadState: DownloadState = DownloadState.Idle
)

class MainViewModel : ViewModel() {

  private val _uiState = MutableStateFlow(MainUiState())
  val uiState: StateFlow<MainUiState> = _uiState.asStateFlow()

  init {
    val initialNarrators = RawihRepository.narrators.value
    val initialBooks = RawihRepository.books.value
    val initialHistory = RawihRepository.searchHistory.value
    val initialProfile = RawihRepository.userProfile.value
    val tiers = RawihRepository.methodologyTiers

    _uiState.update { state ->
      state.copy(
        allNarrators = initialNarrators,
        filteredNarrators = initialNarrators,
        bookmarkedNarrators = initialNarrators.filter { it.isBookmarked },
        books = initialBooks,
        searchHistory = initialHistory,
        userProfile = initialProfile,
        libraryStats = RawihRepository.libraryStats,
        methodologyTiers = tiers,
        selectedNarratorId = initialNarrators.firstOrNull()?.id,
        apiBaseUrl = RawihRepository.apiBaseUrl.value
      )
    }

    // Reactive subscription for background repository updates
    viewModelScope.launch {
      combine(
        RawihRepository.narrators,
        RawihRepository.books,
        RawihRepository.searchHistory,
        RawihRepository.userProfile,
        RawihRepository.libraryStatsFlow
      ) { narrators, books, history, profile, stats ->
        val currentQuery = _uiState.value.searchQuery
        val currentFilter = _uiState.value.selectedGenerationFilter
        val filtered = filterNarrators(narrators, currentQuery, currentFilter)
        val bookmarked = narrators.filter { it.isBookmarked }

        _uiState.update { state ->
          state.copy(
            allNarrators = narrators,
            filteredNarrators = filtered,
            bookmarkedNarrators = bookmarked,
            books = books,
            searchHistory = history,
            userProfile = profile,
            libraryStats = stats,
            methodologyTiers = RawihRepository.methodologyTiers,
            selectedNarratorId = if (filtered.none { it.id == state.selectedNarratorId }) {
              filtered.firstOrNull()?.id
            } else {
              state.selectedNarratorId
            }
          )
        }
      }.collect()
    }

    // Gemini BYOK subscription
    viewModelScope.launch {
      RawihRepository.geminiConfig.collect { config ->
        _uiState.update { it.copy(geminiConfig = config) }
      }
    }

    // Network Loading & Error subscriptions
    viewModelScope.launch {
      RawihRepository.isLoading.collect { loading ->
        _uiState.update { it.copy(isLoading = loading) }
      }
    }

    viewModelScope.launch {
      RawihRepository.networkError.collect { error ->
        _uiState.update { it.copy(networkError = error) }
      }
    }

    viewModelScope.launch {
      RawihRepository.pdfViewerData.collect { pdfData ->
        _uiState.update { it.copy(pdfViewerData = pdfData) }
      }
    }

    viewModelScope.launch {
      RawihRepository.apiBaseUrl.collect { url ->
        _uiState.update { it.copy(apiBaseUrl = url) }
      }
    }

    viewModelScope.launch {
      RawihRepository.customerLibrary.collect { library ->
        _uiState.update { it.copy(customerLibrary = library) }
      }
    }

    viewModelScope.launch {
      RawihRepository.digitalLibraryVolumes.collect { volumes ->
        _uiState.update { it.copy(digitalLibraryVolumes = volumes) }
      }
    }

    viewModelScope.launch {
      RawihRepository.isDigitalLibraryLoading.collect { loading ->
        _uiState.update { it.copy(isDigitalLibraryLoading = loading) }
      }
    }

    viewModelScope.launch {
      RawihRepository.digitalLibraryError.collect { err ->
        _uiState.update { it.copy(digitalLibraryError = err) }
      }
    }

    viewModelScope.launch {
      RawihRepository.activePdfDocument.collect { doc ->
        _uiState.update { it.copy(activePdfDocument = doc) }
      }
    }

    viewModelScope.launch {
      RawihRepository.indexedBooks.collect { indexed ->
        _uiState.update { state ->
          val validFilter = if (state.selectedBookTitleFilter != null &&
            indexed.none { it.bookTitle == state.selectedBookTitleFilter }
          ) {
            null
          } else {
            state.selectedBookTitleFilter
          }
          state.copy(
            indexedBooks = indexed,
            selectedBookTitleFilter = validFilter
          )
        }
      }
    }

    viewModelScope.launch {
      RawihRepository.citationResults.collect { citations ->
        _uiState.update { it.copy(citationResults = citations) }
      }
    }

    viewModelScope.launch {
      RawihRepository.primaryBiographies.collect { primary ->
        _uiState.update { it.copy(primaryBiographies = primary) }
      }
    }

    viewModelScope.launch {
      RawihRepository.scholarlyMentions.collect { mentions ->
        _uiState.update { it.copy(scholarlyMentions = mentions) }
      }
    }

    viewModelScope.launch {
      RawihRepository.citationSearchSummary.collect { summary ->
        _uiState.update { it.copy(citationSearchSummary = summary) }
      }
    }

    viewModelScope.launch {
      RawihRepository.isWakingServer.collect { waking ->
        _uiState.update { it.copy(isWakingServer = waking) }
      }
    }

    viewModelScope.launch {
      RawihRepository.isSearchLoading.collect { loading ->
        _uiState.update { it.copy(isSearchLoading = loading) }
      }
    }

    viewModelScope.launch {
      RawihRepository.offlineIndexStatus.collect { status ->
        _uiState.update { it.copy(offlineIndexStatus = status) }
      }
    }

    viewModelScope.launch {
      RawihRepository.offlineDownloadState.collect { dlState ->
        _uiState.update { it.copy(offlineDownloadState = dlState) }
      }
    }
  }

  fun setTab(tab: NavDestination) {
    _uiState.update { it.copy(currentTab = tab) }
  }

  fun setLanguage(language: Language) {
    _uiState.update { it.copy(currentLanguage = language) }
  }

  fun setThemeMode(mode: ThemeMode) {
    _uiState.update { it.copy(themeMode = mode) }
  }

  // -------------------------------------------------------------
  // Backend Configuration & Sync Actions
  // -------------------------------------------------------------
  fun updateApiBaseUrl(newUrl: String) {
    RawihRepository.updateBaseUrl(newUrl)
    _uiState.update { it.copy(apiBaseUrl = RawihRepository.apiBaseUrl.value) }
  }

  fun dismissNetworkError() {
    RawihRepository.clearNetworkError()
  }

  fun refreshBackendData() {
    viewModelScope.launch {
      RawihRepository.fetchIndexedBooksFromApi()
      RawihRepository.fetchBooksFromApi()
      RawihRepository.fetchCustomerLibrary()
      RawihRepository.fetchNarratorsFromApi()
      if (_uiState.value.userProfile?.isLoggedIn == true) {
        RawihRepository.refreshBookmarksFromApi()
        RawihRepository.refreshSearchHistoryFromApi()
      }
    }
  }

  fun refreshIndexedBooks() {
    viewModelScope.launch {
      RawihRepository.fetchIndexedBooksFromApi()
    }
  }

  fun downloadOrUpdateOfflineIndex(forceRedownload: Boolean = false) {
    viewModelScope.launch {
      RawihRepository.downloadOrUpdateOfflineIndex(forceRedownload = forceRedownload)
    }
  }

  fun refreshCustomerLibrary() {
    viewModelScope.launch {
      RawihRepository.fetchCustomerLibrary()
    }
  }

  // -------------------------------------------------------------
  // User Authentication Actions
  // -------------------------------------------------------------
  fun loginUser(email: String, pass: String) {
    viewModelScope.launch {
      RawihRepository.login(email, pass)
    }
  }

  fun registerUser(email: String, pass: String, fullName: String) {
    viewModelScope.launch {
      RawihRepository.register(email, pass, fullName)
    }
  }

  fun loginWithFirebaseToken(idToken: String) {
    viewModelScope.launch {
      RawihRepository.loginWithFirebaseIdToken(idToken)
    }
  }

  fun checkBackendHealth() {
    viewModelScope.launch {
      RawihRepository.verifyBackendConnectivity()
    }
  }

  fun logoutUser() {
    RawihRepository.logout()
  }

  // -------------------------------------------------------------
  // PDF Page Viewer, Upload, & Processing Status Actions
  // -------------------------------------------------------------
  fun openPdfPageView(bookId: String, volumeNumber: Int, pageNumber: Int) {
    viewModelScope.launch {
      RawihRepository.fetchPdfPageView(bookId, volumeNumber, pageNumber)
    }
  }

  fun dismissPdfViewer() {
    RawihRepository.dismissPdfViewer()
  }

  fun openDigitalLibraryPdf(item: DigitalLibraryVolumeItem, startPage: Int = 1) {
    RawihRepository.openDigitalLibraryPdf(
      ActivePdfDocument(
        bookId = item.bookId,
        bookTitleArabic = item.titleArabic,
        bookTitleEnglish = item.titleEnglish,
        authorArabic = item.authorArabic,
        authorEnglish = item.authorEnglish,
        volumeNumber = item.volumeNumber,
        volumeTitle = item.volumeTitle,
        totalPagesHint = item.totalPages,
        initialPageNumber = startPage.coerceAtLeast(1),
        pdfUrl = item.pdfUrl,
        originalFilename = item.originalFilename
      )
    )
  }

  fun openDigitalLibraryPdfFromPageData(pdfData: PdfPageViewerData) {
    RawihRepository.dismissPdfViewer()
    RawihRepository.openDigitalLibraryPdf(
      ActivePdfDocument(
        bookId = pdfData.bookId,
        bookTitleArabic = pdfData.bookTitleArabic,
        bookTitleEnglish = pdfData.bookTitleEnglish,
        volumeNumber = pdfData.volumeNumber,
        volumeTitle = "Volume ${pdfData.volumeNumber}",
        initialPageNumber = pdfData.pdfPageNumber.coerceAtLeast(1),
        pdfUrl = pdfData.pdfPageUrl
      )
    )
  }

  fun dismissDigitalLibraryPdf() {
    RawihRepository.dismissDigitalLibraryPdf()
  }

  fun refreshBookStatus(bookId: String) {
    viewModelScope.launch {
      val res = RawihRepository.refreshBookProcessingStatus(bookId)
      res.onSuccess { statusDto ->
        val jobSuffix = statusDto.jobStatus?.let { " • Job: $it" } ?: ""
        val ocrSuffix = if (statusDto.ocrPagesProcessed > 0) " • OCR: ${statusDto.ocrPagesProcessed}p" else ""
        val reviewSuffix = if (statusDto.pagesNeedingManualReview > 0) " • Review: ${statusDto.pagesNeedingManualReview}p" else ""
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Book '${statusDto.titleEnglish}' status: ${statusDto.processingStatus}$jobSuffix (${statusDto.indexedVolumesCount}/${statusDto.totalVolumes} volumes indexed$ocrSuffix$reviewSuffix)"
          )
        }
      }
    }
  }

  fun refreshIndexingJobStatus(jobId: String) {
    viewModelScope.launch {
      val res = RawihRepository.fetchIndexingJobStatus(jobId)
      res.onSuccess { jobDto ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Job ${jobDto.id}: ${jobDto.status} (${jobDto.pagesProcessed}/${jobDto.totalPagesDetected} pages, OCR: ${jobDto.ocrPagesProcessed}, Manual review: ${jobDto.pagesNeedingManualReview}, Retries: ${jobDto.retryCount})"
          )
        }
      }
    }
  }

  fun retryIndexingJob(jobId: String) {
    viewModelScope.launch {
      val res = RawihRepository.retryIndexingJob(jobId)
      res.onSuccess { jobDto ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Retried Job ${jobDto.id}: ${jobDto.status} (${jobDto.pagesProcessed}/${jobDto.totalPagesDetected} pages indexed)"
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Job retry failed: ${err.message ?: "Unknown error"}"
          )
        }
      }
    }
  }

  fun uploadPdfVolume(
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    pdfBytes: ByteArray
  ) {
    viewModelScope.launch {
      val res = RawihRepository.uploadPdfVolume(
        bookId = bookId,
        volumeNumber = volumeNumber,
        titleArabic = titleArabic,
        titleEnglish = titleEnglish,
        authorArabic = authorArabic,
        authorEnglish = authorEnglish,
        filename = filename,
        pdfBytes = pdfBytes
      )
      res.onSuccess { dto ->
        val jobInfo = dto.jobId?.let { " [Job: $it (${dto.jobStatus})]" } ?: ""
        val ocrInfo = if (dto.ocrPagesProcessed > 0) ", OCR: ${dto.ocrPagesProcessed}" else ""
        val reviewInfo = if (dto.pagesNeedingManualReview > 0) ", Review: ${dto.pagesNeedingManualReview}" else ""
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Uploaded ${dto.bookTitleArabic} Vol. ${dto.volumeNumber}: ${dto.processingStatus} (${dto.validArabicPagesIndexed}/${dto.totalPagesInspected} pages indexed$ocrInfo$reviewInfo)$jobInfo"
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Upload failed: ${err.message ?: "Unknown error"}"
          )
        }
      }
    }
  }

  fun uploadEpubForSearch(
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    epubBytes: ByteArray
  ) {
    viewModelScope.launch {
      val res = RawihRepository.uploadEpubForSearch(
        bookId = bookId,
        volumeNumber = volumeNumber,
        titleArabic = titleArabic,
        titleEnglish = titleEnglish,
        authorArabic = authorArabic,
        authorEnglish = authorEnglish,
        filename = filename,
        epubBytes = epubBytes
      )
      res.onSuccess { dto ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Search EPUB indexed: ${dto.titleArabic.ifBlank { dto.titleEnglish }} Vol. ${dto.volumeNumber} (${dto.totalPagesIndexed} pages, ${dto.chaptersIndexed} chapters, ${dto.statementsExtracted} statements, backend: ${dto.storageBackend ?: "cloud"})"
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "EPUB upload failed: ${err.message ?: "Unknown error"}"
          )
        }
      }
    }
  }

  fun uploadLibraryPdfVolume(
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    pdfBytes: ByteArray
  ) {
    viewModelScope.launch {
      val res = RawihRepository.uploadLibraryPdfVolume(
        bookId = bookId,
        volumeNumber = volumeNumber,
        titleArabic = titleArabic,
        titleEnglish = titleEnglish,
        authorArabic = authorArabic,
        authorEnglish = authorEnglish,
        filename = filename,
        pdfBytes = pdfBytes
      )
      res.onSuccess { vol ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Reading PDF uploaded: ${vol.bookId} Vol. ${vol.volumeNumber} (${vol.totalPages} pages, ${vol.processingStatus}, backend: ${vol.storageBackend ?: "cloud"})"
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            uploadStatusMessage = "Library PDF upload failed: ${err.message ?: "Unknown error"}"
          )
        }
      }
    }
  }


  fun dismissUploadStatusMessage() {
    _uiState.update { it.copy(uploadStatusMessage = null) }
  }

  // -------------------------------------------------------------
  // Search & Filters Actions
  // -------------------------------------------------------------
  fun updateSearchQuery(query: String) {
    _uiState.update { state ->
      val filtered = filterNarrators(state.allNarrators, query, state.selectedGenerationFilter)
      state.copy(
        searchQuery = query,
        filteredNarrators = filtered,
        selectedNarratorId = if (filtered.none { it.id == state.selectedNarratorId }) {
          filtered.firstOrNull()?.id
        } else {
          state.selectedNarratorId
        }
      )
    }
  }

  fun selectBookTitleFilter(bookTitle: String?) {
    val cleanFilter = bookTitle?.trim()?.takeIf { it.isNotEmpty() }
    _uiState.update { it.copy(selectedBookTitleFilter = cleanFilter) }
    val activeQuery = _uiState.value.searchQuery.trim()
    if (activeQuery.isNotEmpty()) {
      submitSearch(activeQuery, forceRefresh = false)
    }
  }

  fun submitSearch(query: String, forceRefresh: Boolean = false) {
    updateSearchQuery(query)
    val cleanQuery = query.trim()
    val localMatchCount = _uiState.value.filteredNarrators.size
    if (cleanQuery.isNotEmpty()) {
      RawihRepository.addSearchHistory(cleanQuery, localMatchCount)
    }
    viewModelScope.launch {
      val bookFilter = _uiState.value.selectedBookTitleFilter
      val citationRes = RawihRepository.searchDeterministicCitations(
        query = cleanQuery,
        bookTitleFilter = bookFilter,
        forceRefresh = forceRefresh
      )
      val citationCount = citationRes.getOrNull()?.size ?: 0
      val finalCount = if (citationCount > 0) citationCount else _uiState.value.filteredNarrators.size
      if (cleanQuery.isNotEmpty()) {
        RawihRepository.recordSearchHistoryApi(cleanQuery, finalCount)
      }
    }
  }

  fun refreshActiveSearch() {
    val activeQuery = _uiState.value.searchQuery.trim()
    if (activeQuery.isNotEmpty()) {
      submitSearch(activeQuery, forceRefresh = true)
    } else {
      refreshIndexedBooks()
    }
  }

  fun quickSearchFromHome(query: String) {
    updateSearchQuery(query)
    setTab(NavDestination.SEARCH)
    submitSearch(query)
  }

  fun filterByGeneration(generation: String?) {
    _uiState.update { state ->
      val newFilter = if (state.selectedGenerationFilter == generation) null else generation
      val filtered = filterNarrators(state.allNarrators, state.searchQuery, newFilter)
      state.copy(
        selectedGenerationFilter = newFilter,
        filteredNarrators = filtered,
        selectedNarratorId = if (filtered.none { it.id == state.selectedNarratorId }) {
          filtered.firstOrNull()?.id
        } else {
          state.selectedNarratorId
        }
      )
    }
  }

  fun selectNarrator(narratorId: String) {
    _uiState.update { it.copy(selectedNarratorId = narratorId) }
  }

  fun toggleBookmark(narratorId: String): Boolean {
    val nowBookmarked = RawihRepository.toggleBookmark(narratorId)
    viewModelScope.launch {
      if (_uiState.value.userProfile?.isLoggedIn == true) {
        RawihRepository.toggleBookmarkApi(narratorId, willBeBookmarked = nowBookmarked)
      }
    }
    return nowBookmarked
  }

  fun syncFirestoreFavorites(favorites: List<com.example.data.firebase.FavoriteNarratorRecord>) {
    RawihRepository.syncFirestoreFavorites(favorites)
  }

  fun findNarratorById(narratorId: String): Narrator? {
    return _uiState.value.allNarrators.find { it.id == narratorId }
      ?: RawihRepository.getNarratorById(narratorId)
  }

  fun clearSearchHistory() {
    RawihRepository.clearSearchHistory()
    viewModelScope.launch {
      if (_uiState.value.userProfile?.isLoggedIn == true) {
        RawihRepository.clearSearchHistoryApi()
      }
    }
  }

  // -------------------------------------------------------------
  // Gemini BYOK Actions (Connected to Real Backend Endpoints)
  // -------------------------------------------------------------
  fun connectGeminiKey(apiKey: String, model: String) {
    viewModelScope.launch {
      RawihRepository.connectGeminiApi(apiKey, model)
    }
  }

  fun verifyGeminiConnection() {
    viewModelScope.launch {
      RawihRepository.verifyGeminiApi()
    }
  }

  fun disconnectGeminiKey() {
    viewModelScope.launch {
      RawihRepository.disconnectGeminiApi()
    }
    _uiState.update { it.copy(activeAiResult = null, aiErrorMessage = null) }
  }

  fun selectGeminiModel(model: String) {
    RawihRepository.selectGeminiModel(model)
  }

  fun dismissAiResult() {
    _uiState.update { it.copy(activeAiResult = null, aiErrorMessage = null) }
  }

  // AI Feature 1: Arabic to English Translation
  fun translatePassageToEnglish(evaluation: Evaluation) {
    val cfg = _uiState.value.geminiConfig
    if (!cfg.isConnected) {
      _uiState.update {
        it.copy(
          aiErrorMessage = "Gemini AI is optional. Connect your personal Google AI Studio API key in Settings to enable translations.",
          activeAiResult = null
        )
      }
      return
    }

    _uiState.update { it.copy(isAiLoading = true, aiErrorMessage = null) }
    viewModelScope.launch {
      val result = RawihRepository.translateToEnglishApi(evaluation)
      result.onSuccess { aiRes ->
        _uiState.update { it.copy(isAiLoading = false, activeAiResult = aiRes) }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isAiLoading = false,
            aiErrorMessage = err.message ?: "Translation request failed.",
            activeAiResult = null
          )
        }
      }
    }
  }

  // AI Feature 2: Arabic to Roman Urdu Translation
  fun translatePassageToRomanUrdu(evaluation: Evaluation) {
    val cfg = _uiState.value.geminiConfig
    if (!cfg.isConnected) {
      _uiState.update {
        it.copy(
          aiErrorMessage = "Gemini AI is optional. Connect your personal Google AI Studio API key in Settings to enable translations.",
          activeAiResult = null
        )
      }
      return
    }

    _uiState.update { it.copy(isAiLoading = true, aiErrorMessage = null) }
    viewModelScope.launch {
      val result = RawihRepository.translateToRomanUrduApi(evaluation)
      result.onSuccess { aiRes ->
        _uiState.update { it.copy(isAiLoading = false, activeAiResult = aiRes) }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isAiLoading = false,
            aiErrorMessage = err.message ?: "Roman Urdu translation request failed.",
            activeAiResult = null
          )
        }
      }
    }
  }

  // AI Feature 3: Explanation of Jarh wa Ta'dil Terminology
  fun explainHadithTerminology(termArabic: String, termEnglish: String) {
    val cfg = _uiState.value.geminiConfig
    if (!cfg.isConnected) {
      _uiState.update {
        it.copy(
          aiErrorMessage = "Gemini AI is optional. Connect your personal Google AI Studio API key in Settings to enable terminology analysis.",
          activeAiResult = null
        )
      }
      return
    }

    _uiState.update { it.copy(isAiLoading = true, aiErrorMessage = null) }
    viewModelScope.launch {
      val result = RawihRepository.explainTerminologyApi(termArabic, termEnglish)
      result.onSuccess { aiRes ->
        _uiState.update { it.copy(isAiLoading = false, activeAiResult = aiRes) }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isAiLoading = false,
            aiErrorMessage = err.message ?: "Terminology explanation request failed.",
            activeAiResult = null
          )
        }
      }
    }
  }

  // AI Feature 4: Explanation of Retrieved Scholarly Passages
  fun explainScholarlyPassage(evaluation: Evaluation) {
    val cfg = _uiState.value.geminiConfig
    if (!cfg.isConnected) {
      _uiState.update {
        it.copy(
          aiErrorMessage = "Gemini AI is optional. Connect your personal Google AI Studio API key in Settings to enable passage analysis.",
          activeAiResult = null
        )
      }
      return
    }

    _uiState.update { it.copy(isAiLoading = true, aiErrorMessage = null) }
    viewModelScope.launch {
      val result = RawihRepository.explainPassageApi(evaluation)
      result.onSuccess { aiRes ->
        _uiState.update { it.copy(isAiLoading = false, activeAiResult = aiRes) }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isAiLoading = false,
            aiErrorMessage = err.message ?: "Passage explanation request failed.",
            activeAiResult = null
          )
        }
      }
    }
  }

  // AI Feature 5: Structured Presentation of Evidence
  fun generateStructuredNarratorEvidence(narrator: Narrator) {
    val cfg = _uiState.value.geminiConfig
    if (!cfg.isConnected) {
      _uiState.update {
        it.copy(
          aiErrorMessage = "Gemini AI is optional. Connect your personal Google AI Studio API key in Settings to view structured evidence synthesis.",
          activeAiResult = null
        )
      }
      return
    }

    _uiState.update { it.copy(isAiLoading = true, aiErrorMessage = null) }
    viewModelScope.launch {
      val result = RawihRepository.structureEvidenceApi(narrator)
      result.onSuccess { aiRes ->
        _uiState.update { it.copy(isAiLoading = false, activeAiResult = aiRes) }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isAiLoading = false,
            aiErrorMessage = err.message ?: "Structured evidence request failed.",
            activeAiResult = null
          )
        }
      }
    }
  }

  private fun filterNarrators(
    narrators: List<Narrator>,
    query: String,
    generationFilter: String?
  ): List<Narrator> {
    return narrators.filter { narrator ->
      val matchesQuery = query.isBlank() ||
          narrator.nameArabic.contains(query, ignoreCase = true) ||
          narrator.nameEnglish.contains(query, ignoreCase = true) ||
          narrator.kunya.contains(query, ignoreCase = true) ||
          narrator.overallGradeEnglish.contains(query, ignoreCase = true) ||
          narrator.overallGradeArabic.contains(query, ignoreCase = true) ||
          narrator.overallGradeRomanUrdu.contains(query, ignoreCase = true)

      val matchesGeneration = generationFilter == null || narrator.generation.contains(generationFilter, ignoreCase = true)

      matchesQuery && matchesGeneration
    }
  }
}
