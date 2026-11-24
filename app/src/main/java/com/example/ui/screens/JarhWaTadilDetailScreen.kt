package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudDone
import androidx.compose.material.icons.filled.FilterList
import androidx.compose.material.icons.filled.Gavel
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.ThumbDown
import androidx.compose.material.icons.filled.ThumbUp
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.data.firebase.FirestoreNarratorRepository
import com.example.model.AiFeatureResult
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.Language
import com.example.model.Narrator
import com.example.ui.components.EvaluationItemCard
import com.example.ui.components.ExtractedGradingChipRow
import com.example.ui.components.GradingSummaryCard
import com.example.ui.components.OfflineTranslationPanel
import com.example.ui.components.buildHighlightedArabicText
import com.example.ui.components.detectVerbatimGradingBadges
import com.example.ui.components.extractVerbatimGradingsLocal
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald

/**
 * Filter mode for classifying Jarh wa Ta'dil scholarly statements.
 */
enum class JarhFilterMode {
  ALL,
  TADIL_PRAISE,
  JARH_CRITICISM,
  NEUTRAL_EXPLANATION
}

/**
 * Detail screen component dedicated to displaying classical Jarh wa Ta'dil
 * (criticism and appraisal) information for a selected narrator from Cloud Firestore.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun JarhWaTadilDetailScreen(
  narratorId: String,
  fallbackNarrator: Narrator? = null,
  language: Language = Language.ENGLISH,
  onBack: () -> Unit = {},
  onToggleBookmark: (String) -> Unit = {},
  isBookmarked: Boolean = false,
  activeAiResult: AiFeatureResult? = null,
  isAiLoading: Boolean = false,
  aiErrorMessage: String? = null,
  onTranslateEnglish: (Evaluation) -> Unit = {},
  onTranslateRomanUrdu: (Evaluation) -> Unit = {},
  onExplainPassage: (Evaluation) -> Unit = {},
  onStructuredEvidence: (Narrator) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onDismissAiResult: () -> Unit = {}
) {
  val context = LocalContext.current
  val repository = remember { FirestoreNarratorRepository(context) }
  val narratorFlow = remember(narratorId) { repository.observeNarratorDetail(narratorId) }
  val narratorState by narratorFlow.collectAsState(initial = null)
  val resolvedNarrator = narratorState ?: fallbackNarrator

  var activeFilter by remember { mutableStateOf(JarhFilterMode.ALL) }
  var isLoading by remember { mutableStateOf(fallbackNarrator == null) }

  LaunchedEffect(resolvedNarrator) {
    if (resolvedNarrator != null) {
      isLoading = false
    }
  }

  Scaffold(
    topBar = {
      TopAppBar(
        title = {
          Column {
            Text(
              text = resolvedNarrator?.canonicalName ?: "Narrator Dossier",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              maxLines = 1
            )
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
              Icon(
                Icons.Default.CloudDone,
                contentDescription = "Firestore Synced",
                tint = VerifiedEmerald,
                modifier = Modifier
                  .size(14.dp)
                  .testTag("firestore_sync_badge")
              )
              Text(
                text = "Cloud Firestore • Jarh wa Ta'dil",
                style = MaterialTheme.typography.labelSmall,
                color = VerifiedEmerald
              )
            }
          }
        },
        navigationIcon = {
          IconButton(
            onClick = onBack,
            modifier = Modifier.testTag("narrator_detail_back_btn")
          ) {
            Icon(
              Icons.AutoMirrored.Filled.ArrowBack,
              contentDescription = "Back",
              tint = ElegantGold
            )
          }
        },
        actions = {
          IconButton(
            onClick = { onToggleBookmark(narratorId) },
            modifier = Modifier.testTag("detail_bookmark_btn")
          ) {
            Icon(
              imageVector = if (isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
              contentDescription = "Bookmark",
              tint = if (isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        },
        colors = TopAppBarDefaults.topAppBarColors(
          containerColor = MaterialTheme.colorScheme.surface
        )
      )
    }
  ) { paddingValues ->
    Box(
      modifier = Modifier
        .fillMaxSize()
        .padding(paddingValues)
    ) {
      val narrator = resolvedNarrator

      when {
        narrator != null -> {
          val evaluations = narrator.evaluations
          val praiseCount = evaluations.count { it.type == EvaluationType.PRAISE }
          val criticismCount = evaluations.count { it.type == EvaluationType.CRITICISM }
          val neutralCount = evaluations.count { it.type == EvaluationType.NEUTRAL }
          val combinedVerbatimArabic = remember(narrator) {
            buildString {
              append(narrator.overallGradeArabic)
              append(' ')
              append(narrator.biographyArabic)
              evaluations.forEach { ev ->
                append(' ')
                append(ev.statementArabic)
              }
            }
          }
          val verbatimBadges = remember(combinedVerbatimArabic) {
            detectVerbatimGradingBadges(combinedVerbatimArabic)
          }

          val filteredEvaluations = remember(evaluations, activeFilter) {
            when (activeFilter) {
              JarhFilterMode.ALL -> evaluations
              JarhFilterMode.TADIL_PRAISE -> evaluations.filter { it.type == EvaluationType.PRAISE }
              JarhFilterMode.JARH_CRITICISM -> evaluations.filter { it.type == EvaluationType.CRITICISM }
              JarhFilterMode.NEUTRAL_EXPLANATION -> evaluations.filter { it.type == EvaluationType.NEUTRAL }
            }
          }

          LazyColumn(
            modifier = Modifier
              .fillMaxSize()
              .padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
            contentPadding = PaddingValues(vertical = 16.dp)
          ) {
            // 1. Academic Prosopography & Identity Card
            item {
              AcademicIdentityCard(
                narrator = narrator,
                language = language
              )
            }

            // 1b. Color-Coded Jarh wa Ta'dil Grading Summary Card
            item {
              GradingSummaryCard(
                gradeArabic = narrator.overallGradeArabic,
                gradeEnglish = narrator.overallGradeEnglish,
                gradeRomanUrdu = narrator.overallGradeRomanUrdu,
                evaluations = evaluations,
                verbatimBadges = verbatimBadges,
                language = language
              )
            }

            // 1c. Primary Verbatim Arabic Biography with 100% Offline ML Kit Translation Panel
            if (narrator.biographyArabic.isNotBlank()) {
              item {
                Card(
                  modifier = Modifier
                    .fillMaxWidth()
                    .testTag("jarh_detail_arabic_biography_card"),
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
                      text = if (language == Language.ARABIC) {
                        "الترجمة العربية الأصلية للراوي"
                      } else {
                        "Primary Verbatim Arabic Biography"
                      },
                      style = MaterialTheme.typography.labelMedium,
                      fontWeight = FontWeight.Bold,
                      color = VerifiedEmerald
                    )
                    val bioGradings = remember(narrator.biographyArabic) {
                      extractVerbatimGradingsLocal(narrator.biographyArabic)
                    }
                    val highlightedBio = remember(narrator.biographyArabic, bioGradings) {
                      buildHighlightedArabicText(narrator.biographyArabic, bioGradings)
                    }
                    ExtractedGradingChipRow(
                      gradings = bioGradings,
                      language = language
                    )
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f))
                    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
                      Text(
                        text = highlightedBio,
                        modifier = Modifier.fillMaxWidth(),
                        style = MaterialTheme.typography.bodyLarge.copy(
                          fontFamily = FontFamily.Serif,
                          lineHeight = 30.sp
                        ),
                        color = MaterialTheme.colorScheme.onSurface
                      )
                    }
                    OfflineTranslationPanel(
                      sourceArabicText = narrator.biographyArabic,
                      cardKey = "narrator_bio_${narrator.id}",
                      language = language
                    )
                  }
                }
              }
            }

            // 2. Jarh wa Ta'dil Statistical Breakdown Grid
            item {
              JarhWaTadilStatsGrid(
                totalCount = evaluations.size,
                praiseCount = praiseCount,
                criticismCount = criticismCount,
                neutralCount = neutralCount,
                language = language
              )
            }

            // 3. Interactive Assessment Filter Tabs
            item {
              JarhFilterBar(
                selectedMode = activeFilter,
                onModeSelected = { activeFilter = it },
                totalCount = evaluations.size,
                praiseCount = praiseCount,
                criticismCount = criticismCount,
                neutralCount = neutralCount,
                language = language
              )
            }

            // 4. Divergence of Scholarly Opinions Notice (Methodological Invariant)
            item {
              ScholarlyMethodologyNoticeCard(language = language)
            }

            // 5. Section Header for Filtered Evaluations
            item {
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
              ) {
                Text(
                  text = when (activeFilter) {
                    JarhFilterMode.ALL -> if (language == Language.ARABIC) "جميع أقوال الأئمة النقاد" else "All Scholarly Verdicts"
                    JarhFilterMode.TADIL_PRAISE -> if (language == Language.ARABIC) "أقوال التعديل والتوثيق" else "Appraisal & Praise Statements"
                    JarhFilterMode.JARH_CRITICISM -> if (language == Language.ARABIC) "أقوال الجرح والتضعيف" else "Criticism & Weakening Statements"
                    JarhFilterMode.NEUTRAL_EXPLANATION -> if (language == Language.ARABIC) "أقوال التوقف والبيان" else "Neutral Explanatory Statements"
                  },
                  style = MaterialTheme.typography.titleMedium,
                  fontWeight = FontWeight.Bold,
                  color = MaterialTheme.colorScheme.onSurface
                )

                Text(
                  text = "${filteredEvaluations.size} Sources",
                  style = MaterialTheme.typography.labelMedium,
                  color = ElegantGold,
                  fontWeight = FontWeight.SemiBold
                )
              }
            }

            // 6. Evaluations Cards List
            if (filteredEvaluations.isEmpty()) {
              item {
                Card(
                  modifier = Modifier.fillMaxWidth(),
                  colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
                ) {
                  Text(
                    text = if (language == Language.ARABIC)
                      "لا توجد أقوال مسجلة في هذا التصنيف لهذا الراوي."
                    else
                      "No scholarly statements recorded in this category for this narrator.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(24.dp),
                    textAlign = TextAlign.Center
                  )
                }
              }
            } else {
              items(filteredEvaluations, key = { it.id }) { eval ->
                EvaluationItemCard(
                  evaluation = eval,
                  language = language,
                  onTranslateEnglish = onTranslateEnglish,
                  onTranslateRomanUrdu = onTranslateRomanUrdu,
                  onExplainPassage = onExplainPassage,
                  onOpenPdfViewer = onOpenPdfViewer
                )
              }
            }

            item {
              Spacer(modifier = Modifier.height(32.dp))
            }
          }
        }

        isLoading -> {
          Column(
            modifier = Modifier
              .fillMaxSize()
              .testTag("firestore_loading_indicator"),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
          ) {
            CircularProgressIndicator(
              color = ElegantGold,
              strokeWidth = 3.dp,
              modifier = Modifier.size(48.dp)
            )
            Spacer(modifier = Modifier.height(16.dp))
            Text(
              text = if (language == Language.ARABIC)
                "جاري استرجاع ملف الجرح والتعديل من Cloud Firestore..."
              else
                "Retrieving Jarh wa Ta'dil dossier from Cloud Firestore...",
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }

        else -> {
          // Empty or Not Found State
          Column(
            modifier = Modifier
              .fillMaxSize()
              .padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
          ) {
            Icon(
              Icons.AutoMirrored.Filled.MenuBook,
              contentDescription = null,
              tint = ElegantGold,
              modifier = Modifier.size(56.dp)
            )
            Spacer(modifier = Modifier.height(16.dp))
            Text(
              text = if (language == Language.ARABIC)
                "لم يتم العثور على سجل الراوي في قاعدة البيانات"
              else
                "Narrator Record Not Found in Firestore",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold
            )
            Spacer(modifier = Modifier.height(8.dp))
            Button(
              onClick = onBack,
              colors = ButtonDefaults.buttonColors(containerColor = ElegantGold)
            ) {
              Text("Return to Research", color = Color.Black)
            }
          }
        }
      }
    }
  }
}

/**
 * Academic identity and biographical prosopography card.
 */
