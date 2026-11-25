package com.example.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.Gavel
import androidx.compose.material.icons.filled.ReportProblem
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.ExtractedGrading
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.ArabicNormalizer
import com.example.util.NarratorSearchAccuracy

enum class GradingBadgeSeverity {
  HIGH_TRUST,     // Thiqah, Thabt, Hujjah, Imam
  MODERATE_TRUST, // Saduq, La Ba'sa Bihi, Hasan
  WEAK_OR_CRITICIZED, // Da'if, Matruk, Kadhdhab, Munkar
  NEUTRAL         // Majhul, Layyin, Unspecified
}

data class VerbatimGradingBadge(
  val termArabic: String,
  val labelEnglish: String,
  val labelRomanUrdu: String,
  val severity: GradingBadgeSeverity
)

private const val OPTIONAL_TASHKEEL = "[\\u0617-\\u061A\\u064B-\\u065F\\u0670\\u0640]*"
private const val ARABIC_LEFT_BOUNDARY = "(?<![\\u0621-\\u064A\\u0671\\u064B-\\u065F\\u0670\\u06CC\\u06A9])"
private const val ARABIC_RIGHT_BOUNDARY = "(?![\\u0621-\\u064A\\u0671\\u064B-\\u065F\\u0670\\u06CC\\u06A9])"

private val VERBATIM_CHAR_CLASSES = mapOf(
  'ا' to "[اأإآٱ]",
  'أ' to "[اأإآٱ]",
  'إ' to "[اأإآٱ]",
  'آ' to "[اأإآٱ]",
  'ٱ' to "[اأإآٱ]",
  'ة' to "[ةه]",
  'ه' to "[هة]",
  'ي' to "[يىی]",
  'ى' to "[يىی]",
  'ئ' to "[ئءي]",
  'ك' to "[كک]"
)

private data class CompiledGradingPattern(
  val canonicalTerm: String,
  val category: String,
  val englishLabel: String,
  val regex: Regex
)

private val RAW_GRADING_LEXICON = listOf(
  // Ta'dil (including negated Jarh -> Ta'dil)
  Triple("ثقة ثبت حجة", "tadil", "Thiqah Thabt Hujjah"),
  Triple("ثقة ثبت", "tadil", "Thiqah Thabt"),
  Triple("ثقة حافظ", "tadil", "Thiqah Hafiz"),
  Triple("ثقة مأمون", "tadil", "Thiqah Ma'mun"),
  Triple("ثقة حجة", "tadil", "Thiqah Hujjah"),
  Triple("ليس بمتروك", "tadil", "Laysa bi-Matruk"),
  Triple("ليس بضعيف", "tadil", "Laysa bi-Da'if"),
  Triple("ليس به بأس", "tadil", "Laysa Bihi Ba's"),
  Triple("لا بأس به", "tadil", "La Ba'sa Bihi"),
  Triple("صالح الحديث", "tadil", "Salih al-Hadith"),
  Triple("ثقة", "tadil", "Thiqah"),
  Triple("صدوق", "tadil", "Saduq"),
  Triple("عدل", "tadil", "Adl"),
  Triple("حجة", "tadil", "Hujjah"),
  Triple("إمام", "tadil", "Imam"),
  // Jarh (including negated Ta'dil -> Jarh)
  Triple("روى الموضوعات", "jarh", "Rawa al-Mawdu'at"),
  Triple("متروك الحديث", "jarh", "Matruk al-Hadith"),
  Triple("يضع الحديث", "jarh", "Yada' al-Hadith"),
  Triple("ضعيف الحديث", "jarh", "Da'if al-Hadith"),
  Triple("منكر الحديث", "jarh", "Munkar al-Hadith"),
  Triple("واهي الحديث", "jarh", "Wahi al-Hadith"),
  Triple("لين الحديث", "jarh", "Layyin al-Hadith"),
  Triple("مجهول العين", "jarh", "Majhul al-Ayn"),
  Triple("مجهول الحال", "jarh", "Majhul al-Hal"),
  Triple("ليس بثقة", "jarh", "Laysa bi-Thiqah"),
  Triple("غير ثقة", "jarh", "Ghayr Thiqah"),
  Triple("ضعيف جدا", "jarh", "Da'if Jiddan"),
  Triple("سيئ الحفظ", "jarh", "Sayyi' al-Hifz"),
  Triple("متروك", "jarh", "Matruk"),
  Triple("موضوع", "jarh", "Mawdu'"),
  Triple("كذاب", "jarh", "Kadhdhab"),
  Triple("وضاع", "jarh", "Wadda'"),
  Triple("ضعيف", "jarh", "Da'if"),
  Triple("مجهول", "jarh", "Majhul"),
  Triple("مدلس", "jarh", "Mudallis"),
  Triple("مختلط", "jarh", "Mukhtalit"),
  Triple("ساقط", "jarh", "Saqit")
)

