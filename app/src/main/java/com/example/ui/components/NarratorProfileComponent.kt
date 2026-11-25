package com.example.ui.components

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.AccountTree
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Gavel
import androidx.compose.material.icons.filled.HistoryEdu
import androidx.compose.material.icons.filled.PersonSearch
import androidx.compose.material.icons.filled.School
import androidx.compose.material.icons.filled.ThumbDown
import androidx.compose.material.icons.filled.ThumbUp
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.R
import com.example.model.CitationResult
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.Language
import com.example.model.Narrator
import com.example.model.RelatedHadithEntry
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.ArabicNormalizer
import com.example.util.NarratorSearchAccuracy

/**
 * Filter modes for Jarh wa Ta'dil scholarly verdicts within the Narrator Profile.
 */
enum class NarratorVerdictFilter {
  ALL,
  TADIL_PRAISE,
  JARH_CRITICISM,
  NEUTRAL_EXPLANATION
}

/**
 * Deterministic summary of a narrator's Jarh wa Ta'dil standing computed strictly
 * from attested evaluations and verbatim Arabic text (zero fabrication).
 */
data class JarhWaTadilStatusSummary(
  val totalCount: Int,
  val praiseCount: Int,
  val criticismCount: Int,
  val neutralCount: Int,
  val praiseRatio: Float,
  val criticismRatio: Float,
  val neutralRatio: Float,
  val dominantSeverity: GradingBadgeSeverity,
  val verbatimBadges: List<VerbatimGradingBadge>
)

fun computeJarhWaTadilStatusSummary(narrator: Narrator): JarhWaTadilStatusSummary {
  val evaluations = narrator.evaluations
  val total = evaluations.size
  val praise = evaluations.count { it.type == EvaluationType.PRAISE }
  val criticism = evaluations.count { it.type == EvaluationType.CRITICISM }
  val neutral = evaluations.count { it.type == EvaluationType.NEUTRAL }

  val combinedArabic = buildString {
    append(narrator.overallGradeArabic)
    append(' ')
    append(narrator.biographyArabic)
    evaluations.forEach { ev ->
      append(' ')
      append(ev.statementArabic)
    }
  }
  val badges = detectVerbatimGradingBadges(combinedArabic)
  val dominantSeverity = when {
    badges.any { it.severity == GradingBadgeSeverity.WEAK_OR_CRITICIZED } && criticism > praise ->
      GradingBadgeSeverity.WEAK_OR_CRITICIZED
    badges.any { it.severity == GradingBadgeSeverity.HIGH_TRUST } && praise >= criticism ->
      GradingBadgeSeverity.HIGH_TRUST
    criticism > praise && criticism > 0 -> GradingBadgeSeverity.WEAK_OR_CRITICIZED
    praise > 0 -> GradingBadgeSeverity.HIGH_TRUST
    badges.isNotEmpty() -> badges.first().severity
    else -> GradingBadgeSeverity.NEUTRAL
  }

  val denom = if (total > 0) total.toFloat() else 1f
  return JarhWaTadilStatusSummary(
    totalCount = total,
    praiseCount = praise,
    criticismCount = criticism,
    neutralCount = neutral,
    praiseRatio = if (total > 0) praise / denom else 0f,
    criticismRatio = if (total > 0) criticism / denom else 0f,
    neutralRatio = if (total > 0) neutral / denom else 0f,
    dominantSeverity = dominantSeverity,
    verbatimBadges = badges
  )
}

private val ARABIC_LETTER_CLASS = "\u0621-\u064A\u0671\u06CC\u06A9"
private val HAS_ARABIC_REGEX = Regex("[\u0600-\u06FF]")

/**
 * Builds a strict word-boundary regex for a normalized Arabic narrator name, matching
 * `backend/services/arabic_normalizer.py::build_exact_narrator_regex()`:
 * - Never matches substrings inside longer words (e.g. "علي" will NOT match "عليه" or "يعلى").
 * - Handles patronymic `بن` / `ابن` and kunyah inflection `ابو` / `ابي` / `ابا`.
 * - Allows optional definite article `ال` on a trailing long nisbah in multi-token queries.
 */
private fun buildStrictArabicNameRegex(rawName: String): Regex? {
  val norm = ArabicNormalizer.normalize(rawName)
  if (norm.length < 3 || !HAS_ARABIC_REGEX.containsMatchIn(norm)) return null
  val tokens = norm.split(' ').filter { it.isNotBlank() }
  if (tokens.isEmpty()) return null

  val parts = tokens.mapIndexed { idx, tok ->
    when {
      tok == "بن" || tok == "ابن" -> "(?:ا)?بن"
      tok == "ابو" || tok == "ابي" || tok == "ابا" -> "اب[ويا]"
      idx == tokens.lastIndex && tokens.size >= 2 && tok.startsWith("ال") && tok.length >= 5 ->
        "(?:ال)?${Regex.escape(tok.removePrefix("ال"))}"
      idx == tokens.lastIndex && tokens.size >= 2 && !tok.startsWith("ال") && tok.length >= 4 ->
        "(?:ال)?${Regex.escape(tok)}"
      else -> Regex.escape(tok)
    }
  }
  val phrase = parts.joinToString("\\s+")
  return Regex("(?<![$ARABIC_LETTER_CLASS])$phrase(?![$ARABIC_LETTER_CLASS])")
}

private fun buildStrictLatinNameRegex(rawName: String): Regex? {
  val cleaned = rawName.trim().replace(Regex("\\s+"), " ")
  if (cleaned.length < 3 || HAS_ARABIC_REGEX.containsMatchIn(cleaned)) return null
  val pattern = cleaned.split(' ')
    .filter { it.isNotBlank() }
    .joinToString("\\s+") { Regex.escape(it) }
  if (pattern.isEmpty()) return null
  return Regex("(?i)(?<![a-z0-9])$pattern(?![a-z0-9])")
}

/**
 * Grounded derivation of related hadith / attested source entries for a narrator.
 * Merges explicit `narrator.relatedHadithEntries` with strictly verified `CitationResult` records:
 * - Enforces exact word-boundary Arabic/Latin matching (zero substring leakage).
 * - Requires non-empty provenance (`bookTitle`, `volume`, `page`) on derived citations.
 * - Prioritizes `primary_biography` entries ahead of `scholarly_mention` entries, ordered by `matchScore`.
 * - Never fabricates or hallucinates unattested hadith entries.
 */
