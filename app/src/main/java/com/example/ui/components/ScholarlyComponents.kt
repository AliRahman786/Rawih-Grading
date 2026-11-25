package com.example.ui.components

import androidx.compose.foundation.BorderStroke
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
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.Language
import com.example.service.ModelDownloadStatus
import com.example.service.OfflineTargetLanguage
import com.example.service.OfflineTranslator
import com.example.ui.theme.*
import com.example.util.AppStrings
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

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

fun formatEvaluationForCopy(
  evaluation: Evaluation,
  language: Language = Language.ENGLISH
): String {
  val scholar = if (language == Language.ARABIC) evaluation.scholarNameArabic else evaluation.scholarNameEnglish
  val book = if (language == Language.ARABIC) evaluation.bookTitleArabic else evaluation.bookTitleEnglish
  val pageNum = evaluation.printedPageNumber ?: evaluation.page
  return buildString {
    appendLine("$scholar:")
    if (evaluation.statementArabic.isNotBlank()) {
      appendLine(evaluation.statementArabic.trim())
    }
    if (language != Language.ARABIC && evaluation.statementEnglish.isNotBlank()) {
      appendLine("“${evaluation.statementEnglish.trim()}”")
    }
    if (language == Language.ROMAN_URDU && evaluation.statementRomanUrdu.isNotBlank()) {
      appendLine("“${evaluation.statementRomanUrdu.trim()}”")
    }
    append("[$book • Vol. ${evaluation.volume} • p. $pageNum]")
  }.trim()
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
  val clipboardManager = LocalClipboardManager.current
  val copyScope = rememberCoroutineScope()
  var isCopied by remember(evaluation.id) { mutableStateOf(false) }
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

      // Classical Arabic Verbatim Text (Distinctly styled original quote with inline verbatim grading highlights)
      val statementGradings = remember(evaluation.statementArabic) {
        extractVerbatimGradingsLocal(evaluation.statementArabic)
      }
      val highlightedStatement = remember(evaluation.statementArabic, statementGradings) {
        buildHighlightedArabicText(evaluation.statementArabic, statementGradings)
      }
      Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
          text = if (language == Language.ARABIC) "النص العربي الأصلي المسند:" else "Original Classical Arabic Quotation:",
          style = MaterialTheme.typography.labelSmall,
          fontWeight = FontWeight.Bold,
          color = ElegantGold
        )
        ExtractedGradingChipRow(
          gradings = statementGradings,
          language = language
        )
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.85f))
            .border(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.35f), RoundedCornerShape(8.dp))
            .padding(14.dp)
        ) {
          CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
            Text(
              text = highlightedStatement,
              style = MaterialTheme.typography.bodyLarge.copy(
                fontFamily = FontFamily.Serif,
                lineHeight = 28.sp
              ),
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
          }
        }
      }

      // 100% Offline On-Demand ML Kit Translation (English LTR & Urdu RTL) directly below verbatim Arabic
      if (evaluation.statementArabic.isNotBlank()) {
        OfflineTranslationPanel(
          sourceArabicText = evaluation.statementArabic,
          cardKey = "eval_${evaluation.id}",
          language = language
        )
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

          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            OutlinedButton(
              onClick = {
                clipboardManager.setText(AnnotatedString(formatEvaluationForCopy(evaluation, language)))
                isCopied = true
                copyScope.launch {
                  delay(2000)
                  isCopied = false
                }
              },
              modifier = Modifier
                .heightIn(min = 48.dp)
                .testTag("copy_evaluation_btn_${evaluation.id}"),
              contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
              shape = RoundedCornerShape(6.dp),
              border = BorderStroke(
                1.dp,
                if (isCopied) VerifiedEmerald.copy(alpha = 0.65f) else MaterialTheme.colorScheme.outline.copy(alpha = 0.5f)
              )
            ) {
              Icon(
                imageVector = if (isCopied) Icons.Default.Check else Icons.Default.ContentCopy,
                contentDescription = if (language == Language.ARABIC) "نسخ القول مع المرجع" else "Copy scholarly verdict with reference",
                modifier = Modifier.size(14.dp),
                tint = if (isCopied) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant
              )
              Spacer(modifier = Modifier.width(4.dp))
              Text(
                text = when {
                  isCopied && language == Language.ARABIC -> "تم النسخ"
                  isCopied -> "Copied"
                  language == Language.ARABIC -> "نسخ"
                  else -> "Copy"
                },
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = if (isCopied) VerifiedEmerald else MaterialTheme.colorScheme.onSurface
              )
            }

            FilledTonalButton(
              onClick = {
                onOpenPdfViewer?.invoke(
                  evaluation.bookId.ifBlank { evaluation.bookTitleEnglish },
                  evaluation.volume,
                  evaluation.printedPageNumber ?: evaluation.page
                )
              },
              modifier = Modifier
                .heightIn(min = 48.dp)
                .testTag("view_original_page_${evaluation.id}"),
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

/**
 * 100% Offline On-Demand Translation Trigger Buttons & Dedicated Output Panel (Google ML Kit).
 *
 * Always rendered BELOW verbatim Arabic text and exact citation badges so primary source text
 * is never overwritten or obscured. Enforces LTR layout for English and RTL layout for Urdu (اردو).
 */
@Composable
fun OfflineTranslationPanel(
  sourceArabicText: String,
  cardKey: String,
  language: Language,
  modifier: Modifier = Modifier
) {
  val cleanSource = remember(sourceArabicText) { sourceArabicText.trim() }
  if (cleanSource.isEmpty()) return

  val coroutineScope = rememberCoroutineScope()
  val modelDownloadMap by OfflineTranslator.modelDownloadStatus.collectAsState()

  var activeTarget by remember(cardKey, cleanSource) { mutableStateOf<OfflineTargetLanguage?>(null) }
  var loadingTarget by remember(cardKey, cleanSource) { mutableStateOf<OfflineTargetLanguage?>(null) }
  var errorMessage by remember(cardKey, cleanSource) { mutableStateOf<String?>(null) }
  var translatedCache by remember(cardKey, cleanSource) {
    mutableStateOf(
      buildMap {
        OfflineTranslator.getCachedTranslation(cleanSource, OfflineTargetLanguage.ENGLISH)
          ?.let { put(OfflineTargetLanguage.ENGLISH, it) }
        OfflineTranslator.getCachedTranslation(cleanSource, OfflineTargetLanguage.URDU)
          ?.let { put(OfflineTargetLanguage.URDU, it) }
      }
    )
  }

  fun requestOfflineTranslation(target: OfflineTargetLanguage, forceRetry: Boolean = false) {
    if (!forceRetry && activeTarget == target && loadingTarget == null && errorMessage == null) {
      // Toggle panel closed when tapping already-active language button (keeps cache warm)
      activeTarget = null
      return
    }

    activeTarget = target
    errorMessage = null

    val existing = translatedCache[target] ?: OfflineTranslator.getCachedTranslation(cleanSource, target)
    if (!forceRetry && !existing.isNullOrBlank()) {
      translatedCache = translatedCache + (target to existing)
      loadingTarget = null
      return
    }

    loadingTarget = target
    coroutineScope.launch {
      val result = OfflineTranslator.translateFromArabic(cleanSource, target)
      result.fold(
        onSuccess = { translated ->
          translatedCache = translatedCache + (target to translated)
          if (activeTarget == target) {
            loadingTarget = null
            errorMessage = null
          }
        },
        onFailure = { error ->
          if (activeTarget == target) {
            loadingTarget = null
            errorMessage = error.message ?: "Offline translation failed."
          }
        }
      )
    }
  }

  Column(
    modifier = modifier
      .fillMaxWidth()
      .testTag("offline_translation_panel_$cardKey"),
    verticalArrangement = Arrangement.spacedBy(8.dp)
  ) {
    Row(
      modifier = Modifier.fillMaxWidth(),
      horizontalArrangement = Arrangement.spacedBy(8.dp),
      verticalAlignment = Alignment.CenterVertically
    ) {
      OfflineTranslateActionButton(
        label = if (language == Language.ARABIC) "ترجمة إنجليزية" else "Translate to English",
        shortLabel = "English",
        isSelected = activeTarget == OfflineTargetLanguage.ENGLISH,
        isLoading = loadingTarget == OfflineTargetLanguage.ENGLISH,
        modifier = Modifier
          .weight(1f)
          .heightIn(min = 48.dp)
          .testTag("offline_translate_en_$cardKey"),
        onClick = { requestOfflineTranslation(OfflineTargetLanguage.ENGLISH) }
      )

      OfflineTranslateActionButton(
        label = "اردو (Urdu)",
        shortLabel = "اردو (Urdu)",
        isSelected = activeTarget == OfflineTargetLanguage.URDU,
        isLoading = loadingTarget == OfflineTargetLanguage.URDU,
        modifier = Modifier
          .weight(1f)
          .heightIn(min = 48.dp)
          .testTag("offline_translate_ur_$cardKey"),
        onClick = { requestOfflineTranslation(OfflineTargetLanguage.URDU) }
      )
    }

    val currentTarget = activeTarget
    if (currentTarget != null) {
      val currentLoading = loadingTarget == currentTarget
      val currentTranslation = translatedCache[currentTarget]
      val downloadState = modelDownloadMap[currentTarget]

      Surface(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("offline_translation_output_${currentTarget.mlKitCode}_$cardKey"),
        shape = RoundedCornerShape(10.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
        border = BorderStroke(
          width = 1.dp,
          color = if (errorMessage != null) CriticismCrimson.copy(alpha = 0.5f) else ElegantGold.copy(alpha = 0.45f)
        )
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
                imageVector = Icons.Default.Translate,
                contentDescription = null,
                tint = ElegantGold,
                modifier = Modifier.size(16.dp)
              )
              Text(
                text = if (currentTarget == OfflineTargetLanguage.URDU) {
                  "اردو ترجمہ • Offline ML Kit"
                } else {
                  "English Translation • Offline ML Kit"
                },
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = ElegantGold
              )
            }

            Surface(
              shape = RoundedCornerShape(4.dp),
              color = VerifiedEmerald.copy(alpha = 0.16f)
            ) {
              Text(
                text = "100% On-Device",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = VerifiedEmerald,
                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
              )
            }
          }

          when {
            currentLoading -> {
              Row(
                modifier = Modifier
                  .fillMaxWidth()
                  .padding(vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
              ) {
                CircularProgressIndicator(
                  modifier = Modifier.size(18.dp),
                  strokeWidth = 2.dp,
                  color = ElegantGold
                )
                Text(
                  text = if (downloadState == ModelDownloadStatus.DOWNLOADING) {
                    "Downloading offline ${currentTarget.displayName} language pack (one-time)..."
                  } else {
                    "Translating offline into ${currentTarget.displayName}..."
                  },
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant
                )
              }
            }

            errorMessage != null -> {
              Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                  text = errorMessage.orEmpty(),
                  style = MaterialTheme.typography.bodySmall,
                  color = CriticismCrimson
                )
                OutlinedButton(
                  onClick = { requestOfflineTranslation(currentTarget, forceRetry = true) },
                  modifier = Modifier
                    .heightIn(min = 48.dp)
                    .testTag("offline_translate_retry_$cardKey"),
                  border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.7f))
                ) {
                  Icon(Icons.Default.Refresh, contentDescription = "Retry offline translation", tint = ElegantGold, modifier = Modifier.size(16.dp))
                  Spacer(modifier = Modifier.width(6.dp))
                  Text("Retry Download & Translate", color = ElegantGold, style = MaterialTheme.typography.labelMedium)
                }
              }
            }

            !currentTranslation.isNullOrBlank() -> {
              val targetDirection = if (currentTarget.isRtl) LayoutDirection.Rtl else LayoutDirection.Ltr
              CompositionLocalProvider(LocalLayoutDirection provides targetDirection) {
                Text(
                  text = currentTranslation,
                  modifier = Modifier.fillMaxWidth(),
                  textAlign = TextAlign.Start,
                  style = if (currentTarget.isRtl) {
                    MaterialTheme.typography.bodyMedium.copy(
                      fontFamily = FontFamily.Serif,
                      lineHeight = 28.sp
                    )
                  } else {
                    MaterialTheme.typography.bodyMedium.copy(
                      lineHeight = 22.sp
                    )
                  },
                  color = MaterialTheme.colorScheme.onSurface
                )
              }
            }
          }
        }
      }
    }
  }
}

