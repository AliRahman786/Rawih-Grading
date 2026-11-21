package com.example.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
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
import com.example.ui.theme.*
import com.example.util.AppStrings

@Composable
fun GradeBadge(
  gradeEnglish: String,
  gradeArabic: String,
  gradeRomanUrdu: String,
  language: Language,
  modifier: Modifier = Modifier
) {
  val text = when (language) {
    Language.ENGLISH -> gradeEnglish
    Language.ARABIC -> gradeArabic
    Language.ROMAN_URDU -> gradeRomanUrdu
  }

  val isTrustworthy = gradeEnglish.contains("Siqah", ignoreCase = true) ||
      gradeEnglish.contains("Amir", ignoreCase = true) ||
      gradeEnglish.contains("Imam", ignoreCase = true) ||
      gradeEnglish.contains("Saduq", ignoreCase = true)

  val isCriticized = gradeEnglish.contains("Matruk", ignoreCase = true) ||
      gradeEnglish.contains("Kadhdhab", ignoreCase = true) ||
      gradeEnglish.contains("Da'if", ignoreCase = true)

  val (bgColor, textColor, borderColor) = when {
    isTrustworthy -> Triple(
      VerifiedEmerald.copy(alpha = 0.15f),
      VerifiedEmerald,
      VerifiedEmerald.copy(alpha = 0.5f)
    )
    isCriticized -> Triple(
      CriticismCrimson.copy(alpha = 0.15f),
      CriticismCrimson,
      CriticismCrimson.copy(alpha = 0.5f)
    )
    else -> Triple(
      ElegantGold.copy(alpha = 0.15f),
      ElegantGold,
      ElegantGold.copy(alpha = 0.5f)
    )
  }

  Box(
    modifier = modifier
      .clip(RoundedCornerShape(6.dp))
      .background(bgColor)
      .border(1.dp, borderColor, RoundedCornerShape(6.dp))
      .padding(horizontal = 8.dp, vertical = 4.dp)
  ) {
    Text(
      text = text,
      color = textColor,
      style = MaterialTheme.typography.labelSmall,
      fontWeight = FontWeight.Bold
    )
  }
}

