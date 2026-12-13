package com.example

import com.example.data.local.OfflineFts5SearchEngine
import com.example.data.local.OfflineIndexManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class OfflineFts5SearchEngineTest {

  @Test
  fun normalizeArabic_matchesPythonEtlRules() {
    val input = "إِمَامٌ حَافِظٌ — أَحْمَدُ بْنُ حَنْبَلٍ (١٦٤ - ٢٤١ هـ) ؤ ئ ة ى"
    val normalized = OfflineFts5SearchEngine.normalizeArabic(input)
    assertEquals("امام حافظ احمد بن حنبل 164 241 ه و ي ه ي", normalized)
  }

  @Test
  fun buildFts5MatchQuery_sanitizesOperatorsAndHandlesPhrases() {
    // Special FTS5 characters must never leak raw syntax operators
    val (_, sanitized) = OfflineFts5SearchEngine.buildFts5MatchQuery("عمر* - (بن) الخطاب: + ^ ~")
    assertEquals("\"عمر\" AND \"بن\" AND \"الخطاب\"", sanitized)

    // Explicit quoted phrase builds an FTS5 phrase match
    val (_, phrase) = OfflineFts5SearchEngine.buildFts5MatchQuery("\"عمر بن الخطاب\"")
    assertEquals("\"عمر بن الخطاب\"", phrase)

    // Reserved FTS5 keywords are safely quoted
    val (_, reserved) = OfflineFts5SearchEngine.buildFts5MatchQuery("NOT OR NEAR")
    assertEquals("\"NOT\" AND \"OR\" AND \"NEAR\"", reserved)

    // Latin transliteration resolves cleanly to normalized Arabic FTS5 query
    val (normLatin, latinExpr) = OfflineFts5SearchEngine.buildFts5MatchQuery("Malik")
    assertEquals("مالك", normLatin)
    assertEquals("\"مالك\"", latinExpr)
  }

  @Test
  fun parseGradingTagsJson_mapsEtlCategoriesForExistingUi() {
    val tagsJson = """
      [
        {"keyword_verbatim":"ثِقَةٌ","canonical_term":"ثقة","category":"ta_dil","start_index":0,"end_index":6},
        {"keyword_verbatim":"مُدَلِّسٌ","canonical_term":"مدلس","category":"caution","start_index":8,"end_index":16},
        {"keyword_verbatim":"ضَعِيفٌ","canonical_term":"ضعيف","category":"jarh","start_index":18,"end_index":25}
      ]
    """.trimIndent()

    val parsed = OfflineFts5SearchEngine.parseGradingTagsJson(tagsJson)
    assertEquals(3, parsed.size)
    assertEquals("tadil", parsed[0].category)
    assertEquals("ثِقَةٌ", parsed[0].keywordVerbatim)
    assertEquals("caution", parsed[1].category)
    assertEquals("jarh", parsed[2].category)
  }

  @Test
  fun parseManifestJson_parsesEtlManifestSchema() {
    val json = """
      {
        "version": "index-v1",
        "schema_version": 1,
        "built_at": "2026-12-13T00:00:00Z",
        "db_filename": "rawih_index.sqlite",
        "gzip_filename": "rawih_index.sqlite.gz",
        "sha256_db": "${"a".repeat(64)}",
        "sha256_gzip": "${"b".repeat(64)}",
        "size_bytes_db": 102400,
        "size_bytes_gzip": 32768,
        "total_entries": 250,
        "books": [
          {
            "id": 1,
            "slug": "taqrib_altahdhib",
            "title": "تقريب التهذيب",
            "author": "ابن حجر العسقلاني",
            "edition": "دار الرشيد",
            "total_volumes": 2,
            "total_entries": 250
          }
        ]
      }
    """.trimIndent()

    val manifest = OfflineIndexManager.parseManifestJson(json)
    assertEquals("index-v1", manifest.version)
    assertEquals(1, manifest.books.size)
    assertEquals("تقريب التهذيب", manifest.books[0].title)
    assertEquals(250, manifest.totalEntries)
    assertTrue(OfflineIndexManager.manifestUrlForRepo("myorg/rawih").endsWith("/releases/latest/download/manifest.json"))
  }
}
