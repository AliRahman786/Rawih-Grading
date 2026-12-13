package com.example.ui.screens

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudDone
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.FilterList
import androidx.compose.material.icons.filled.FindInPage
import androidx.compose.material.icons.filled.OfflineBolt
import androidx.compose.material.icons.filled.PersonSearch
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.TabRowDefaults
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import com.example.model.AiFeatureResult
import com.example.model.CitationResult
import com.example.model.CitationSearchSummary
import com.example.model.Evaluation
import com.example.model.IndexedBookInfo
import com.example.model.Language
import com.example.model.Narrator
import com.example.ui.components.AiResultDisplayCard
import com.example.ui.components.EvaluationItemCard
import com.example.ui.components.ExtractedGradingChipRow
import com.example.ui.components.GradeBadge
import com.example.ui.components.GradingBadgePill
import com.example.ui.components.GradingSummaryCard
import com.example.data.local.DownloadState
import com.example.data.local.OfflineIndexStatus
import com.example.ui.components.NarratorProfileComponent
import com.example.ui.components.OfflineLibraryCompactBanner
import com.example.ui.components.OfflineTranslationPanel
import com.example.ui.components.buildHighlightedArabicText
import com.example.ui.components.detectVerbatimGradingBadges
import com.example.ui.components.extractVerbatimGradingsLocal
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
import com.example.util.NarratorSearchAccuracy
import com.example.util.WindowDimensions
import java.util.Locale

private fun openValidatedExternalUrl(context: Context, rawUrl: String?): Boolean {
  val clean = rawUrl?.trim().orEmpty()
  if (!clean.startsWith("https://") && !clean.startsWith("http://")) return false
  return runCatching {
    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(clean)).apply {
      addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    context.startActivity(intent)
    true
  }.getOrDefault(false)
}

private fun formatProvenanceHeader(citation: CitationResult): String {
  val dual = NarratorSearchAccuracy.resolveDualPages(
    page = citation.page,
    bodyDisplay = citation.bodyDisplay,
    explicitPrintedPage = citation.printedPage,
    explicitEpubPage = citation.epubPage
  )
  val parts = mutableListOf(
    citation.bookTitle,
    "Vol. ${citation.volume}",
    "Printed p. ${dual.printedPage}",
    "EPUB p. ${dual.epubPage}"
  )
  val entry = citation.entryNo?.trim()
  if (!entry.isNullOrEmpty()) {
    parts.add("#$entry")
  }
  return "[${parts.joinToString(" • ")}]"
}

