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
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudDone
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
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MenuAnchorType
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.FilterChip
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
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
import com.example.ui.components.OfflineTranslationPanel
import com.example.ui.components.buildHighlightedArabicText
import com.example.ui.components.detectVerbatimGradingBadges
import com.example.ui.components.extractVerbatimGradingsLocal
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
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
  val parts = mutableListOf(
    citation.bookTitle,
    "Vol. ${citation.volume}",
    "p. ${citation.page}"
  )
  val entry = citation.entryNo?.trim()
  if (!entry.isNullOrEmpty()) {
    parts.add("#$entry")
  }
  return "[${parts.joinToString(" • ")}]"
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
  onDismissAiResult: () -> Unit = {}
) {
  var phoneDetailNarratorId by remember { mutableStateOf<String?>(null) }
  var selectedCitation by remember { mutableStateOf<CitationResult?>(null) }

  // Phone back handling when viewing a citation detail
  if (!windowDimensions.isTabletOrExpanded && selectedCitation != null) {
    BackHandler { selectedCitation = null }
    CitationDetailScreen(
      citation = selectedCitation!!,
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
        .padding(16.dp),
      horizontalArrangement = Arrangement.spacedBy(16.dp)
    ) {
      // Left Pane: Search, Dynamic Book Dropdown & Results
      Card(
        modifier = Modifier
          .weight(0.44f)
          .fillMaxHeight(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxSize()
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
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
          .weight(0.56f)
          .fillMaxHeight(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        when {
          activeTabletCitation != null && (selectedCitation != null || citationResults.isNotEmpty()) -> {
            CitationDetailContent(
              citation = activeTabletCitation,
              language = language
            )
          }
          selectedNarrator != null -> {
            NarratorDetailContent(
              narrator = selectedNarrator,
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
    // Phone Single-Column Layout
    Column(
      modifier = Modifier
        .fillMaxSize()
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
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

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EpubSearchEngineCard(
  searchQuery: String,
  indexedBooks: List<IndexedBookInfo>,
  selectedBookTitleFilter: String?,
  citationSearchSummary: CitationSearchSummary?,
  isWakingServer: Boolean,
  isSearchLoading: Boolean,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
  onBookFilterSelected: (String?) -> Unit,
  onRefreshSearch: () -> Unit,
  onRefreshIndexedBooks: () -> Unit,
  language: Language,
  modifier: Modifier = Modifier
) {
  var dropdownExpanded by remember { mutableStateOf(false) }

  val totalIndexedEntries = remember(indexedBooks) {
    indexedBooks.sumOf { it.totalEntries }
  }
  val selectedBookInfo = remember(indexedBooks, selectedBookTitleFilter) {
    indexedBooks.find { it.bookTitle == selectedBookTitleFilter }
  }
  val dropdownLabel = when {
    selectedBookInfo != null -> {
      val vols = if (selectedBookInfo.volumes.isNotEmpty()) {
        " • Vols ${selectedBookInfo.volumes.joinToString(",")}"
      } else ""
      "${selectedBookInfo.bookTitle} (${selectedBookInfo.totalEntries}$vols)"
    }
    indexedBooks.isEmpty() -> {
      if (language == Language.ARABIC)
        "جميع الكتب المفهرسة (لا توجد كتب مفهرسة بعد)"
      else
        "All Indexed Books (0 books in Neon DB)"
    }
    else -> {
      if (language == Language.ARABIC)
        "جميع الكتب المفهرسة (${indexedBooks.size} كتب • $totalIndexedEntries ترجمة)"
      else
        "All Indexed Books (${indexedBooks.size} books • $totalIndexedEntries entries)"
    }
  }

  Card(
    modifier = modifier
      .fillMaxWidth()
      .testTag("epub_search_engine_card"),
    colors = CardDefaults.cardColors(
      containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f)
    ),
    shape = RoundedCornerShape(14.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(12.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          Icon(
            Icons.Default.FindInPage,
            contentDescription = null,
            tint = ElegantGold,
            modifier = Modifier.size(18.dp)
          )
          Text(
            text = if (language == Language.ARABIC) "محرك بحث كتب الرجال (EPUB)" else "Deterministic Rijal Search",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
        Box(
          modifier = Modifier
            .clip(RoundedCornerShape(4.dp))
            .background(VerifiedEmerald.copy(alpha = 0.15f))
            .border(0.8.dp, VerifiedEmerald.copy(alpha = 0.4f), RoundedCornerShape(4.dp))
            .padding(horizontal = 6.dp, vertical = 2.dp)
        ) {
          Text(
            text = "Neon SQL • Zero AI",
            style = MaterialTheme.typography.labelSmall,
            color = VerifiedEmerald,
            fontWeight = FontWeight.Bold,
            fontSize = 10.sp
          )
        }
      }

      // Dynamic Book Selector Dropdown (fed strictly by GET /api/v1/books/indexed)
      Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)
      ) {
        ExposedDropdownMenuBox(
          expanded = dropdownExpanded,
          onExpandedChange = { dropdownExpanded = !dropdownExpanded },
          modifier = Modifier.weight(1f)
        ) {
          OutlinedTextField(
            value = dropdownLabel,
            onValueChange = {},
            readOnly = true,
            singleLine = true,
            label = {
              Text(
                text = if (language == Language.ARABIC) "الكتاب المفهرس" else "Indexed Book Filter",
                style = MaterialTheme.typography.labelSmall
              )
            },
            trailingIcon = {
              ExposedDropdownMenuDefaults.TrailingIcon(expanded = dropdownExpanded)
            },
            modifier = Modifier
              .menuAnchor(MenuAnchorType.PrimaryNotEditable)
              .fillMaxWidth()
              .testTag("indexed_book_filter_dropdown"),
            textStyle = MaterialTheme.typography.bodySmall,
            shape = RoundedCornerShape(10.dp)
          )

          ExposedDropdownMenu(
            expanded = dropdownExpanded,
            onDismissRequest = { dropdownExpanded = false }
          ) {
            DropdownMenuItem(
              text = {
                Column {
                  Text(
                    text = if (language == Language.ARABIC) "جميع الكتب المفهرسة" else "All Indexed Books",
                    fontWeight = if (selectedBookTitleFilter == null) FontWeight.Bold else FontWeight.Normal
                  )
                  Text(
                    text = "${indexedBooks.size} books • $totalIndexedEntries entries in Neon DB",
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                  )
                }
              },
              onClick = {
                dropdownExpanded = false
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
                  dropdownExpanded = false
                  onBookFilterSelected(book.bookTitle)
                },
                modifier = Modifier.testTag("book_filter_option_${book.bookTitle.hashCode()}")
              )
            }
          }
        }

        IconButton(
          onClick = onRefreshIndexedBooks,
          modifier = Modifier
            .size(48.dp)
            .testTag("btn_refresh_indexed_books")
        ) {
          Icon(
            Icons.Default.Refresh,
            contentDescription = "Refresh indexed books",
            tint = ElegantGold
          )
        }
      }

      // Search Input with IME Search Action & Submit Button
      OutlinedTextField(
        value = searchQuery,
        onValueChange = onSearchQueryChange,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("epub_narrator_search_input"),
        placeholder = {
          Text(
            text = if (language == Language.ARABIC)
              "اكتب اسم الراوي (مثل: مالك بن أنس أو سفيان)..."
            else
              "Search narrator name in Arabic (e.g., مالك بن أنس)...",
            style = MaterialTheme.typography.bodySmall
          )
        },
        leadingIcon = {
          Icon(Icons.Default.PersonSearch, contentDescription = null, tint = ElegantGold)
        },
        trailingIcon = {
          if (searchQuery.isNotEmpty()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
              IconButton(
                onClick = { onSearchSubmit(searchQuery) },
                modifier = Modifier
                  .size(48.dp)
                  .testTag("btn_epub_search_submit")
              ) {
                Icon(
                  Icons.AutoMirrored.Filled.ArrowForward,
                  contentDescription = "Run search",
                  tint = ElegantGold
                )
              }
              IconButton(
                onClick = { onSearchQueryChange("") },
                modifier = Modifier
                  .size(48.dp)
                  .testTag("btn_epub_search_clear")
              ) {
                Icon(Icons.Default.Clear, contentDescription = "Clear search")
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
        shape = RoundedCornerShape(10.dp)
      )

      if (isSearchLoading) {
        LinearProgressIndicator(
          modifier = Modifier
            .fillMaxWidth()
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
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            CircularProgressIndicator(
              modifier = Modifier.size(16.dp),
              strokeWidth = 2.dp,
              color = ElegantGold
            )
            Text(
              text = if (language == Language.ARABIC)
                "جاري إيقاظ خادم البحث وقاعدة بيانات Neon (قد يستغرق بضع ثوانٍ)..."
              else
                "Waking search server and Neon database (Render cold start)...",
              style = MaterialTheme.typography.labelSmall,
              color = ElegantGold,
              fontWeight = FontWeight.SemiBold
            )
          }
        }
      }

      // Live Telemetry Bar (Total count, ms latency, Offline Cache vs Live Neon DB, Refresh)
      if (citationSearchSummary != null) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 10.dp, vertical = 6.dp)
            .testTag("search_telemetry_bar"),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.weight(1f)
          ) {
            Icon(
              imageVector = if (citationSearchSummary.fromOfflineCache) Icons.Default.OfflineBolt else Icons.Default.CloudDone,
              contentDescription = null,
              tint = if (citationSearchSummary.fromOfflineCache) ElegantGold else VerifiedEmerald,
              modifier = Modifier.size(15.dp)
            )
            val latencyStr = String.format(Locale.US, "%.1f ms", citationSearchSummary.executionTimeMs)
            val sourceLabel = if (citationSearchSummary.fromOfflineCache) "Offline Cache" else "Live Neon DB"
            Text(
              text = "${citationSearchSummary.totalCount} results • $latencyStr • $sourceLabel",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurface,
              maxLines = 1,
              overflow = TextOverflow.Ellipsis
            )
          }

          TextButton(
            onClick = onRefreshSearch,
            modifier = Modifier
              .heightIn(min = 48.dp)
              .testTag("btn_force_refresh_search")
          ) {
            Icon(
              Icons.Default.Refresh,
              contentDescription = "Refresh from Neon",
              tint = ElegantGold,
              modifier = Modifier.size(15.dp)
            )
            Spacer(modifier = Modifier.width(4.dp))
            Text(
              text = if (language == Language.ARABIC) "تحديث" else "Refresh",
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
  Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
    EpubSearchEngineCard(
      searchQuery = searchQuery,
      indexedBooks = indexedBooks,
      selectedBookTitleFilter = selectedBookTitleFilter,
      citationSearchSummary = citationSearchSummary,
      isWakingServer = isWakingServer,
      isSearchLoading = isSearchLoading,
      onSearchQueryChange = onSearchQueryChange,
      onSearchSubmit = onSearchSubmit,
      onBookFilterSelected = onBookFilterSelected,
      onRefreshSearch = onRefreshSearch,
      onRefreshIndexedBooks = onRefreshIndexedBooks,
      language = language
    )

    LazyRow(
      horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
      item {
        FilterChip(
          selected = selectedGenerationFilter == null,
          onClick = { onGenerationFilterChange(null) },
          label = { Text(AppStrings.allGenerations(language), style = MaterialTheme.typography.labelSmall) },
          modifier = Modifier.testTag("filter_gen_all")
        )
      }
      item {
        FilterChip(
          selected = selectedGenerationFilter == "Tabi'i",
          onClick = { onGenerationFilterChange("Tabi'i") },
          label = {
            Text(
              if (language == Language.ARABIC) "التابعون" else "Tabi'i",
              style = MaterialTheme.typography.labelSmall
            )
          },
          modifier = Modifier.testTag("filter_gen_tabii")
        )
      }
      item {
        FilterChip(
          selected = selectedGenerationFilter == "Tabi' al-Tabi'in",
          onClick = { onGenerationFilterChange("Tabi' al-Tabi'in") },
          label = {
            Text(
              if (language == Language.ARABIC) "أتباع التابعين" else "Tabi' al-Tabi'in",
              style = MaterialTheme.typography.labelSmall
            )
          },
          modifier = Modifier.testTag("filter_gen_tabi_tabiin")
        )
      }
    }
  }
}

@Composable
private fun SearchResultsFeed(
  citationResults: List<CitationResult>,
  primaryBiographies: List<CitationResult>,
  scholarlyMentions: List<CitationResult>,
  citationSearchSummary: CitationSearchSummary?,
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
    verticalArrangement = Arrangement.spacedBy(10.dp)
  ) {
    if (hasCitations) {
      // Two-Tab Result View: Primary Biographies (ترجمة الراوي) vs Mentions (ذكره في التراجم)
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
              .heightIn(min = 48.dp)
              .testTag("tab_primary_biographies"),
            text = {
              Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                  text = if (language == Language.ARABIC) "ترجمة الراوي ($primaryCount)" else "Primary Biographies ($primaryCount)",
                  style = MaterialTheme.typography.labelMedium,
                  fontWeight = if (activeTabIndex == 0) FontWeight.Bold else FontWeight.Medium,
                  color = if (activeTabIndex == 0) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
                  maxLines = 1,
                  overflow = TextOverflow.Ellipsis
                )
                if (language != Language.ARABIC) {
                  Text(
                    text = "ترجمة الراوي",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (activeTabIndex == 0) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant
                  )
                }
              }
            }
          )

          Tab(
            selected = activeTabIndex == 1,
            onClick = { activeTabIndex = 1 },
            modifier = Modifier
              .heightIn(min = 48.dp)
              .testTag("tab_scholarly_mentions"),
            text = {
              Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                  text = if (language == Language.ARABIC) "ذكره في التراجم ($mentionsCount)" else "Mentions ($mentionsCount)",
                  style = MaterialTheme.typography.labelMedium,
                  fontWeight = if (activeTabIndex == 1) FontWeight.Bold else FontWeight.Medium,
                  color = if (activeTabIndex == 1) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
                  maxLines = 1,
                  overflow = TextOverflow.Ellipsis
                )
                if (language != Language.ARABIC) {
                  Text(
                    text = "ذكره في التراجم",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (activeTabIndex == 1) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
                  )
                }
              }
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
  isSelected: Boolean,
  language: Language,
  onClick: () -> Unit
) {
  val context = LocalContext.current
  val provenance = remember(citation) { formatProvenanceHeader(citation) }
  val gradings = remember(citation.id, citation.extractedGradings, citation.bodyDisplay) {
    citation.extractedGradings.ifEmpty { extractVerbatimGradingsLocal(citation.bodyDisplay) }
  }
  val highlightedBody = remember(citation.bodyDisplay, gradings) {
    buildHighlightedArabicText(citation.bodyDisplay, gradings)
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
        .padding(14.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      // Exact Provenance Header + Match Scope Badge
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = provenance,
          style = MaterialTheme.typography.labelSmall,
          fontWeight = FontWeight.Bold,
          color = ElegantGold,
          maxLines = 2,
          overflow = TextOverflow.Ellipsis,
          modifier = Modifier
            .weight(1f)
            .testTag("citation_provenance_${citation.id}")
        )
        Spacer(modifier = Modifier.width(8.dp))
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
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
          )
        }
      }

      // Compact Extracted Grading Chips Row (strictly verbatim; hidden if empty)
      ExtractedGradingChipRow(
        gradings = gradings,
        language = language
      )

      // Verbatim Arabic Heading + Highlighted Body in RTL Serif
      CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        Column(
          modifier = Modifier.fillMaxWidth(),
          verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          Text(
            text = citation.headingDisplay,
            style = MaterialTheme.typography.titleMedium.copy(
              fontFamily = FontFamily.Serif,
              lineHeight = 28.sp
            ),
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
          Text(
            text = highlightedBody,
            style = MaterialTheme.typography.bodyMedium.copy(
              fontFamily = FontFamily.Serif,
              lineHeight = 26.sp
            ),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 6,
            overflow = TextOverflow.Ellipsis
          )
        }
      }

      // 100% Offline On-Demand ML Kit Translation (English LTR & Urdu RTL) below primary Arabic citation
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

      // Footer Actions: View Full Biography + Open Drive Source
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = if (language == Language.ARABIC) "اضغط لعرض النص الكامل وملخص الجرح والتعديل" else "Tap for full biography & grading summary",
          style = MaterialTheme.typography.labelSmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          modifier = Modifier.weight(1f)
        )

        if (hasValidDriveUrl) {
          OutlinedButton(
            onClick = { openValidatedExternalUrl(context, citation.driveUrl) },
            modifier = Modifier
              .heightIn(min = 48.dp)
              .testTag("citation_drive_btn_${citation.id}"),
            border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.6f))
          ) {
            Icon(
              Icons.AutoMirrored.Filled.OpenInNew,
              contentDescription = "Open Drive Source",
              tint = ElegantGold,
              modifier = Modifier.size(16.dp)
            )
            Spacer(modifier = Modifier.width(6.dp))
            Text(
              text = if (language == Language.ARABIC) "فتح المصدر" else "Open Drive Source",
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

@Composable
fun CitationDetailScreen(
  citation: CitationResult,
  language: Language,
  onBack: () -> Unit
) {
  Column(
    modifier = Modifier
      .fillMaxSize()
      .padding(horizontal = 16.dp, vertical = 10.dp)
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
        text = if (language == Language.ARABIC) "تفاصيل الترجمة والمصدر المسند" else "Verbatim Citation & Jarh wa Ta'dil",
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface
      )
    }

    CitationDetailContent(
      citation = citation,
      language = language,
      modifier = Modifier
        .fillMaxWidth()
        .weight(1f)
    )
  }
}

@Composable
fun CitationDetailContent(
  citation: CitationResult,
  language: Language,
  modifier: Modifier = Modifier
) {
  val context = LocalContext.current
  val provenance = remember(citation) { formatProvenanceHeader(citation) }
  val gradings = remember(citation.id, citation.extractedGradings, citation.bodyDisplay) {
    citation.extractedGradings.ifEmpty { extractVerbatimGradingsLocal(citation.bodyDisplay) }
  }
  val highlightedBody = remember(citation.bodyDisplay, gradings) {
    buildHighlightedArabicText(citation.bodyDisplay, gradings)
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
      .padding(16.dp)
      .testTag("citation_detail_content"),
    verticalArrangement = Arrangement.spacedBy(16.dp)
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
            .padding(16.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Text(
            text = provenance,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          if (!citation.edition.isNullOrBlank()) {
            Text(
              text = "Edition: ${citation.edition}",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
          CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
            Text(
              text = citation.headingDisplay,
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
            .padding(16.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Text(
            text = if (language == Language.ARABIC) "النص العربي الحرفي من المصدر" else "Verbatim Arabic Text (Unmodified from EPUB)",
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
  activeAiResult: AiFeatureResult? = null,
  isAiLoading: Boolean = false,
  aiErrorMessage: String? = null,
  onToggleBookmark: () -> Unit,
  onTranslateEnglish: (Evaluation) -> Unit = {},
  onTranslateRomanUrdu: (Evaluation) -> Unit = {},
  onExplainPassage: (Evaluation) -> Unit = {},
  onStructuredEvidence: (Narrator) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onDismissAiResult: () -> Unit = {}
) {
  val verbatimBadges = remember(narrator) {
    detectVerbatimGradingBadges(
      "${narrator.overallGradeArabic} ${narrator.biographyArabic} " +
        narrator.evaluations.joinToString(" ") { it.statementArabic }
    )
  }

  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    if (aiErrorMessage != null) {
      item {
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
      item {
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
      item {
        AiResultDisplayCard(
          result = activeAiResult,
          onDismiss = onDismissAiResult
        )
      }
    }

    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("narrator_academic_header"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.Top
          ) {
            Column(modifier = Modifier.weight(1f)) {
              Text(
                text = "CANONICAL NARRATOR RECORD",
                style = MaterialTheme.typography.labelSmall,
                color = ElegantGold,
                fontWeight = FontWeight.Bold
              )
              Text(
                text = narrator.canonicalName,
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
            }

            IconButton(onClick = onToggleBookmark, modifier = Modifier.size(48.dp)) {
              Icon(
                imageVector = if (narrator.isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                contentDescription = "Bookmark",
                tint = if (narrator.isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
              )
            }
          }

          Box(
            modifier = Modifier
              .fillMaxWidth()
              .clip(RoundedCornerShape(8.dp))
              .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
              .padding(12.dp)
          ) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
              Text(
                text = "الاسم الكامل والرسم العربي المعتمد:",
                style = MaterialTheme.typography.labelSmall,
                color = ElegantGold,
                fontWeight = FontWeight.Bold
              )
              Text(
                text = narrator.nameArabic,
                style = MaterialTheme.typography.titleLarge.copy(
                  fontFamily = FontFamily.Serif,
                  lineHeight = 32.sp
                ),
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
            }
          }

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
          ) {
            Box(
              modifier = Modifier
                .clip(RoundedCornerShape(4.dp))
                .background(ElegantGold.copy(alpha = 0.15f))
                .padding(horizontal = 8.dp, vertical = 4.dp)
            ) {
              Text(
                text = if (language == Language.ARABIC) narrator.generationArabic else narrator.generation,
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = ElegantGold
              )
            }

            narrator.deathYearHijri?.let { death ->
              Box(
                modifier = Modifier
                  .clip(RoundedCornerShape(4.dp))
                  .background(MaterialTheme.colorScheme.surfaceVariant)
                  .padding(horizontal = 8.dp, vertical = 4.dp)
              ) {
                Text(
                  text = if (language == Language.ARABIC) "توفي سنة $death هـ" else "Died $death AH",
                  style = MaterialTheme.typography.labelSmall,
                  color = MaterialTheme.colorScheme.onSurface
                )
              }
            }
          }
        }
      }
    }

    item {
      GradingSummaryCard(
        gradeArabic = narrator.overallGradeArabic,
        gradeEnglish = narrator.overallGradeEnglish,
        gradeRomanUrdu = narrator.overallGradeRomanUrdu,
        evaluations = narrator.evaluations,
        verbatimBadges = verbatimBadges,
        language = language
      )
    }

    item {
      Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(12.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(16.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          Text(
            text = if (language == Language.ARABIC) "نبذة عن الراوي وتوثيقه التاريخي" else "Academic Biographical Synopsis",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = when (language) {
              Language.ARABIC -> narrator.biographyArabic
              Language.ROMAN_URDU -> narrator.biographyRomanUrdu
              Language.ENGLISH -> narrator.biographyEnglish
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface
          )
          if (narrator.biographyArabic.isNotBlank()) {
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
            OfflineTranslationPanel(
              sourceArabicText = narrator.biographyArabic,
              cardKey = "narrator_research_bio_${narrator.id}",
              language = language
            )
          }
        }
      }
    }

    item {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = AppStrings.scholarlyEvaluationsTitle(language),
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface
        )

        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          Icon(
            Icons.Default.CheckCircle,
            contentDescription = null,
            tint = VerifiedEmerald,
            modifier = Modifier.size(16.dp)
          )
          Text(
            text = "${narrator.evaluations.size} Sources",
            style = MaterialTheme.typography.labelSmall,
            color = VerifiedEmerald,
            fontWeight = FontWeight.Bold
          )
        }
      }
    }

    items(narrator.evaluations, key = { it.id }) { evaluation ->
      EvaluationItemCard(
        evaluation = evaluation,
        language = language,
        onTranslateEnglish = onTranslateEnglish,
        onTranslateRomanUrdu = onTranslateRomanUrdu,
        onExplainPassage = onExplainPassage,
        onOpenPdfViewer = onOpenPdfViewer
      )
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
}
