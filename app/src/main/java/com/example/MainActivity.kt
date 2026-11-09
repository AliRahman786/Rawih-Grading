package com.example

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.model.NavDestination
import com.example.ui.components.AcademicTopBar
import com.example.ui.components.AdaptiveNavigationScaffold
import com.example.ui.screens.*
import com.example.ui.theme.RawihGradingTheme
import com.example.util.rememberWindowDimensions
import com.example.viewmodel.MainViewModel

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()

    setContent {
      val viewModel: MainViewModel = viewModel()
      val uiState by viewModel.uiState.collectAsState()
      val windowDimensions = rememberWindowDimensions()

      // Dynamically switch layout direction based on selected language (RTL for Arabic)
      val layoutDirection = if (uiState.currentLanguage.isRtl) {
        LayoutDirection.Rtl
      } else {
        LayoutDirection.Ltr
      }

      CompositionLocalProvider(LocalLayoutDirection provides layoutDirection) {
        RawihGradingTheme(themeMode = uiState.themeMode) {
          Surface(
            modifier = Modifier.fillMaxSize()
          ) {
            AdaptiveNavigationScaffold(
              currentTab = uiState.currentTab,
              onTabSelected = { viewModel.setTab(it) },
              language = uiState.currentLanguage,
              windowDimensions = windowDimensions,
              topBar = {
                AcademicTopBar(
                  language = uiState.currentLanguage,
                  themeMode = uiState.themeMode,
                  onLanguageChange = { viewModel.setLanguage(it) },
                  onThemeModeChange = { viewModel.setThemeMode(it) }
                )
              }
            ) { _ ->
              when (uiState.currentTab) {
                NavDestination.HOME -> {
                  HomeScreen(
                    narrators = uiState.allNarrators,
                    searchHistory = uiState.searchHistory,
                    libraryStats = uiState.libraryStats,
                    language = uiState.currentLanguage,
                    windowDimensions = windowDimensions,
                    onNavigateToSearch = { query ->
                      viewModel.quickSearchFromHome(query)
                    },
                    onNavigateToLibrary = { viewModel.setTab(NavDestination.LIBRARY) },
                    onNavigateToHistory = { viewModel.setTab(NavDestination.HISTORY) },
                    onNarratorSelected = { narratorId ->
                      viewModel.selectNarrator(narratorId)
                      viewModel.setTab(NavDestination.SEARCH)
                    }
                  )
                }
                NavDestination.SEARCH -> {
                  NarratorResearchScreen(
                    narrators = uiState.filteredNarrators,
                    selectedNarratorId = uiState.selectedNarratorId,
                    searchQuery = uiState.searchQuery,
                    selectedGenerationFilter = uiState.selectedGenerationFilter,
                    language = uiState.currentLanguage,
                    windowDimensions = windowDimensions,
                    activeAiResult = uiState.activeAiResult,
                    isAiLoading = uiState.isAiLoading,
                    aiErrorMessage = uiState.aiErrorMessage,
                    onSearchQueryChange = { viewModel.updateSearchQuery(it) },
                    onSearchSubmit = { viewModel.submitSearch(it) },
                    onGenerationFilterChange = { viewModel.filterByGeneration(it) },
                    onNarratorSelected = { viewModel.selectNarrator(it) },
                    onToggleBookmark = { viewModel.toggleBookmark(it) },
                    onTranslateEnglish = { viewModel.translatePassageToEnglish(it) },
                    onTranslateRomanUrdu = { viewModel.translatePassageToRomanUrdu(it) },
                    onExplainPassage = { viewModel.explainScholarlyPassage(it) },
                    onStructuredEvidence = { viewModel.generateStructuredNarratorEvidence(it) },
                    onOpenPdfViewer = { bookId, vol, pg -> viewModel.openPdfPageView(bookId, vol, pg) },
                    onDismissAiResult = { viewModel.dismissAiResult() }
                  )
                }
                NavDestination.LIBRARY -> {
                  BookLibraryScreen(
                    books = uiState.books,
                    language = uiState.currentLanguage
                  )
                }
                NavDestination.BOOKMARKS -> {
                  BookmarksScreen(
                    bookmarkedNarrators = uiState.bookmarkedNarrators,
                    language = uiState.currentLanguage,
                    onNarratorSelected = { narratorId ->
                      viewModel.selectNarrator(narratorId)
                      viewModel.setTab(NavDestination.SEARCH)
                    },
                    onToggleBookmark = { viewModel.toggleBookmark(it) },
                    onNavigateToSearch = { viewModel.setTab(NavDestination.SEARCH) }
                  )
                }
                NavDestination.HISTORY -> {
                  SearchHistoryScreen(
                    searchHistory = uiState.searchHistory,
                    language = uiState.currentLanguage,
                    onSearchSelected = { query ->
                      viewModel.quickSearchFromHome(query)
                    },
                    onClearHistory = { viewModel.clearSearchHistory() }
                  )
                }
                NavDestination.PROFILE -> {
                  UserProfileScreen(
                    userProfile = uiState.userProfile,
                    bookmarkedCount = uiState.bookmarkedNarrators.size,
                    language = uiState.currentLanguage,
                    onNavigateToBookmarks = { viewModel.setTab(NavDestination.BOOKMARKS) },
                    onNavigateToHistory = { viewModel.setTab(NavDestination.HISTORY) },
                    onNavigateToSettings = { viewModel.setTab(NavDestination.SETTINGS) },
                    onLogin = { email, pass -> viewModel.loginUser(email, pass) },
                    onRegister = { email, pass, name -> viewModel.registerUser(email, pass, name) },
                    onLogout = { viewModel.logoutUser() }
                  )
                }
                NavDestination.SETTINGS -> {
                  SettingsScreen(
                    currentLanguage = uiState.currentLanguage,
                    currentThemeMode = uiState.themeMode,
                    geminiConfig = uiState.geminiConfig,
                    apiBaseUrl = uiState.apiBaseUrl,
                    onLanguageSelected = { viewModel.setLanguage(it) },
                    onThemeModeSelected = { viewModel.setThemeMode(it) },
                    onConnectGeminiKey = { key, model -> viewModel.connectGeminiKey(key, model) },
                    onVerifyGeminiConnection = { viewModel.verifyGeminiConnection() },
                    onDisconnectGemini = { viewModel.disconnectGeminiKey() },
                    onSelectGeminiModel = { viewModel.selectGeminiModel(it) },
                    onUpdateApiBaseUrl = { viewModel.updateApiBaseUrl(it) },
                    onRefreshBackendData = { viewModel.refreshBackendData() }
                  )
                }
                NavDestination.METHODOLOGY -> {
                  MethodologyScreen(
                    tiers = uiState.methodologyTiers,
                    language = uiState.currentLanguage
                  )
                }
              }

              // Modal PDF Page Viewer Dialog
              uiState.pdfViewerData?.let { pdfData ->
                com.example.ui.components.PdfPageViewerDialog(
                  pdfData = pdfData,
                  onDismiss = { viewModel.dismissPdfViewer() }
                )
              }
            }
          }
        }
      }
    }
  }
}