fun formatCitationForCopy(citation: CitationResult): String {
  return buildString {
    appendLine(formatProvenanceHeader(citation))
    if (citation.headingDisplay.isNotBlank()) {
      appendLine(citation.headingDisplay.trim())
    }
    if (citation.bodyDisplay.isNotBlank()) {
      append(citation.bodyDisplay.trim())
    }
  }.trim()
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NarratorResearchScreen(
  narrators: List<Narrator>,
  selectedNarratorId: String?,
  searchQuery: String,
  selectedGenerationFilter: String?,
  indexedBooks: List<IndexedBookInfo> = emptyList(),
  selectedBookTitleFilter: String? = null,
  citationResults: List<CitationResult> = emptyList(),
  primaryBiographies: List<CitationResult> = emptyList(),
  scholarlyMentions: List<CitationResult> = emptyList(),
  citationSearchSummary: CitationSearchSummary? = null,
  isWakingServer: Boolean = false,
  isSearchLoading: Boolean = false,
  language: Language,
  windowDimensions: WindowDimensions,
  activeAiResult: AiFeatureResult? = null,
  isAiLoading: Boolean = false,
  aiErrorMessage: String? = null,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
  onBookFilterSelected: (String?) -> Unit = {},
  onRefreshSearch: () -> Unit = {},
  onRefreshIndexedBooks: () -> Unit = {},
  onGenerationFilterChange: (String?) -> Unit,
  onNarratorSelected: (String) -> Unit,
  onToggleBookmark: (String) -> Unit,
  onTranslateEnglish: (Evaluation) -> Unit = {},
  onTranslateRomanUrdu: (Evaluation) -> Unit = {},
  onExplainPassage: (Evaluation) -> Unit = {},
  onStructuredEvidence: (Narrator) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onDismissAiResult: () -> Unit = {},
  offlineIndexStatus: OfflineIndexStatus = OfflineIndexStatus(),
  offlineDownloadState: DownloadState = DownloadState.Idle,
  onDownloadOrUpdateOfflineIndex: () -> Unit = {}
) {
  var phoneDetailNarratorId by remember { mutableStateOf<String?>(null) }
  var selectedCitation by remember { mutableStateOf<CitationResult?>(null) }

  // Phone back handling when viewing a citation detail
  if (!windowDimensions.isTabletOrExpanded && selectedCitation != null) {
    BackHandler { selectedCitation = null }
    CitationDetailScreen(
      citation = selectedCitation!!,
      activeQuery = citationSearchSummary?.normalizedQuery ?: searchQuery,
      language = language,
      onBack = { selectedCitation = null }
    )
    return
  }

  // Phone back handling when viewing a narrator dossier
  if (!windowDimensions.isTabletOrExpanded && phoneDetailNarratorId != null) {
    BackHandler { phoneDetailNarratorId = null }
    val selectedNarrator = narrators.find { it.id == phoneDetailNarratorId }
    JarhWaTadilDetailScreen(
      narratorId = phoneDetailNarratorId!!,
      fallbackNarrator = selectedNarrator,
      relatedCitations = citationResults,
      language = language,
      isBookmarked = selectedNarrator?.isBookmarked ?: false,
      activeAiResult = activeAiResult,
      isAiLoading = isAiLoading,
      aiErrorMessage = aiErrorMessage,
      onBack = { phoneDetailNarratorId = null },
      onToggleBookmark = { onToggleBookmark(phoneDetailNarratorId!!) },
      onTranslateEnglish = onTranslateEnglish,
      onTranslateRomanUrdu = onTranslateRomanUrdu,
      onExplainPassage = onExplainPassage,
      onStructuredEvidence = onStructuredEvidence,
      onOpenPdfViewer = onOpenPdfViewer,
      onSearchRelatedCitations = { query ->
        phoneDetailNarratorId = null
        onSearchQueryChange(query)
        onSearchSubmit(query)
      },
      onDismissAiResult = onDismissAiResult
    )
    return
  }

  val selectedNarrator = narrators.find { it.id == selectedNarratorId } ?: narrators.firstOrNull()
  val activeTabletCitation = selectedCitation
    ?: primaryBiographies.firstOrNull()
    ?: citationResults.firstOrNull()

  if (windowDimensions.isTabletOrExpanded) {
    Row(
      modifier = Modifier
        .fillMaxSize()
        .padding(14.dp),
      horizontalArrangement = Arrangement.spacedBy(14.dp)
    ) {
      // Left Pane: Compact Search, Dynamic Book Dropdown & Results
      Card(
        modifier = Modifier
          .weight(0.42f)
          .fillMaxHeight(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxSize()
            .padding(12.dp),
          verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          OfflineLibraryCompactBanner(
            status = offlineIndexStatus,
            downloadState = offlineDownloadState,
            language = language,
            onDownloadOrUpdate = onDownloadOrUpdateOfflineIndex
          )

          NarratorSearchHeader(
            searchQuery = searchQuery,
            selectedGenerationFilter = selectedGenerationFilter,
            indexedBooks = indexedBooks,
            selectedBookTitleFilter = selectedBookTitleFilter,
            citationSearchSummary = citationSearchSummary,
            isWakingServer = isWakingServer,
            isSearchLoading = isSearchLoading,
            language = language,
            onSearchQueryChange = onSearchQueryChange,
            onSearchSubmit = onSearchSubmit,
            onBookFilterSelected = onBookFilterSelected,
            onRefreshSearch = onRefreshSearch,
            onRefreshIndexedBooks = onRefreshIndexedBooks,
            onGenerationFilterChange = onGenerationFilterChange
          )

          SearchResultsFeed(
            citationResults = citationResults,
            primaryBiographies = primaryBiographies,
            scholarlyMentions = scholarlyMentions,
            citationSearchSummary = citationSearchSummary,
            activeQuery = citationSearchSummary?.normalizedQuery ?: searchQuery,
            indexedBooks = indexedBooks,
            narrators = narrators,
            selectedNarratorId = selectedNarrator?.id,
            selectedCitationId = activeTabletCitation?.id,
            isSearchLoading = isSearchLoading,
            language = language,
            modifier = Modifier
              .fillMaxWidth()
              .weight(1f),
            onCitationSelected = { citation ->
              selectedCitation = citation
            },
            onNarratorSelected = { narratorId ->
              selectedCitation = null
              onNarratorSelected(narratorId)
            },
            onToggleBookmark = onToggleBookmark
          )
        }
      }

      // Right Pane: Citation Detail or Narrator Dossier
      Card(
        modifier = Modifier
          .weight(0.58f)
          .fillMaxHeight(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        when {
          activeTabletCitation != null && (selectedCitation != null || citationResults.isNotEmpty()) -> {
            CitationDetailContent(
              citation = activeTabletCitation,
              activeQuery = citationSearchSummary?.normalizedQuery ?: searchQuery,
              language = language
            )
          }
          selectedNarrator != null -> {
            NarratorDetailContent(
              narrator = selectedNarrator,
              relatedCitations = citationResults,
              language = language,
              activeAiResult = activeAiResult,
              isAiLoading = isAiLoading,
              aiErrorMessage = aiErrorMessage,
              onToggleBookmark = { onToggleBookmark(selectedNarrator.id) },
              onTranslateEnglish = onTranslateEnglish,
              onTranslateRomanUrdu = onTranslateRomanUrdu,
              onExplainPassage = onExplainPassage,
              onStructuredEvidence = onStructuredEvidence,
              onOpenPdfViewer = onOpenPdfViewer,
              onSearchRelatedCitations = { query ->
                onSearchQueryChange(query)
                onSearchSubmit(query)
              },
              onDismissAiResult = onDismissAiResult
            )
          }
          else -> {
            Box(
              modifier = Modifier.fillMaxSize(),
              contentAlignment = Alignment.Center
            ) {
              Text(
                text = AppStrings.selectNarratorToView(language),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )
            }
          }
        }
      }
    }
  } else {
    // Mobile-First Phone Single-Column Layout: ultra-compact header so >75% viewport shows results
    Column(
      modifier = Modifier
        .fillMaxSize()
        .padding(horizontal = 10.dp, vertical = 6.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      OfflineLibraryCompactBanner(
        status = offlineIndexStatus,
        downloadState = offlineDownloadState,
        language = language,
        onDownloadOrUpdate = onDownloadOrUpdateOfflineIndex
      )

      NarratorSearchHeader(
        searchQuery = searchQuery,
        selectedGenerationFilter = selectedGenerationFilter,
        indexedBooks = indexedBooks,
        selectedBookTitleFilter = selectedBookTitleFilter,
        citationSearchSummary = citationSearchSummary,
        isWakingServer = isWakingServer,
        isSearchLoading = isSearchLoading,
        language = language,
        onSearchQueryChange = onSearchQueryChange,
        onSearchSubmit = onSearchSubmit,
        onBookFilterSelected = onBookFilterSelected,
        onRefreshSearch = onRefreshSearch,
        onRefreshIndexedBooks = onRefreshIndexedBooks,
        onGenerationFilterChange = onGenerationFilterChange
      )

      SearchResultsFeed(
        citationResults = citationResults,
        primaryBiographies = primaryBiographies,
        scholarlyMentions = scholarlyMentions,
        citationSearchSummary = citationSearchSummary,
        activeQuery = citationSearchSummary?.normalizedQuery ?: searchQuery,
        indexedBooks = indexedBooks,
        narrators = narrators,
        selectedNarratorId = null,
        selectedCitationId = null,
        isSearchLoading = isSearchLoading,
        language = language,
        modifier = Modifier
          .fillMaxWidth()
          .weight(1f),
        onCitationSelected = { citation ->
          selectedCitation = citation
        },
        onNarratorSelected = { narratorId ->
          onNarratorSelected(narratorId)
          phoneDetailNarratorId = narratorId
        },
        onToggleBookmark = onToggleBookmark
      )
    }
  }
}

@Composable
fun EpubSearchEngineCard(
  searchQuery: String,
  indexedBooks: List<IndexedBookInfo>,
  selectedBookTitleFilter: String?,
  selectedGenerationFilter: String?,
  citationSearchSummary: CitationSearchSummary?,
  isWakingServer: Boolean,
  isSearchLoading: Boolean,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
  onBookFilterSelected: (String?) -> Unit,
  onGenerationFilterChange: (String?) -> Unit,
  onRefreshSearch: () -> Unit,
  onRefreshIndexedBooks: () -> Unit,
  language: Language,
  modifier: Modifier = Modifier
) {
  var bookMenuExpanded by remember { mutableStateOf(false) }
  var eraMenuExpanded by remember { mutableStateOf(false) }

  val totalIndexedEntries = remember(indexedBooks) {
    indexedBooks.sumOf { it.totalEntries }
  }
  val selectedBookInfo = remember(indexedBooks, selectedBookTitleFilter) {
    indexedBooks.find { it.bookTitle == selectedBookTitleFilter }
  }
  val bookChipText = when {
    selectedBookInfo != null -> selectedBookInfo.bookTitle
    language == Language.ARABIC -> "الكتب (${indexedBooks.size})"
    else -> "Books (${indexedBooks.size})"
  }
  val eraChipText = when (selectedGenerationFilter) {
    "Tabi'i" -> if (language == Language.ARABIC) "التابعون" else "Tabi'i"
    "Tabi' al-Tabi'in" -> if (language == Language.ARABIC) "أتباع التابعين" else "Tabi' al-Tabi'in"
    else -> if (language == Language.ARABIC) "كل الطبقات" else "All Eras"
  }

  Surface(
    modifier = modifier
      .fillMaxWidth()
      .testTag("epub_search_engine_card"),
    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
    shape = RoundedCornerShape(14.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = 10.dp, vertical = 8.dp),
      verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
      // Compact Single-Row Search Bar
      OutlinedTextField(
        value = searchQuery,
        onValueChange = onSearchQueryChange,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("epub_narrator_search_input"),
        placeholder = {
          Text(
            text = if (language == Language.ARABIC)
              "ابحث عن راوٍ (مثل: علي، مالك بن أنس)..."
            else
              "Search narrator (e.g. Ali, مالك بن أنس)...",
            style = MaterialTheme.typography.bodySmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
          )
        },
        leadingIcon = {
          Icon(
            Icons.Default.PersonSearch,
            contentDescription = null,
            tint = ElegantGold,
            modifier = Modifier.size(20.dp)
          )
        },
        trailingIcon = {
          if (searchQuery.isNotEmpty()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
              IconButton(
                onClick = { onSearchSubmit(searchQuery) },
                modifier = Modifier
                  .size(44.dp)
                  .testTag("btn_epub_search_submit")
              ) {
                Icon(
                  Icons.AutoMirrored.Filled.ArrowForward,
                  contentDescription = "Run search",
                  tint = ElegantGold,
                  modifier = Modifier.size(20.dp)
                )
              }
              IconButton(
                onClick = { onSearchQueryChange("") },
                modifier = Modifier
                  .size(44.dp)
                  .testTag("btn_epub_search_clear")
              ) {
                Icon(
                  Icons.Default.Clear,
                  contentDescription = "Clear search",
                  modifier = Modifier.size(18.dp)
                )
              }
            }
          }
        },
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        keyboardActions = KeyboardActions(
          onSearch = {
            if (searchQuery.isNotBlank()) onSearchSubmit(searchQuery)
          }
        ),
        singleLine = true,
        textStyle = MaterialTheme.typography.bodyMedium,
        shape = RoundedCornerShape(12.dp)
      )

      // Compact Single Horizontal Controls & Telemetry Row (fits cleanly on phones and tablets)
      LazyRow(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically
      ) {
        // Book Filter Pill Dropdown
        item(key = "ctrl_book_filter") {
          Box {
            Surface(
              onClick = { bookMenuExpanded = true },
              shape = RoundedCornerShape(8.dp),
              color = if (selectedBookTitleFilter != null) ElegantGold.copy(alpha = 0.16f) else MaterialTheme.colorScheme.surface,
              border = BorderStroke(
                1.dp,
                if (selectedBookTitleFilter != null) ElegantGold.copy(alpha = 0.6f) else MaterialTheme.colorScheme.outline.copy(alpha = 0.4f)
              ),
              modifier = Modifier
                .heightIn(min = 36.dp)
                .testTag("indexed_book_filter_dropdown")
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)
              ) {
                Icon(
                  Icons.AutoMirrored.Filled.MenuBook,
                  contentDescription = null,
                  tint = ElegantGold,
                  modifier = Modifier.size(14.dp)
                )
                Text(
                  text = bookChipText,
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.SemiBold,
                  color = MaterialTheme.colorScheme.onSurface,
                  maxLines = 1,
                  softWrap = false,
                  overflow = TextOverflow.Ellipsis
                )
                Icon(
                  Icons.Default.ArrowDropDown,
                  contentDescription = "Select book filter",
                  tint = MaterialTheme.colorScheme.onSurfaceVariant,
                  modifier = Modifier.size(16.dp)
                )
              }
            }

            DropdownMenu(
              expanded = bookMenuExpanded,
              onDismissRequest = { bookMenuExpanded = false }
            ) {
              DropdownMenuItem(
                text = {
                  Column {
                    Text(
                      text = if (language == Language.ARABIC) "جميع الكتب المفهرسة" else "All Indexed Books",
                      fontWeight = if (selectedBookTitleFilter == null) FontWeight.Bold else FontWeight.Normal
                    )
                    Text(
                      text = "${indexedBooks.size} books • $totalIndexedEntries entries",
                      style = MaterialTheme.typography.labelSmall,
                      color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                  }
                },
                onClick = {
                  bookMenuExpanded = false
                  onBookFilterSelected(null)
                },
                modifier = Modifier.testTag("book_filter_option_all")
              )

              indexedBooks.forEach { book ->
                val isSelected = book.bookTitle == selectedBookTitleFilter
                DropdownMenuItem(
                  text = {
                    Column {
                      Text(
                        text = book.bookTitle,
                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                        color = if (isSelected) ElegantGold else MaterialTheme.colorScheme.onSurface
                      )
                      Text(
                        text = "Vols: ${book.volumes.joinToString(", ").ifBlank { "1" }} • ${book.totalEntries} entries",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                      )
                    }
                  },
                  onClick = {
                    bookMenuExpanded = false
                    onBookFilterSelected(book.bookTitle)
                  },
                  modifier = Modifier.testTag("book_filter_option_${book.bookTitle.hashCode()}")
                )
              }

              HorizontalDivider()
              DropdownMenuItem(
                text = {
                  Text(
                    text = if (language == Language.ARABIC) "تحديث قائمة الكتب" else "Refresh Indexed Books",
                    color = ElegantGold,
                    fontWeight = FontWeight.SemiBold
                  )
                },
                leadingIcon = {
                  Icon(Icons.Default.Refresh, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(16.dp))
                },
                onClick = {
                  bookMenuExpanded = false
                  onRefreshIndexedBooks()
                },
                modifier = Modifier.testTag("btn_refresh_indexed_books")
              )
            }
          }
        }

        // Era / Generation Pill Dropdown
        item(key = "ctrl_era_filter") {
          Box {
            Surface(
              onClick = { eraMenuExpanded = true },
              shape = RoundedCornerShape(8.dp),
              color = if (selectedGenerationFilter != null) VerifiedEmerald.copy(alpha = 0.14f) else MaterialTheme.colorScheme.surface,
              border = BorderStroke(
                1.dp,
                if (selectedGenerationFilter != null) VerifiedEmerald.copy(alpha = 0.55f) else MaterialTheme.colorScheme.outline.copy(alpha = 0.4f)
              ),
              modifier = Modifier
                .heightIn(min = 36.dp)
                .testTag("filter_gen_dropdown")
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)
              ) {
                Icon(
                  Icons.Default.FilterList,
                  contentDescription = null,
                  tint = if (selectedGenerationFilter != null) VerifiedEmerald else ElegantGold,
                  modifier = Modifier.size(14.dp)
                )
                Text(
                  text = eraChipText,
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.SemiBold,
                  color = MaterialTheme.colorScheme.onSurface,
                  maxLines = 1,
                  softWrap = false
                )
                Icon(
                  Icons.Default.ArrowDropDown,
                  contentDescription = "Select era",
                  tint = MaterialTheme.colorScheme.onSurfaceVariant,
                  modifier = Modifier.size(16.dp)
                )
              }
            }

            DropdownMenu(
              expanded = eraMenuExpanded,
              onDismissRequest = { eraMenuExpanded = false }
            ) {
              DropdownMenuItem(
                text = { Text(AppStrings.allGenerations(language)) },
                onClick = {
                  eraMenuExpanded = false
                  onGenerationFilterChange(null)
                },
                modifier = Modifier.testTag("filter_gen_all")
              )
              DropdownMenuItem(
                text = { Text(if (language == Language.ARABIC) "التابعون" else "Tabi'i") },
                onClick = {
                  eraMenuExpanded = false
                  onGenerationFilterChange("Tabi'i")
                },
                modifier = Modifier.testTag("filter_gen_tabii")
              )
              DropdownMenuItem(
                text = { Text(if (language == Language.ARABIC) "أتباع التابعين" else "Tabi' al-Tabi'in") },
                onClick = {
                  eraMenuExpanded = false
                  onGenerationFilterChange("Tabi' al-Tabi'in")
                },
                modifier = Modifier.testTag("filter_gen_tabi_tabiin")
              )
            }
          }
        }

        // Compact Single-Line Telemetry Pill (never wraps awkwardly)
        if (citationSearchSummary != null) {
          item(key = "ctrl_telemetry") {
            val latencyStr = String.format(Locale.US, "%.0fms", citationSearchSummary.executionTimeMs)
            Surface(
              shape = RoundedCornerShape(8.dp),
              color = MaterialTheme.colorScheme.surface,
              border = BorderStroke(1.dp, VerifiedEmerald.copy(alpha = 0.4f)),
              modifier = Modifier
                .heightIn(min = 36.dp)
                .testTag("search_telemetry_bar")
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)
              ) {
                Icon(
                  imageVector = if (citationSearchSummary.fromOfflineCache) Icons.Default.OfflineBolt else Icons.Default.CloudDone,
                  contentDescription = null,
                  tint = if (citationSearchSummary.fromOfflineCache) ElegantGold else VerifiedEmerald,
                  modifier = Modifier.size(13.dp)
                )
                Text(
                  text = "${citationSearchSummary.totalCount} exact • $latencyStr",
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.Bold,
                  color = VerifiedEmerald,
                  maxLines = 1,
                  softWrap = false
                )
              }
            }
          }

          item(key = "ctrl_refresh_search") {
            Surface(
              onClick = onRefreshSearch,
              shape = RoundedCornerShape(8.dp),
              color = ElegantGold.copy(alpha = 0.14f),
              border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.45f)),
              modifier = Modifier
                .heightIn(min = 36.dp)
                .testTag("btn_force_refresh_search")
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)
              ) {
                Icon(
                  Icons.Default.Refresh,
                  contentDescription = "Refresh search",
                  tint = ElegantGold,
                  modifier = Modifier.size(14.dp)
                )
                Text(
                  text = if (language == Language.ARABIC) "تحديث" else "Sync",
                  style = MaterialTheme.typography.labelSmall,
                  color = ElegantGold,
                  fontWeight = FontWeight.Bold,
                  maxLines = 1,
                  softWrap = false
                )
              }
            }
          }
        }
      }

      if (isSearchLoading) {
        LinearProgressIndicator(
          modifier = Modifier
            .fillMaxWidth()
            .height(3.dp)
            .testTag("search_loading_progress"),
          color = ElegantGold
        )
      }

      // Non-blocking Render Free Tier Cold-Start Banner (> 3 seconds)
      if (isWakingServer) {
        Surface(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("waking_server_banner"),
          shape = RoundedCornerShape(8.dp),
          color = ElegantGold.copy(alpha = 0.14f),
          border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.45f))
        ) {
          Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            CircularProgressIndicator(
              modifier = Modifier.size(14.dp),
              strokeWidth = 2.dp,
              color = ElegantGold
            )
            Text(
              text = if (language == Language.ARABIC)
                "جاري إيقاظ خادم البحث..."
              else
                "Waking Neon search server...",
              style = MaterialTheme.typography.labelSmall,
              color = ElegantGold,
              fontWeight = FontWeight.SemiBold,
              maxLines = 1,
              overflow = TextOverflow.Ellipsis
            )
          }
        }
      }
    }
  }
}