@Composable
private fun AcademicIdentityCard(
  narrator: Narrator,
  language: Language
) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("narrator_academic_header"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(16.dp),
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
        verticalAlignment = Alignment.CenterVertically
      ) {
        Box(
          modifier = Modifier
            .clip(RoundedCornerShape(6.dp))
            .background(ElegantGold.copy(alpha = 0.15f))
            .padding(horizontal = 8.dp, vertical = 4.dp)
        ) {
          Text(
            text = "CANONICAL RIJAL RECORD",
            style = MaterialTheme.typography.labelSmall,
            color = ElegantGold,
            fontWeight = FontWeight.Bold
          )
        }

        narrator.deathYearHijri?.let { death ->
          Box(
            modifier = Modifier
              .clip(RoundedCornerShape(6.dp))
              .background(MaterialTheme.colorScheme.surfaceVariant)
              .padding(horizontal = 8.dp, vertical = 4.dp)
          ) {
            Text(
              text = if (language == Language.ARABIC) "توفي $death هـ" else "Died $death AH",
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.SemiBold,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }

      // Arabic Name
      Text(
        text = narrator.nameArabic,
        style = MaterialTheme.typography.headlineSmall.copy(
          fontFamily = FontFamily.Serif,
          fontSize = 24.sp,
          lineHeight = 34.sp
        ),
        fontWeight = FontWeight.Bold,
        color = ElegantGold
      )

      // Canonical Transliteration Name
      Text(
        text = narrator.canonicalName,
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.onSurface
      )

      HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))

      // Kunyah, Nasab, Generation
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp)
      ) {
        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = if (language == Language.ARABIC) "الكنية الموثقة:" else "Kunyah:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = narrator.kunya.ifBlank { "—" },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurface
          )
        }

        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = if (language == Language.ARABIC) "الطبقة والرتبة:" else "Generation:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = if (language == Language.ARABIC) narrator.generationArabic else narrator.generation,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      if (narrator.nasab.isNotBlank()) {
        Column {
          Text(
            text = if (language == Language.ARABIC) "النسب والانتماء:" else "Lineage & Affiliation:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = narrator.nasab,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }
    }
  }
}

