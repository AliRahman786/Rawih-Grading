package com.example

import com.example.service.GeminiService
import com.example.service.OfflineTargetLanguage
import com.example.service.OfflineTranslator
import com.example.ui.components.extractVerbatimGradingsLocal
import com.example.util.ArabicNormalizer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OfflineTranslatorAndGeminiServiceTest {

  @Test
  fun geminiServiceTargetsGemini35FlashAndFlashLite() {
    assertEquals("gemini-3.5-flash", GeminiService.DEFAULT_MODEL)
    assertEquals("gemini-3.5-flash-lite", GeminiService.FLASH_LITE_MODEL)
    assertEquals(
      listOf("gemini-3.5-flash", "gemini-3.5-flash-lite"),
      GeminiService.SUPPORTED_MODELS
    )
    assertEquals("gemini-3.5-flash", GeminiService.resolveModel(null))
    assertEquals("gemini-3.5-flash", GeminiService.resolveModel(""))
    assertEquals("gemini-3.5-flash", GeminiService.resolveModel("gemini-3.5-flash"))
    assertEquals("gemini-3.5-flash-lite", GeminiService.resolveModel("gemini-3.5-flash-lite"))
  }

  @Test(expected = IllegalArgumentException::class)
  fun geminiServiceRejectsLegacyModels() {
    GeminiService.resolveModel("gemini-2.5-flash")
  }

  @Test
  fun geminiServiceBuildsCleanGenerateContentUrlWithoutApiKey() {
    val url = GeminiService.buildGenerateContentUrl()
    assertEquals(
      "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",
      url
    )
    assertFalse(url.contains("key="))

    val liteUrl = GeminiService.buildGenerateContentUrl("gemini-3.5-flash-lite")
    assertEquals(
      "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
      liteUrl
    )
  }

  @Test
  fun geminiServiceMasksApiKeySafely() {
    val masked = GeminiService.maskApiKey("AIzaSyTestSecretKey1234567890")
    assertEquals("AIzaSy...7890", masked)
    assertFalse(masked.contains("SecretKey"))
  }

  @Test
  fun arabicNormalizerMatchesBackendParityIncludingIbnToBin() {
    assertEquals("عمر بن الخطاب", ArabicNormalizer.normalize("عُمَرُ بْنُ الْخَطَّابِ"))
    assertEquals("عمر بن الخطاب", ArabicNormalizer.normalize("عمر ابن الخطاب"))
    assertEquals("مالك بن انس", ArabicNormalizer.normalize("مَالِكُ ابْنُ أَنَسٍ"))
  }

  @Test
  fun verbatimGradingExtractorHandlesNegationsWithoutHallucination() {
    val negatedTadil = "قال أبو حاتم: هو لَيْسَ بِمَتْرُوكٍ، وَلَا بَأْسَ بِهِ."
    val tadilMatches = extractVerbatimGradingsLocal(negatedTadil)
    assertTrue(tadilMatches.any { it.canonicalTerm == "ليس بمتروك" && it.category == "tadil" })
    assertTrue(tadilMatches.any { it.canonicalTerm == "لا بأس به" && it.category == "tadil" })
    assertFalse(tadilMatches.any { it.canonicalTerm == "متروك" })
    tadilMatches.forEach { m ->
      assertEquals(m.keywordVerbatim, negatedTadil.substring(m.startIndex, m.endIndex))
    }

    val negatedJarh = "قال يحيى: فُلَانٌ لَيْسَ بِثِقَةٍ وَغَيْرُ ثِقَةٍ."
    val jarhMatches = extractVerbatimGradingsLocal(negatedJarh)
    assertTrue(jarhMatches.any { it.canonicalTerm == "ليس بثقة" && it.category == "jarh" })
    assertTrue(jarhMatches.any { it.canonicalTerm == "غير ثقة" && it.category == "jarh" })
    assertFalse(jarhMatches.any { it.canonicalTerm == "ثقة" })

    val plainText = "سكن البصرة وتوفي سنة مائتين."
    assertTrue(extractVerbatimGradingsLocal(plainText).isEmpty())
  }

  @Test
  fun offlineTargetLanguageDirectionsAreCorrect() {
    assertFalse(OfflineTargetLanguage.ENGLISH.isRtl)
    assertTrue(OfflineTargetLanguage.URDU.isRtl)
    assertEquals("en", OfflineTargetLanguage.ENGLISH.mlKitCode)
    assertEquals("ur", OfflineTargetLanguage.URDU.mlKitCode)
  }

  @Test
  fun offlineTranslatorSplitsLongArabicBiographyDeterministically() {
    val shortQuote = "إبراهيم بن شماس أبو إسحاق السمرقندي، ثقة ثبت."
    assertEquals(listOf(shortQuote), OfflineTranslator.splitArabicIntoChunks(shortQuote, 200))

    val longBiography = buildString {
      repeat(12) { idx ->
        append("قال البخاري في التاريخ الكبير رقم $idx: حدثنا إبراهيم بن شماس أبو إسحاق السمرقندي عن ابن المبارك وهو ثقة حافظ متقن. ")
      }
    }
    val chunks = OfflineTranslator.splitArabicIntoChunks(longBiography, maxChunkChars = 240)
    assertTrue("Expected multiple chunks for long classical biography", chunks.size > 2)
    assertTrue("Every chunk must respect limit", chunks.all { it.length <= 240 })
    assertTrue("Chunks must preserve full narrator name", chunks.first().contains("إبراهيم بن شماس"))
  }
}
