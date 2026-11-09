package com.example.util

import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

enum class WindowWidthSizeClass {
  COMPACT,   // Standard Phones (< 600dp)
  MEDIUM,    // Foldables / Small Tablets (600dp - 839dp)
  EXPANDED   // Full Tablets / Large Foldables (>= 840dp)
}

data class WindowDimensions(
  val widthClass: WindowWidthSizeClass,
  val screenWidth: Dp,
  val isTabletOrExpanded: Boolean
)

@Composable
fun rememberWindowDimensions(): WindowDimensions {
  val configuration = LocalConfiguration.current
  val screenWidth = configuration.screenWidthDp.dp

  val widthClass = when {
    screenWidth < 600.dp -> WindowWidthSizeClass.COMPACT
    screenWidth < 840.dp -> WindowWidthSizeClass.MEDIUM
    else -> WindowWidthSizeClass.EXPANDED
  }

  return WindowDimensions(
    widthClass = widthClass,
    screenWidth = screenWidth,
    isTabletOrExpanded = widthClass != WindowWidthSizeClass.COMPACT
  )
}
