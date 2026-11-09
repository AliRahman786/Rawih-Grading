package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.IslamicBook
import com.example.model.Language
import com.example.ui.theme.DeepNavyContainer
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings

@Composable
fun BookLibraryScreen(
  books: List<IslamicBook>,
  language: Language
) {
  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    item {
      // Academic Verification Banner
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("library_notice_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(14.dp)
      ) {
        Row(
          modifier = Modifier.padding(18.dp),
          horizontalArrangement = Arrangement.spacedBy(14.dp),
          verticalAlignment = Alignment.Top
        ) {
          Box(
            modifier = Modifier
              .size(44.dp)
              .clip(RoundedCornerShape(10.dp))
              .background(VerifiedEmerald.copy(alpha = 0.15f))
              .border(1.dp, VerifiedEmerald.copy(alpha = 0.5f), RoundedCornerShape(10.dp)),
            contentAlignment = Alignment.Center
          ) {
            Icon(
              Icons.Default.Shield,
              contentDescription = null,
              tint = VerifiedEmerald,
              modifier = Modifier.size(24.dp)
            )
          }

          Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(4.dp)
          ) {
            Text(
              text = AppStrings.centralLibraryHeader(language),
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = AppStrings.textPdfOnlyRule(language),
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    item {
      Text(
        text = if (language == Language.ARABIC) "المصادر المعتمدة المفهرسة (${books.size})" else "Indexed Canonical Works (${books.size})",
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface
      )
    }

    if (books.isEmpty()) {
      item {
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("library_empty_card"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          shape = RoundedCornerShape(14.dp),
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
              text = if (language == Language.ARABIC) "لم يتم العثور على كتب مفهرسة" else "No Indexed Books Available",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = if (language == Language.ARABIC)
                "يرجى التأكد من اتصال التطبيق بخادم RawihGrading أو رفع الكتب عبر حساب المشرف."
              else
                "Connect to the RawihGrading FastAPI server in Settings or upload verified Arabic PDFs via an Administrator account.",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    items(books, key = { it.id }) { book ->
      IslamicBookCard(book = book, language = language)
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
}

@Composable
fun IslamicBookCard(
  book: IslamicBook,
  language: Language
) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("book_card_${book.id}"),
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
            text = book.titleArabic,
            style = MaterialTheme.typography.titleLarge.copy(fontFamily = FontFamily.Serif),
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
          Text(
            text = when (language) {
              Language.ARABIC -> book.authorArabic
              Language.ROMAN_URDU -> "${book.titleEnglish} • ${book.authorEnglish}"
              Language.ENGLISH -> book.titleEnglish
            },
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface
          )
        }

        if (book.verifiedTextPdf) {
          Box(
            modifier = Modifier
              .clip(RoundedCornerShape(6.dp))
              .background(VerifiedEmerald.copy(alpha = 0.15f))
              .border(0.8.dp, VerifiedEmerald.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
              .padding(horizontal = 8.dp, vertical = 4.dp)
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(4.dp)
            ) {
              Icon(Icons.Default.PictureAsPdf, contentDescription = null, tint = VerifiedEmerald, modifier = Modifier.size(14.dp))
              Text(
                text = if (language == Language.ARABIC) "نص معتمد" else "Text Verified",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = VerifiedEmerald
              )
            }
          }
        }
      }

      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(16.dp)
      ) {
        Text(
          text = if (language == Language.ARABIC) "المؤلف: ${book.authorArabic} (ت: ${book.deathYearHijri} هـ)" else "Author: ${book.authorEnglish} (d. ${book.deathYearHijri} AH)",
          style = MaterialTheme.typography.bodySmall,
          fontWeight = FontWeight.SemiBold,
          color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Text(
          text = if (language == Language.ARABIC) "${book.totalVolumes} أجزاء" else "${book.totalVolumes} Volumes",
          style = MaterialTheme.typography.bodySmall,
          fontWeight = FontWeight.SemiBold,
          color = ElegantGold
        )
      }

      Text(
        text = when (language) {
          Language.ARABIC -> book.descriptionArabic
          Language.ROMAN_URDU -> book.descriptionRomanUrdu
          Language.ENGLISH -> book.descriptionEnglish
        },
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurface
      )
    }
  }
}
