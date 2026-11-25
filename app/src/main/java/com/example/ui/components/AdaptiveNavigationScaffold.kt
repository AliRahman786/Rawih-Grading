package com.example.ui.components

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.LibraryBooks
import androidx.compose.material.icons.automirrored.outlined.LibraryBooks
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.example.model.Language
import com.example.model.NavDestination
import com.example.ui.theme.ElegantGold
import com.example.util.AppStrings
import com.example.util.WindowDimensions

data class NavigationTabItem(
  val destination: NavDestination,
  val title: (Language) -> String,
  val selectedIcon: ImageVector,
  val unselectedIcon: ImageVector
)

// Primary Tabs shown on Phone Bottom Bar (5 items complies with M3 specifications)
val PhoneNavigationTabs = listOf(
  NavigationTabItem(
    destination = NavDestination.HOME,
    title = { AppStrings.navHome(it) },
    selectedIcon = Icons.Filled.Home,
    unselectedIcon = Icons.Outlined.Home
  ),
  NavigationTabItem(
    destination = NavDestination.SEARCH,
    title = { AppStrings.navSearch(it) },
    selectedIcon = Icons.Filled.PersonSearch,
    unselectedIcon = Icons.Outlined.PersonSearch
  ),
  NavigationTabItem(
    destination = NavDestination.AI_CHAT,
    title = { AppStrings.navAiChat(it) },
    selectedIcon = Icons.Filled.AutoAwesome,
    unselectedIcon = Icons.Outlined.AutoAwesome
  ),
  NavigationTabItem(
    destination = NavDestination.LIBRARY,
    title = { AppStrings.navLibrary(it) },
    selectedIcon = Icons.AutoMirrored.Filled.LibraryBooks,
    unselectedIcon = Icons.AutoMirrored.Outlined.LibraryBooks
  ),
  NavigationTabItem(
    destination = NavDestination.PROFILE,
    title = { AppStrings.navProfile(it) },
    selectedIcon = Icons.Filled.AccountCircle,
    unselectedIcon = Icons.Outlined.AccountCircle
  )
)

// Full set of destinations for Tablet NavigationRail
val TabletNavigationTabs = listOf(
  NavigationTabItem(
    destination = NavDestination.HOME,
    title = { AppStrings.navHome(it) },
    selectedIcon = Icons.Filled.Home,
    unselectedIcon = Icons.Outlined.Home
  ),
  NavigationTabItem(
    destination = NavDestination.SEARCH,
    title = { AppStrings.navSearch(it) },
    selectedIcon = Icons.Filled.PersonSearch,
    unselectedIcon = Icons.Outlined.PersonSearch
  ),
  NavigationTabItem(
    destination = NavDestination.AI_CHAT,
    title = { AppStrings.navAiChat(it) },
    selectedIcon = Icons.Filled.AutoAwesome,
    unselectedIcon = Icons.Outlined.AutoAwesome
  ),
  NavigationTabItem(
    destination = NavDestination.LIBRARY,
    title = { AppStrings.navLibrary(it) },
    selectedIcon = Icons.AutoMirrored.Filled.LibraryBooks,
    unselectedIcon = Icons.AutoMirrored.Outlined.LibraryBooks
  ),
  NavigationTabItem(
    destination = NavDestination.BOOKMARKS,
    title = { AppStrings.navBookmarks(it) },
    selectedIcon = Icons.Filled.Bookmark,
    unselectedIcon = Icons.Outlined.BookmarkBorder
  ),
  NavigationTabItem(
    destination = NavDestination.HISTORY,
    title = { AppStrings.navHistory(it) },
    selectedIcon = Icons.Filled.History,
    unselectedIcon = Icons.Outlined.History
  ),
  NavigationTabItem(
    destination = NavDestination.PROFILE,
    title = { AppStrings.navProfile(it) },
    selectedIcon = Icons.Filled.AccountCircle,
    unselectedIcon = Icons.Outlined.AccountCircle
  ),
  NavigationTabItem(
    destination = NavDestination.SETTINGS,
    title = { AppStrings.navSettings(it) },
    selectedIcon = Icons.Filled.Settings,
    unselectedIcon = Icons.Outlined.Settings
  )
)