@Composable
fun NarratorSearchHeader(
  searchQuery: String,
  selectedGenerationFilter: String?,
  indexedBooks: List<IndexedBookInfo>,
  selectedBookTitleFilter: String?,
  citationSearchSummary: CitationSearchSummary?,
  isWakingServer: Boolean,
  isSearchLoading: Boolean,
  language: Language,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
  onBookFilterSelected: (String?) -> Unit,
  onRefreshSearch: () -> Unit,
  onRefreshIndexedBooks: () -> Unit,
  onGenerationFilterChange: (String?) -> Unit
) {
  EpubSearchEngineCard(
    searchQuery = searchQuery,
    indexedBooks = indexedBooks,
    selectedBookTitleFilter = selectedBookTitleFilter,
    selectedGenerationFilter = selectedGenerationFilter,
    citationSearchSummary = citationSearchSummary,
    isWakingServer = isWakingServer,
    isSearchLoading = isSearchLoading,
    onSearchQueryChange = onSearchQueryChange,
    onSearchSubmit = onSearchSubmit,
    onBookFilterSelected = onBookFilterSelected,
    onGenerationFilterChange = onGenerationFilterChange,
    onRefreshSearch = onRefreshSearch,
    onRefreshIndexedBooks = onRefreshIndexedBooks,
    language = language
  )
}

