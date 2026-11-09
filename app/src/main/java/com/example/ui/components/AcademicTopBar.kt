package com.example.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.Language
import com.example.model.ThemeMode
import com.example.ui.theme.ElegantGold
import com.example.util.AppStrings

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AcademicTopBar(
  language: Language,
  themeMode: ThemeMode,
  onLanguageChange: (Language) -> Unit,
  onThemeModeChange: (ThemeMode) -> Unit,
  modifier: Modifier = Modifier
) {
  var showLanguageMenu by remember { mutableStateOf(false) }
  var showThemeMenu by remember { mutableStateOf(false) }

  TopAppBar(
    modifier = modifier.testTag("academic_top_bar"),
    title = {
      Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)
      ) {
        Box(
          modifier = Modifier
            .size(36.dp)
            .clip(RoundedCornerShape(8.dp))
            .background(ElegantGold.copy(alpha = 0.2f))
            .border(1.dp, ElegantGold, RoundedCornerShape(8.dp)),
          contentAlignment = Alignment.Center
        ) {
          Text(
            text = "ر",
            fontFamily = FontFamily.Serif,
            fontWeight = FontWeight.Bold,
            color = ElegantGold,
            fontSize = 20.sp
          )
        }

        Column {
          Text(
            text = AppStrings.getAppName(language),
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
          Text(
            text = AppStrings.getAppSubtitle(language),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1
          )
        }
      }
    },
    actions = {
      // Language Selector Button
      Box {
        TextButton(
          onClick = { showLanguageMenu = true },
          modifier = Modifier.testTag("language_selector_btn")
        ) {
          Icon(
            Icons.Default.Translate,
            contentDescription = "Language",
            tint = ElegantGold,
            modifier = Modifier.size(18.dp)
          )
          Spacer(modifier = Modifier.width(4.dp))
          Text(
            text = language.displayName,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface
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