private val ENGLISH_LABEL_BY_CANONICAL: Map<String, String> =
  RAW_GRADING_LEXICON.associate { it.first to it.third }

private fun compileVerbatimPhraseRegex(phrase: String): Regex {
  val tokens = phrase.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
  val tokenPatterns = tokens.map { tok ->
    buildString {
      for (ch in tok) {
        if (ch in '\u064B'..'\u065F' || ch == '\u0670' || ch == '\u0640') continue
        val pat = VERBATIM_CHAR_CLASSES[ch] ?: Regex.escape(ch.toString())
        append(pat)
        append(OPTIONAL_TASHKEEL)
      }
    }
  }
  val body = tokenPatterns.joinToString("\\s+")
  val proclitic = "(?:[وف]$OPTIONAL_TASHKEEL)?"
  return Regex("$ARABIC_LEFT_BOUNDARY$proclitic($body)$ARABIC_RIGHT_BOUNDARY")
}

private val COMPILED_GRADING_PATTERNS: List<CompiledGradingPattern> by lazy {
  RAW_GRADING_LEXICON
    .sortedWith(
      compareByDescending<Triple<String, String, String>> { it.first.replace(" ", "").length }
        .thenByDescending { it.first.split(" ").size }
        .thenBy { it.first }
    )
    .map { (term, category, englishLabel) ->
      CompiledGradingPattern(
        canonicalTerm = term,
        category = category,
        englishLabel = englishLabel,
        regex = compileVerbatimPhraseRegex(term)
      )
    }
}

/**
 * 100% deterministic, zero-hallucination, negation-aware verbatim Jarh wa Ta'dil extractor
 * matching backend/services/grading_extractor.py.
 * Never strips negations (`ليس بمتروك` -> tadil, `ليس بثقة` -> jarh) and never emits
 * overlapping sub-matches inside an already-claimed span.
 */
fun extractVerbatimGradingsLocal(verbatimArabic: String): List<ExtractedGrading> {
  if (verbatimArabic.isBlank()) return emptyList()
  val claimed = mutableListOf<IntRange>()
  val results = mutableListOf<ExtractedGrading>()

  for (pattern in COMPILED_GRADING_PATTERNS) {
    for (match in pattern.regex.findAll(verbatimArabic)) {
      val spanRange = match.groups[1]?.range ?: match.range
      val start = spanRange.first
      val end = spanRange.last + 1
      if (start >= end) continue
      val overlaps = claimed.any { start < it.last + 1 && end > it.first }
      if (overlaps) continue
      claimed.add(start until end)
      results.add(
        ExtractedGrading(
          keywordVerbatim = verbatimArabic.substring(start, end),
          canonicalTerm = pattern.canonicalTerm,
          category = pattern.category,
          startIndex = start,
          endIndex = end
        )
      )
    }
  }
  return results.sortedWith(compareBy<ExtractedGrading> { it.startIndex }.thenBy { it.endIndex })
}

/**
 * Builds an AnnotatedString highlighting exact verbatim Jarh wa Ta'dil grading spans
 * (green for Ta'dil, crimson for Jarh, gold for Neutral) AND optional searched narrator query
 * occurrences (gold highlight + underline) directly inside `verbatimArabic`.
 */
fun buildHighlightedArabicText(
  verbatimArabic: String,
  gradings: List<ExtractedGrading>,
  queryToHighlight: String? = null
): AnnotatedString {
  if (verbatimArabic.isEmpty()) {
    return AnnotatedString(verbatimArabic)
  }
  val queryRanges = NarratorSearchAccuracy.findQueryHighlightRanges(verbatimArabic, queryToHighlight)
  if (gradings.isEmpty() && queryRanges.isEmpty()) {
    return AnnotatedString(verbatimArabic)
  }
  val textLen = verbatimArabic.length
  return buildAnnotatedString {
    append(verbatimArabic)
    for (range in queryRanges) {
      val start = range.first.coerceIn(0, textLen)
      val end = range.last.coerceIn(start, textLen)
      if (start >= end) continue
      addStyle(
        style = SpanStyle(
          background = ElegantGold.copy(alpha = 0.28f),
          color = ElegantGold,
          fontWeight = FontWeight.ExtraBold,
          textDecoration = TextDecoration.Underline
        ),
        start = start,
        end = end
      )
    }
    for (g in gradings) {
      val start = g.startIndex.coerceIn(0, textLen)
      val end = g.endIndex.coerceIn(start, textLen)
      if (start >= end) continue
      val accent = when (g.category.lowercase()) {
        "tadil" -> VerifiedEmerald
        "jarh" -> CriticismCrimson
        else -> ElegantGold
      }
      addStyle(
        style = SpanStyle(
          background = accent.copy(alpha = 0.22f),
          color = accent,
          fontWeight = FontWeight.ExtraBold
        ),
        start = start,
        end = end
      )
    }
  }
}