@Composable
private fun SearchResultsFeed(
  citationResults: List<CitationResult>,
  primaryBiographies: List<CitationResult>,
  scholarlyMentions: List<CitationResult>,
  citationSearchSummary: CitationSearchSummary?,
  activeQuery: String,
  indexedBooks: List<IndexedBookInfo>,
  narrators: List<Narrator>,
  selectedNarratorId: String?,
  selectedCitationId: Long?,
  isSearchLoading: Boolean,
  language: Language,
  modifier: Modifier = Modifier,
  onCitationSelected: (CitationResult) -> Unit,
  onNarratorSelected: (String) -> Unit,
  onToggleBookmark: (String) -> Unit
) {
  val effectivePrimary = remember(primaryBiographies, citationResults) {
    if (primaryBiographies.isNotEmpty() || scholarlyMentions.isNotEmpty()) {
      primaryBiographies
    } else {
      citationResults.filter { it.matchScope == "primary_biography" }
    }
  }
  val effectiveMentions = remember(primaryBiographies, scholarlyMentions, citationResults) {
    if (primaryBiographies.isNotEmpty() || scholarlyMentions.isNotEmpty()) {
      scholarlyMentions
    } else {
      citationResults.filter { it.matchScope != "primary_biography" }
    }
  }
  val primaryCount = citationSearchSummary?.primaryCount?.takeIf { it > 0 || effectivePrimary.isEmpty() }
    ?: effectivePrimary.size
  val mentionsCount = citationSearchSummary?.mentionsCount?.takeIf { it > 0 || effectiveMentions.isEmpty() }
    ?: effectiveMentions.size

  val hasCitations = citationResults.isNotEmpty() || effectivePrimary.isNotEmpty() || effectiveMentions.isNotEmpty()
  val hasNarrators = narrators.isNotEmpty()

  var activeTabIndex by remember { mutableIntStateOf(0) }
  LaunchedEffect(citationSearchSummary?.normalizedQuery, effectivePrimary.size, effectiveMentions.size) {
    activeTabIndex = if (effectivePrimary.isEmpty() && effectiveMentions.isNotEmpty()) 1 else 0
  }

  if (!hasCitations && !hasNarrators) {
    Card(
      modifier = modifier
        .fillMaxWidth()
        .testTag("search_empty_results_card"),
      colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
      shape = RoundedCornerShape(12.dp),
      border = CardDefaults.outlinedCardBorder()
    ) {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp)
      ) {
        Icon(
          Icons.AutoMirrored.Filled.MenuBook,
          contentDescription = null,
          tint = ElegantGold,
          modifier = Modifier.size(36.dp)
        )
        Text(
          text = when {
            isSearchLoading -> if (language == Language.ARABIC) "جاري البحث في قاعدة بيانات Neon..." else "Searching Neon PostgreSQL..."
            citationSearchSummary != null -> if (language == Language.ARABIC) "لا توجد نتائج مطابقة لهذا الاسم" else "No Exact Matching Citations Found"
            else -> if (language == Language.ARABIC) "ابحث في كتب الرجال المفهرسة" else "Search Indexed Rijal Volumes"
          },
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.Bold,
          color = ElegantGold
        )
        Text(
          text = when {
            citationSearchSummary != null -> {
              val totalEntries = indexedBooks.sumOf { it.totalEntries }
              "Exact-narrator normalized query: \"${citationSearchSummary.normalizedQuery}\". " +
                "Neon DB currently holds ${indexedBooks.size} indexed book(s) ($totalEntries entries). " +
                "Verify full narrator spelling or clear the book filter."
            }
            indexedBooks.isEmpty() -> {
              "No EPUB entries are currently indexed in Neon PostgreSQL. Upload an EPUB in /admin or run the ETL pipeline, then tap Refresh."
            }
            else -> {
              val totalEntries = indexedBooks.sumOf { it.totalEntries }
              "Ready to search $totalEntries verbatim Arabic entries across ${indexedBooks.size} indexed book(s). Enter an Arabic narrator name and tap Search."
            }
          },
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant
        )
      }
    }
    return
  }

  val displayedCitations = if (activeTabIndex == 0) effectivePrimary else effectiveMentions

  Column(
    modifier = modifier,
    verticalArrangement = Arrangement.spacedBy(8.dp)
  ) {
    if (hasCitations) {
      // Sleek Single-Line Two-Tab Bar: Biographies vs Mentions
      Surface(
        shape = RoundedCornerShape(10.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
        border = CardDefaults.outlinedCardBorder()
      ) {
        TabRow(
          selectedTabIndex = activeTabIndex,
          containerColor = Color.Transparent,
          contentColor = ElegantGold,
          indicator = { tabPositions ->
            if (activeTabIndex < tabPositions.size) {
              TabRowDefaults.SecondaryIndicator(
                modifier = Modifier.tabIndicatorOffset(tabPositions[activeTabIndex]),
                color = ElegantGold
              )
            }
          }
        ) {
          Tab(
            selected = activeTabIndex == 0,
            onClick = { activeTabIndex = 0 },
            modifier = Modifier
              .height(42.dp)
              .testTag("tab_primary_biographies"),
            text = {
              Text(
                text = if (language == Language.ARABIC) "ترجمة الراوي ($primaryCount)" else "Biographies ($primaryCount)",
                style = MaterialTheme.typography.labelMedium,
                fontWeight = if (activeTabIndex == 0) FontWeight.Bold else FontWeight.Medium,
                color = if (activeTabIndex == 0) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
              )
            }
          )

          Tab(
            selected = activeTabIndex == 1,
            onClick = { activeTabIndex = 1 },
            modifier = Modifier
              .height(42.dp)
              .testTag("tab_scholarly_mentions"),
            text = {
              Text(
                text = if (language == Language.ARABIC) "ذكره في التراجم ($mentionsCount)" else "Mentions ($mentionsCount)",
                style = MaterialTheme.typography.labelMedium,
                fontWeight = if (activeTabIndex == 1) FontWeight.Bold else FontWeight.Medium,
                color = if (activeTabIndex == 1) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
              )
            }
          )
        }
      }
    }

    LazyColumn(
      modifier = Modifier
        .fillMaxWidth()
        .weight(1f)
        .testTag("search_results_list"),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      if (hasCitations) {
        if (displayedCitations.isEmpty()) {
          item(key = "tab_empty_state_$activeTabIndex") {
            Card(
              modifier = Modifier
                .fillMaxWidth()
                .testTag("tab_empty_card_$activeTabIndex"),
              colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)),
              shape = RoundedCornerShape(10.dp)
            ) {
              Text(
                text = if (activeTabIndex == 0) {
                  if (language == Language.ARABIC)
                    "لم تُسجَّل ترجمة مستقلة مطابقة في العنوان؛ راجع تبويب (ذكره في التراجم)."
                  else
                    "No standalone biography heading matched verbatim. Switch to Mentions (ذكره في التراجم) to view citations in other entries."
                } else {
                  if (language == Language.ARABIC)
                    "لا توجد إشارات إضافية في تراجم أخرى لهذا الراوي."
                  else
                    "No additional mentions in other biographies matched for this narrator."
                },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(14.dp)
              )
            }
          }
        } else {
          items(displayedCitations, key = { "citation_${it.id}_${it.matchScope}" }) { citation ->
            CitationResultCard(
              citation = citation,
              activeQuery = citation.matchedQueryTerm ?: activeQuery,
              isSelected = citation.id == selectedCitationId,
              language = language,
              onClick = { onCitationSelected(citation) }
            )
          }
        }
      }

      if (hasNarrators) {
        if (hasCitations) {
          item(key = "section_narrators_divider") {
            Text(
              text = if (language == Language.ARABIC) "ملفات الرواة المسندة" else "Synced Narrator Dossiers",
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold,
              modifier = Modifier.padding(top = 6.dp)
            )
          }
        }
        items(narrators, key = { "narrator_${it.id}" }) { narrator ->
          NarratorListItem(
            narrator = narrator,
            isSelected = narrator.id == selectedNarratorId,
            language = language,
            onClick = { onNarratorSelected(narrator.id) },
            onToggleBookmark = { onToggleBookmark(narrator.id) }
          )
        }
      }
    }
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CitationResultCard(
  citation: CitationResult,
  activeQuery: String = "",
  isSelected: Boolean,
  language: Language,
  onClick: () -> Unit
) {
  val context = LocalContext.current
  val clipboardManager = LocalClipboardManager.current
  val copyScope = rememberCoroutineScope()
  var isCopied by remember(citation.id) { mutableStateOf(false) }

  val dualPages = remember(citation.page, citation.printedPage, citation.epubPage, citation.bodyDisplay) {
    NarratorSearchAccuracy.resolveDualPages(
      page = citation.page,
      bodyDisplay = citation.bodyDisplay,
      explicitPrintedPage = citation.printedPage,
      explicitEpubPage = citation.epubPage
    )
  }
  val highlightQuery = citation.matchedQueryTerm?.takeIf { it.isNotBlank() } ?: activeQuery
  val excerptText = remember(citation.id, citation.matchedExcerpt, citation.bodyDisplay, highlightQuery) {
    citation.matchedExcerpt?.takeIf { it.isNotBlank() }
      ?: NarratorSearchAccuracy.extractMatchedExcerpt(
        headingDisplay = citation.headingDisplay,
        bodyDisplay = citation.bodyDisplay,
        normalizedArabicQuery = NarratorSearchAccuracy.resolveEffectiveArabicQuery(highlightQuery)
      )
  }
  val gradings = remember(citation.id, citation.extractedGradings, citation.bodyDisplay) {
    citation.extractedGradings.ifEmpty { extractVerbatimGradingsLocal(citation.bodyDisplay) }
  }
  val excerptGradings = remember(excerptText) {
    extractVerbatimGradingsLocal(excerptText)
  }
  val highlightedHeading = remember(citation.headingDisplay, highlightQuery) {
    buildHighlightedArabicText(citation.headingDisplay, emptyList(), queryToHighlight = highlightQuery)
  }
  val highlightedExcerpt = remember(excerptText, excerptGradings, highlightQuery) {
    buildHighlightedArabicText(excerptText, excerptGradings, queryToHighlight = highlightQuery)
  }
  val hasValidDriveUrl = remember(citation.driveUrl) {
    val u = citation.driveUrl?.trim().orEmpty()
    u.startsWith("https://") || u.startsWith("http://")
  }

  val border = if (isSelected) {
    BorderStroke(1.5.dp, ElegantGold)
  } else {
    CardDefaults.outlinedCardBorder()
  }

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .clickable(onClick = onClick)
      .testTag("citation_card_${citation.id}"),
    colors = CardDefaults.cardColors(
      containerColor = if (isSelected) {
        MaterialTheme.colorScheme.surfaceVariant
      } else {
        MaterialTheme.colorScheme.surface
      }
    ),
    shape = RoundedCornerShape(14.dp),
    border = border
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(12.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      // Book Title + Scope Badge
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = citation.bookTitle,
          style = MaterialTheme.typography.labelMedium,
          fontWeight = FontWeight.Bold,
          color = ElegantGold,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis,
          modifier = Modifier
            .weight(1f)
            .testTag("citation_provenance_${citation.id}")
        )
        Spacer(modifier = Modifier.width(6.dp))
        val isPrimary = citation.matchScope == "primary_biography"
        val scopeColor = if (isPrimary) VerifiedEmerald else ElegantGold
        Surface(
          shape = RoundedCornerShape(6.dp),
          color = scopeColor.copy(alpha = 0.14f)
        ) {
          Text(
            text = if (isPrimary) "ترجمة الراوي" else "ذكره في التراجم",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = scopeColor,
            maxLines = 1,
            softWrap = false,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
          )
        }
      }

      // Dual Page Provenance Strip: Printed Page + EPUB Page + Volume + Entry #
      FlowRow(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("citation_dual_pages_${citation.id}"),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
      ) {
        Surface(
          shape = RoundedCornerShape(6.dp),
          color = ElegantGold.copy(alpha = 0.14f),
          border = BorderStroke(0.8.dp, ElegantGold.copy(alpha = 0.45f))
        ) {
          Text(
            text = if (language == Language.ARABIC) "ص المطبوع: ${dualPages.printedPage}" else "Printed p. ${dualPages.printedPage}",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
          )
        }
        Surface(
          shape = RoundedCornerShape(6.dp),
          color = VerifiedEmerald.copy(alpha = 0.14f),
          border = BorderStroke(0.8.dp, VerifiedEmerald.copy(alpha = 0.45f))
        ) {
          Text(
            text = if (language == Language.ARABIC) "صفحة EPUB: ${dualPages.epubPage}" else "EPUB p. ${dualPages.epubPage}",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = VerifiedEmerald,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
          )
        }
        Surface(
          shape = RoundedCornerShape(6.dp),
          color = MaterialTheme.colorScheme.surfaceVariant
        ) {
          Text(
            text = if (language == Language.ARABIC) "ج ${citation.volume}" else "Vol. ${citation.volume}",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
          )
        }
        citation.entryNo?.trim()?.takeIf { it.isNotEmpty() }?.let { entry ->
          Surface(
            shape = RoundedCornerShape(6.dp),
            color = MaterialTheme.colorScheme.surfaceVariant
          ) {
            Text(
              text = "#$entry",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp)
            )
          }
        }
      }

      // Compact Extracted Grading Chips Row (strictly verbatim; hidden if empty)
      ExtractedGradingChipRow(
        gradings = gradings,
        language = language
      )

      // Verbatim Arabic Heading + Highlighted Matched Page Excerpt in RTL Serif
      CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        Column(
          modifier = Modifier.fillMaxWidth(),
          verticalArrangement = Arrangement.spacedBy(5.dp)
        ) {
          Text(
            text = highlightedHeading,
            style = MaterialTheme.typography.titleSmall.copy(
              fontFamily = FontFamily.Serif,
              fontSize = 17.sp,
              lineHeight = 26.sp
            ),
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
          Surface(
            shape = RoundedCornerShape(10.dp),
            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
            modifier = Modifier.fillMaxWidth()
          ) {
            Text(
              text = highlightedExcerpt,
              style = MaterialTheme.typography.bodyMedium.copy(
                fontFamily = FontFamily.Serif,
                lineHeight = 25.sp
              ),
              color = MaterialTheme.colorScheme.onSurface,
              maxLines = 5,
              overflow = TextOverflow.Ellipsis,
              modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp)
            )
          }
        }
      }

      // 100% Offline On-Demand ML Kit Translation below primary Arabic citation
      val citationArabicSource = remember(citation.headingDisplay, citation.bodyDisplay) {
        listOf(citation.headingDisplay.trim(), citation.bodyDisplay.trim())
          .filter { it.isNotEmpty() }
          .joinToString("\n")
      }
      if (citationArabicSource.isNotBlank()) {
        OfflineTranslationPanel(
          sourceArabicText = citationArabicSource,
          cardKey = "citation_card_${citation.id}",
          language = language
        )
      }

      // Footer Actions: Tap hint + Copy (with Printed & EPUB page) + Open Drive Source
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = if (language == Language.ARABIC) "اضغط للنص الكامل للصفحة" else "Tap for full page text",
          style = MaterialTheme.typography.labelSmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis,
          modifier = Modifier.weight(1f)
        )

        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          OutlinedButton(
            onClick = {
              clipboardManager.setText(AnnotatedString(formatCitationForCopy(citation)))
              isCopied = true
              copyScope.launch {
                delay(2000)
                isCopied = false
              }
            },
            modifier = Modifier
              .heightIn(min = 40.dp)
              .testTag("citation_copy_btn_${citation.id}"),
            border = BorderStroke(
              1.dp,
              if (isCopied) VerifiedEmerald.copy(alpha = 0.65f) else MaterialTheme.colorScheme.outline.copy(alpha = 0.5f)
            )
          ) {
            Icon(
              imageVector = if (isCopied) Icons.Default.Check else Icons.Default.ContentCopy,
              contentDescription = if (language == Language.ARABIC) "نسخ النص مع المرجع" else "Copy citation with reference",
              tint = if (isCopied) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(15.dp)
            )
            Spacer(modifier = Modifier.width(5.dp))
            Text(
              text = when {
                isCopied && language == Language.ARABIC -> "تم النسخ"
                isCopied -> "Copied"
                language == Language.ARABIC -> "نسخ"
                else -> "Copy"
              },
              style = MaterialTheme.typography.labelSmall,
              color = if (isCopied) VerifiedEmerald else MaterialTheme.colorScheme.onSurface,
              fontWeight = FontWeight.Bold
            )
          }

          if (hasValidDriveUrl) {
            OutlinedButton(
              onClick = { openValidatedExternalUrl(context, citation.driveUrl) },
              modifier = Modifier
                .heightIn(min = 40.dp)
                .testTag("citation_drive_btn_${citation.id}"),
              border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.6f))
            ) {
              Icon(
                Icons.AutoMirrored.Filled.OpenInNew,
                contentDescription = "Open Drive Source",
                tint = ElegantGold,
                modifier = Modifier.size(15.dp)
              )
              Spacer(modifier = Modifier.width(4.dp))
              Text(
                text = if (language == Language.ARABIC) "المصدر" else "Source",
                style = MaterialTheme.typography.labelSmall,
                color = ElegantGold,
                fontWeight = FontWeight.Bold
              )
            }
          }
        }
      }
    }
  }
}

