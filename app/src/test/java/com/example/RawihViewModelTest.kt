package com.example

import com.example.model.Language
import com.example.model.NavDestination
import com.example.model.ThemeMode
import com.example.viewmodel.MainViewModel
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

class RawihViewModelTest {

  private lateinit var viewModel: MainViewModel

  @Before
  fun setUp() {
    viewModel = MainViewModel()
  }

  @Test
  fun testInitialState_hasNarratorsAndBooksAndHomeTab() {
    val state = viewModel.uiState.value
    assertTrue("Narrators list should not be empty", state.allNarrators.isNotEmpty())
    assertTrue("Books list should not be empty", state.books.isNotEmpty())
    assertEquals(NavDestination.HOME, state.currentTab)
    assertEquals(ThemeMode.DARK, state.themeMode)
    assertTrue("Library stats should have verified books", state.libraryStats.canonicalBooksCount > 0)
  }

  @Test
  fun testLanguageSwitching_andRtlSupport() {
    // Switch to Arabic
    viewModel.setLanguage(Language.ARABIC)
    val arabicState = viewModel.uiState.value
    assertEquals(Language.ARABIC, arabicState.currentLanguage)
    assertTrue("Arabic must have RTL layout enabled", arabicState.currentLanguage.isRtl)

    // Switch to Roman Urdu
    viewModel.setLanguage(Language.ROMAN_URDU)
    val urduState = viewModel.uiState.value
    assertEquals(Language.ROMAN_URDU, urduState.currentLanguage)
    assertFalse("Roman Urdu is LTR", urduState.currentLanguage.isRtl)
  }

  @Test
  fun testSearchFiltering_andHistory() {
    // Search for "Malik"
    viewModel.submitSearch("Malik")
    val state = viewModel.uiState.value
    assertTrue("Should find Malik ibn Anas", state.filteredNarrators.any { it.nameEnglish.contains("Malik") })
    assertTrue("Search history should contain recent search", state.searchHistory.any { it.query == "Malik" })

    // Clear search
    viewModel.updateSearchQuery("")
    assertEquals(state.allNarrators.size, viewModel.uiState.value.filteredNarrators.size)
  }

  @Test
  fun testBookmarkToggle() {
    val initialBookmarks = viewModel.uiState.value.bookmarkedNarrators.size
    val firstNarratorId = viewModel.uiState.value.allNarrators.first().id
    val initialStatus = viewModel.uiState.value.allNarrators.first().isBookmarked

    viewModel.toggleBookmark(firstNarratorId)
    val updatedStatus = viewModel.uiState.value.allNarrators.first().isBookmarked
    assertNotEquals(initialStatus, updatedStatus)
  }

  @Test
  fun testThemeModeSwitching() {
    viewModel.setThemeMode(ThemeMode.LIGHT)
    assertEquals(ThemeMode.LIGHT, viewModel.uiState.value.themeMode)

    viewModel.setThemeMode(ThemeMode.DARK)
    assertEquals(ThemeMode.DARK, viewModel.uiState.value.themeMode)
  }
}