/**
 * Compact FlowRow of verbatim extracted Jarh wa Ta'dil chips.
 * Renders NOTHING when `gradings` is empty (Zero-Hallucination rule).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ExtractedGradingChipRow(
  gradings: List<ExtractedGrading>,
  language: Language,
  modifier: Modifier = Modifier
) {
  if (gradings.isEmpty()) return
  val uniqueGradings = gradings.distinctBy { "${it.category}:${it.canonicalTerm}" }

  FlowRow(
    modifier = modifier
      .fillMaxWidth()
      .testTag("extracted_grading_chips_row"),
    horizontalArrangement = Arrangement.spacedBy(6.dp),
    verticalArrangement = Arrangement.spacedBy(6.dp)
  ) {
    uniqueGradings.forEach { g ->
      val (color, icon, categoryTag) = when (g.category.lowercase()) {
        "tadil" -> Triple(VerifiedEmerald, Icons.Default.Verified, if (language == Language.ARABIC) "تعديل" else "Ta'dil")
        "jarh" -> Triple(CriticismCrimson, Icons.Default.ReportProblem, if (language == Language.ARABIC) "جرح" else "Jarh")
        else -> Triple(ElegantGold, Icons.Default.Gavel, if (language == Language.ARABIC) "بيان" else "Note")
      }
      val englishName = ENGLISH_LABEL_BY_CANONICAL[g.canonicalTerm]
      val labelText = when (language) {
        Language.ARABIC -> "${g.keywordVerbatim} • $categoryTag"
        else -> if (englishName != null) "${g.keywordVerbatim} ($englishName)" else "${g.keywordVerbatim} • $categoryTag"
      }

      Surface(
        modifier = Modifier.testTag("grading_chip_${g.category}_${g.canonicalTerm}"),
        shape = RoundedCornerShape(8.dp),
        color = color.copy(alpha = 0.14f),
        border = BorderStroke(1.dp, color.copy(alpha = 0.45f))
      ) {
        Row(
          modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(5.dp)
        ) {
          Icon(
            imageVector = icon,
            contentDescription = "$categoryTag: ${g.canonicalTerm}",
            tint = color,
            modifier = Modifier.size(14.dp)
          )
          Text(
            text = labelText,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = color
          )
        }
      }
    }
  }
}

/**
 * Deterministically inspects verbatim Arabic text extracted from classical Rijal sources
 * and surfaces ONLY explicitly attested, negation-aware classical Jarh wa Ta'dil terms.
 * Never fabricates or infers an unstated grade.
 */
fun detectVerbatimGradingBadges(verbatimArabicText: String): List<VerbatimGradingBadge> {
  val extracted = extractVerbatimGradingsLocal(verbatimArabicText)
  if (extracted.isEmpty()) return emptyList()
  return extracted
    .distinctBy { it.canonicalTerm }
    .map { g ->
      val english = ENGLISH_LABEL_BY_CANONICAL[g.canonicalTerm] ?: g.canonicalTerm
      val severity = when (g.category.lowercase()) {
        "jarh" -> GradingBadgeSeverity.WEAK_OR_CRITICIZED
        "tadil" -> if (g.canonicalTerm in setOf("صدوق", "لا بأس به", "ليس به بأس", "ليس بمتروك", "ليس بضعيف", "صالح الحديث")) {
          GradingBadgeSeverity.MODERATE_TRUST
        } else {
          GradingBadgeSeverity.HIGH_TRUST
        }
        else -> GradingBadgeSeverity.NEUTRAL
      }
      VerbatimGradingBadge(
        termArabic = g.keywordVerbatim,
        labelEnglish = english,
        labelRomanUrdu = english,
        severity = severity
      )
    }
}

