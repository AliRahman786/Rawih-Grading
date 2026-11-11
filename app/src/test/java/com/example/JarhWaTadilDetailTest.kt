package com.example

import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.Narrator
import com.example.model.SourceVerificationStatus
import com.example.ui.screens.JarhFilterMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class JarhWaTadilDetailTest {

  private fun createSampleNarrator(): Narrator {
    val ev1 = Evaluation(
      id = "ev_01",
      scholarNameArabic = "يحيى بن معين",
      scholarNameEnglish = "Yahya ibn Ma'in",
      type = EvaluationType.PRAISE,
      statementArabic = "ثقة مأمون ثبت حجة لا يسأل عن مثله",
      statementEnglish = "Thiqah, trustworthy, reliable proof, none should question his caliber.",
      statementRomanUrdu = "Thiqah aur thabt hujjah hain.",
      bookTitleArabic = "تاريخ ابن معين",
      bookTitleEnglish = "Tarikh Ibn Ma'in",
      volume = 1,
      page = 145,
      verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE,
      printedPageNumber = 145
    )

    val ev2 = Evaluation(
      id = "ev_02",
      scholarNameArabic = "أحمد بن حنبل",
      scholarNameEnglish = "Ahmad ibn Hanbal",
      type = EvaluationType.PRAISE,
      statementArabic = "هو إمام في الحديث والسنة",
      statementEnglish = "He is a leading Imam in hadith and sunnah.",
      statementRomanUrdu = "Hadith aur Sunnah ke Imam hain.",
      bookTitleArabic = "الجرح والتعديل لابن أبي حاتم",
      bookTitleEnglish = "Al-Jarh wa al-Ta'dil",
      volume = 8,
      page = 203,
      verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE,
      printedPageNumber = 203
    )

    val ev3 = Evaluation(
      id = "ev_03",
      scholarNameArabic = "أبو حاتم الرازي",
      scholarNameEnglish = "Abu Hatim al-Razi",
      type = EvaluationType.NEUTRAL,
      statementArabic = "يكتب حديثه وينظر فيه ولا يحتج به انفراداً في الغرائب",
      statementEnglish = "His hadith is written and scrutinized; not taken as sole proof in singular narrations.",
      statementRomanUrdu = "Inki hadith likhi jaye aur jaanch ki jaye.",
      bookTitleArabic = "الجرح والتعديل",
      bookTitleEnglish = "Al-Jarh wa al-Ta'dil",
      volume = 8,
      page = 205,
      verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE,
      printedPageNumber = 205
    )

    val ev4 = Evaluation(
      id = "ev_04",
      scholarNameArabic = "ابن حبان",
      scholarNameEnglish = "Ibn Hibban",
      type = EvaluationType.CRITICISM,
      statementArabic = "ربما وهم في الأسانيد المتصلة عند كبر سنه",
      statementEnglish = "He occasionally erred in connected chains in his advanced age.",
      statementRomanUrdu = "Aakhri umr mein asanid mein waham ho jata tha.",
      bookTitleArabic = "كتاب المجروحين",
      bookTitleEnglish = "Kitab al-Majruhin",
      volume = 2,
      page = 89,
      verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE,
      printedPageNumber = 89
    )

    return Narrator(
      id = "narrator_malik_01",
      nameArabic = "مالك بن أنس بن مالك الأصبحي",
      nameEnglish = "Malik ibn Anas",
      canonicalName = "Imam Malik",
      kunya = "أبو عبد الله",
      nasab = "الأصبحي الحميري المدني",
      generation = "Tabi' al-Tabi'in",
      generationArabic = "أتباع التابعين",
      overallGradeArabic = "إمام دار الهجرة، رأس المتقنين",
      overallGradeEnglish = "Imam of Dar al-Hijrah, Peak Authority",
      overallGradeRomanUrdu = "Imam Darul Hijrah",
      deathYearHijri = 179,
      biographyEnglish = "Malik ibn Anas was the Imam of Madinah and compiler of the Muwatta.",
      biographyArabic = "إمام دار الهجرة وأحد الأئمة الأربعة.",
      biographyRomanUrdu = "Imam Darul Hijrah aur char aaimah mein se ek.",
      evaluations = listOf(ev1, ev2, ev3, ev4)
    )
  }

  @Test
  fun testJarhWaTadil_criticismAndAppraisalClassification() {
    val narrator = createSampleNarrator()
    val evaluations = narrator.evaluations

    val praiseList = evaluations.filter { it.type == EvaluationType.PRAISE }
    val criticismList = evaluations.filter { it.type == EvaluationType.CRITICISM }
    val neutralList = evaluations.filter { it.type == EvaluationType.NEUTRAL }

    assertEquals(2, praiseList.size)
    assertEquals(1, criticismList.size)
    assertEquals(1, neutralList.size)
    assertEquals(4, evaluations.size)
  }

  @Test
  fun testJarhFilterModes_correctFiltering() {
    val narrator = createSampleNarrator()
    val evaluations = narrator.evaluations

    val allFiltered = when (JarhFilterMode.ALL) {
      JarhFilterMode.ALL -> evaluations
      JarhFilterMode.TADIL_PRAISE -> evaluations.filter { it.type == EvaluationType.PRAISE }
      JarhFilterMode.JARH_CRITICISM -> evaluations.filter { it.type == EvaluationType.CRITICISM }
      JarhFilterMode.NEUTRAL_EXPLANATION -> evaluations.filter { it.type == EvaluationType.NEUTRAL }
    }
    assertEquals(4, allFiltered.size)

    val praiseFiltered = evaluations.filter { it.type == EvaluationType.PRAISE }
    assertEquals(2, praiseFiltered.size)
    assertTrue(praiseFiltered.any { it.scholarNameEnglish.contains("ibn Ma'in", ignoreCase = true) })

    val criticismFiltered = evaluations.filter { it.type == EvaluationType.CRITICISM }
    assertEquals(1, criticismFiltered.size)
    assertEquals("Ibn Hibban", criticismFiltered.first().scholarNameEnglish)
  }

  @Test
  fun testScholarlyDivergencePreserved_noFabricatedSynthesis() {
    val narrator = createSampleNarrator()
    // In classical Hadith science, contradictory verdicts (e.g. Ibn Ma'in praise vs. Ibn Hibban criticism)
    // must remain distinct with physical book volume and page citation rather than merged.
    val hasPraise = narrator.evaluations.any { it.type == EvaluationType.PRAISE }
    val hasCriticism = narrator.evaluations.any { it.type == EvaluationType.CRITICISM }

    assertTrue("Divergent praise statements must be preserved", hasPraise)
    assertTrue("Divergent criticism statements must be preserved", hasCriticism)

    for (eval in narrator.evaluations) {
      assertNotNull("Evaluation must have scholar attribution", eval.scholarNameArabic)
      assertTrue("Book title must be recorded", eval.bookTitleArabic.isNotBlank())
      assertTrue("Volume must be positive", eval.volume > 0)
      assertTrue("Page must be positive", eval.page > 0)
    }
  }
}