fun deriveRelatedHadithEntries(
  narrator: Narrator,
  relatedCitations: List<CitationResult> = emptyList()
): List<RelatedHadithEntry> {
  val explicitResult = mutableListOf<RelatedHadithEntry>()
  val seenKeys = mutableSetOf<String>()

  for (entry in narrator.relatedHadithEntries) {
    if (entry.matnArabic.isBlank() && entry.matnTranslation.isBlank()) continue
    val key = entry.sourceCitationId?.let { "cit_$it" }
      ?: "${entry.collectionArabic.trim()}_${entry.hadithNumber.trim()}_${entry.matnArabic.take(48)}"
    if (seenKeys.add(key)) {
      explicitResult.add(entry)
    }
  }

  val arabicRegexes = buildList {
    buildStrictArabicNameRegex(narrator.nameArabic)?.let { add(it) }
    narrator.alternativeNames.forEach { alias ->
      buildStrictArabicNameRegex(alias)?.let { add(it) }
    }
  }
  val latinRegexes = buildList {
    buildStrictLatinNameRegex(narrator.canonicalName)?.let { add(it) }
    buildStrictLatinNameRegex(narrator.nameEnglish)?.let { add(it) }
    narrator.alternativeNames.forEach { alias ->
      buildStrictLatinNameRegex(alias)?.let { add(it) }
    }
  }

  // Strict accuracy guard: never blindly attach citations when narrator identity is empty.
  if (arabicRegexes.isEmpty() && latinRegexes.isEmpty()) {
    return explicitResult
  }

  val matchedCitations = mutableListOf<Pair<CitationResult, RelatedHadithEntry>>()
  for (citation in relatedCitations) {
    val key = "cit_${citation.id}"
    if (key in seenKeys) continue
    // Require grounded bibliographic provenance and non-empty body
    if (citation.bookTitle.isBlank() || citation.volume.isBlank() || citation.page.isBlank()) continue
    if (citation.bodyDisplay.isBlank() && citation.headingDisplay.isBlank()) continue

    val haystackArabic = ArabicNormalizer.normalize("${citation.headingDisplay} ${citation.bodyDisplay}")
    val haystackRaw = "${citation.headingDisplay} ${citation.bodyDisplay}"
    val narratorNorm = ArabicNormalizer.normalize(narrator.nameArabic)
    val matchesNarrator = (arabicRegexes.any { it.containsMatchIn(haystackArabic) } &&
      NarratorSearchAccuracy.passesStrictAliDisambiguation(haystackRaw, narratorNorm)) ||
      latinRegexes.any { it.containsMatchIn(haystackRaw) }
    if (!matchesNarrator) continue

    if (seenKeys.add(key)) {
      val firstGrading = citation.extractedGradings.firstOrNull()?.keywordVerbatim.orEmpty()
      val role = if (citation.matchScope == "primary_biography") "Primary Tarjamah" else "Isnad / Citation Mention"
      val dualPages = NarratorSearchAccuracy.resolveDualPages(
        page = citation.page,
        bodyDisplay = citation.bodyDisplay,
        explicitPrintedPage = citation.printedPage,
        explicitEpubPage = citation.epubPage
      )
      val formattedPage = if (dualPages.epubPage.isNotBlank() && dualPages.epubPage != dualPages.printedPage) {
        "${dualPages.printedPage} (EPUB p. ${dualPages.epubPage})"
      } else {
        dualPages.printedPage.ifBlank { citation.page }
      }
      matchedCitations.add(
        citation to RelatedHadithEntry(
          id = "citation_${citation.id}",
          collectionArabic = citation.bookTitle,
          collectionEnglish = citation.edition?.takeIf { it.isNotBlank() } ?: citation.bookTitle,
          hadithNumber = citation.entryNo.orEmpty(),
          bookChapter = citation.headingDisplay,
          chainRole = role,
          matnArabic = citation.bodyDisplay,
          gradeLabel = firstGrading,
          volume = citation.volume,
          page = formattedPage,
          sourceCitationId = citation.id,
          driveUrl = citation.driveUrl
        )
      )
    }
  }

  val sortedDerived = matchedCitations
    .sortedWith(
      compareByDescending<Pair<CitationResult, RelatedHadithEntry>> { it.first.matchScope == "primary_biography" }
        .thenByDescending { it.first.matchScore }
        .thenBy { it.first.id }
    )
    .map { it.second }

  return explicitResult + sortedDerived
}

/**
 * Formats a single related hadith / citation entry with exact bibliographic reference for clipboard copy.
 */
fun formatHadithEntryForCopy(
  entry: RelatedHadithEntry,
  language: Language = Language.ENGLISH
): String {
  val provenanceParts = buildList {
    val book = if (language == Language.ARABIC) {
      entry.collectionArabic.ifBlank { entry.collectionEnglish }
    } else {
      entry.collectionEnglish.ifBlank { entry.collectionArabic }
    }
    if (book.isNotBlank()) add(book)
    if (entry.volume.isNotBlank()) add("Vol. ${entry.volume}")
    if (entry.page.isNotBlank()) add("p. ${entry.page}")
    if (entry.hadithNumber.isNotBlank()) add("#${entry.hadithNumber}")
  }
  return buildString {
    if (provenanceParts.isNotEmpty()) {
      append("[${provenanceParts.joinToString(" • ")}]")
    }
    if (entry.bookChapter.isNotBlank()) {
      if (isNotEmpty()) append('\n')
      append(entry.bookChapter.trim())
    }
    if (entry.matnArabic.isNotBlank()) {
      if (isNotEmpty()) append('\n')
      append(entry.matnArabic.trim())
    }
    if (entry.matnTranslation.isNotBlank()) {
      if (isNotEmpty()) append('\n')
      append(entry.matnTranslation.trim())
    }
    if (entry.gradeLabel.isNotBlank()) {
      if (isNotEmpty()) append('\n')
      append(if (language == Language.ARABIC) "الحكم: ${entry.gradeLabel}" else "Grade: ${entry.gradeLabel}")
    }
  }.trim()
}

/**
 * Formats the complete Narrator Profile dossier (biographical data, Jarh wa Ta'dil summary,
 * scholarly verdicts with exact volume/page references, and linked hadith entries) for clipboard copy.
 */
