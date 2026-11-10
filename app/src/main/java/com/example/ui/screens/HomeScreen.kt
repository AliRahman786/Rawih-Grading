package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.*
import com.example.ui.components.GradeBadge
import com.example.ui.theme.DeepNavyContainer
import com.example.ui.theme.DeepNavyDark
import com.example.ui.theme.DeepNavySurface
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
import com.example.util.WindowDimensions

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(
  narrators: List<Narrator>,
  searchHistory: List<SearchHistoryItem>,
  libraryStats: LibraryStats,
  language: Language,
  windowDimensions: WindowDimensions,
  onNavigateToSearch: (String) -> Unit,
  onNavigateToLibrary: () -> Unit,
  onNavigateToHistory: () -> Unit,
  onNarratorSelected: (String) -> Unit
) {
  var quickSearchText by remember { mutableStateOf("") }

  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(horizontal = if (windowDimensions.isTabletOrExpanded) 32.dp else 16.dp),
    verticalArrangement = Arrangement.spacedBy(18.dp)
  ) {
    item {
      Spacer(modifier = Modifier.height(8.dp))
      // RawihGrading Emblem & Hero Header
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("home_hero_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(20.dp),
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          // Elegant Islamic Academic Calligraphic Emblem
          Box(
            modifier = Modifier
              .size(76.dp)
              .clip(CircleShape)
              .background(
                Brush.radialGradient(
                  colors = listOf(
                    ElegantGold.copy(alpha = 0.25f),
                    DeepNavyContainer
                  )
                )
              )
              .border(2.dp, ElegantGold, CircleShape),
            contentAlignment = Alignment.Center
          ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
              Text(
                text = "رُوَاة",
                fontFamily = FontFamily.Serif,
                fontWeight = FontWeight.Bold,
                color = ElegantGold,
                fontSize = 26.sp
              )
            }
          }

          Text(
            text = AppStrings.getAppName(language),
            style = MaterialTheme.typography.headlineMedium.copy(fontFamily = FontFamily.Serif),
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )

          Text(
            text = AppStrings.getAppSubtitle(language),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )

          // Integrated Quick Search Bar
          OutlinedTextField(
            value = quickSearchText,
            onValueChange = { quickSearchText = it },
            modifier = Modifier
              .fillMaxWidth()
              .testTag("home_quick_search_input"),
            placeholder = { Text(AppStrings.searchPlaceholder(language)) },
            leadingIcon = {
              Icon(Icons.Default.Search, contentDescription = null, tint = ElegantGold)
            },
            trailingIcon = {
              if (quickSearchText.isNotEmpty()) {
                IconButton(onClick = { onNavigateToSearch(quickSearchText) }) {
                  Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = "Search", tint = ElegantGold)
                }
              }
            },
            singleLine = true,
            shape = RoundedCornerShape(12.dp)
          )
        }
      }
    }

    // Recent Searches Section
    if (searchHistory.isNotEmpty()) {
      item {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Text(
              text = AppStrings.recentSearches(language),
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
            TextButton(
              onClick = onNavigateToHistory,
              modifier = Modifier.testTag("home_view_history_btn")
            ) {
              Text(
                text = if (language == Language.ARABIC) "عرض الكل" else "View All",
                style = MaterialTheme.typography.labelSmall,
                color = ElegantGold
              )
            }
          }

          LazyRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            items(searchHistory) { item ->
              SuggestionChip(
                onClick = { onNavigateToSearch(item.query) },
                label = { Text(item.query, style = MaterialTheme.typography.labelSmall) },
                icon = {
                  Icon(Icons.Default.History, contentDescription = null, modifier = Modifier.size(14.dp), tint = ElegantGold)
                },
                modifier = Modifier.testTag("chip_search_${item.id}")
              )
            }
          }
        }
      }
    }

    // Canonical Library Statistics
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("home_library_stats_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f)),
        shape = RoundedCornerShape(14.dp)
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(14.dp)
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
              Icon(Icons.Default.Analytics, contentDescription = null, tint = ElegantGold)
              Text(
                text = AppStrings.libraryStatistics(language),
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
            }
            TextButton(onClick = onNavigateToLibrary) {
              Text(
                text = if (language == Language.ARABIC) "المكتبة" else "Explore",
                style = MaterialTheme.typography.labelSmall,
                color = ElegantGold
              )
            }
          }

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween
          ) {
            StatBlock(
              value = "${libraryStats.canonicalBooksCount}",
              label = if (language == Language.ARABIC) "كتب معتمدة" else "Canonical Books",
              modifier = Modifier.weight(1f)
            )
            StatBlock(
              value = "${libraryStats.totalVolumesCount}",
              label = if (language == Language.ARABIC) "مجلدات مفهرسة" else "Total Volumes",
              modifier = Modifier.weight(1f)
            )
            StatBlock(
              value = "${libraryStats.indexedPagesCount}",
              label = if (language == Language.ARABIC) "صفحات نصية" else "Indexed Pages",
              modifier = Modifier.weight(1f)
            )
            StatBlock(
              value = "${libraryStats.verifiedCitationsCount}",
              label = if (language == Language.ARABIC) "نقول موثقة" else "Citations",
              modifier = Modifier.weight(1f)
            )
          }
        }
      }
    }

    // Recently Researched Narrators
    item {
      Text(
        text = AppStrings.recentlyResearched(language),
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface
      )
    }

    if (narrators.isEmpty()) {
      item {
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("home_empty_narrators_card"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          shape = RoundedCornerShape(12.dp),
          border = CardDefaults.outlinedCardBorder()
        ) {
          Column(
            modifier = Modifier
              .fillMaxWidth()
              .padding(20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Text(
              text = if (language == Language.ARABIC) "لا توجد تراجم محمّلة حالياً من الخادم" else "No narrator records loaded from backend yet",
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = if (language == Language.ARABIC)
                "ابحث عن راوٍ بالاسم العربي أو الإنجليزي، أو تحقق من عنوان الخادم في الإعدادات."
              else
                "Enter a narrator query above or verify the FastAPI backend address in Settings.",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    items(narrators.take(4), key = { it.id }) { narrator ->
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .clickable {
            onNavigateToSearch(narrator.nameEnglish)
            onNarratorSelected(narrator.id)
          }
          .testTag("recent_narrator_${narrator.id}"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(12.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(16.dp),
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

    item {
      Spacer(modifier = Modifier.height(24.dp))
    }
  }
}

@Composable
fun StatBlock(
  value: String,
  label: String,
  modifier: Modifier = Modifier
) {
  Column(
    modifier = modifier,
    horizontalAlignment = Alignment.CenterHorizontally
  ) {
    Text(
      text = value,
      style = MaterialTheme.typography.titleLarge,
      fontWeight = FontWeight.Bold,
      color = ElegantGold
    )
    Text(
      text = label,
      style = MaterialTheme.typography.labelSmall,
      color = MaterialTheme.colorScheme.onSurfaceVariant,
      maxLines = 1
    )
  }
}