@Composable
fun EvaluationItemCard(
  evaluation: Evaluation,
  language: Language,
  modifier: Modifier = Modifier,
  onTranslateEnglish: ((Evaluation) -> Unit)? = null,
  onTranslateRomanUrdu: ((Evaluation) -> Unit)? = null,
  onExplainPassage: ((Evaluation) -> Unit)? = null,
  onOpenPdfViewer: ((String, Int, Int) -> Unit)? = null
) {
  val (badgeBg, badgeText, badgeLabel) = when (evaluation.type) {
    EvaluationType.PRAISE -> Triple(
      VerifiedEmerald.copy(alpha = 0.2f),
      VerifiedEmerald,
      when (language) {
        Language.ARABIC -> "تعديل وتوثيق"
        Language.ROMAN_URDU -> "Ta'deel (Tareef)"
        Language.ENGLISH -> "Ta'dil (Praise)"
      }
    )
    EvaluationType.CRITICISM -> Triple(
      CriticismCrimson.copy(alpha = 0.2f),
      CriticismCrimson,
      when (language) {
        Language.ARABIC -> "جرح وتضعيف"
        Language.ROMAN_URDU -> "Jarh (Tanqeed)"
        Language.ENGLISH -> "Jarh (Criticism)"
      }
    )
    EvaluationType.NEUTRAL -> Triple(
      NeutralSlate.copy(alpha = 0.2f),
      NeutralSlate,
      when (language) {
        Language.ARABIC -> "بيان وتوقف"
        Language.ROMAN_URDU -> "Tawwaquf"
        Language.ENGLISH -> "Neutral / Detail"
      }
    )
  }

  Card(
    modifier = modifier
      .fillMaxWidth()
      .testTag("evaluation_card_${evaluation.id}"),
    colors = CardDefaults.cardColors(
      containerColor = MaterialTheme.colorScheme.surfaceVariant
    ),
    shape = RoundedCornerShape(12.dp)
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          Icon(
            Icons.Default.Bookmark,
            contentDescription = null,
            tint = ElegantGold,
            modifier = Modifier.size(18.dp)
          )
          Text(
            text = when (language) {
              Language.ARABIC -> evaluation.scholarNameArabic
              Language.ROMAN_URDU -> evaluation.scholarNameEnglish
              Language.ENGLISH -> evaluation.scholarNameEnglish
            },
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
        }

        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          // Evaluation Type Badge
          Box(
            modifier = Modifier
              .clip(RoundedCornerShape(4.dp))
              .background(badgeBg)
              .padding(horizontal = 7.dp, vertical = 3.dp)
          ) {
            Text(
              text = badgeLabel,
              color = badgeText,
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.Bold
            )
          }

          // Source Verification Badge (VERIFIED SOURCE, UNVERIFIED SOURCE, NEEDS REVIEW)
          val (verBg, verText, verLabel) = when (evaluation.verificationStatus) {
            com.example.model.SourceVerificationStatus.VERIFIED_SOURCE -> Triple(
              VerifiedEmerald.copy(alpha = 0.2f),
              VerifiedEmerald,
              "VERIFIED SOURCE"
            )
            com.example.model.SourceVerificationStatus.UNVERIFIED_SOURCE -> Triple(
              CriticismCrimson.copy(alpha = 0.2f),
              CriticismCrimson,
              "UNVERIFIED SOURCE"
            )
            com.example.model.SourceVerificationStatus.NEEDS_REVIEW -> Triple(
              ElegantGold.copy(alpha = 0.2f),
              ElegantGold,
              "NEEDS REVIEW"
            )
          }

          Box(
            modifier = Modifier
              .clip(RoundedCornerShape(4.dp))
              .background(verBg)
              .border(0.8.dp, verText.copy(alpha = 0.4f), RoundedCornerShape(4.dp))
              .padding(horizontal = 6.dp, vertical = 3.dp)
          ) {
            Text(
              text = verLabel,
              color = verText,
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.Bold
            )
          }
        }
      }

      // Classical Arabic Verbatim Text (Distinctly styled original quote)
      Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
          text = if (language == Language.ARABIC) "النص العربي الأصلي المسند:" else "Original Classical Arabic Quotation:",
          style = MaterialTheme.typography.labelSmall,
          fontWeight = FontWeight.Bold,
          color = ElegantGold
        )
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.85f))
            .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.35f), RoundedCornerShape(8.dp))
            .padding(14.dp)
        ) {
          Text(
            text = evaluation.statementArabic,
            style = MaterialTheme.typography.bodyLarge.copy(
              fontFamily = FontFamily.Serif,
              lineHeight = 28.sp
            ),
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Translations Section (English & Roman Urdu translations clearly distinguished from original Arabic)
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(8.dp))
          .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
          .padding(10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
      ) {
        if (evaluation.statementEnglish.isNotBlank()) {
          Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
              text = "English Translation:",
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.SemiBold,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
              text = "“${evaluation.statementEnglish}”",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurface
            )
          }
        }

        if (evaluation.statementRomanUrdu.isNotBlank()) {
          HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.2f))
          Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
              text = "Roman Urdu Translation:",
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.SemiBold,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Text(
              text = "“${evaluation.statementRomanUrdu}”",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurface
            )
          }
        }
      }

      HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.4f))

      // Verified Book Citation & EPUB Citation Connection
      Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(6.dp)
      ) {
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.weight(1f)
          ) {
            Icon(
              Icons.AutoMirrored.Filled.MenuBook,
              contentDescription = null,
              tint = ElegantGold,
              modifier = Modifier.size(16.dp)
            )
            Text(
              text = when (language) {
                Language.ARABIC -> evaluation.bookTitleArabic
                Language.ROMAN_URDU -> evaluation.bookTitleEnglish
                Language.ENGLISH -> evaluation.bookTitleEnglish
              },
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.SemiBold,
              color = MaterialTheme.colorScheme.onSurface
            )
          }

          if (evaluation.pdfPageMappingStatus == "UNCERTAIN_MAPPING") {
            Box(
              modifier = Modifier
                .clip(RoundedCornerShape(4.dp))
                .background(CriticismCrimson.copy(alpha = 0.15f))
                .border(0.8.dp, CriticismCrimson.copy(alpha = 0.5f), RoundedCornerShape(4.dp))
                .padding(horizontal = 6.dp, vertical = 2.dp)
            ) {
              Text(
                text = "Uncertain Mapping",
                style = MaterialTheme.typography.labelSmall,
                color = CriticismCrimson,
                fontWeight = FontWeight.Bold
              )
            }
          }
        }

        if (evaluation.chapterTitle.isNotBlank()) {
          Text(
            text = "الفصل / الباب: ${evaluation.chapterTitle}",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }

        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically
        ) {
          Text(
            text = "${AppStrings.volume(language)}: ${evaluation.volume} | Printed Page (ص): ${evaluation.printedPageNumber ?: evaluation.page}",
            style = MaterialTheme.typography.labelSmall,
            color = ElegantGold,
            fontWeight = FontWeight.SemiBold
          )

          FilledTonalButton(
            onClick = {
              onOpenPdfViewer?.invoke(
                evaluation.bookId.ifBlank { evaluation.bookTitleEnglish },
                evaluation.volume,
                evaluation.printedPageNumber ?: evaluation.page
              )
            },
            modifier = Modifier.testTag("view_original_page_${evaluation.id}"),
            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
            shape = RoundedCornerShape(6.dp)
          ) {
            Icon(
              Icons.Default.PictureAsPdf,
              contentDescription = "View Original Page",
              modifier = Modifier.size(14.dp),
              tint = MaterialTheme.colorScheme.primary
            )
            Spacer(modifier = Modifier.width(4.dp))
            Text(
              text = "View Original Page",
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.Bold
            )
          }
        }
      }

      // AI Research Assistant Action Row (Optional BYOK)
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically
      ) {
        if (onTranslateEnglish != null) {
          AssistChip(
            onClick = { onTranslateEnglish(evaluation) },
            label = { Text("AI Translate (EN)", style = MaterialTheme.typography.labelSmall) },
            leadingIcon = {
              Icon(Icons.Default.AutoAwesome, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(14.dp))
            }
          )
        }
        if (onTranslateRomanUrdu != null) {
          AssistChip(
            onClick = { onTranslateRomanUrdu(evaluation) },
            label = { Text("AI Translate (Urdu)", style = MaterialTheme.typography.labelSmall) }
          )
        }
        if (onExplainPassage != null) {
          AssistChip(
            onClick = { onExplainPassage(evaluation) },
            label = { Text("AI Context", style = MaterialTheme.typography.labelSmall) }
          )
        }
      }
    }
  }
}

