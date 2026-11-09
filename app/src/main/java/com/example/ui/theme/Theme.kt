package com.example.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import com.example.model.ThemeMode

private val DarkColorScheme = darkColorScheme(
  primary = ElegantGoldLight,
  onPrimary = DeepNavyDark,
  primaryContainer = GoldContainerDark,
  onPrimaryContainer = ElegantGoldLight,
  secondary = ElegantGold,
  onSecondary = DeepNavyDark,
  secondaryContainer = DeepNavyContainer,
  onSecondaryContainer = ElegantGoldLight,
  tertiary = VerifiedEmerald,
  onTertiary = Color.White,
  tertiaryContainer = VerifiedEmeraldContainer,
  onTertiaryContainer = Color(0xFFA7F3D0),
  background = DeepNavyDark,
  onBackground = Color(0xFFF1F5F9),
  surface = DeepNavySurface,
  onSurface = Color(0xFFF8FAFC),
  surfaceVariant = DeepNavyContainer,
  onSurfaceVariant = Color(0xFFCBD5E1),
  outline = DeepNavyBorder,
  error = CriticismCrimson,
  errorContainer = CriticismCrimsonContainer,
  onError = Color.White
)

private val LightColorScheme = lightColorScheme(
  primary = LightNavyText,
  onPrimary = Color.White,
  primaryContainer = DeepNavyContainer,
  onPrimaryContainer = Color.White,
  secondary = ElegantGoldDark,
  onSecondary = Color.White,
  secondaryContainer = GoldContainerLight,
  onSecondaryContainer = ElegantGoldDark,
  tertiary = VerifiedEmerald,
  onTertiary = Color.White,
  tertiaryContainer = Color(0xFFD1FAE5),
  onTertiaryContainer = Color(0xFF065F46),
  background = LightBackground,
  onBackground = LightNavyText,
  surface = LightSurface,
  onSurface = LightNavyText,
  surfaceVariant = LightSurfaceVariant,
  onSurfaceVariant = Color(0xFF334155),
  outline = LightBorder,
  error = CriticismCrimson,
  errorContainer = Color(0xFFFEE2E2),
  onError = Color.White
)

@Composable
fun RawihGradingTheme(
  themeMode: ThemeMode = ThemeMode.SYSTEM,
  content: @Composable () -> Unit
) {
  val isDark = when (themeMode) {
    ThemeMode.SYSTEM -> isSystemInDarkTheme()
    ThemeMode.DARK -> true
    ThemeMode.LIGHT -> false
  }

  val colorScheme = if (isDark) DarkColorScheme else LightColorScheme

  MaterialTheme(
    colorScheme = colorScheme,
    typography = Typography,
    content = content
  )
}
