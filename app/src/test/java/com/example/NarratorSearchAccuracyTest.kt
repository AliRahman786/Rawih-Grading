package com.example

import com.example.model.CitationResult
import com.example.ui.components.buildHighlightedArabicText
import com.example.ui.components.extractVerbatimGradingsLocal
import com.example.ui.screens.formatCitationForCopy
import com.example.util.NarratorSearchAccuracy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NarratorSearchAccuracyTest {

  @Test
  fun aliSearchRejectsPrepositionAlaAndRanksSubjectPrefixFirst() {
    val citations = listOf(
      // False positive: contains ONLY the Arabic preposition على
      CitationResult(
        id = 1L,
        bookTitle = "تقريب التهذيب",
        volume = "1",
        page = "42",
        headingDisplay = "مالك بن أنس",
        bodyDisplay = "إمام دار الهجرة، أجمع العلماء على إمامته وجلالته، ثقة ثبت."
      ),
      // Valid patronymic mention (son of Ali)
      CitationResult(
        id = 2L,
        bookTitle = "تقريب التهذيب",
        volume = "1",
        page = "112",
        headingDisplay = "الحسن بن علي بن أبي طالب",
        bodyDisplay = "سبط رسول الله صلى الله عليه وسلم، صحابي جليل."
      ),
      // Valid subject-prefix biography (Ali ibn al-Madini)
      CitationResult(
        id = 3L,
        bookTitle = "تقريب التهذيب",
        volume = "1",
        page = "403",
        printedPage = "403",
        epubPage = "418",
        headingDisplay = "علي بن عبد الله بن جعفر المديني",
        bodyDisplay = "علي بن المديني ثقة ثبت إمام أعلم أهل عصره بالحديث والعلل."
      ),
      // Valid Egyptian-print spelling (على بن ... followed by بن)
      CitationResult(
        id = 4L,
        bookTitle = "تهذيب الكمال",
        volume = "20",
        page = "380",
        headingDisplay = "على بن الحسين بن علي",
        bodyDisplay = "على بن الحسين زين العابدين ثقة ثبت عابد فقيه فاضل."
      )
    )

    val batch = NarratorSearchAccuracy.filterAndRankCitations(
      citations = citations,
      rawQuery = "ali",
      backendNormalizedQuery = "علي"
    )

    // Preposition-only entry (#1) MUST be filtered out completely
    assertEquals(3, batch.allCitations.size)
    assertFalse(batch.allCitations.any { it.id == 1L })

    // Subject-prefix Ali biographies (#3 and #4) MUST rank strictly above patronymic (#2)
    val ids = batch.primaryBiographies.map { it.id }
    assertTrue(ids.indexOf(3L) < ids.indexOf(2L))
    assertTrue(ids.indexOf(4L) < ids.indexOf(2L))

    // Dual page provenance preserved
    val madini = batch.allCitations.first { it.id == 3L }
    assertEquals("403", madini.printedPage)
    assertEquals("418", madini.epubPage)
    assertTrue(madini.matchedExcerpt.orEmpty().contains("علي"))
  }

  @Test
  fun resolveDualPagesExtractsInlinePrintedPageAndPreservesEpubPage() {
    val dual = NarratorSearchAccuracy.resolveDualPages(
      page = "215",
      bodyDisplay = "[ص: 198] علي بن المديني ثقة ثبت حجة."
    )
    assertEquals("198", dual.printedPage)
    assertEquals("215", dual.epubPage)
  }

  @Test
  fun resolveDualPagesNormalizesArabicIndicDigits() {
    val dual = NarratorSearchAccuracy.resolveDualPages(
      page = "٢٤٠",
      bodyDisplay = "(ص: ٢١٢) سفيان بن عيينة ثقة حافظ."
    )
    assertEquals("212", dual.printedPage)
    assertEquals("240", dual.epubPage)
  }

  @Test
  fun formatCitationForCopyIncludesBothPrintedAndEpubPages() {
    val citation = CitationResult(
      id = 99L,
      bookTitle = "تقريب التهذيب",
      volume = "1",
      page = "403",
      printedPage = "403",
      epubPage = "418",
      entryNo = "4749",
      headingDisplay = "علي بن المديني",
      bodyDisplay = "ثقة ثبت إمام."
    )
    val copied = formatCitationForCopy(citation)
    assertTrue(copied.contains("Printed p. 403"))
    assertTrue(copied.contains("EPUB p. 418"))
    assertTrue(copied.contains("#4749"))
    assertTrue(copied.contains("علي بن المديني"))
  }

  @Test
  fun buildHighlightedArabicTextHighlightsBothNarratorQueryAndGradings() {
    val text = "علي بن المديني ثقة ثبت، وأجمع العلماء على جلالته."
    val gradings = extractVerbatimGradingsLocal(text)
    val ranges = NarratorSearchAccuracy.findQueryHighlightRanges(text, "ali")

    // Must match ONLY `علي` (index 0..3), NOT the preposition `على` later in the sentence!
    assertEquals(1, ranges.size)
    assertEquals(0..3, ranges.first())

    val annotated = buildHighlightedArabicText(text, gradings, queryToHighlight = "ali")
    assertTrue(annotated.spanStyles.size >= 2)
  }
}