private fun resolveSeverityFromGrade(gradeEnglish: String, gradeArabic: String): GradingBadgeSeverity {
  val combined = "${gradeEnglish.lowercase()} ${ArabicNormalizer.normalize(gradeArabic)}"
  return when {
    combined.contains("matruk") ||
      combined.contains("kadhdhab") ||
      combined.contains("da'if") ||
      combined.contains("daif") ||
      combined.contains("weak") ||
      combined.contains("ضعيف") ||
      combined.contains("متروك") ||
      combined.contains("كذاب") -> GradingBadgeSeverity.WEAK_OR_CRITICIZED
    combined.contains("thiqah") ||
      combined.contains("thabt") ||
      combined.contains("hujjah") ||
      combined.contains("ثقه") ||
      combined.contains("ثبت") ||
      combined.contains("حجه") -> GradingBadgeSeverity.HIGH_TRUST
    combined.contains("saduq") ||
      combined.contains("hasan") ||
      combined.contains("صدوق") ||
      combined.contains("لا باس") -> GradingBadgeSeverity.MODERATE_TRUST
    else -> GradingBadgeSeverity.NEUTRAL
  }
}

fun gradingBadgeColor(severity: GradingBadgeSeverity): Color = when (severity) {
  GradingBadgeSeverity.HIGH_TRUST -> VerifiedEmerald
  GradingBadgeSeverity.MODERATE_TRUST -> ElegantGold
  GradingBadgeSeverity.WEAK_OR_CRITICIZED -> CriticismCrimson
  GradingBadgeSeverity.NEUTRAL -> ElegantGold
}

@Composable
fun GradingBadgePill(
  badge: VerbatimGradingBadge,
  language: Language,
  modifier: Modifier = Modifier
) {
  val color = gradingBadgeColor(badge.severity)
  val icon = when (badge.severity) {
    GradingBadgeSeverity.HIGH_TRUST -> Icons.Default.Verified
    GradingBadgeSeverity.MODERATE_TRUST -> Icons.Default.Balance
    GradingBadgeSeverity.WEAK_OR_CRITICIZED -> Icons.Default.ReportProblem
    GradingBadgeSeverity.NEUTRAL -> Icons.Default.Gavel
  }
  val text = when (language) {
    Language.ARABIC -> badge.termArabic
    Language.ROMAN_URDU -> "${badge.labelRomanUrdu} (${badge.termArabic})"
    Language.ENGLISH -> "${badge.labelEnglish} (${badge.termArabic})"
  }

  Surface(
    modifier = modifier,
    shape = RoundedCornerShape(8.dp),
    color = color.copy(alpha = 0.14f),
    border = BorderStroke(1.dp, color.copy(alpha = 0.45f))
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(5.dp)
    ) {
      Icon(
        imageVector = icon,
        contentDescription = badge.labelEnglish,
        tint = color,
        modifier = Modifier.size(14.dp)
      )
      Text(
        text = text,
        style = MaterialTheme.typography.labelSmall,
        fontWeight = FontWeight.Bold,
        color = color
      )
    }
  }
}

