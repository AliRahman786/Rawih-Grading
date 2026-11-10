package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkRemove
import androidx.compose.material.icons.outlined.BookmarkBorder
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
import com.example.model.Language
import com.example.model.Narrator
import com.example.ui.components.GradeBadge
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings

@Composable
fun BookmarksScreen(
  bookmarkedNarrators: List<Narrator>,
  language: Language,
  onNarratorSelected: (String) -> Unit,
  onToggleBookmark: (String) -> Unit,
  onNavigateToSearch: () -> Unit
) {
  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("bookmarks_hero_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(14.dp)
      ) {
        Row(
          modifier = Modifier.padding(18.dp),
          horizontalArrangement = Arrangement.spacedBy(14.dp),
          verticalAlignment = Alignment.CenterVertically
        ) {
          Box(
            modifier = Modifier
              .size(46.dp)
              .clip(RoundedCornerShape(10.dp))
              .background(ElegantGold.copy(alpha = 0.15f))
              .border(1.dp, ElegantGold.copy(alpha = 0.5f), RoundedCornerShape(10.dp)),
            contentAlignment = Alignment.Center
          ) {
            Icon(Icons.Default.Bookmark, contentDescription = null, tint = ElegantGold)
          }

          Column {
            Text(
              text = AppStrings.bookmarksTitle(language),
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
            Text(
              text = if (language == Language.ARABIC) "${bookmarkedNarrators.size} رواة في قائمتك الدراسية" else "${bookmarkedNarrators.size} narrators in your research list",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    if (bookmarkedNarrators.isEmpty()) {
      item {
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("bookmarks_empty_card"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          shape = RoundedCornerShape(14.dp),
          border = CardDefaults.outlinedCardBorder()
        ) {
          Column(
            modifier = Modifier
              .fillMaxWidth()
              .padding(32.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp)
          ) {
            Icon(
              Icons.Outlined.BookmarkBorder,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(48.dp)
            )
            Text(
              text = AppStrings.bookmarksEmpty(language),
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Button(
              onClick = onNavigateToSearch,
              modifier = Modifier.testTag("bookmarks_explore_search_btn")
            ) {
              Text(if (language == Language.ARABIC) "تصفح وبحث الرواة" else "Explore Narrator Index")
            }
          }
        }
      }
    } else {
      items(bookmarkedNarrators, key = { it.id }) { narrator ->
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .clickable { onNarratorSelected(narrator.id) }
            .testTag("bookmark_item_${narrator.id}"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          shape = RoundedCornerShape(12.dp),
          border = CardDefaults.outlinedCardBorder()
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
              verticalAlignment = Alignment.Top
            ) {
              Column(modifier = Modifier.weight(1f)) {
                Text(
                  text = narrator.nameArabic,
                  style = MaterialTheme.typography.titleMedium.copy(fontFamily = FontFamily.Serif),
                  fontWeight = FontWeight.Bold,
                  color = ElegantGold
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

              IconButton(
                onClick = { onToggleBookmark(narrator.id) },
                modifier = Modifier.testTag("remove_bookmark_${narrator.id}")
              ) {
                Icon(
                  Icons.Default.BookmarkRemove,
                  contentDescription = "Remove Bookmark",
                  tint = MaterialTheme.colorScheme.error
                )
              }
            }

            Row(
              modifier = Modifier.fillMaxWidth(),
              horizontalArrangement = Arrangement.SpaceBetween,
              verticalAlignment = Alignment.CenterVertically
            ) {
              GradeBadge(
                gradeEnglish = narrator.overallGradeEnglish,
                gradeArabic = narrator.overallGradeArabic,
                gradeRomanUrdu = narrator.overallGradeRomanUrdu,
                language = language
              )

              Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)
              ) {
                Icon(Icons.AutoMirrored.Filled.MenuBook, contentDescription = null, tint = VerifiedEmerald, modifier = Modifier.size(14.dp))
                Text(
                  text = "${narrator.evaluations.size} Sources",
                  style = MaterialTheme.typography.labelSmall,
                  color = VerifiedEmerald,
                  fontWeight = FontWeight.SemiBold
                )
              }
            }
          }
        }
      }
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
}