@Composable
fun AiResultDisplayCard(
  result: com.example.model.AiFeatureResult,
  onDismiss: () -> Unit,
  modifier: Modifier = Modifier
) {
  Card(
    modifier = modifier
      .fillMaxWidth()
      .testTag("ai_result_display_card"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(14.dp),
    border = CardDefaults.outlinedCardBorder().copy(brush = androidx.compose.ui.graphics.SolidColor(ElegantGold))
  ) {
    Column(
      modifier = Modifier.padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          Icon(Icons.Default.AutoAwesome, contentDescription = null, tint = ElegantGold)
          Text(
            text = result.title,
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
        }

        IconButton(onClick = onDismiss, modifier = Modifier.size(24.dp)) {
          Icon(Icons.Default.Clear, contentDescription = "Dismiss", tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
      }

      // Verbatim Arabic Quote (Clearly separated from AI text)
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(8.dp))
          .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
          .padding(10.dp)
      ) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Text(
            text = "Retrieved Physical Arabic Source:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
          Text(
            text = result.originalArabicQuote,
            style = MaterialTheme.typography.bodyMedium.copy(fontFamily = FontFamily.Serif),
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // AI-Generated Explanation
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(8.dp))
          .background(GoldContainerDark.copy(alpha = 0.15f))
          .border(1.dp, ElegantGold.copy(alpha = 0.4f), RoundedCornerShape(8.dp))
          .padding(12.dp)
      ) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
          Text(
            text = "AI-Generated Explanation (${result.targetLanguage} • ${result.modelUsed}):",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = result.aiContent,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Research Disclaimer
      Text(
        text = result.disclaimer,
        style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant
      )
    }
  }
}

@Composable
fun PdfPageViewerDialog(
  pdfData: com.example.model.PdfPageViewerData,
  onDismiss: () -> Unit,
  onOpenFacsimilePdf: (() -> Unit)? = null
) {
  AlertDialog(
    onDismissRequest = onDismiss,
    title = {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          Icon(Icons.Default.PictureAsPdf, contentDescription = null, tint = ElegantGold)
          Column {
            Text(
              text = pdfData.bookTitleArabic,
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = "${pdfData.bookTitleEnglish} • Vol ${pdfData.volumeNumber}, Page ${pdfData.printedPageNumber ?: pdfData.pdfPageNumber}",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
        IconButton(onClick = onDismiss) {
          Icon(Icons.Default.Clear, contentDescription = "Close", tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
      }
    },
    text = {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .padding(vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
      ) {
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant)
            .padding(10.dp)
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Text(
              text = "PDF Coordinates: Page ${pdfData.pdfPageNumber}",
              style = MaterialTheme.typography.labelSmall,
              color = ElegantGold,
              fontWeight = FontWeight.Bold
            )
            Box(
              modifier = Modifier
                .clip(RoundedCornerShape(4.dp))
                .background(VerifiedEmerald.copy(alpha = 0.2f))
                .padding(horizontal = 6.dp, vertical = 2.dp)
            ) {
              Text(
                text = "VERIFIED SOURCE",
                style = MaterialTheme.typography.labelSmall,
                color = VerifiedEmerald,
                fontWeight = FontWeight.Bold
              )
            }
          }
        }

        Text(
          text = "Extracted Source Page Text:",
          style = MaterialTheme.typography.labelMedium,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface
        )

        Box(
          modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 120.dp, max = 260.dp)
            .clip(RoundedCornerShape(8.dp))
            .background(MaterialTheme.colorScheme.surface)
            .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.3f), RoundedCornerShape(8.dp))
            .padding(14.dp)
        ) {
          Text(
            text = pdfData.pageTextArabic,
            style = MaterialTheme.typography.bodyMedium.copy(
              fontFamily = FontFamily.Serif,
              lineHeight = 26.sp
            ),
            color = MaterialTheme.colorScheme.onSurface
          )
        }

        Text(
          text = "Source Link: ${pdfData.pdfPageUrl}",
          style = MaterialTheme.typography.labelSmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant
        )
      }
    },
    dismissButton = if (onOpenFacsimilePdf != null) {
      {
        OutlinedButton(
          onClick = onOpenFacsimilePdf,
          modifier = Modifier.testTag("btn_open_facsimile_pdf_from_citation")
        ) {
          Icon(Icons.Default.PictureAsPdf, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(modifier = Modifier.width(6.dp))
          Text("Open Facsimile PDF")
        }
      }
    } else null,
    confirmButton = {
      Button(
        onClick = onDismiss,
        colors = ButtonDefaults.buttonColors(containerColor = ElegantGold, contentColor = Color.Black)
      ) {
        Text("Done")
      }
    }
  )
}