@Composable
fun CitationDetailScreen(
  citation: CitationResult,
  activeQuery: String = "",
  language: Language,
  onBack: () -> Unit
) {
  Column(
    modifier = Modifier
      .fillMaxSize()
      .padding(horizontal = 12.dp, vertical = 8.dp)
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      IconButton(
        onClick = onBack,
        modifier = Modifier
          .size(48.dp)
          .testTag("citation_detail_back_btn")
      ) {
        Icon(
          Icons.AutoMirrored.Filled.ArrowBack,
          contentDescription = "Back to search results",
          tint = ElegantGold
        )
      }
      Text(
        text = if (language == Language.ARABIC) "تفاصيل الصفحة والمصدر المسند" else "Page Text & Verified Reference",
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis
      )
    }

    CitationDetailContent(
      citation = citation,
      activeQuery = activeQuery,
      language = language,
      modifier = Modifier
        .fillMaxWidth()
        .weight(1f)
    )
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun CitationDetailContent(
  citation: CitationResult,
  activeQuery: String = "",
  language: Language,
  modifier: Modifier = Modifier
) {
  val context = LocalContext.current
  val clipboardManager = LocalClipboardManager.current
  val copyScope = rememberCoroutineScope()
  var isDetailCopied by remember(citation.id) { mutableStateOf(false) }

  val dualPages = remember(citation.page, citation.printedPage, citation.epubPage, citation.bodyDisplay) {
    NarratorSearchAccuracy.resolveDualPages(
      page = citation.page,
      bodyDisplay = citation.bodyDisplay,
      explicitPrintedPage = citation.printedPage,
      explicitEpubPage = citation.epubPage
    )
  }
  val highlightQuery = citation.matchedQueryTerm?.takeIf { it.isNotBlank() } ?: activeQuery
  val provenance = remember(citation) { formatProvenanceHeader(citation) }
  val gradings = remember(citation.id, citation.extractedGradings, citation.bodyDisplay) {
    citation.extractedGradings.ifEmpty { extractVerbatimGradingsLocal(citation.bodyDisplay) }
  }
  val highlightedHeading = remember(citation.headingDisplay, highlightQuery) {
    buildHighlightedArabicText(citation.headingDisplay, emptyList(), queryToHighlight = highlightQuery)
  }
  val highlightedBody = remember(citation.bodyDisplay, gradings, highlightQuery) {
    buildHighlightedArabicText(citation.bodyDisplay, gradings, queryToHighlight = highlightQuery)
  }
  val verbatimBadges = remember(citation.headingDisplay, citation.bodyDisplay) {
    detectVerbatimGradingBadges("${citation.headingDisplay} ${citation.bodyDisplay}")
  }
  val hasValidDriveUrl = remember(citation.driveUrl) {
    val u = citation.driveUrl?.trim().orEmpty()
    u.startsWith("https://") || u.startsWith("http://")
  }

  LazyColumn(
    modifier = modifier
      .fillMaxSize()
      .padding(horizontal = 12.dp, vertical = 10.dp)
      .testTag("citation_detail_content"),
    verticalArrangement = Arrangement.spacedBy(14.dp)
  ) {
    item {
      Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Text(
              text = provenance,
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold,
              modifier = Modifier.weight(1f)
            )
            OutlinedButton(
              onClick = {
                clipboardManager.setText(AnnotatedString(formatCitationForCopy(citation)))
                isDetailCopied = true
                copyScope.launch {
                  delay(2000)
                  isDetailCopied = false
                }
              },
              modifier = Modifier
                .heightIn(min = 44.dp)
                .testTag("citation_detail_copy_btn"),
              border = BorderStroke(
                1.dp,
                if (isDetailCopied) VerifiedEmerald.copy(alpha = 0.65f) else ElegantGold.copy(alpha = 0.55f)
              )
            ) {
              Icon(
                imageVector = if (isDetailCopied) Icons.Default.Check else Icons.Default.ContentCopy,
                contentDescription = if (language == Language.ARABIC) "نسخ النص مع المرجع" else "Copy citation with reference",
                tint = if (isDetailCopied) VerifiedEmerald else ElegantGold,
                modifier = Modifier.size(16.dp)
              )
              Spacer(modifier = Modifier.width(6.dp))
              Text(
                text = when {
                  isDetailCopied && language == Language.ARABIC -> "تم النسخ"
                  isDetailCopied -> "Copied"
                  language == Language.ARABIC -> "نسخ"
                  else -> "Copy"
                },
                style = MaterialTheme.typography.labelSmall,
                color = if (isDetailCopied) VerifiedEmerald else ElegantGold,
                fontWeight = FontWeight.Bold
              )
            }
          }

          FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            Surface(
              shape = RoundedCornerShape(8.dp),
              color = ElegantGold.copy(alpha = 0.16f),
              border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.5f))
            ) {
              Text(
                text = if (language == Language.ARABIC) "الصفحة المطبوعة: ص ${dualPages.printedPage}" else "Printed Page: p. ${dualPages.printedPage}",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = ElegantGold,
                modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
              )
            }
            Surface(
              shape = RoundedCornerShape(8.dp),
              color = VerifiedEmerald.copy(alpha = 0.16f),
              border = BorderStroke(1.dp, VerifiedEmerald.copy(alpha = 0.5f))
            ) {
              Text(
                text = if (language == Language.ARABIC) "صفحة EPUB: ${dualPages.epubPage}" else "EPUB Page: p. ${dualPages.epubPage}",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = VerifiedEmerald,
                modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
              )
            }
            Surface(
              shape = RoundedCornerShape(8.dp),
              color = MaterialTheme.colorScheme.surfaceVariant
            ) {
              Text(
                text = if (language == Language.ARABIC) "الجزء ${citation.volume}" else "Volume ${citation.volume}",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
              )
            }
          }

          if (!citation.edition.isNullOrBlank()) {
            Text(
              text = "Edition: ${citation.edition}",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
          CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
            Text(
              text = highlightedHeading,
              style = MaterialTheme.typography.headlineSmall.copy(
                fontFamily = FontFamily.Serif,
                lineHeight = 34.sp
              ),
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
          }
          if (hasValidDriveUrl) {
            Button(
              onClick = { openValidatedExternalUrl(context, citation.driveUrl) },
              modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 48.dp)
                .testTag("citation_detail_drive_btn"),
              colors = ButtonDefaults.buttonColors(
                containerColor = ElegantGold,
                contentColor = Color.Black
              )
            ) {
              Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(18.dp))
              Spacer(modifier = Modifier.width(8.dp))
              Text(
                text = if (language == Language.ARABIC) "فتح ملف الكتاب على Google Drive" else "Open Source EPUB on Google Drive",
                fontWeight = FontWeight.Bold
              )
            }
          }
        }
      }
    }

    item {
      GradingSummaryCard(
        gradeArabic = verbatimBadges.firstOrNull()?.termArabic ?: "",
        gradeEnglish = verbatimBadges.firstOrNull()?.labelEnglish ?: "",
        gradeRomanUrdu = verbatimBadges.firstOrNull()?.labelRomanUrdu ?: "",
        verbatimBadges = verbatimBadges,
        language = language
      )
    }

    item {
      Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Text(
            text = if (language == Language.ARABIC)
              "النص الكامل من صفحة EPUB (${dualPages.epubPage}) • ص المطبوع (${dualPages.printedPage})"
            else
              "Verbatim Page Text • EPUB p. ${dualPages.epubPage} • Printed p. ${dualPages.printedPage}",
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Bold,
            color = VerifiedEmerald
          )
          ExtractedGradingChipRow(
            gradings = gradings,
            language = language
          )
          HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f))
          CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
            Text(
              text = highlightedBody,
              style = MaterialTheme.typography.bodyLarge.copy(
                fontFamily = FontFamily.Serif,
                lineHeight = 32.sp
              ),
              color = MaterialTheme.colorScheme.onSurface
            )
          }
          if (citation.bodyDisplay.isNotBlank()) {
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
            OfflineTranslationPanel(
              sourceArabicText = citation.bodyDisplay,
              cardKey = "citation_detail_${citation.id}",
              language = language
            )
          }
        }
      }
    }

    item {
      Spacer(modifier = Modifier.height(24.dp))
    }
  }
}

