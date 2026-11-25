package com.example

import com.example.data.firebase.UserSyncRepository
import com.example.model.CitationResult
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.ExtractedGrading
import com.example.model.Language
import com.example.model.Narrator
import com.example.model.RelatedHadithEntry
import com.example.ui.components.GradingBadgeSeverity
import com.example.ui.components.computeJarhWaTadilStatusSummary
import com.example.ui.components.deriveRelatedHadithEntries
import com.example.ui.components.formatEvaluationForCopy
import com.example.ui.components.formatHadithEntryForCopy
import com.example.ui.components.formatNarratorProfileForCopy
import com.example.ui.screens.formatCitationForCopy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NarratorProfileComponentTest {

  private fun sampleNarrator(
    evaluations: List<Evaluation> = listOf(
      Evaluation(
        id = "ev1",
        scholarNameArabic = "يحيى بن معين",
        scholarNameEnglish = "Yahya ibn Ma'in",
        type = EvaluationType.PRAISE,
        statementArabic = "ثقة ثبت حجة",
        statementEnglish = "Thiqah Thabt Hujjah",
        statementRomanUrdu = "Thiqah thabt hujjah",
        bookTitleArabic = "تاريخ ابن معين",
        bookTitleEnglish = "Tarikh Ibn Ma'in",
        volume = 1,
        page = 120
      ),
      Evaluation(
        id = "ev2",
        scholarNameArabic = "أبو حاتم الرازي",
        scholarNameEnglish = "Abu Hatim al-Razi",
        type = EvaluationType.NEUTRAL,
        statementArabic = "يكتب حديثه",
        statementEnglish = "His hadith is recorded",
        statementRomanUrdu = "Unki hadith likhi jati hai",
        bookTitleArabic = "الجرح والتعديل",
        bookTitleEnglish = "Al-Jarh wa al-Ta'dil",
        volume = 8,
        page = 205
      )
    ),
    relatedHadithEntries: List<RelatedHadithEntry> = emptyList()
  ): Narrator {
    return Narrator(
      id = "narrator_malik",
      nameArabic = "مالك بن أنس",
      nameEnglish = "Malik ibn Anas",
      canonicalName = "Imam Malik ibn Anas",
      kunya = "أبو عبد الله",
      nasab = "الأصبحي الحميري المدني",
      alternativeNames = listOf("إمام دار الهجرة"),
      verifiedTeachers = listOf("نافع مولى ابن عمر", "ابن شهاب الزهري"),
      verifiedStudents = listOf("عبد الله بن المبارك", "الشافعي"),
      generation = "Tabi' al-Tabi'in",
      generationArabic = "أتباع التابعين",
      overallGradeArabic = "ثقة ثبت حجة",
      overallGradeEnglish = "Thiqah Thabt Hujjah",
      overallGradeRomanUrdu = "Thiqah Thabt Hujjah",
      deathYearHijri = 179,
      biographyEnglish = "Imam of Madinah and compiler of al-Muwatta.",
      biographyArabic = "مالك بن أنس إمام دار الهجرة ثقة ثبت حجة.",
      biographyRomanUrdu = "Madinah ke Imam aur Muwatta ke musannif.",
      evaluations = evaluations,
      relatedHadithEntries = relatedHadithEntries
    )
  }

  @Test
  fun testComputeJarhWaTadilStatusSummary_ratiosAndSeverity() {
    val narrator = sampleNarrator()
    val summary = computeJarhWaTadilStatusSummary(narrator)

    assertEquals(2, summary.totalCount)
    assertEquals(1, summary.praiseCount)
    assertEquals(0, summary.criticismCount)
    assertEquals(1, summary.neutralCount)
    assertEquals(0.5f, summary.praiseRatio, 0.001f)
    assertEquals(0.5f, summary.neutralRatio, 0.001f)
    assertEquals(GradingBadgeSeverity.HIGH_TRUST, summary.dominantSeverity)
    assertTrue(summary.verbatimBadges.any { it.labelEnglish == "Thiqah Thabt Hujjah" })
  }

  @Test
  fun testDeriveRelatedHadithEntries_mergesExplicitAndMatchedCitationsWithoutDuplicates() {
    val explicit = RelatedHadithEntry(
      id = "hadith_bukhari_1",
      collectionArabic = "صحيح البخاري",
      collectionEnglish = "Sahih al-Bukhari",
      hadithNumber = "1",
      bookChapter = "بدء الوحي",
      chainRole = "Narrator in Isnad",
      matnArabic = "حدثنا الحميدي قال حدثنا سفيان عن مالك بن أنس...",
      volume = "1",
      page = "6",
      sourceCitationId = 101L
    )
    val narrator = sampleNarrator(relatedHadithEntries = listOf(explicit))

    val citations = listOf(
      // Duplicate of explicit citation id -> must be deduplicated
      CitationResult(
        id = 101L,
        bookTitle = "صحيح البخاري",
        volume = "1",
        page = "6",
        entryNo = "1",
        headingDisplay = "مالك بن أنس",
        bodyDisplay = "حدثنا الحميدي قال حدثنا سفيان عن مالك بن أنس..."
      ),
      // New matched citation -> must be included
      CitationResult(
        id = 202L,
        bookTitle = "التاريخ الكبير",
        volume = "7",
        page = "310",
        entryNo = "4512",
        headingDisplay = "4512 - مالك بن أنس",
        bodyDisplay = "مالك بن أنس أبو عبد الله المدني ثقة ثبت حجة روى عن نافع.",
        extractedGradings = listOf(
          ExtractedGrading("ثقة ثبت حجة", "ثقة ثبت حجة", "tadil", 29, 40)
        )
      ),
      // Unrelated narrator citation -> must NOT be attached
      CitationResult(
        id = 303L,
        bookTitle = "التاريخ الكبير",
        volume = "3",
        page = "12",
        entryNo = "99",
        headingDisplay = "99 - زيد بن ثابت",
        bodyDisplay = "زيد بن ثابت الأنصاري صحابي جليل."
      )
    )

    val derived = deriveRelatedHadithEntries(narrator, citations)
    assertEquals(2, derived.size)
    assertEquals("hadith_bukhari_1", derived[0].id)
    assertEquals("citation_202", derived[1].id)
    assertEquals("ثقة ثبت حجة", derived[1].gradeLabel)
  }

  @Test
  fun testDeriveRelatedHadithEntries_strictWordBoundaryRejectsPartialFalseMatchesAndMissingProvenance() {
    val aliNarrator = sampleNarrator().copy(
      id = "narrator_ali",
      nameArabic = "علي",
      nameEnglish = "Ali",
      canonicalName = "Ali",
      alternativeNames = emptyList()
    )

    val citations = listOf(
      // Substring false-positive: "عليه" and "يعلى" MUST NOT match "علي"
      CitationResult(
        id = 10L,
        bookTitle = "التاريخ الكبير",
        volume = "2",
        page = "44",
        headingDisplay = "يعلى بن عبيد",
        bodyDisplay = "أثنى عليه أحمد بن حنبل وقال ثقة."
      ),
      // Missing provenance (blank page) MUST be rejected
      CitationResult(
        id = 11L,
        bookTitle = "التاريخ الكبير",
        volume = "2",
        page = "",
        headingDisplay = "علي",
        bodyDisplay = "روى عن علي حديثا."
      ),
      // Exact standalone word-boundary match with full provenance MUST be accepted
      CitationResult(
        id = 12L,
        bookTitle = "التاريخ الكبير",
        volume = "6",
        page = "260",
        entryNo = "2340",
        headingDisplay = "2340 - علي بن أبي طالب",
        bodyDisplay = "روى عنه جماعة من الصحابة.",
        matchScope = "primary_biography",
        matchScore = 10.0
      )
    )

    val derived = deriveRelatedHadithEntries(aliNarrator, citations)
    assertEquals(1, derived.size)
    assertEquals("citation_12", derived[0].id)
  }

  @Test
  fun testDeriveRelatedHadithEntries_handlesKunyahInflectionAndPrioritizesPrimaryBiography() {
    val abuHurayrah = sampleNarrator().copy(
      id = "narrator_abu_hurayrah",
      nameArabic = "أبو هريرة",
      nameEnglish = "Abu Hurayrah",
      canonicalName = "Abu Hurayrah",
      alternativeNames = emptyList()
    )

    val citations = listOf(
      CitationResult(
        id = 50L,
        bookTitle = "تهذيب الكمال",
        volume = "10",
        page = "88",
        headingDisplay = "سعيد بن المسيب",
        bodyDisplay = "روى عن أبي هريرة فأكثر.",
        matchScope = "scholarly_mention",
        matchScore = 2.0
      ),
      CitationResult(
        id = 51L,
        bookTitle = "تهذيب الكمال",
        volume = "34",
        page = "366",
        entryNo = "7698",
        headingDisplay = "7698 - أبو هريرة الدوسي",
        bodyDisplay = "حافظ الصحابة رضي الله عنه.",
        matchScope = "primary_biography",
        matchScore = 10.0
      )
    )

    val derived = deriveRelatedHadithEntries(abuHurayrah, citations)
    assertEquals(2, derived.size)
    // Primary biography must sort ahead of scholarly mention
    assertEquals("citation_51", derived[0].id)
    assertEquals("citation_50", derived[1].id)
  }

  @Test
  fun testDeriveRelatedHadithEntries_zeroHallucinationWhenNoEntriesExist() {
    val narrator = sampleNarrator(relatedHadithEntries = emptyList())
    val derived = deriveRelatedHadithEntries(narrator, emptyList())
    assertTrue("No hadith entries may be fabricated when unattested", derived.isEmpty())
  }

  @Test
  fun testCopyFormattersIncludeExactBibliographicReferences() {
    val entry = RelatedHadithEntry(
      id = "hadith_1",
      collectionArabic = "صحيح البخاري",
      collectionEnglish = "Sahih al-Bukhari",
      hadithNumber = "1",
      bookChapter = "كتاب بدء الوحي",
      matnArabic = "إنما الأعمال بالنيات",
      gradeLabel = "ثقة ثبت حجة",
      volume = "1",
      page = "6"
    )
    val narrator = sampleNarrator(relatedHadithEntries = listOf(entry))

    val profileText = formatNarratorProfileForCopy(narrator, language = Language.ENGLISH)
    assertTrue(profileText.contains("مالك بن أنس"))
    assertTrue(profileText.contains("Tarikh Ibn Ma'in • Vol. 1 • p. 120"))
    assertTrue(profileText.contains("[Sahih al-Bukhari • Vol. 1 • p. 6 • #1]"))

    val entryText = formatHadithEntryForCopy(entry, Language.ARABIC)
    assertTrue(entryText.contains("[صحيح البخاري • Vol. 1 • p. 6 • #1]"))
    assertTrue(entryText.contains("إنما الأعمال بالنيات"))

    val evalText = formatEvaluationForCopy(narrator.evaluations.first(), Language.ENGLISH)
    assertTrue(evalText.contains("Yahya ibn Ma'in"))
    assertTrue(evalText.contains("ثقة ثبت حجة"))
    assertTrue(evalText.contains("[Tarikh Ibn Ma'in • Vol. 1 • p. 120]"))

    val citationText = formatCitationForCopy(
      CitationResult(
        id = 77L,
        bookTitle = "تهذيب الكمال",
        volume = "27",
        page = "91",
        entryNo = "5707",
        headingDisplay = "مالك بن أنس",
        bodyDisplay = "ثقة ثبت حجة"
      )
    )
    assertTrue(citationText.contains("[تهذيب الكمال • Vol. 27 • Printed p. 91 • EPUB p. 91 • #5707]"))
    assertTrue(citationText.contains("مالك بن أنس"))
  }

  @Test
  fun testSanitizeFavoriteDocIdProducesValidFirestoreSegment() {
    val sanitized = UserSyncRepository.sanitizeFavoriteDocId("book/narrator 4512")
    assertFalse(sanitized.contains("/"))
    assertFalse(sanitized.contains(" "))
    assertTrue(sanitized.length in 1..120)
    assertEquals("book_narrator_4512", sanitized)
  }
}
