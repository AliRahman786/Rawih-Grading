package com.example.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.AiFeatureResult
import com.example.model.Evaluation
import com.example.model.Language
import com.example.model.Narrator
import com.example.ui.components.AiResultDisplayCard
import com.example.ui.components.EvaluationItemCard
import com.example.ui.components.GradeBadge
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
import com.example.util.WindowDimensions

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NarratorResearchScreen(
  narrators: List<Narrator>,
  selectedNarratorId: String?,
  searchQuery: String,
  selectedGenerationFilter: String?,
  language: Language,
  windowDimensions: WindowDimensions,
  activeAiResult: AiFeatureResult? = null,
  isAiLoading: Boolean = false,
  aiErrorMessage: String? = null,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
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

  // Phone back handling when viewing detail
  if (!windowDimensions.isTabletOrExpanded && phoneDetailNarratorId != null) {
    BackHandler {
      phoneDetailNarratorId = null
    }

    val selectedNarrator = narrators.find { it.id == phoneDetailNarratorId }
    JarhWaTadilDetailScreen(
      narratorId = phoneDetailNarratorId!!,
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

  if (windowDimensions.isTabletOrExpanded) {
    // Tablet Two-Pane Split Layout
    Row(
      modifier = Modifier
        .fillMaxSize()
        .padding(16.dp),
      horizontalArrangement = Arrangement.spacedBy(16.dp)
    ) {
      // Left Pane: Search, Filter & Narrator List (approx 40%)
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
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          NarratorSearchHeader(
            searchQuery = searchQuery,
            selectedGenerationFilter = selectedGenerationFilter,
            language = language,
            onSearchQueryChange = onSearchQueryChange,
            onSearchSubmit = onSearchSubmit,
            onGenerationFilterChange = onGenerationFilterChange
          )

          LazyColumn(
            modifier = Modifier
              .fillMaxWidth()
              .weight(1f),
            verticalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            items(narrators, key = { it.id }) { narrator ->
              val isSelected = narrator.id == selectedNarrator?.id
              NarratorListItem(
                narrator = narrator,
                isSelected = isSelected,
                language = language,
                onClick = { onNarratorSelected(narrator.id) },
                onToggleBookmark = { onToggleBookmark(narrator.id) }
              )
            }
          }
        }
      }

      // Right Pane: In-depth Academic Evidence Viewer (approx 60%)
      Card(
        modifier = Modifier
          .weight(0.58f)
          .fillMaxHeight(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        if (selectedNarrator != null) {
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
        } else {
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
        language = language,
        onSearchQueryChange = onSearchQueryChange,
        onSearchSubmit = onSearchSubmit,
        onGenerationFilterChange = onGenerationFilterChange
      )

      if (narrators.isEmpty()) {
        Card(
          modifier = Modifier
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
            Text(
              text = if (language == Language.ARABIC) "لا توجد نتائج مطابقة" else "No Narrator Records Found",
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = if (language == Language.ARABIC)
                "أدخل اسم الراوي بالعربية أو الإنجليزية واضغط بحث للاستعلام من الخادم."
              else
                "Enter a narrator name in Arabic, English, or Roman Urdu and submit to query the backend.",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      } else {
        LazyColumn(
          modifier = Modifier
            .fillMaxWidth()
            .weight(1f),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          items(narrators, key = { it.id }) { narrator ->
            NarratorListItem(
              narrator = narrator,
              isSelected = false,
              language = language,
              onClick = {
                onNarratorSelected(narrator.id)
                phoneDetailNarratorId = narrator.id
              },
              onToggleBookmark = { onToggleBookmark(narrator.id) }
            )
          }
        }
      }
    }
  }
}

@Composable
fun EpubSearchEngineCard(
  searchQuery: String,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
  language: Language,
  modifier: Modifier = Modifier,
  indexedBookTitle: String = "Tahdhib al-Tahdhib (تهذيب التهذيب)",
  indexedVolumes: String = "Vols 1–12 Indexed"
) {
  Card(
    modifier = modifier
      .fillMaxWidth()
      .testTag("epub_search_engine_card"),
    colors = CardDefaults.cardColors(
      containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f)
    ),
    shape = RoundedCornerShape(12.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(12.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp)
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
            text = if (language == Language.ARABIC) "محرك بحث EPUB الحصري" else "EPUB Search Engine",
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
            text = "EPUB Only • No PDF OCR",
            style = MaterialTheme.typography.labelSmall,
            color = VerifiedEmerald,
            fontWeight = FontWeight.Bold,
            fontSize = 10.sp
          )
        }
      }

      // Metadata Display: Title & Volume
      Row(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(8.dp))
          .background(MaterialTheme.colorScheme.surface)
          .padding(horizontal = 10.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          Text(
            text = "Title:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = indexedBookTitle,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          Text(
            text = "Volume:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = indexedVolumes,
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Text input for searching narrator names across indexed EPUB files
      OutlinedTextField(
        value = searchQuery,
        onValueChange = onSearchQueryChange,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("epub_narrator_search_input"),
        placeholder = {
          Text(
            text = if (language == Language.ARABIC) "ابحث عن اسم الراوي في ملفات EPUB المفهرسة..." else "Search narrator name across indexed EPUBs...",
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
                modifier = Modifier.testTag("btn_epub_search_submit")
              ) {
                Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = "Search", tint = ElegantGold)
              }
              IconButton(onClick = { onSearchQueryChange("") }) {
                Icon(Icons.Default.Clear, contentDescription = "Clear")
              }
            }
          }
        },
        singleLine = true,
        shape = RoundedCornerShape(10.dp)
      )
    }
  }
}