@Composable
fun NarratorListItem(
  narrator: Narrator,
  isSelected: Boolean,
  language: Language,
  onClick: () -> Unit,
  onToggleBookmark: () -> Unit
) {
  val borderModifier = if (isSelected) {
    Modifier.border(1.5.dp, ElegantGold, RoundedCornerShape(12.dp))
  } else {
    Modifier
  }

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .then(borderModifier)
      .clickable(onClick = onClick)
      .testTag("narrator_item_${narrator.id}"),
    colors = CardDefaults.cardColors(
      containerColor = if (isSelected) {
        MaterialTheme.colorScheme.surfaceVariant
      } else {
        MaterialTheme.colorScheme.surface
      }
    ),
    shape = RoundedCornerShape(12.dp)
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(14.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top
      ) {
        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = narrator.nameArabic,
            style = MaterialTheme.typography.titleMedium.copy(fontFamily = FontFamily.Serif),
            fontWeight = FontWeight.Bold,
            color = if (isSelected) ElegantGold else MaterialTheme.colorScheme.onSurface
          )
          Text(
            text = when (language) {
              Language.ARABIC -> narrator.kunya
              Language.ROMAN_URDU -> "${narrator.nameEnglish} (${narrator.kunya})"
              Language.ENGLISH -> narrator.nameEnglish
            },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }

        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
          narrator.deathYearHijri?.let { death ->
            Box(
              modifier = Modifier
                .clip(RoundedCornerShape(4.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant)
                .padding(horizontal = 6.dp, vertical = 2.dp)
            ) {
              Text(
                text = if (language == Language.ARABIC) "ت: $death هـ" else "d. $death AH",
                style = MaterialTheme.typography.labelSmall,
                color = ElegantGold
              )
            }
          }

          IconButton(
            onClick = onToggleBookmark,
            modifier = Modifier
              .size(48.dp)
              .testTag("bookmark_btn_${narrator.id}")
          ) {
            Icon(
              imageVector = if (narrator.isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
              contentDescription = "Bookmark",
              tint = if (narrator.isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(18.dp)
            )
          }
        }
      }

      GradeBadge(
        gradeEnglish = narrator.overallGradeEnglish,
        gradeArabic = narrator.overallGradeArabic,
        gradeRomanUrdu = narrator.overallGradeRomanUrdu,
        language = language
      )
    }
  }
}