fun formatNarratorProfileForCopy(
  narrator: Narrator,
  summary: JarhWaTadilStatusSummary = computeJarhWaTadilStatusSummary(narrator),
  relatedEntries: List<RelatedHadithEntry> = narrator.relatedHadithEntries,
  language: Language = Language.ENGLISH
): String {
  return buildString {
    appendLine(narrator.nameArabic.trim())
    if (narrator.canonicalName.isNotBlank()) {
      appendLine(narrator.canonicalName.trim())
    }
    val meta = buildList {
      val gen = if (language == Language.ARABIC) narrator.generationArabic else narrator.generation
      if (gen.isNotBlank()) add(gen)
      narrator.deathYearHijri?.let {
        add(if (language == Language.ARABIC) "توفي $it هـ" else "Died $it AH")
      }
      if (narrator.kunya.isNotBlank()) {
        add(if (language == Language.ARABIC) "الكنية: ${narrator.kunya}" else "Kunyah: ${narrator.kunya}")
      }
    }
    if (meta.isNotEmpty()) appendLine(meta.joinToString(" • "))
    if (narrator.nasab.isNotBlank()) {
      appendLine(if (language == Language.ARABIC) "النسب: ${narrator.nasab}" else "Nasab: ${narrator.nasab}")
    }

    val gradeLine = listOf(narrator.overallGradeArabic, narrator.overallGradeEnglish)
      .filter { it.isNotBlank() }
      .distinct()
      .joinToString(" — ")
    if (gradeLine.isNotBlank()) {
      appendLine()
      appendLine(
        if (language == Language.ARABIC) {
          "حالة الجرح والتعديل: $gradeLine (تعديل: ${summary.praiseCount} | جرح: ${summary.criticismCount} | توقف: ${summary.neutralCount})"
        } else {
          "Jarh wa Ta'dil Status: $gradeLine (Ta'dil: ${summary.praiseCount} | Jarh: ${summary.criticismCount} | Neutral: ${summary.neutralCount})"
        }
      )
    }

    if (narrator.biographyArabic.isNotBlank()) {
      appendLine()
      appendLine(narrator.biographyArabic.trim())
    }
    if (language != Language.ARABIC && narrator.biographyEnglish.isNotBlank()) {
      appendLine(narrator.biographyEnglish.trim())
    }

    if (narrator.evaluations.isNotEmpty()) {
      appendLine()
      appendLine(if (language == Language.ARABIC) "أقوال الأئمة النقاد:" else "Scholarly Verdicts:")
      narrator.evaluations.forEach { ev ->
        val scholar = if (language == Language.ARABIC) ev.scholarNameArabic else ev.scholarNameEnglish
        val book = if (language == Language.ARABIC) ev.bookTitleArabic else ev.bookTitleEnglish
        val printedPage = ev.printedPageNumber ?: ev.page
        appendLine("• $scholar: ${ev.statementArabic.trim()} [$book • Vol. ${ev.volume} • p. $printedPage]")
      }
    }

    if (relatedEntries.isNotEmpty()) {
      appendLine()
      appendLine(if (language == Language.ARABIC) "المرويات والمصادر المرتبطة:" else "Related Hadith & Attested References:")
      relatedEntries.forEach { entry ->
        appendLine(formatHadithEntryForCopy(entry, language))
        appendLine("---")
      }
    }
  }.trimEnd('-', '\n', ' ')
}