/**
 * Visual Jarh wa Ta'dil Grading Summary Card.
 * Displays color-coded status badges (Thiqah / Saduq / Da'if / Matruk) and
 * critic verdict distribution while preserving scholarly plurality (Ikhtilaf).
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun GradingSummaryCard(
  gradeArabic: String,
  gradeEnglish: String,
  gradeRomanUrdu: String,
  evaluations: List<Evaluation> = emptyList(),
  verbatimBadges: List<VerbatimGradingBadge> = emptyList(),
  language: Language = Language.ENGLISH,
  modifier: Modifier = Modifier
) {
  val praiseCount = evaluations.count { it.type == EvaluationType.PRAISE }
  val criticismCount = evaluations.count { it.type == EvaluationType.CRITICISM }
  val neutralCount = evaluations.count { it.type == EvaluationType.NEUTRAL }

  val hasRecordedOverall = gradeEnglish.isNotBlank() || gradeArabic.isNotBlank()
  val primarySeverity = when {
    hasRecordedOverall -> resolveSeverityFromGrade(gradeEnglish, gradeArabic)
    verbatimBadges.any { it.severity == GradingBadgeSeverity.WEAK_OR_CRITICIZED } -> GradingBadgeSeverity.WEAK_OR_CRITICIZED
    verbatimBadges.any { it.severity == GradingBadgeSeverity.HIGH_TRUST } -> GradingBadgeSeverity.HIGH_TRUST
    verbatimBadges.any { it.severity == GradingBadgeSeverity.MODERATE_TRUST } -> GradingBadgeSeverity.MODERATE_TRUST
    else -> GradingBadgeSeverity.NEUTRAL
  }
  val accentColor = gradingBadgeColor(primarySeverity)
  val statusIcon = when (primarySeverity) {
    GradingBadgeSeverity.HIGH_TRUST -> Icons.Default.Verified
    GradingBadgeSeverity.MODERATE_TRUST -> Icons.Default.Balance
    GradingBadgeSeverity.WEAK_OR_CRITICIZED -> Icons.Default.ReportProblem
    GradingBadgeSeverity.NEUTRAL -> Icons.Default.Gavel
  }

  val primaryLabel = when {
    hasRecordedOverall -> when (language) {
      Language.ARABIC -> gradeArabic.ifBlank { gradeEnglish }
      Language.ROMAN_URDU -> gradeRomanUrdu.ifBlank { gradeEnglish }
      Language.ENGLISH -> gradeEnglish.ifBlank { gradeArabic }
    }
    verbatimBadges.isNotEmpty() -> {
      val first = verbatimBadges.first()
      if (language == Language.ARABIC) first.termArabic else "${first.labelEnglish} (${first.termArabic})"
    }
    else -> if (language == Language.ARABIC) "راجع أقوال النقاد أدناه" else "Review Individual Critic Verdicts"
  }

  Card(
    modifier = modifier
      .fillMaxWidth()
      .testTag("grading_summary_card"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(14.dp),
    border = BorderStroke(1.2.dp, accentColor.copy(alpha = 0.45f))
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
        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
          Text(
            text = if (language == Language.ARABIC) "ملخص الجرح والتعديل" else "JARH WA TA'DIL GRADING SUMMARY",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold,
            letterSpacing = 0.8.sp
          )
          Text(
            text = primaryLabel,
            style = MaterialTheme.typography.titleMedium.copy(
              fontFamily = if (language == Language.ARABIC) FontFamily.Serif else FontFamily.Default
            ),
            fontWeight = FontWeight.Bold,
            color = accentColor
          )
        }

        Box(
          modifier = Modifier
            .clip(RoundedCornerShape(10.dp))
            .background(accentColor.copy(alpha = 0.16f))
            .padding(10.dp),
          contentAlignment = Alignment.Center
        ) {
          Icon(
            imageVector = statusIcon,
            contentDescription = primaryLabel,
            tint = accentColor,
            modifier = Modifier.size(22.dp)
          )
        }
      }

      if (verbatimBadges.isNotEmpty()) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
          Text(
            text = if (language == Language.ARABIC)
              "الألفاظ الواردة بنصها في الترجمة:"
            else
              "Attested Classical Grading Terms in Verbatim Text:",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
          FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            verbatimBadges.forEach { badge ->
              GradingBadgePill(badge = badge, language = language)
            }
          }
        }
      }

      if (evaluations.isNotEmpty()) {
        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f))
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          VerdictPillChip(
            label = if (language == Language.ARABIC) "تعديل: $praiseCount" else "Ta'dil: $praiseCount",
            color = VerifiedEmerald,
            modifier = Modifier.weight(1f)
          )
          VerdictPillChip(
            label = if (language == Language.ARABIC) "جرح: $criticismCount" else "Jarh: $criticismCount",
            color = CriticismCrimson,
            modifier = Modifier.weight(1f)
          )
          VerdictPillChip(
            label = if (language == Language.ARABIC) "بيان: $neutralCount" else "Neutral: $neutralCount",
            color = ElegantGold,
            modifier = Modifier.weight(1f)
          )
        }
      }

      Text(
        text = if (language == Language.ARABIC)
          "ملاحظة منهجية: تعرض البطاقة الألفاظ الواردة نصياً في المصادر المسندة فقط، وتُبقي أقوال النقاد منفصلة دون تلفيق حكم آلي."
        else
          "Zero-Hallucination Rule: Badges reflect only terms explicitly attested in retrieved source records; each critic's verdict remains preserved below.",
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant
      )
    }
  }
}

@Composable
private fun VerdictPillChip(
  label: String,
  color: Color,
  modifier: Modifier = Modifier
) {
  Surface(
    modifier = modifier,
    shape = RoundedCornerShape(8.dp),
    color = color.copy(alpha = 0.12f),
    border = BorderStroke(0.8.dp, color.copy(alpha = 0.35f))
  ) {
    Box(
      modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp),
      contentAlignment = Alignment.Center
    ) {
      Text(
        text = label,
        style = MaterialTheme.typography.labelSmall,
        fontWeight = FontWeight.Bold,
        color = color
      )
    }
  }
}
