package com.example.ui.components

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.model.Language
import com.example.model.NavDestination
import com.example.model.ThemeMode
import com.example.ui.theme.ElegantGold
import com.example.util.AppStrings

private val BrandParchmentBg = Color(0xFFFEF8EE)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AcademicTopBar(
  language: Language,
  themeMode: ThemeMode,
  currentTab: NavDestination = NavDestination.HOME,
  onLanguageChange: (Language) -> Unit,
  onThemeModeChange: (ThemeMode) -> Unit,
  onOpenBookmarks: (() -> Unit)? = null,
  modifier: Modifier = Modifier
) {
  var showLanguageMenu by remember { mutableStateOf(false) }
  var showThemeMenu by remember { mutableStateOf(false) }

  TopAppBar(
    modifier = modifier.testTag("academic_top_bar"),
    title = {
      Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(9.dp)
      ) {
        Box(
          modifier = Modifier
            .size(38.dp)
            .clip(RoundedCornerShape(9.dp))
            .background(BrandParchmentBg)
            .border(1.dp, ElegantGold.copy(alpha = 0.75f), RoundedCornerShape(9.dp))
            .padding(2.dp),
          contentAlignment = Alignment.Center
        ) {
          Image(
            painter = painterResource(id = R.drawable.rawih_brand_logo),
            contentDescription = AppStrings.getAppName(language),
            contentScale = ContentScale.Fit,
            modifier = Modifier
              .fillMaxSize()
              .testTag("top_bar_brand_logo")
          )
        }

        Column(modifier = Modifier.weight(1f, fill = false)) {
          Text(
            text = AppStrings.getAppName(language),
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
          )
          Text(
            text = AppStrings.getAppSubtitle(language),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
          )
        }
      }
    },
    actions = {
      // Quick Bookmarks shortcut (especially handy on mobile)
      if (onOpenBookmarks != null) {
        val isBookmarksActive = currentTab == NavDestination.BOOKMARKS
        IconButton(
          onClick = onOpenBookmarks,
          modifier = Modifier.testTag("top_bar_bookmarks_btn")
        ) {
          Icon(
            imageVector = if (isBookmarksActive) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
            contentDescription = AppStrings.navBookmarks(language),
            tint = if (isBookmarksActive) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }

      // Compact Language Selector Button
      Box {
        IconButton(
          onClick = { showLanguageMenu = true },
          modifier = Modifier.testTag("language_selector_btn")
        ) {
          Icon(
            Icons.Default.Translate,
            contentDescription = "Language: ${language.displayName}",
            tint = ElegantGold,
            modifier = Modifier.size(20.dp)
          )
        }

        DropdownMenu(
          expanded = showLanguageMenu,
          onDismissRequest = { showLanguageMenu = false }
        ) {
          Language.values().forEach { lang ->
            DropdownMenuItem(
              text = {
                Row(
                  modifier = Modifier.fillMaxWidth(),
                  horizontalArrangement = Arrangement.SpaceBetween,
                  verticalAlignment = Alignment.CenterVertically
                ) {
                  Text(lang.displayName, fontWeight = if (lang == language) FontWeight.Bold else FontWeight.Normal)
                  if (lang.isRtl) {
                    Text(" (RTL)", style = MaterialTheme.typography.bodySmall, color = ElegantGold)
                  }
                }
              },
              onClick = {
                onLanguageChange(lang)
                showLanguageMenu = false
              },
              trailingIcon = {
                if (lang == language) {
                  Icon(Icons.Default.Check, contentDescription = null, tint = ElegantGold)
                }
              }
            )
          }
        }
      }

      // Theme Mode Button
      Box {
        IconButton(
          onClick = { showThemeMenu = true },
          modifier = Modifier.testTag("theme_selector_btn")
        ) {
          Icon(
            imageVector = when (themeMode) {
              ThemeMode.DARK -> Icons.Default.DarkMode
              ThemeMode.LIGHT -> Icons.Default.LightMode
              ThemeMode.SYSTEM -> Icons.Default.BrightnessAuto
            },
            contentDescription = "Theme",
            tint = ElegantGold
          )
        }

        DropdownMenu(
          expanded = showThemeMenu,
          onDismissRequest = { showThemeMenu = false }
        ) {
          DropdownMenuItem(
            text = { Text("Deep Navy (Dark)") },
            onClick = {
              onThemeModeChange(ThemeMode.DARK)
              showThemeMenu = false
            },
            leadingIcon = { Icon(Icons.Default.DarkMode, contentDescription = null) },
            trailingIcon = { if (themeMode == ThemeMode.DARK) Icon(Icons.Default.Check, contentDescription = null, tint = ElegantGold) }
          )
          DropdownMenuItem(
            text = { Text("Academic (Light)") },
            onClick = {
              onThemeModeChange(ThemeMode.LIGHT)
              showThemeMenu = false
            },
            leadingIcon = { Icon(Icons.Default.LightMode, contentDescription = null) },
            trailingIcon = { if (themeMode == ThemeMode.LIGHT) Icon(Icons.Default.Check, contentDescription = null, tint = ElegantGold) }
          )
          DropdownMenuItem(
            text = { Text("System Default") },
            onClick = {
              onThemeModeChange(ThemeMode.SYSTEM)
              showThemeMenu = false
            },
            leadingIcon = { Icon(Icons.Default.BrightnessAuto, contentDescription = null) },
            trailingIcon = { if (themeMode == ThemeMode.SYSTEM) Icon(Icons.Default.Check, contentDescription = null, tint = ElegantGold) }
          )
        }
      }
    },
    colors = TopAppBarDefaults.topAppBarColors(
      containerColor = MaterialTheme.colorScheme.surface,
      titleContentColor = MaterialTheme.colorScheme.onSurface
    )
  )
}