private fun openValidatedSourceUrl(context: Context, rawUrl: String?): Boolean {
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

/**
 * Standalone detailed Narrator Profile component presenting:
 * 1. Illuminated biographical dossier (names, kunyah, nasab, era, death year, teachers, students, verbatim bio).
 * 2. Jarh wa Ta'dil (criticism & validation) status, proportional breakdown, and filterable verdicts.
 * 3. Related hadith & attested citation entries with expandable details and offline translation.
 */
@Composable
fun NarratorProfileComponent(
  narrator: Narrator,
  language: Language = Language.ENGLISH,
  relatedCitations: List<CitationResult> = emptyList(),
  isBookmarked: Boolean = narrator.isBookmarked,
  showBookmarkButton: Boolean = true,
  modifier: Modifier = Modifier,
  contentPadding: PaddingValues = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
  headerExtraContent: (LazyListScope.() -> Unit)? = null,
  onToggleBookmark: () -> Unit = {},
  onTranslateEnglish: (Evaluation) -> Unit = {},
  onTranslateRomanUrdu: (Evaluation) -> Unit = {},
  onExplainPassage: (Evaluation) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onSearchRelatedCitations: ((String) -> Unit)? = null
) {
  var activeFilter by rememberSaveable(narrator.id) { mutableStateOf(NarratorVerdictFilter.ALL) }

  val statusSummary = remember(narrator) {
    computeJarhWaTadilStatusSummary(narrator)
  }
  val relatedEntries = remember(narrator, relatedCitations) {
    deriveRelatedHadithEntries(narrator, relatedCitations)
  }
  val filteredEvaluations = remember(narrator.evaluations, activeFilter) {
    when (activeFilter) {
      NarratorVerdictFilter.ALL -> narrator.evaluations
      NarratorVerdictFilter.TADIL_PRAISE -> narrator.evaluations.filter { it.type == EvaluationType.PRAISE }
      NarratorVerdictFilter.JARH_CRITICISM -> narrator.evaluations.filter { it.type == EvaluationType.CRITICISM }
      NarratorVerdictFilter.NEUTRAL_EXPLANATION -> narrator.evaluations.filter { it.type == EvaluationType.NEUTRAL }
    }
  }

  Box(
    modifier = modifier.fillMaxWidth(),
    contentAlignment = Alignment.TopCenter
  ) {
    LazyColumn(
      modifier = Modifier
        .fillMaxWidth()
        .widthIn(max = 760.dp)
        .testTag("narrator_profile_component"),
      verticalArrangement = Arrangement.spacedBy(16.dp),
      contentPadding = contentPadding
    ) {
      headerExtraContent?.invoke(this)

      // SECTION 1: Illuminated Biographical Dossier Header & Prosopography
      item(key = "profile_header_${narrator.id}") {
        BiographicalDossierCard(
          narrator = narrator,
          summary = statusSummary,
          relatedEntries = relatedEntries,
          language = language,
          isBookmarked = isBookmarked,
          showBookmarkButton = showBookmarkButton,
          onToggleBookmark = onToggleBookmark
        )
      }

      // SECTION 1b: Verbatim Arabic Biography & Localized Synopsis with Offline Translation
      if (narrator.biographyArabic.isNotBlank() || narrator.biographyEnglish.isNotBlank()) {
        item(key = "profile_bio_${narrator.id}") {
          BiographicalNarrativeCard(
            narrator = narrator,
            language = language
          )
        }
      }

      // SECTION 2: Jarh wa Ta'dil Status, Grading Summary & Proportional Distribution
      item(key = "profile_jarh_status_${narrator.id}") {
        JarhWaTadilStatusSection(
          narrator = narrator,
          summary = statusSummary,
          language = language
        )
      }

      // SECTION 2b: Interactive Verdict Filter Bar
      item(key = "profile_verdict_filter_${narrator.id}") {
        VerdictFilterRow(
          selectedFilter = activeFilter,
          summary = statusSummary,
          language = language,
          onFilterSelected = { activeFilter = it }
        )
      }

      // SECTION 2c: Scholarly Verdicts List
      item(key = "profile_verdicts_header_${narrator.id}") {
        SectionHeaderRow(
          title = when (activeFilter) {
            NarratorVerdictFilter.ALL ->
              if (language == Language.ARABIC) "جميع أقوال الأئمة النقاد" else "Scholarly Jarh wa Ta'dil Verdicts"
            NarratorVerdictFilter.TADIL_PRAISE ->
              if (language == Language.ARABIC) "أقوال التعديل والتوثيق" else "Validation & Praise (Ta'dil)"
            NarratorVerdictFilter.JARH_CRITICISM ->
              if (language == Language.ARABIC) "أقوال الجرح والتضعيف" else "Criticism & Weakening (Jarh)"
            NarratorVerdictFilter.NEUTRAL_EXPLANATION ->
              if (language == Language.ARABIC) "أقوال التوقف والبيان" else "Explanatory & Neutral Notes"
          },
          countBadge = "${filteredEvaluations.size}",
          accentColor = ElegantGold
        )
      }

      if (filteredEvaluations.isEmpty()) {
        item(key = "profile_verdicts_empty_${narrator.id}") {
          Surface(
            modifier = Modifier
              .fillMaxWidth()
              .testTag("narrator_verdicts_empty_card"),
            shape = RoundedCornerShape(14.dp),
            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))
          ) {
            Text(
              text = if (language == Language.ARABIC) {
                "لا توجد أقوال مسجلة في هذا التصنيف لهذا الراوي."
              } else {
                "No scholarly statements recorded in this category for this narrator."
              },
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.padding(20.dp),
              textAlign = TextAlign.Center
            )
          }
        }
      } else {
        items(filteredEvaluations, key = { "verdict_${it.id}" }) { evaluation ->
          EvaluationItemCard(
            evaluation = evaluation,
            language = language,
            onTranslateEnglish = onTranslateEnglish,
            onTranslateRomanUrdu = onTranslateRomanUrdu,
            onExplainPassage = onExplainPassage,
            onOpenPdfViewer = onOpenPdfViewer
          )
        }
      }

      // SECTION 3: Related Hadith & Attested Source Entries
      item(key = "profile_hadith_header_${narrator.id}") {
        SectionHeaderRow(
          title = stringResource(
            if (language == Language.ARABIC) R.string.narrator_profile_related_hadith_ar
            else R.string.narrator_profile_related_hadith
          ),
          countBadge = "${relatedEntries.size}",
          accentColor = VerifiedEmerald,
          modifier = Modifier.testTag("narrator_profile_related_hadith_section")
        )
      }

      if (relatedEntries.isEmpty()) {
        item(key = "profile_hadith_empty_${narrator.id}") {
          RelatedHadithEmptyCard(
            narrator = narrator,
            language = language,
            onSearchRelatedCitations = onSearchRelatedCitations
          )
        }
      } else {
        items(relatedEntries, key = { "hadith_${it.id}" }) { entry ->
          RelatedHadithEntryCard(
            entry = entry,
            language = language
          )
        }
      }

      item(key = "profile_bottom_spacer") {
        Spacer(modifier = Modifier.height(24.dp))
      }
    }
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun BiographicalDossierCard(
  narrator: Narrator,
  summary: JarhWaTadilStatusSummary,
  relatedEntries: List<RelatedHadithEntry>,
  language: Language,
  isBookmarked: Boolean,
  showBookmarkButton: Boolean,
  onToggleBookmark: () -> Unit
) {
  val clipboardManager = LocalClipboardManager.current
  val coroutineScope = rememberCoroutineScope()
  var copiedProfile by remember(narrator.id) { mutableStateOf(false) }

  val goldGlow = ElegantGold.copy(alpha = 0.14f)
  val emeraldGlow = VerifiedEmerald.copy(alpha = 0.08f)
  val monogramChar = remember(narrator.nameArabic, narrator.canonicalName) {
    narrator.nameArabic.trim().firstOrNull()?.toString()
      ?: narrator.canonicalName.trim().firstOrNull()?.uppercase()
      ?: "ر"
  }

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("narrator_academic_header"),
    shape = RoundedCornerShape(18.dp),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.35f)),
    elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .drawBehind {
          drawRect(
            brush = Brush.radialGradient(
              colors = listOf(goldGlow, Color.Transparent),
              center = Offset(size.width * 0.92f, size.height * 0.12f),
              radius = size.width * 0.72f
            )
          )
          drawRect(
            brush = Brush.linearGradient(
              colors = listOf(Color.Transparent, emeraldGlow),
              start = Offset(0f, 0f),
              end = Offset(size.width, size.height)
            )
          )
        }
        .padding(18.dp)
        .testTag("narrator_profile_header_card"),
      verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
      // Top provenance strip + Copy & Save-to-Favorites actions
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Surface(
          shape = RoundedCornerShape(8.dp),
          color = ElegantGold.copy(alpha = 0.16f),
          border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.4f)),
          modifier = Modifier.weight(1f, fill = false)
        ) {
          Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            Icon(
              imageVector = Icons.Default.HistoryEdu,
              contentDescription = null,
              tint = ElegantGold,
              modifier = Modifier.size(14.dp)
            )
            Text(
              text = stringResource(
                if (language == Language.ARABIC) R.string.narrator_profile_canonical_badge_ar
                else R.string.narrator_profile_canonical_badge
              ),
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.Bold,
              color = ElegantGold,
              maxLines = 1,
              overflow = TextOverflow.Ellipsis
            )
          }
        }

        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          Surface(
            onClick = {
              val copyPayload = formatNarratorProfileForCopy(narrator, summary, relatedEntries, language)
              clipboardManager.setText(AnnotatedString(copyPayload))
              copiedProfile = true
              coroutineScope.launch {
                delay(2000)
                copiedProfile = false
              }
            },
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("narrator_profile_copy_btn"),
            shape = RoundedCornerShape(10.dp),
            color = if (copiedProfile) VerifiedEmerald.copy(alpha = 0.16f) else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f),
            border = BorderStroke(
              1.dp,
              if (copiedProfile) VerifiedEmerald.copy(alpha = 0.5f) else MaterialTheme.colorScheme.outline.copy(alpha = 0.35f)
            )
          ) {
            Row(
              modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
              Icon(
                imageVector = if (copiedProfile) Icons.Default.Check else Icons.Default.ContentCopy,
                contentDescription = stringResource(R.string.narrator_profile_copy_cd),
                tint = if (copiedProfile) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(16.dp)
              )
              Text(
                text = stringResource(
                  when {
                    copiedProfile && language == Language.ARABIC -> R.string.narrator_profile_copied_ar
                    copiedProfile -> R.string.narrator_profile_copied
                    language == Language.ARABIC -> R.string.narrator_profile_copy_ar
                    else -> R.string.narrator_profile_copy
                  }
                ),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.SemiBold,
                color = if (copiedProfile) VerifiedEmerald else MaterialTheme.colorScheme.onSurface
              )
            }
          }

          if (showBookmarkButton) {
            Surface(
              onClick = onToggleBookmark,
              modifier = Modifier
                .minimumInteractiveComponentSize()
                .testTag("narrator_profile_bookmark_btn"),
              shape = RoundedCornerShape(10.dp),
              color = if (isBookmarked) ElegantGold.copy(alpha = 0.2f) else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f),
              border = BorderStroke(
                1.dp,
                if (isBookmarked) ElegantGold.copy(alpha = 0.65f) else MaterialTheme.colorScheme.outline.copy(alpha = 0.35f)
              )
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)
              ) {
                Icon(
                  imageVector = if (isBookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                  contentDescription = stringResource(R.string.narrator_profile_bookmark_cd),
                  tint = if (isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
                  modifier = Modifier.size(16.dp)
                )
                Text(
                  text = stringResource(
                    when {
                      isBookmarked && language == Language.ARABIC -> R.string.narrator_profile_saved_favorite_ar
                      isBookmarked -> R.string.narrator_profile_saved_favorite
                      language == Language.ARABIC -> R.string.narrator_profile_save_favorite_ar
                      else -> R.string.narrator_profile_save_favorite
                    }
                  ),
                  style = MaterialTheme.typography.labelSmall,
                  fontWeight = FontWeight.Bold,
                  color = if (isBookmarked) ElegantGold else MaterialTheme.colorScheme.onSurface
                )
              }
            }
          }
        }
      }

      // Illuminated Seal + Primary Bilingual Name Identity
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        verticalAlignment = Alignment.CenterVertically
      ) {
        Box(
          modifier = Modifier
            .size(56.dp)
            .clip(CircleShape)
            .background(
              Brush.linearGradient(
                colors = listOf(ElegantGold.copy(alpha = 0.28f), ElegantGold.copy(alpha = 0.08f))
              )
            )
            .border(1.5.dp, ElegantGold.copy(alpha = 0.7f), CircleShape),
          contentAlignment = Alignment.Center
        ) {
          Text(
            text = monogramChar,
            style = MaterialTheme.typography.headlineSmall.copy(fontFamily = FontFamily.Serif),
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
        }

        Column(
          modifier = Modifier.weight(1f),
          verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
            Text(
              text = narrator.nameArabic,
              modifier = Modifier.fillMaxWidth(),
              style = MaterialTheme.typography.headlineSmall.copy(
                fontFamily = FontFamily.Serif,
                fontSize = 23.sp,
                lineHeight = 32.sp
              ),
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }
          Text(
            text = narrator.canonicalName,
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Era / Generation & Hijri Death Year Pills
      FlowRow(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
      ) {
        MetadataBadgePill(
          label = if (language == Language.ARABIC) narrator.generationArabic else narrator.generation,
          accentColor = ElegantGold
        )
        narrator.deathYearHijri?.let { death ->
          MetadataBadgePill(
            label = if (language == Language.ARABIC) "توفي سنة $death هـ" else "Died $death AH",
            accentColor = MaterialTheme.colorScheme.onSurfaceVariant,
            neutral = true
          )
        }
        if (narrator.kunya.isNotBlank()) {
          MetadataBadgePill(
            label = if (language == Language.ARABIC) "الكنية: ${narrator.kunya}" else "Kunyah: ${narrator.kunya}",
            accentColor = VerifiedEmerald
          )
        }
      }

      HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.35f))

      // Nasab / Lineage
      if (narrator.nasab.isNotBlank()) {
        Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
          Text(
            text = if (language == Language.ARABIC) "النسب والانتماء" else "Lineage & Affiliation (Nasab)",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = narrator.nasab,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Alternative Names / Aliases
      if (narrator.alternativeNames.isNotEmpty()) {
        ProsopographyChipGroup(
          title = stringResource(
            if (language == Language.ARABIC) R.string.narrator_profile_alt_names_ar
            else R.string.narrator_profile_alt_names
          ),
          items = narrator.alternativeNames,
          icon = Icons.Default.PersonSearch,
          accent = ElegantGold
        )
      }

      // Verified Teachers (Shuyukh) & Students (Talamidh)
      if (narrator.verifiedTeachers.isNotEmpty()) {
        ProsopographyChipGroup(
          title = stringResource(
            if (language == Language.ARABIC) R.string.narrator_profile_teachers_ar
            else R.string.narrator_profile_teachers
          ),
          items = narrator.verifiedTeachers,
          icon = Icons.Default.School,
          accent = VerifiedEmerald
        )
      }
      if (narrator.verifiedStudents.isNotEmpty()) {
        ProsopographyChipGroup(
          title = stringResource(
            if (language == Language.ARABIC) R.string.narrator_profile_students_ar
            else R.string.narrator_profile_students
          ),
          items = narrator.verifiedStudents,
          icon = Icons.Default.AccountTree,
          accent = MaterialTheme.colorScheme.secondary
        )
      }
    }
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ProsopographyChipGroup(
  title: String,
  items: List<String>,
  icon: androidx.compose.ui.graphics.vector.ImageVector,
  accent: Color
) {
  Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Row(
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
      Icon(
        imageVector = icon,
        contentDescription = null,
        tint = accent,
        modifier = Modifier.size(15.dp)
      )
      Text(
        text = title,
        style = MaterialTheme.typography.labelSmall,
        fontWeight = FontWeight.Bold,
        color = accent
      )
    }
    FlowRow(
      horizontalArrangement = Arrangement.spacedBy(6.dp),
      verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
      items.filter { it.isNotBlank() }.forEach { label ->
        Surface(
          shape = RoundedCornerShape(8.dp),
          color = accent.copy(alpha = 0.1f),
          border = BorderStroke(1.dp, accent.copy(alpha = 0.28f))
        ) {
          Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
          )
        }
      }
    }
  }
}

@Composable
private fun MetadataBadgePill(
  label: String,
  accentColor: Color,
  neutral: Boolean = false
) {
  Surface(
    shape = RoundedCornerShape(8.dp),
    color = if (neutral) MaterialTheme.colorScheme.surfaceVariant else accentColor.copy(alpha = 0.14f),
    border = BorderStroke(
      1.dp,
      if (neutral) MaterialTheme.colorScheme.outline.copy(alpha = 0.35f) else accentColor.copy(alpha = 0.35f)
    )
  ) {
    Text(
      text = label,
      style = MaterialTheme.typography.labelSmall,
      fontWeight = FontWeight.SemiBold,
      color = if (neutral) MaterialTheme.colorScheme.onSurfaceVariant else accentColor,
      modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
    )
  }
}

@Composable
private fun BiographicalNarrativeCard(
  narrator: Narrator,
  language: Language
) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("jarh_detail_arabic_biography_card"),
    shape = RoundedCornerShape(16.dp),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Text(
        text = stringResource(
          if (language == Language.ARABIC) R.string.narrator_profile_biographical_section_ar
          else R.string.narrator_profile_biographical_section
        ),
        style = MaterialTheme.typography.labelMedium,
        fontWeight = FontWeight.Bold,
        color = VerifiedEmerald
      )

      if (narrator.biographyArabic.isNotBlank()) {
        val bioGradings = remember(narrator.biographyArabic) {
          extractVerbatimGradingsLocal(narrator.biographyArabic)
        }
        val highlightedBio = remember(narrator.biographyArabic, bioGradings) {
          buildHighlightedArabicText(narrator.biographyArabic, bioGradings)
        }
        ExtractedGradingChipRow(gradings = bioGradings, language = language)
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
      }

      val localizedBio = when (language) {
        Language.ARABIC -> ""
        Language.ROMAN_URDU -> narrator.biographyRomanUrdu.ifBlank { narrator.biographyEnglish }
        Language.ENGLISH -> narrator.biographyEnglish
      }
      if (localizedBio.isNotBlank()) {
        if (narrator.biographyArabic.isNotBlank()) {
          HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.25f))
        }
        Text(
          text = localizedBio,
          style = MaterialTheme.typography.bodyMedium,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          lineHeight = 22.sp
        )
      }

      if (narrator.biographyArabic.isNotBlank()) {
        OfflineTranslationPanel(
          sourceArabicText = narrator.biographyArabic,
          cardKey = "narrator_profile_bio_${narrator.id}",
          language = language
        )
      }
    }
  }
}