@Composable
fun NarratorSearchHeader(
  searchQuery: String,
  selectedGenerationFilter: String?,
  language: Language,
  onSearchQueryChange: (String) -> Unit,
  onSearchSubmit: (String) -> Unit,
  onGenerationFilterChange: (String?) -> Unit
) {
  Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
    EpubSearchEngineCard(
      searchQuery = searchQuery,
      onSearchQueryChange = onSearchQueryChange,
      onSearchSubmit = onSearchSubmit,
      language = language
    )

    // Generation Filter Chips
    LazyRow(
      horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
      item {
        FilterChip(
          selected = selectedGenerationFilter == null,
          onClick = { onGenerationFilterChange(null) },
          label = { Text(AppStrings.allGenerations(language), style = MaterialTheme.typography.labelSmall) }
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
          }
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
          }
        )
      }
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
            modifier = Modifier.size(28.dp).testTag("bookmark_btn_${narrator.id}")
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
fun NarratorDetailView(
  narrator: Narrator,
  language: Language,
  activeAiResult: AiFeatureResult? = null,
  isAiLoading: Boolean = false,
  aiErrorMessage: String? = null,
  onBack: () -> Unit,
  onToggleBookmark: () -> Unit,
  onTranslateEnglish: (Evaluation) -> Unit = {},
  onTranslateRomanUrdu: (Evaluation) -> Unit = {},
  onExplainPassage: (Evaluation) -> Unit = {},
  onStructuredEvidence: (Narrator) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onDismissAiResult: () -> Unit = {}
) {
  Column(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp)
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically
    ) {
      IconButton(
        onClick = onBack,
        modifier = Modifier.testTag("narrator_detail_back_btn")
      ) {
        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back", tint = ElegantGold)
      }

      IconButton(
        onClick = onToggleBookmark,
        modifier = Modifier.testTag("detail_bookmark_btn")
      ) {
        Icon(
          imageVector = if (narrator.isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
          contentDescription = "Bookmark",
          tint = if (narrator.isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
        )
      }
    }

    NarratorDetailContent(
      narrator = narrator,
      language = language,
      activeAiResult = activeAiResult,
      isAiLoading = isAiLoading,
      aiErrorMessage = aiErrorMessage,
      onToggleBookmark = onToggleBookmark,
      onTranslateEnglish = onTranslateEnglish,
      onTranslateRomanUrdu = onTranslateRomanUrdu,
      onExplainPassage = onExplainPassage,
      onStructuredEvidence = onStructuredEvidence,
      onOpenPdfViewer = onOpenPdfViewer,
      onDismissAiResult = onDismissAiResult
    )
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
  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    // Optional AI Error Banner
    if (aiErrorMessage != null) {
      item {
        Card(
          modifier = Modifier.fillMaxWidth(),
          colors = CardDefaults.cardColors(containerColor = CriticismCrimson.copy(alpha = 0.15f)),
          border = CardDefaults.outlinedCardBorder().copy(brush = androidx.compose.ui.graphics.SolidColor(CriticismCrimson))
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
            IconButton(onClick = onDismissAiResult, modifier = Modifier.size(24.dp)) {
              Icon(Icons.Default.Close, contentDescription = "Dismiss", tint = CriticismCrimson)
            }
          }
        }
      }
    }

    // Optional AI Loading Indicator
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

    // Active AI Result Display Card
    if (activeAiResult != null) {
      item {
        AiResultDisplayCard(
          result = activeAiResult,
          onDismiss = onDismissAiResult
        )
      }
    }

    item {
      // Header Banner
      // -----------------------------------------------------------
      // 1-5: Academic Identity & Prosopography Dossier
      // -----------------------------------------------------------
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
          // Top Row: Canonical Name & Bookmark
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

            IconButton(onClick = onToggleBookmark) {
              Icon(
                imageVector = if (narrator.isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                contentDescription = "Bookmark",
                tint = if (narrator.isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
              )
            }
          }

          // Full Arabic Name (prominently featured in classical Naskh typography)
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

          // Alternative Names / Aliases
          if (narrator.alternativeNames.isNotEmpty()) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
              Text(
                text = if (language == Language.ARABIC) "الأسماء والكنى البديلة المشهورة:" else "Documented Alternative Names & Aliases:",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
              ) {
                narrator.alternativeNames.forEach { altName ->
                  SuggestionChip(
                    onClick = {},
                    label = { Text(altName, style = MaterialTheme.typography.labelSmall) }
                  )
                }
              }
            }
          }

          // Kunyah and Nasab
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
              Text(
                text = if (language == Language.ARABIC) "الكنية الموثقة:" else "Verified Kunyah:",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = ElegantGold
              )
              Text(
                text = narrator.kunya.ifBlank { "Not recorded" },
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.Medium,
                color = MaterialTheme.colorScheme.onSurface
              )
            }

            if (narrator.nasab.isNotBlank()) {
              Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                  text = if (language == Language.ARABIC) "النسب والانتماء:" else "Verified Nasab & Lineage:",
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.Bold,
                  color = ElegantGold
                )
                Text(
                  text = narrator.nasab,
                  style = MaterialTheme.typography.bodyMedium,
                  fontWeight = FontWeight.Medium,
                  color = MaterialTheme.colorScheme.onSurface
                )
              }
            }
          }

          // Generation Rank & Death Year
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

          // Verified Teachers & Students (Isnad Relations)
          if (narrator.verifiedTeachers.isNotEmpty() || narrator.verifiedStudents.isNotEmpty()) {
            HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))

            if (narrator.verifiedTeachers.isNotEmpty()) {
              Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                  text = if (language == Language.ARABIC) "شيوخه المعتمدون في الرواية (من روى عنهم):" else "Verified Teachers (Mashayikh & Asanid):",
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.Bold,
                  color = ElegantGold
                )
                Text(
                  text = narrator.verifiedTeachers.joinToString(" • "),
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant
                )
              }
            }

            if (narrator.verifiedStudents.isNotEmpty()) {
              Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                  text = if (language == Language.ARABIC) "أشهر تلاميذه والرواة عنه:" else "Verified Students (Transmitters from him):",
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.Bold,
                  color = ElegantGold
                )
                Text(
                  text = narrator.verifiedStudents.joinToString(" • "),
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant
                )
              }
            }
          }
        }
      }
    }

    // Biographical Synopsis Card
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
        }
      }
    }

    // Critical Research Principle: No Automatic Single Grade Calculation Notice
    item {
      Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f)),
        shape = RoundedCornerShape(12.dp)
      ) {
        Column(
          modifier = Modifier.padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Icon(Icons.Default.Balance, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(20.dp))
            Text(
              text = if (language == Language.ARABIC) "منهجية عرض أقوال النقاد دون تلفيق حكم موحد" else "Scholarly Divergence & Plurality Notice",
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }

          Text(
            text = if (language == Language.ARABIC)
              "في منهج علم الجرح والتعديل الأكاديمي، تُعرض أقوال كل إمام ناقد على حدة بسندها ومصدرها المطبوع. لا يُحسب حكم إجمالي آلي لتفادي حجب تعارض الأقوال أو إخفاء خلاف أهل العلم."
            else
              "In classical Ilm al-Rijal methodology, each critic's verdict is presented individually with verified volume and page references. RawihGrading does not calculate a single synthesized grade automatically, ensuring that scholarly disagreement (Ikhtilaf) and divergent assessments remain transparently auditable.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }
    }

    item {
      // Section Header: Scholarly Citations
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

