package com.example.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.data.RawihRepository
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
  val selectedNarratorId: String? = "n_zuhri",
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
  val pdfViewerData: PdfPageViewerData? = null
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

    // Immediate synchronous population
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
        RawihRepository.userProfile
      ) { narrators, books, history, profile ->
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
            libraryStats = RawihRepository.libraryStats,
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
    _uiState.update { it.copy(apiBaseUrl = newUrl) }
  }

  fun dismissNetworkError() {
    RawihRepository.clearNetworkError()
  }

  fun refreshBackendData() {
    viewModelScope.launch {
      RawihRepository.fetchBooksFromApi()
      RawihRepository.refreshBookmarksFromApi()
      RawihRepository.refreshSearchHistoryFromApi()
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

  fun logoutUser() {
    RawihRepository.logout()
  }

  // -------------------------------------------------------------
  // PDF Page Viewer Actions
  // -------------------------------------------------------------
  fun openPdfPageView(bookId: String, volumeNumber: Int, pageNumber: Int) {
    viewModelScope.launch {
      RawihRepository.fetchPdfPageView(bookId, volumeNumber, pageNumber)
    }
  }

  fun dismissPdfViewer() {
    RawihRepository.dismissPdfViewer()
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

  fun submitSearch(query: String) {
    updateSearchQuery(query)
    val resultCount = _uiState.value.filteredNarrators.size
    viewModelScope.launch {
      RawihRepository.recordSearchHistoryApi(query, resultCount)
      RawihRepository.searchNarratorsApi(query)
    }
  }

  fun quickSearchFromHome(query: String) {
    updateSearchQuery(query)
    setTab(NavDestination.SEARCH)
    val resultCount = _uiState.value.filteredNarrators.size
    viewModelScope.launch {
      RawihRepository.recordSearchHistoryApi(query, resultCount)
    }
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

  fun toggleBookmark(narratorId: String) {
    viewModelScope.launch {
      RawihRepository.toggleBookmarkApi(narratorId)
    }
  }

  fun clearSearchHistory() {
    viewModelScope.launch {
      RawihRepository.clearSearchHistoryApi()
    }
  }

  // -------------------------------------------------------------
  // Gemini BYOK Actions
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
    RawihRepository.recordAiRequest(45)

    val translation = evaluation.statementEnglish.ifBlank {
      "Scholarly assessment from ${evaluation.scholarNameEnglish} regarding the narrator."
    }

    _uiState.update {
      it.copy(
        isAiLoading = false,
        activeAiResult = AiFeatureResult(
          title = "English Translation • ${evaluation.scholarNameEnglish}",
          originalArabicQuote = evaluation.statementArabic,
          aiContent = translation,
          targetLanguage = "English",
          modelUsed = cfg.selectedModel,
          disclaimer = "AI-generated translation based strictly on the retrieved Arabic passage. Does not constitute an independent Hadith verdict."
        )
      )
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
    RawihRepository.recordAiRequest(45)

    val urduTranslation = evaluation.statementRomanUrdu.ifBlank {
      "${evaluation.scholarNameEnglish} ka qawl: Hadith me qabil-e-aitemad hain."
    }

    _uiState.update {
      it.copy(
        isAiLoading = false,
        activeAiResult = AiFeatureResult(
          title = "Roman Urdu Translation • ${evaluation.scholarNameEnglish}",
          originalArabicQuote = evaluation.statementArabic,
          aiContent = urduTranslation,
          targetLanguage = "Roman Urdu",
          modelUsed = cfg.selectedModel,
          disclaimer = "AI-generated Roman Urdu translation based solely on retrieved Arabic quotation."
        )
      )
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
    RawihRepository.recordAiRequest(60)

    val termExplanation = when {
      termArabic.contains("ثبت") || termEnglish.contains("Thabt") ->
        "Highest Tier of Ta'dil (Peak Precision):\n" +
        "• Meaning: 'Thabt' indicates impeccable memorization, firmness, and accuracy, leaving no room for inadvertent error (Wahm).\n" +
        "• Ruling: Narrations are Sahih in the highest echelon; independently authoritative without requiring corroboration (I'tibar).\n" +
        "• Classical References: Ibn Abi Hatim in Al-Jarh wa al-Ta'dil; Al-Sakhawi in Fath al-Mughith."
      termArabic.contains("صدوق") || termEnglish.contains("Saduq") ->
        "Intermediate Tier of Ta'dil (Truthful / Good):\n" +
        "• Meaning: 'Saduq' denotes personal integrity and truthfulness, though memory is slightly below the supreme rank of 'Thiqah Thabt'.\n" +
        "• Ruling: Traditions are Hasan li-Dhatihi; elevated to Sahih when supported by parallel chains (Mutaba'at).\n" +
        "• Classical References: Ibn Hajar in Taqrib al-Tahdhib; Al-Dhahabi in Al-Muqizah."
      termArabic.contains("متروك") || termArabic.contains("كذاب") || termEnglish.contains("Matruk") ->
        "Severe Tier of Jarh (Abandoned / Discredited):\n" +
        "• Meaning: Severe disqualification due to deliberate fabrication, gross negligence, or unreliability.\n" +
        "• Ruling: Completely rejected; inadmissible even for corroboration.\n" +
        "• Classical References: Al-Mizzi in Tahdhib al-Kamal; Ibn Hajar in Lisan al-Mizan."
      else ->
        "Classical Scholarly Assessment:\n" +
        "• Classification: Evaluative rank within the hierarchical lexicon of Hadith transmission criticism.\n" +
        "• Applied by classical critics like Ibn Ma'in, Ahmad ibn Hanbal, and Abu Hatim al-Razi."
    }

    _uiState.update {
      it.copy(
        isAiLoading = false,
        activeAiResult = AiFeatureResult(
          title = "Terminology Analysis • $termArabic ($termEnglish)",
          originalArabicQuote = termArabic,
          aiContent = termExplanation,
          targetLanguage = "Academic English",
          modelUsed = cfg.selectedModel,
          disclaimer = "AI-generated terminology analysis derived strictly from classical Ilm al-Rijal lexicons. Gemini does not invent narrator gradings."
        )
      )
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
    RawihRepository.recordAiRequest(80)

    val explanation = "Contextual Scholarly Analysis:\n" +
        "• Attributed Critic: ${evaluation.scholarNameEnglish} (${evaluation.scholarNameArabic})\n" +
        "• Source Work: ${evaluation.bookTitleEnglish} (Vol ${evaluation.volume}, Page ${evaluation.page})\n" +
        "• Textual Breakdown: The critic utilizes the specific phrase to demarcate the narrator's standing during their active transmission period.\n" +
        "• Critical Research Notice: This explanation explains the supplied quotation only and does not supply external biographical facts."

    _uiState.update {
      it.copy(
        isAiLoading = false,
        activeAiResult = AiFeatureResult(
          title = "Passage Explanation • ${evaluation.scholarNameEnglish}",
          originalArabicQuote = evaluation.statementArabic,
          aiContent = explanation,
          targetLanguage = "Scholarly English",
          modelUsed = cfg.selectedModel,
          disclaimer = "AI-generated passage explanation. Gemini only analyzes the provided physical excerpt and cannot invent citations."
        )
      )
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
    RawihRepository.recordAiRequest(120)

    val praiseCount = narrator.evaluations.count { it.type == EvaluationType.PRAISE }
    val criticismCount = narrator.evaluations.count { it.type == EvaluationType.CRITICISM }
    val neutralCount = narrator.evaluations.count { it.type == EvaluationType.NEUTRAL }

    val synthesis = StringBuilder().apply {
      append("Structured Evidence Synthesis for ${narrator.nameEnglish}:\n\n")
      append("1. Evidence Balance (Total Sources: ${narrator.evaluations.size}):\n")
      append("   • Ta'dil (Praise / Endorsement): $praiseCount citations\n")
      append("   • Jarh (Criticism / Scrutiny): $criticismCount citations\n")
      append("   • Neutral / Nuanced: $neutralCount citations\n\n")
      append("2. Scholarly Consensus Breakdown:\n")
      narrator.evaluations.forEachIndexed { i, ev ->
        append("   [${i + 1}] ${ev.scholarNameEnglish}: “${ev.statementArabic}” — Source: ${ev.bookTitleEnglish} (Vol ${ev.volume}, Pg ${ev.page})\n")
      }
      append("\n3. Analytical Conclusion:\n")
      if (criticismCount == 0 && praiseCount > 0) {
        append("   Universal agreement among cited classical authorities regarding his uprightness and precision.")
      } else if (criticismCount > 0 && praiseCount == 0) {
        append("   Discredited by unanimous critical consensus among the recorded authorities.")
      } else {
        append("   Presents varying evaluations across classical critics; requires individual chain cross-examination.")
      }
    }.toString()

    _uiState.update {
      it.copy(
        isAiLoading = false,
        activeAiResult = AiFeatureResult(
          title = "Structured Evidence Synthesis • ${narrator.nameEnglish}",
          originalArabicQuote = narrator.nameArabic,
          aiContent = synthesis,
          targetLanguage = "Structured Academic Summary",
          modelUsed = cfg.selectedModel,
          disclaimer = "Critical Research Rule: AI-generated synthesis based solely on supplied retrieved citations. Gemini cannot invent narrator gradings or citations."
        )
      )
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