@Composable
private fun JarhWaTadilStatusSection(
  narrator: Narrator,
  summary: JarhWaTadilStatusSummary,
  language: Language
) {
  Column(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("narrator_profile_jarh_status_card"),
    verticalArrangement = Arrangement.spacedBy(12.dp)
  ) {
    GradingSummaryCard(
      gradeArabic = narrator.overallGradeArabic,
      gradeEnglish = narrator.overallGradeEnglish,
      gradeRomanUrdu = narrator.overallGradeRomanUrdu,
      evaluations = narrator.evaluations,
      verbatimBadges = summary.verbatimBadges,
      language = language
    )

    // Proportional Ta'dil vs. Jarh vs. Neutral Bar + Metric Tiles
    Card(
      modifier = Modifier.fillMaxWidth(),
      shape = RoundedCornerShape(14.dp),
      colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
      border = CardDefaults.outlinedCardBorder()
    ) {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
      ) {
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically
        ) {
          Text(
            text = stringResource(
              if (language == Language.ARABIC) R.string.narrator_profile_jarh_status_ar
              else R.string.narrator_profile_jarh_status
            ),
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = if (language == Language.ARABIC) "${summary.totalCount} قول موثق" else "${summary.totalCount} Attested Verdicts",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }

        if (summary.totalCount > 0) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .height(10.dp)
              .clip(RoundedCornerShape(5.dp))
              .background(MaterialTheme.colorScheme.surfaceVariant)
          ) {
            if (summary.praiseCount > 0) {
              Box(
                modifier = Modifier
                  .weight(summary.praiseRatio.coerceAtLeast(0.05f))
                  .height(10.dp)
                  .background(VerifiedEmerald)
              )
            }
            if (summary.neutralCount > 0) {
              Box(
                modifier = Modifier
                  .weight(summary.neutralRatio.coerceAtLeast(0.05f))
                  .height(10.dp)
                  .background(ElegantGold)
              )
            }
            if (summary.criticismCount > 0) {
              Box(
                modifier = Modifier
                  .weight(summary.criticismRatio.coerceAtLeast(0.05f))
                  .height(10.dp)
                  .background(CriticismCrimson)
              )
            }
          }
        }

        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          StatusCountTile(
            modifier = Modifier.weight(1f),
            label = if (language == Language.ARABIC) "تعديل" else "Ta'dil",
            count = summary.praiseCount,
            color = VerifiedEmerald,
            icon = Icons.Default.ThumbUp
          )
          StatusCountTile(
            modifier = Modifier.weight(1f),
            label = if (language == Language.ARABIC) "جرح" else "Jarh",
            count = summary.criticismCount,
            color = CriticismCrimson,
            icon = Icons.Default.ThumbDown
          )
          StatusCountTile(
            modifier = Modifier.weight(1f),
            label = if (language == Language.ARABIC) "توقف" else "Neutral",
            count = summary.neutralCount,
            color = ElegantGold,
            icon = Icons.Default.Balance
          )
        }
      }
    }
  }
}