/**
 * Statistical card grid summarizing the Criticism (Jarh) and Appraisal (Ta'dil) distribution.
 */
@Composable
private fun JarhWaTadilStatsGrid(
  totalCount: Int,
  praiseCount: Int,
  criticismCount: Int,
  neutralCount: Int,
  language: Language
) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("jarh_stats_grid"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(14.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = if (language == Language.ARABIC) "إحصائية أقوال الجرح والتعديل" else "Criticism & Appraisal Distribution",
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface
        )

        Text(
          text = "$totalCount Statements",
          style = MaterialTheme.typography.labelSmall,
          color = ElegantGold,
          fontWeight = FontWeight.Bold
        )
      }

      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
      ) {
        // Ta'dil / Praise Box
        StatBox(
          modifier = Modifier.weight(1f),
          count = praiseCount,
          label = if (language == Language.ARABIC) "تعديل وتوثيق" else "Ta'dil (Praise)",
          color = VerifiedEmerald,
          icon = Icons.Default.ThumbUp
        )

        // Jarh / Criticism Box
        StatBox(
          modifier = Modifier.weight(1f),
          count = criticismCount,
          label = if (language == Language.ARABIC) "جرح وتضعيف" else "Jarh (Critic)",
          color = CriticismCrimson,
          icon = Icons.Default.ThumbDown
        )

        // Neutral / Bayan Box
        StatBox(
          modifier = Modifier.weight(1f),
          count = neutralCount,
          label = if (language == Language.ARABIC) "توقف وبيان" else "Neutral",
          color = ElegantGold,
          icon = Icons.Default.Balance
        )
      }
    }
  }
}