@Composable
fun NarratorDetailContent(
  narrator: Narrator,
  language: Language,
  relatedCitations: List<CitationResult> = emptyList(),
  activeAiResult: AiFeatureResult? = null,
  isAiLoading: Boolean = false,
  aiErrorMessage: String? = null,
  onToggleBookmark: () -> Unit,
  onTranslateEnglish: (Evaluation) -> Unit = {},
  onTranslateRomanUrdu: (Evaluation) -> Unit = {},
  onExplainPassage: (Evaluation) -> Unit = {},
  onStructuredEvidence: (Narrator) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onSearchRelatedCitations: ((String) -> Unit)? = null,
  onDismissAiResult: () -> Unit = {}
) {
  NarratorProfileComponent(
    narrator = narrator,
    language = language,
    relatedCitations = relatedCitations,
    isBookmarked = narrator.isBookmarked,
    showBookmarkButton = true,
    modifier = Modifier.fillMaxSize(),
    headerExtraContent = {
      if (aiErrorMessage != null) {
        item(key = "ai_error_banner") {
          Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = CriticismCrimson.copy(alpha = 0.15f)),
            border = CardDefaults.outlinedCardBorder().copy(brush = SolidColor(CriticismCrimson))
          ) {
            Row(
              modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp),
              horizontalArrangement = Arrangement.SpaceBetween,
              verticalAlignment = Alignment.CenterVertically
            ) {
              Text(
                text = aiErrorMessage,
                style = MaterialTheme.typography.bodySmall,
                color = CriticismCrimson,
                modifier = Modifier.weight(1f)
              )
              IconButton(onClick = onDismissAiResult, modifier = Modifier.size(48.dp)) {
                Icon(Icons.Default.Close, contentDescription = "Dismiss", tint = CriticismCrimson)
              }
            }
          }
        }
      }

      if (isAiLoading) {
        item(key = "ai_loading_banner") {
          Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
          ) {
            Row(
              modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
              horizontalArrangement = Arrangement.spacedBy(12.dp),
              verticalAlignment = Alignment.CenterVertically
            ) {
              CircularProgressIndicator(modifier = Modifier.size(20.dp), color = ElegantGold, strokeWidth = 2.dp)
              Text(
                text = "Consulting Gemini AI with verified physical excerpts...",
                style = MaterialTheme.typography.bodySmall,
                color = ElegantGold
              )
            }
          }
        }
      }

      if (activeAiResult != null) {
        item(key = "ai_result_card") {
          AiResultDisplayCard(
            result = activeAiResult,
            onDismiss = onDismissAiResult
          )
        }
      }
    },
    onToggleBookmark = onToggleBookmark,
    onTranslateEnglish = onTranslateEnglish,
    onTranslateRomanUrdu = onTranslateRomanUrdu,
    onExplainPassage = onExplainPassage,
    onOpenPdfViewer = onOpenPdfViewer,
    onSearchRelatedCitations = onSearchRelatedCitations
  )
}
