package com.example

import com.example.service.GeminiService
import com.example.service.OfflineTargetLanguage
import com.example.service.OfflineTranslator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OfflineTranslatorAndGeminiServiceTest {

  @Test
  fun geminiServiceTargetsGemini35FlashExclusively() {
    assertEquals("gemini-3.5-flash", GeminiService.DEFAULT_MODEL)
    assertEquals(listOf("gemini-3.5-flash"), GeminiService.SUPPORTED_MODELS)
    assertEquals("gemini-3.5-flash", GeminiService.resolveModel(null))
    assertEquals("gemini-3.5-flash", GeminiService.resolveModel(""))
    assertEquals("gemini-3.5-flash", GeminiService.resolveModel("gemini-3.5-flash"))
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
  }

  @Test
  fun geminiServiceMasksApiKeySafely() {
    val masked = GeminiService.maskApiKey("AIzaSyTestSecretKey1234567890")
    assertEquals("AIzaSy...7890", masked)
    assertFalse(masked.contains("SecretKey"))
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