@Composable
private fun StatusCountTile(
  modifier: Modifier,
  label: String,
  count: Int,
  color: Color,
  icon: androidx.compose.ui.graphics.vector.ImageVector
) {
  Surface(
    modifier = modifier,
    shape = RoundedCornerShape(10.dp),
    color = color.copy(alpha = 0.1f),
    border = BorderStroke(1.dp, color.copy(alpha = 0.25f))
  ) {
    Column(
      modifier = Modifier.padding(vertical = 10.dp, horizontal = 8.dp),
      horizontalAlignment = Alignment.CenterHorizontally,
      verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
      Icon(
        imageVector = icon,
        contentDescription = null,
        tint = color,
        modifier = Modifier.size(16.dp)
      )
      Text(
        text = count.toString(),
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = color
      )
      Text(
        text = label,
        style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis
      )
    }
  }
}

@Composable
private fun VerdictFilterRow(
  selectedFilter: NarratorVerdictFilter,
  summary: JarhWaTadilStatusSummary,
  language: Language,
  onFilterSelected: (NarratorVerdictFilter) -> Unit
) {
  LazyRow(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("jarh_filter_bar"),
    horizontalArrangement = Arrangement.spacedBy(8.dp)
  ) {
    item {
      FilterChip(
        selected = selectedFilter == NarratorVerdictFilter.ALL,
        onClick = { onFilterSelected(NarratorVerdictFilter.ALL) },
        modifier = Modifier.testTag("filter_chip_all"),
        label = {
          Text(if (language == Language.ARABIC) "الكل (${summary.totalCount})" else "All (${summary.totalCount})")
        },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = ElegantGold.copy(alpha = 0.2f),
          selectedLabelColor = ElegantGold
        )
      )
    }
    item {
      FilterChip(
        selected = selectedFilter == NarratorVerdictFilter.TADIL_PRAISE,
        onClick = { onFilterSelected(NarratorVerdictFilter.TADIL_PRAISE) },
        modifier = Modifier.testTag("filter_chip_praise"),
        label = {
          Text(if (language == Language.ARABIC) "تعديل (${summary.praiseCount})" else "Ta'dil (${summary.praiseCount})")
        },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = VerifiedEmerald.copy(alpha = 0.2f),
          selectedLabelColor = VerifiedEmerald
        )
      )
    }
    item {
      FilterChip(
        selected = selectedFilter == NarratorVerdictFilter.JARH_CRITICISM,
        onClick = { onFilterSelected(NarratorVerdictFilter.JARH_CRITICISM) },
        modifier = Modifier.testTag("filter_chip_criticism"),
        label = {
          Text(if (language == Language.ARABIC) "جرح (${summary.criticismCount})" else "Jarh (${summary.criticismCount})")
        },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = CriticismCrimson.copy(alpha = 0.2f),
          selectedLabelColor = CriticismCrimson
        )
      )
    }
    item {
      FilterChip(
        selected = selectedFilter == NarratorVerdictFilter.NEUTRAL_EXPLANATION,
        onClick = { onFilterSelected(NarratorVerdictFilter.NEUTRAL_EXPLANATION) },
        modifier = Modifier.testTag("filter_chip_neutral"),
        label = {
          Text(if (language == Language.ARABIC) "توقف (${summary.neutralCount})" else "Neutral (${summary.neutralCount})")
        },
        colors = FilterChipDefaults.filterChipColors(
          selectedContainerColor = MaterialTheme.colorScheme.secondaryContainer,
          selectedLabelColor = MaterialTheme.colorScheme.onSecondaryContainer
        )
      )
    }
  }
}

