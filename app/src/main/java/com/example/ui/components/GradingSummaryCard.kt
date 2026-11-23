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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.ArabicNormalizer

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

/**
 * Deterministically inspects verbatim Arabic text extracted from classical Rijal sources
 * and surfaces ONLY explicitly attested classical Jarh wa Ta'dil terms.
 * Never fabricates or infers an unstated grade.
 */
fun detectVerbatimGradingBadges(verbatimArabicText: String): List<VerbatimGradingBadge> {
  if (verbatimArabicText.isBlank()) return emptyList()
  val norm = ArabicNormalizer.normalize(verbatimArabicText)
  if (norm.isBlank()) return emptyList()

  val lexicon = listOf(
    Triple("ثقه ثبت", "Thiqah Thabt", GradingBadgeSeverity.HIGH_TRUST) to "ثقة ثبت",
    Triple("ثقه حافظ", "Thiqah Hafiz", GradingBadgeSeverity.HIGH_TRUST) to "ثقة حافظ",
    Triple("ثقه مامون", "Thiqah Ma'mun", GradingBadgeSeverity.HIGH_TRUST) to "ثقة مأمون",
    Triple("ثقه حجه", "Thiqah Hujjah", GradingBadgeSeverity.HIGH_TRUST) to "ثقة حجة",
    Triple("ثقه", "Thiqah", GradingBadgeSeverity.HIGH_TRUST) to "ثقة",
    Triple("ثبت", "Thabt", GradingBadgeSeverity.HIGH_TRUST) to "ثبت",
    Triple("حجه", "Hujjah", GradingBadgeSeverity.HIGH_TRUST) to "حجة",
    Triple("صدوق", "Saduq", GradingBadgeSeverity.MODERATE_TRUST) to "صدوق",
    Triple("لا باس به", "La Ba'sa Bihi", GradingBadgeSeverity.MODERATE_TRUST) to "لا بأس به",
    Triple("صالح الحديث", "Salih al-Hadith", GradingBadgeSeverity.MODERATE_TRUST) to "صالح الحديث",
    Triple("مقبول", "Maqbul", GradingBadgeSeverity.MODERATE_TRUST) to "مقبول",
    Triple("ضعيف", "Da'if", GradingBadgeSeverity.WEAK_OR_CRITICIZED) to "ضعيف",
    Triple("متروك", "Matruk", GradingBadgeSeverity.WEAK_OR_CRITICIZED) to "متروك",
    Triple("كذاب", "Kadhdhab", GradingBadgeSeverity.WEAK_OR_CRITICIZED) to "كذاب",
    Triple("منكر الحديث", "Munkar al-Hadith", GradingBadgeSeverity.WEAK_OR_CRITICIZED) to "منكر الحديث",
    Triple("ليس بشيء", "Laysa bi-Shay'", GradingBadgeSeverity.WEAK_OR_CRITICIZED) to "ليس بشيء",
    Triple("مجهول", "Majhul", GradingBadgeSeverity.NEUTRAL) to "مجهول",
    Triple("لين الحديث", "Layyin al-Hadith", GradingBadgeSeverity.NEUTRAL) to "لين الحديث"
  )

  val detected = mutableListOf<VerbatimGradingBadge>()
  val seenLabels = mutableSetOf<String>()

  for ((entry, displayArabic) in lexicon) {
    val (normPattern, englishLabel, severity) = entry
    if (norm.contains(normPattern)) {
      // Avoid duplicating plain "Thiqah" if a stronger compound like "Thiqah Thabt" already matched
      if (englishLabel == "Thiqah" && seenLabels.any { it.startsWith("Thiqah ") }) continue
      if (englishLabel == "Thabt" && seenLabels.contains("Thiqah Thabt")) continue
      if (englishLabel == "Hujjah" && seenLabels.contains("Thiqah Hujjah")) continue
      if (seenLabels.add(englishLabel)) {
        detected.add(
          VerbatimGradingBadge(
            termArabic = displayArabic,
            labelEnglish = englishLabel,
            labelRomanUrdu = englishLabel,
            severity = severity
          )
        )
      }
    }
  }
  return detected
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
