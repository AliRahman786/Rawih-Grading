package com.example

import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.auth.FirebaseAuthManager
import com.example.data.RawihRepository
import com.example.data.firebase.UserSyncProfile
import com.example.data.firebase.UserSyncRepository
import com.example.firebase.configureAppCheck
import com.example.model.NavDestination
import com.example.ui.components.AcademicTopBar
import com.example.ui.components.AdaptiveNavigationScaffold
import com.example.ui.screens.*
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.RawihGradingTheme
import com.example.util.rememberWindowDimensions
import com.example.viewmodel.MainViewModel
import com.google.firebase.FirebaseApp
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseUser
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    configureAppCheck(this, intent)
    enableEdgeToEdge()

    runCatching { FirebaseApp.initializeApp(this) }
    RawihRepository.initialize(applicationContext)
    lifecycleScope.launch(Dispatchers.IO) {
      RawihRepository.warmUpServer()
    }

    setContent {
      val context = LocalContext.current
      val coroutineScope = rememberCoroutineScope()
      val viewModel: MainViewModel = viewModel()
      val uiState by viewModel.uiState.collectAsState()
      val windowDimensions = rememberWindowDimensions()

      val firebaseAuth = remember { runCatching { FirebaseAuth.getInstance() }.getOrNull() }
      var firebaseUser by remember { mutableStateOf<FirebaseUser?>(firebaseAuth?.currentUser) }

      // Observe Firebase Auth state and synchronize authenticated user profile to Firestore
      DisposableEffect(firebaseAuth) {
        if (firebaseAuth == null) {
          onDispose { }
        } else {
          val listener = FirebaseAuth.AuthStateListener { auth ->
            val currentUser = auth.currentUser
            firebaseUser = currentUser
            if (currentUser != null) {
              coroutineScope.launch {
                runCatching {
                  val repo = UserSyncRepository(context)
                  repo.upsertUserSyncProfile(
                    UserSyncProfile(
                      userId = currentUser.uid,
                      displayName = currentUser.displayName ?: "Researcher",
                      email = currentUser.email,
                      preferredLanguage = "en"
                    )
                  )
                }.onFailure { err ->
                  Log.w("MainActivity", "Firestore profile sync skipped: ${err.message}")
                }
              }
            }
          }
          firebaseAuth.addAuthStateListener(listener)
          onDispose {
            firebaseAuth.removeAuthStateListener(listener)
          }
        }
      }

      // Observe per-user Firestore Favorites list when signed in for instant cross-device retrieval
      LaunchedEffect(firebaseUser?.uid) {
        val uid = firebaseUser?.uid?.trim().orEmpty()
        if (uid.isNotEmpty()) {
          runCatching {
            val repo = UserSyncRepository(context)
            repo.observeFavorites(uid).collect { favorites ->
              viewModel.syncFirestoreFavorites(favorites)
            }
          }.onFailure { err ->
            Log.w("MainActivity", "Firestore favorites listener skipped: ${err.message}")
          }
        }
      }

      val handleToggleFavoriteBookmark: (String) -> Unit = { narratorId ->
        val narratorSnapshot = viewModel.findNarratorById(narratorId)
        val nowBookmarked = viewModel.toggleBookmark(narratorId)
        val uid = firebaseUser?.uid?.trim().orEmpty()
        if (uid.isNotEmpty()) {
          coroutineScope.launch {
            val repo = UserSyncRepository(context)
            val result = if (nowBookmarked && narratorSnapshot != null) {
              repo.saveFavoriteNarrator(uid, narratorSnapshot)
            } else {
              repo.removeFavoriteNarrator(uid, narratorId)
            }
            result.onFailure { err ->
              Log.w("MainActivity", "Firestore Favorites update failed: ${err.message}")
            }
          }
        }
      }

      LaunchedEffect(Unit) {
        if (uiState.allNarrators.isEmpty() && uiState.books.isEmpty() && uiState.indexedBooks.isEmpty()) {
          viewModel.refreshBackendData()
        } else if (uiState.indexedBooks.isEmpty()) {
          viewModel.refreshIndexedBooks()
        }
        if (firebaseUser == null) {
          FirebaseAuthManager.attemptAutoSignIn(
            activityContext = context,
            onSuccess = { user, idToken ->
              firebaseUser = user
              if (!idToken.isNullOrBlank()) {
                viewModel.loginWithFirebaseToken(idToken)
              }
            }
          )
        }
      }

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
                Column(modifier = Modifier.fillMaxWidth()) {
                  AcademicTopBar(
                    language = uiState.currentLanguage,
                    themeMode = uiState.themeMode,
                    currentTab = uiState.currentTab,
                    onLanguageChange = { viewModel.setLanguage(it) },
                    onThemeModeChange = { viewModel.setThemeMode(it) },
                    onOpenBookmarks = { viewModel.setTab(NavDestination.BOOKMARKS) }
                  )
                  if (uiState.isLoading) {
                    LinearProgressIndicator(
                      modifier = Modifier
                        .fillMaxWidth()
                        .testTag("global_loading_indicator"),
                      color = ElegantGold
                    )
                  }
                  uiState.networkError?.let { errorMsg ->
                    Surface(
                      color = CriticismCrimson.copy(alpha = 0.16f),
                      modifier = Modifier
                        .fillMaxWidth()
                        .testTag("global_network_error_banner")
                    ) {
                      Row(
                        modifier = Modifier
                          .fillMaxWidth()
                          .padding(horizontal = 16.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                      ) {
                        Icon(
                          Icons.Default.CloudOff,
                          contentDescription = "Network Error",
                          tint = CriticismCrimson,
                          modifier = Modifier.size(18.dp)
                        )
                        Text(
                          text = errorMsg,
                          style = MaterialTheme.typography.bodySmall,
                          color = MaterialTheme.colorScheme.onSurface,
                          modifier = Modifier.weight(1f)
                        )
                        TextButton(
                          onClick = { viewModel.refreshBackendData() },
                          modifier = Modifier.testTag("retry_network_btn")
                        ) {
                          Icon(
                            Icons.Default.Refresh,
                            contentDescription = "Retry",
                            tint = ElegantGold,
                            modifier = Modifier.size(16.dp)
                          )
                          Spacer(modifier = Modifier.width(4.dp))
                          Text("Retry", color = ElegantGold, style = MaterialTheme.typography.labelSmall)
                        }
                        IconButton(
                          onClick = { viewModel.setTab(NavDestination.SETTINGS) },
                          modifier = Modifier.size(28.dp).testTag("error_banner_settings_btn")
                        ) {
                          Icon(
                            Icons.Default.Settings,
                            contentDescription = "API Settings",
                            tint = ElegantGold,
                            modifier = Modifier.size(16.dp)
                          )
                        }
                        IconButton(
                          onClick = { viewModel.dismissNetworkError() },
                          modifier = Modifier.size(28.dp).testTag("dismiss_network_error_btn")
                        ) {
                          Icon(
                            Icons.Default.Close,
                            contentDescription = "Dismiss Error",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(16.dp)
                          )
                        }
                      }
                    }
                  }
                }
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
                    onNavigateToAiChat = { viewModel.setTab(NavDestination.AI_CHAT) },
                    onNavigateToLibrary = { viewModel.setTab(NavDestination.LIBRARY) },
                    onNavigateToHistory = { viewModel.setTab(NavDestination.HISTORY) },
                    onNarratorSelected = { narratorId ->
                      viewModel.selectNarrator(narratorId)
                      viewModel.setTab(NavDestination.SEARCH)
                    }
                  )
                }
                NavDestination.AI_CHAT -> {
                  GeminiChatScreen(
                    language = uiState.currentLanguage,
                    windowDimensions = windowDimensions
                  )
                }
                NavDestination.SEARCH -> {
                  NarratorResearchScreen(
                    narrators = uiState.filteredNarrators,
                    selectedNarratorId = uiState.selectedNarratorId,
                    searchQuery = uiState.searchQuery,
                    selectedGenerationFilter = uiState.selectedGenerationFilter,
                    indexedBooks = uiState.indexedBooks,
                    selectedBookTitleFilter = uiState.selectedBookTitleFilter,
                    citationResults = uiState.citationResults,
                    primaryBiographies = uiState.primaryBiographies,
                    scholarlyMentions = uiState.scholarlyMentions,
                    citationSearchSummary = uiState.citationSearchSummary,
                    isWakingServer = uiState.isWakingServer,
                    isSearchLoading = uiState.isSearchLoading,
                    language = uiState.currentLanguage,
                    windowDimensions = windowDimensions,
                    activeAiResult = uiState.activeAiResult,
                    isAiLoading = uiState.isAiLoading,
                    aiErrorMessage = uiState.aiErrorMessage,
                    onSearchQueryChange = { viewModel.updateSearchQuery(it) },
                    onSearchSubmit = { viewModel.submitSearch(it) },
                    onBookFilterSelected = { viewModel.selectBookTitleFilter(it) },
                    onRefreshSearch = { viewModel.refreshActiveSearch() },
                    onRefreshIndexedBooks = { viewModel.refreshIndexedBooks() },
                    onGenerationFilterChange = { viewModel.filterByGeneration(it) },
                    onNarratorSelected = { viewModel.selectNarrator(it) },
                    onToggleBookmark = { handleToggleFavoriteBookmark(it) },
                    onTranslateEnglish = { viewModel.translatePassageToEnglish(it) },
                    onTranslateRomanUrdu = { viewModel.translatePassageToRomanUrdu(it) },
                    onExplainPassage = { viewModel.explainScholarlyPassage(it) },
                    onStructuredEvidence = { viewModel.generateStructuredNarratorEvidence(it) },
                    onOpenPdfViewer = { bookId, vol, pg -> viewModel.openPdfPageView(bookId, vol, pg) },
                    onDismissAiResult = { viewModel.dismissAiResult() },
                    offlineIndexStatus = uiState.offlineIndexStatus,
                    offlineDownloadState = uiState.offlineDownloadState,
                    onDownloadOrUpdateOfflineIndex = { viewModel.downloadOrUpdateOfflineIndex() }
                  )
                }
                NavDestination.LIBRARY -> {
                  BookLibraryScreen(
                    books = uiState.books,
                    language = uiState.currentLanguage,
                    customerLibrary = uiState.customerLibrary,
                    digitalLibraryVolumes = uiState.digitalLibraryVolumes,
                    isDigitalLibraryLoading = uiState.isDigitalLibraryLoading,
                    digitalLibraryError = uiState.digitalLibraryError,
                    windowDimensions = windowDimensions,
                    uploadStatusMessage = uiState.uploadStatusMessage,
                    onUploadPdfVolume = { bookId, vol, titleAr, titleEn, authorAr, authorEn, filename, pdfBytes ->
                      viewModel.uploadPdfVolume(
                        bookId = bookId,
                        volumeNumber = vol,
                        titleArabic = titleAr,
                        titleEnglish = titleEn,
                        authorArabic = authorAr,
                        authorEnglish = authorEn,
                        filename = filename,
                        pdfBytes = pdfBytes
                      )
                    },
                    onUploadEpubForSearch = { bookId, vol, titleAr, titleEn, authorAr, authorEn, filename, epubBytes ->
                      viewModel.uploadEpubForSearch(
                        bookId = bookId,
                        volumeNumber = vol,
                        titleArabic = titleAr,
                        titleEnglish = titleEn,
                        authorArabic = authorAr,
                        authorEnglish = authorEn,
                        filename = filename,
                        epubBytes = epubBytes
                      )
                    },
                    onUploadLibraryPdfVolume = { bookId, vol, titleAr, titleEn, authorAr, authorEn, filename, pdfBytes ->
                      viewModel.uploadLibraryPdfVolume(
                        bookId = bookId,
                        volumeNumber = vol,
                        titleArabic = titleAr,
                        titleEnglish = titleEn,
                        authorArabic = authorAr,
                        authorEnglish = authorEn,
                        filename = filename,
                        pdfBytes = pdfBytes
                      )
                    },
                    onRefreshBookStatus = { bookId -> viewModel.refreshBookStatus(bookId) },
                    onRefreshCustomerLibrary = { viewModel.refreshCustomerLibrary() },
                    onSelectDigitalLibraryVolume = { volumeItem ->
                      viewModel.openDigitalLibraryPdf(volumeItem)
                    },
                    onOpenPdfViewer = { bookId, vol, pg -> viewModel.openPdfPageView(bookId, vol, pg) },
                    onDismissUploadStatus = { viewModel.dismissUploadStatusMessage() }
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
                    onToggleBookmark = { handleToggleFavoriteBookmark(it) },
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
                    firebaseUserEmail = firebaseUser?.email,
                    onNavigateToBookmarks = { viewModel.setTab(NavDestination.BOOKMARKS) },
                    onNavigateToHistory = { viewModel.setTab(NavDestination.HISTORY) },
                    onNavigateToSettings = { viewModel.setTab(NavDestination.SETTINGS) },
                    onLogin = { email, pass -> viewModel.loginUser(email, pass) },
                    onRegister = { email, pass, name -> viewModel.registerUser(email, pass, name) },
                    onGoogleSignInSuccess = { user, idToken ->
                      firebaseUser = user
                      if (!idToken.isNullOrBlank()) {
                        viewModel.loginWithFirebaseToken(idToken)
                      }
                    },
                    onLogout = {
                      FirebaseAuthManager.signOut(context, coroutineScope) {
                        firebaseUser = null
                        viewModel.logoutUser()
                      }
                    }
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
                    onRefreshBackendData = { viewModel.refreshBackendData() },
                    offlineIndexStatus = uiState.offlineIndexStatus,
                    offlineDownloadState = uiState.offlineDownloadState,
                    onDownloadOrUpdateOfflineIndex = { viewModel.downloadOrUpdateOfflineIndex() }
                  )
                }
                NavDestination.METHODOLOGY -> {
                  MethodologyScreen(
                    tiers = uiState.methodologyTiers,
                    language = uiState.currentLanguage
                  )
                }
              }

              // Modal Citation Page Text Viewer Dialog
              uiState.pdfViewerData?.let { pdfData ->
                com.example.ui.components.PdfPageViewerDialog(
                  pdfData = pdfData,
                  onDismiss = { viewModel.dismissPdfViewer() },
                  onOpenFacsimilePdf = { viewModel.openDigitalLibraryPdfFromPageData(pdfData) }
                )
              }

              // Full-Screen In-App Image-Based PDF Renderer Dialog
              uiState.activePdfDocument?.let { activeDoc ->
                com.example.ui.components.DigitalLibraryPdfViewerDialog(
                  document = activeDoc,
                  language = uiState.currentLanguage,
                  onDismiss = { viewModel.dismissDigitalLibraryPdf() }
                )
              }
            }
          }
        }
      }
    }
  }
}