@Composable
private fun SectionHeaderRow(
  title: String,
  countBadge: String,
  accentColor: Color,
  modifier: Modifier = Modifier
) {
  Row(
    modifier = modifier.fillMaxWidth(),
    horizontalArrangement = Arrangement.SpaceBetween,
    verticalAlignment = Alignment.CenterVertically
  ) {
    Row(
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(8.dp),
      modifier = Modifier.weight(1f)
    ) {
      Icon(
        imageVector = Icons.Default.Gavel,
        contentDescription = null,
        tint = accentColor,
        modifier = Modifier.size(18.dp)
      )
      Text(
        text = title,
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface
      )
    }
    Surface(
      shape = RoundedCornerShape(8.dp),
      color = accentColor.copy(alpha = 0.14f)
    ) {
      Text(
        text = countBadge,
        style = MaterialTheme.typography.labelMedium,
        fontWeight = FontWeight.Bold,
        color = accentColor,
        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
      )
    }
  }
}

@Composable
private fun RelatedHadithEntryCard(
  entry: RelatedHadithEntry,
  language: Language
) {
  val context = LocalContext.current
  val clipboardManager = LocalClipboardManager.current
  val coroutineScope = rememberCoroutineScope()
  var isExpanded by rememberSaveable(entry.id) { mutableStateOf(false) }
  var isCopied by remember(entry.id) { mutableStateOf(false) }

  val provenanceText = remember(entry) {
    buildList {
      val col = if (language == Language.ARABIC) entry.collectionArabic.ifBlank { entry.collectionEnglish }
      else entry.collectionEnglish.ifBlank { entry.collectionArabic }
      if (col.isNotBlank()) add(col)
      if (entry.volume.isNotBlank()) add("Vol. ${entry.volume}")
      if (entry.page.isNotBlank()) add("p. ${entry.page}")
      if (entry.hadithNumber.isNotBlank()) add("#${entry.hadithNumber}")
    }.joinToString(" • ")
  }

  val gradings = remember(entry.matnArabic) {
    extractVerbatimGradingsLocal(entry.matnArabic)
  }
  val highlightedArabic = remember(entry.matnArabic, gradings) {
    buildHighlightedArabicText(entry.matnArabic, gradings)
  }

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("narrator_hadith_entry_card_${entry.id}"),
    shape = RoundedCornerShape(14.dp),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.35f))
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .clickable { isExpanded = !isExpanded }
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.Top
      ) {
        Column(
          modifier = Modifier.weight(1f),
          verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          if (provenanceText.isNotBlank()) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
              Icon(
                imageVector = Icons.AutoMirrored.Filled.MenuBook,
                contentDescription = null,
                tint = ElegantGold,
                modifier = Modifier.size(15.dp)
              )
              Text(
                text = provenanceText,
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.Bold,
                color = ElegantGold,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
              )
            }
          }
          if (entry.bookChapter.isNotBlank()) {
            Text(
              text = entry.bookChapter,
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.SemiBold,
              color = MaterialTheme.colorScheme.onSurface,
              maxLines = if (isExpanded) Int.MAX_VALUE else 2,
              overflow = TextOverflow.Ellipsis
            )
          }
        }

        Row(verticalAlignment = Alignment.CenterVertically) {
          IconButton(
            onClick = {
              clipboardManager.setText(AnnotatedString(formatHadithEntryForCopy(entry, language)))
              isCopied = true
              coroutineScope.launch {
                delay(2000)
                isCopied = false
              }
            },
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("narrator_hadith_copy_btn_${entry.id}")
          ) {
            Icon(
              imageVector = if (isCopied) Icons.Default.Check else Icons.Default.ContentCopy,
              contentDescription = stringResource(R.string.narrator_profile_copy_entry_cd),
              tint = if (isCopied) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(18.dp)
            )
          }

          IconButton(
            onClick = { isExpanded = !isExpanded },
            modifier = Modifier.minimumInteractiveComponentSize()
          ) {
            Icon(
              imageVector = if (isExpanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
              contentDescription = stringResource(R.string.narrator_profile_expand_hadith_cd),
              tint = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }

      if (entry.chainRole.isNotBlank() || entry.gradeLabel.isNotBlank()) {
        Row(
          horizontalArrangement = Arrangement.spacedBy(8.dp),
          verticalAlignment = Alignment.CenterVertically
        ) {
          if (entry.chainRole.isNotBlank()) {
            MetadataBadgePill(
              label = entry.chainRole,
              accentColor = VerifiedEmerald
            )
          }
          if (entry.gradeLabel.isNotBlank()) {
            MetadataBadgePill(
              label = entry.gradeLabel,
              accentColor = ElegantGold
            )
          }
        }
      }

      if (entry.matnArabic.isNotBlank()) {
        CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
          Text(
            text = highlightedArabic,
            modifier = Modifier.fillMaxWidth(),
            style = MaterialTheme.typography.bodyLarge.copy(
              fontFamily = FontFamily.Serif,
              lineHeight = 29.sp
            ),
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = if (isExpanded) Int.MAX_VALUE else 4,
            overflow = TextOverflow.Ellipsis
          )
        }
      }

      AnimatedVisibility(
        visible = isExpanded,
        enter = expandVertically(animationSpec = spring(stiffness = Spring.StiffnessMediumLow)) + fadeIn(),
        exit = shrinkVertically(animationSpec = spring(stiffness = Spring.StiffnessMediumLow)) + fadeOut()
      ) {
        Column(
          modifier = Modifier.fillMaxWidth(),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          if (gradings.isNotEmpty()) {
            ExtractedGradingChipRow(gradings = gradings, language = language)
          }
          if (entry.matnTranslation.isNotBlank()) {
            HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.25f))
            Text(
              text = entry.matnTranslation,
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              lineHeight = 22.sp
            )
          }
          if (entry.matnArabic.isNotBlank()) {
            OfflineTranslationPanel(
              sourceArabicText = entry.matnArabic,
              cardKey = "narrator_hadith_${entry.id}",
              language = language
            )
          }
          val validUrl = entry.driveUrl?.trim().orEmpty()
          if (validUrl.startsWith("https://") || validUrl.startsWith("http://")) {
            OutlinedButton(
              onClick = { openValidatedSourceUrl(context, validUrl) },
              modifier = Modifier
                .fillMaxWidth()
                .minimumInteractiveComponentSize()
                .testTag("narrator_hadith_open_source_${entry.id}"),
              border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.6f))
            ) {
              Icon(
                imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                contentDescription = stringResource(R.string.narrator_profile_open_source_cd),
                tint = ElegantGold,
                modifier = Modifier.size(16.dp)
              )
              Spacer(modifier = Modifier.width(8.dp))
              Text(
                text = if (language == Language.ARABIC) "فتح المصدر الأصلي" else "Open Verified Source",
                color = ElegantGold,
                fontWeight = FontWeight.SemiBold
              )
            }
          }
        }
      }
    }
  }
}