@Composable
private fun StatBox(
  modifier: Modifier = Modifier,
  count: Int,
  label: String,
  color: Color,
  icon: androidx.compose.ui.graphics.vector.ImageVector
) {
  Surface(
    modifier = modifier,
    shape = RoundedCornerShape(10.dp),
    color = color.copy(alpha = 0.12f),
    border = androidx.compose.foundation.BorderStroke(1.dp, color.copy(alpha = 0.35f))
  ) {
    Column(
      modifier = Modifier.padding(10.dp),
      horizontalAlignment = Alignment.CenterHorizontally,
      verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
      Icon(icon, contentDescription = null, tint = color, modifier = Modifier.size(18.dp))
      Text(
        text = count.toString(),
        style = MaterialTheme.typography.titleLarge,
        fontWeight = FontWeight.Bold,
        color = color
      )
      Text(
        text = label,
        style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurface,
        textAlign = TextAlign.Center,
        maxLines = 1
      )
    }
  }
}

/**
 * Filter chip bar to alternate between All, Ta'dil, Jarh, and Neutral.
 */
@Composable
private fun JarhFilterBar(
  selectedMode: JarhFilterMode,
  onModeSelected: (JarhFilterMode) -> Unit,
  totalCount: Int,
  praiseCount: Int,
  criticismCount: Int,
  neutralCount: Int,
  language: Language
) {
  LazyRow(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("jarh_filter_row"),
    horizontalArrangement = Arrangement.spacedBy(8.dp)
  ) {
    item {
      FilterChip(
        selected = selectedMode == JarhFilterMode.ALL,
        onClick = { onModeSelected(JarhFilterMode.ALL) },
        label = { Text("All ($totalCount)") },
        leadingIcon = { Icon(Icons.Default.FilterList, contentDescription = null, modifier = Modifier.size(16.dp)) },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = ElegantGold,
          selectedLabelColor = Color.Black
        )
      )
    }

    item {
      FilterChip(
        selected = selectedMode == JarhFilterMode.TADIL_PRAISE,
        onClick = { onModeSelected(JarhFilterMode.TADIL_PRAISE) },
        label = { Text("Ta'dil ($praiseCount)") },
        leadingIcon = { Icon(Icons.Default.ThumbUp, contentDescription = null, modifier = Modifier.size(16.dp)) },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = VerifiedEmerald,
          selectedLabelColor = Color.White
        )
      )
    }

    item {
      FilterChip(
        selected = selectedMode == JarhFilterMode.JARH_CRITICISM,
        onClick = { onModeSelected(JarhFilterMode.JARH_CRITICISM) },
        label = { Text("Jarh ($criticismCount)") },
        leadingIcon = { Icon(Icons.Default.ThumbDown, contentDescription = null, modifier = Modifier.size(16.dp)) },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = CriticismCrimson,
          selectedLabelColor = Color.White
        )
      )
    }

    item {
      FilterChip(
        selected = selectedMode == JarhFilterMode.NEUTRAL_EXPLANATION,
        onClick = { onModeSelected(JarhFilterMode.NEUTRAL_EXPLANATION) },
        label = { Text("Neutral ($neutralCount)") },
        leadingIcon = { Icon(Icons.Default.Balance, contentDescription = null, modifier = Modifier.size(16.dp)) },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = ElegantGold.copy(alpha = 0.8f),
          selectedLabelColor = Color.Black
        )
      )
    }
  }
}

/**
 * Classical Hadith Research Rule: Preserves divergence of scholarly opinions (Ikhtilaf).
 */
@Composable
private fun ScholarlyMethodologyNoticeCard(language: Language) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("methodology_guard_card"),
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
        Icon(Icons.Default.Gavel, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(20.dp))
        Text(
          text = if (language == Language.ARABIC) "ضابط المنهج العلمي: عرض أقوال الأئمة بلا تلفيق" else "Academic Rule: Direct Scholarly Attribution",
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.Bold,
          color = ElegantGold
        )
      }

      Text(
        text = if (language == Language.ARABIC)
          "تُعرض أحكام كل إمام ناقد (كالإمام أحمد، وابن معين، والبخاري، وأبي حاتم) موثقة بالجزء والصفحة من أمهات كتب الرجال، دون اختزال الخلاف العلمي في تقدير آلي مفرد."
        else
          "Every critic's verdict (e.g. Ahmad ibn Hanbal, Yahya ibn Ma'in, Al-Bukhari, Abu Hatim) is preserved with verified volume and page references from canonical works, ensuring scholarly divergence remains transparently verifiable.",
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant
      )
    }
  }
}
