package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.R
import com.example.model.*
import com.example.ui.components.GradeBadge
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
import com.example.util.WindowDimensions

private val HomeLogoParchment = Color(0xFFFEF8EE)

@Composable
fun HomeScreen(
  narrators: List<Narrator>,
  searchHistory: List<SearchHistoryItem>,
  libraryStats: LibraryStats,
  language: Language,
  windowDimensions: WindowDimensions,
  onNavigateToSearch: (String) -> Unit,
  onNavigateToAiChat: () -> Unit = {},
  onNavigateToLibrary: () -> Unit,
  onNavigateToHistory: () -> Unit,
  onNarratorSelected: (String) -> Unit
) {
  var quickSearchText by remember { mutableStateOf("") }

  Box(
    modifier = Modifier.fillMaxSize(),
    contentAlignment = Alignment.TopCenter
  ) {
    LazyColumn(
      modifier = Modifier
        .fillMaxSize()
        .widthIn(max = 820.dp)
        .padding(horizontal = if (windowDimensions.isTabletOrExpanded) 28.dp else 14.dp),
      verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
      item {
        Spacer(modifier = Modifier.height(6.dp))
        // RawihGrading Custom Calligraphic Logo & Quick Search Hero
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("home_hero_card"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          shape = RoundedCornerShape(18.dp),
          border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.4f))
        ) {
          Column(
            modifier = Modifier
              .fillMaxWidth()
              .padding(horizontal = 16.dp, vertical = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            // User's Custom Calligraphic Logo Banner
            Surface(
              shape = RoundedCornerShape(14.dp),
              color = HomeLogoParchment,
              border = BorderStroke(1.2.dp, ElegantGold.copy(alpha = 0.7f)),
              shadowElevation = 2.dp,
              modifier = Modifier
                .fillMaxWidth(if (windowDimensions.isTabletOrExpanded) 0.56f else 0.88f)
                .height(if (windowDimensions.isTabletOrExpanded) 132.dp else 108.dp)
                .testTag("home_brand_logo_card")
            ) {
              Image(
                painter = painterResource(id = R.drawable.rawih_brand_logo),
                contentDescription = AppStrings.getAppName(language),
                contentScale = ContentScale.Fit,
                modifier = Modifier
                  .fillMaxSize()
                  .padding(horizontal = 12.dp, vertical = 6.dp)
              )
            }

            Text(
              text = AppStrings.getAppSubtitle(language),
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              textAlign = TextAlign.Center
            )

            // Integrated Compact Quick Search Bar
            OutlinedTextField(
              value = quickSearchText,
              onValueChange = { quickSearchText = it },
              modifier = Modifier
                .fillMaxWidth()
                .testTag("home_quick_search_input"),
              placeholder = {
                Text(
                  text = AppStrings.searchPlaceholder(language),
                  maxLines = 1,
                  overflow = TextOverflow.Ellipsis,
                  style = MaterialTheme.typography.bodySmall
                )
              },
              leadingIcon = {
                Icon(Icons.Default.Search, contentDescription = null, tint = ElegantGold)
              },
              trailingIcon = {
                if (quickSearchText.isNotEmpty()) {
                  IconButton(
                    onClick = { onNavigateToSearch(quickSearchText) },
                    modifier = Modifier.testTag("home_quick_search_submit")
                  ) {
                    Icon(
                      Icons.AutoMirrored.Filled.ArrowForward,
                      contentDescription = "Search",
                      tint = ElegantGold
                    )
                  }
                }
              },
              keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
              keyboardActions = KeyboardActions(
                onSearch = {
                  if (quickSearchText.isNotBlank()) onNavigateToSearch(quickSearchText)
                }
              ),
              singleLine = true,
              shape = RoundedCornerShape(12.dp)
            )
          }
        }
      }

      // Gemini Scholar Chatbot & Voice Assistant Launch Card
      item {
        Card(
          onClick = onNavigateToAiChat,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("home_gemini_chat_card"),
          shape = RoundedCornerShape(16.dp),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          border = BorderStroke(1.2.dp, VerifiedEmerald.copy(alpha = 0.5f))
        ) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .background(
                Brush.horizontalGradient(
                  colors = listOf(
                    VerifiedEmerald.copy(alpha = 0.14f),
                    ElegantGold.copy(alpha = 0.10f)
                  )
                )
              )
              .padding(horizontal = 14.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
          ) {
            Box(
              modifier = Modifier
                .size(46.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(VerifiedEmerald.copy(alpha = 0.18f))
                .border(1.dp, VerifiedEmerald.copy(alpha = 0.55f), RoundedCornerShape(12.dp)),
              contentAlignment = Alignment.Center
            ) {
              Icon(
                imageVector = Icons.Default.AutoAwesome,
                contentDescription = "Gemini AI Scholar Chat",
                tint = VerifiedEmerald,
                modifier = Modifier.size(24.dp)
              )
            }
            Column(
              modifier = Modifier.weight(1f),
              verticalArrangement = Arrangement.spacedBy(3.dp)
            ) {
              Text(
                text = if (language == Language.ARABIC)
                  "محادثة Gemini العلمية والصوتية"
                else
                  "Gemini Scholar Chat & Voice",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
              Text(
                text = if (language == Language.ARABIC)
                  "اسأل عن علم الرجال، مصطلحات الجرح والتعديل، أو تحدث صوتياً مباشرة."
                else
                  "Ask Ilm al-Rijal & Jarh wa Ta'dil questions or start a hands-free voice session.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
              )
            }
            Icon(
              imageVector = Icons.AutoMirrored.Filled.ArrowForward,
              contentDescription = "Open Gemini Chat",
              tint = ElegantGold
            )
          }
        }
      }

      // Recent Searches Section
      if (searchHistory.isNotEmpty()) {
        item {
          Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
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
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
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
                Icon(Icons.Default.Analytics, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(20.dp))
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
                label = if (language == Language.ARABIC) "كتب" else "Books",
                modifier = Modifier.weight(1f)
              )
              StatBlock(
                value = "${libraryStats.totalVolumesCount}",
                label = if (language == Language.ARABIC) "مجلدات" else "Volumes",
                modifier = Modifier.weight(1f)
              )
              StatBlock(
                value = "${libraryStats.indexedPagesCount}",
                label = if (language == Language.ARABIC) "صفحات" else "Pages",
                modifier = Modifier.weight(1f)
              )
              StatBlock(
                value = "${libraryStats.verifiedCitationsCount}",
                label = if (language == Language.ARABIC) "نقول" else "Citations",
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
                .padding(16.dp),
              horizontalAlignment = Alignment.CenterHorizontally,
              verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
              Text(
                text = if (language == Language.ARABIC) "ابدأ البحث عن أي راوٍ من الأعلى" else "Search any narrator above to explore EPUB citations",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = ElegantGold,
                textAlign = TextAlign.Center
              )
              Text(
                text = if (language == Language.ARABIC)
                  "ستحصل على رقم الصفحة المطبوعة وصفحة EPUB والنص المظلل مباشرة."
                else
                  "Each result returns Printed & EPUB page numbers with exact highlighted source text.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center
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

      // Developer Attribution Footer Badge on Home Page
      item {
        Surface(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("home_developer_credit"),
          shape = RoundedCornerShape(12.dp),
          color = ElegantGold.copy(alpha = 0.10f),
          border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.35f))
        ) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .padding(horizontal = 14.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Icon(
              imageVector = Icons.Default.Verified,
              contentDescription = null,
              tint = ElegantGold,
              modifier = Modifier.size(16.dp)
            )
            Spacer(modifier = Modifier.width(8.dp))
            Text(
              text = "Developed By Ali Rahman",
              style = MaterialTheme.typography.labelLarge.copy(
                fontFamily = FontFamily.Serif,
                letterSpacing = 0.4.sp
              ),
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }
        }
      }

      item {
        Spacer(modifier = Modifier.height(16.dp))
      }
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
      maxLines = 1,
      overflow = TextOverflow.Ellipsis
    )
  }
}