@Composable
private fun OfflineTranslateActionButton(
  label: String,
  shortLabel: String,
  isSelected: Boolean,
  isLoading: Boolean,
  onClick: () -> Unit,
  modifier: Modifier = Modifier
) {
  OutlinedButton(
    onClick = onClick,
    modifier = modifier,
    shape = RoundedCornerShape(8.dp),
    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 8.dp),
    border = BorderStroke(
      width = if (isSelected) 1.5.dp else 1.dp,
      color = if (isSelected) ElegantGold else MaterialTheme.colorScheme.outline.copy(alpha = 0.55f)
    ),
    colors = ButtonDefaults.outlinedButtonColors(
      containerColor = if (isSelected) ElegantGold.copy(alpha = 0.16f) else Color.Transparent,
      contentColor = if (isSelected) ElegantGold else MaterialTheme.colorScheme.onSurface
    )
  ) {
    if (isLoading) {
      CircularProgressIndicator(
        modifier = Modifier.size(15.dp),
        strokeWidth = 2.dp,
        color = ElegantGold
      )
    } else {
      Icon(
        imageVector = Icons.Default.Translate,
        contentDescription = label,
        tint = if (isSelected) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.size(16.dp)
      )
    }
    Spacer(modifier = Modifier.width(6.dp))
    Text(
      text = shortLabel,
      style = MaterialTheme.typography.labelMedium,
      fontWeight = if (isSelected) FontWeight.Bold else FontWeight.SemiBold,
      maxLines = 1
    )
  }
}