@Composable
fun AdaptiveNavigationScaffold(
  currentTab: NavDestination,
  onTabSelected: (NavDestination) -> Unit,
  language: Language,
  windowDimensions: WindowDimensions,
  topBar: @Composable () -> Unit,
  content: @Composable (PaddingValues) -> Unit
) {
  if (windowDimensions.isTabletOrExpanded) {
    // Tablet & Large Screen Layout: Navigation Rail on the leading side
    Scaffold(
      topBar = topBar
    ) { innerPadding ->
      Row(
        modifier = Modifier
          .fillMaxSize()
          .padding(innerPadding)
      ) {
        NavigationRail(
          modifier = Modifier
            .fillMaxHeight()
            .testTag("tablet_navigation_rail"),
          containerColor = MaterialTheme.colorScheme.surface,
          contentColor = MaterialTheme.colorScheme.onSurface,
          header = {
            Spacer(modifier = Modifier.height(8.dp))
          }
        ) {
          TabletNavigationTabs.forEach { tab ->
            val selected = currentTab == tab.destination
            NavigationRailItem(
              selected = selected,
              onClick = { onTabSelected(tab.destination) },
              icon = {
                Icon(
                  imageVector = if (selected) tab.selectedIcon else tab.unselectedIcon,
                  contentDescription = tab.title(language)
                )
              },
              label = {
                Text(
                  text = tab.title(language),
                  style = MaterialTheme.typography.labelSmall
                )
              },
              colors = NavigationRailItemDefaults.colors(
                selectedIconColor = MaterialTheme.colorScheme.onPrimary,
                selectedTextColor = ElegantGold,
                indicatorColor = ElegantGold,
                unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant
              ),
              modifier = Modifier.testTag("nav_rail_${tab.destination.name.lowercase()}")
            )
          }
        }

        VerticalDivider(
          modifier = Modifier.fillMaxHeight(),
          thickness = 1.dp,
          color = MaterialTheme.colorScheme.outline.copy(alpha = 0.5f)
        )

        Box(
          modifier = Modifier
            .fillMaxSize()
            .weight(1f)
        ) {
          content(PaddingValues(0.dp))
        }
      }
    }
  } else {
    // Phone Layout: Standard Bottom Navigation Bar
    Scaffold(
      topBar = topBar,
      bottomBar = {
        NavigationBar(
          modifier = Modifier
            .windowInsetsPadding(WindowInsets.navigationBars)
            .testTag("phone_bottom_nav_bar"),
          containerColor = MaterialTheme.colorScheme.surface,
          contentColor = MaterialTheme.colorScheme.onSurface,
          tonalElevation = 8.dp
        ) {
          PhoneNavigationTabs.forEach { tab ->
            val selected = currentTab == tab.destination
            NavigationBarItem(
              selected = selected,
              onClick = { onTabSelected(tab.destination) },
              icon = {
                Icon(
                  imageVector = if (selected) tab.selectedIcon else tab.unselectedIcon,
                  contentDescription = tab.title(language)
                )
              },
              label = {
                Text(
                  text = tab.title(language),
                  style = MaterialTheme.typography.labelSmall
                )
              },
              colors = NavigationBarItemDefaults.colors(
                selectedIconColor = MaterialTheme.colorScheme.onPrimary,
                selectedTextColor = ElegantGold,
                indicatorColor = ElegantGold,
                unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant
              ),
              modifier = Modifier.testTag("nav_bottom_${tab.destination.name.lowercase()}")
            )
          }
        }
      }
    ) { innerPadding ->
      Box(
        modifier = Modifier
          .fillMaxSize()
          .padding(innerPadding)
      ) {
        content(PaddingValues(0.dp))
      }
    }
  }
}