@Composable
private fun RelatedHadithEmptyCard(
  narrator: Narrator,
  language: Language,
  onSearchRelatedCitations: ((String) -> Unit)?
) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("narrator_hadith_empty_state"),
    shape = RoundedCornerShape(14.dp),
    colors = CardDefaults.cardColors(
      containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)
    ),
    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(20.dp),
      horizontalAlignment = Alignment.CenterHorizontally,
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Icon(
        imageVector = Icons.Default.CheckCircle,
        contentDescription = null,
        tint = VerifiedEmerald,
        modifier = Modifier.size(32.dp)
      )
      Text(
        text = stringResource(
          if (language == Language.ARABIC) R.string.narrator_profile_no_hadith_title_ar
          else R.string.narrator_profile_no_hadith_title
        ),
        style = MaterialTheme.typography.titleSmall,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface,
        textAlign = TextAlign.Center
      )
      Text(
        text = stringResource(
          if (language == Language.ARABIC) R.string.narrator_profile_no_hadith_body_ar
          else R.string.narrator_profile_no_hadith_body
        ),
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        textAlign = TextAlign.Center
      )
      if (onSearchRelatedCitations != null) {
        OutlinedButton(
          onClick = { onSearchRelatedCitations(narrator.nameArabic.ifBlank { narrator.canonicalName }) },
          modifier = Modifier
            .minimumInteractiveComponentSize()
            .testTag("narrator_profile_search_citations_btn"),
          border = BorderStroke(1.dp, VerifiedEmerald.copy(alpha = 0.6f))
        ) {
          Icon(
            imageVector = Icons.Default.PersonSearch,
            contentDescription = null,
            tint = VerifiedEmerald,
            modifier = Modifier.size(16.dp)
          )
          Spacer(modifier = Modifier.width(8.dp))
          Text(
            text = stringResource(
              if (language == Language.ARABIC) R.string.narrator_profile_search_citations_ar
              else R.string.narrator_profile_search_citations
            ),
            color = VerifiedEmerald,
            fontWeight = FontWeight.SemiBold
          )
        }
      }
    }
  }
}
