package com.example.data.local

import androidx.sqlite.SQLiteConnection
import androidx.sqlite.driver.bundled.BundledSQLiteDriver
import androidx.sqlite.driver.bundled.SQLITE_OPEN_READONLY
import com.example.model.CitationResult
import com.example.model.ExtractedGrading
import com.example.model.IndexedBookInfo
import com.example.util.NarratorSearchAccuracy
import java.io.Closeable
import java.io.File
import java.text.Normalizer
import org.json.JSONArray

/**
 * Full metadata row from the `books` table in `rawih_index.sqlite`.
 */
data class OfflineBookRecord(
  val id: Long,
  val slug: String,
  val title: String,
  val author: String?,
  val edition: String?,
  val totalVolumes: Int,
  val totalEntries: Int,
  val volumes: List<Int> = emptyList()
)

/**
 * Structured output from [OfflineFts5SearchEngine.searchNarrators].
 */
data class OfflineSearchResult(
  val query: String,
  val normalizedQuery: String,
  val ftsMatchExpression: String,
  val totalCount: Int,
  val allCitations: List<CitationResult>,
  val primaryBiographies: List<CitationResult>,
  val scholarlyMentions: List<CitationResult>,
  val executionTimeMs: Double
)

/**
 * Read-only offline SQLite FTS5 query engine backed by `BundledSQLiteDriver`
 * (`androidx.sqlite:sqlite-bundled`) — NEVER uses stock Android SQLite or Room.
 *
 * Guarantees:
 * - Opens `rawih_index.sqlite` strictly in `SQLITE_OPEN_READONLY` mode.
 * - Normalizes Arabic queries with the exact deterministic pipeline from `etl/arabic_utils.py`.
 * - Sanitizes all FTS5 special operators so user queries can never trigger SQLite syntax errors.
 * - Supports exact phrase search (`"عمر بن الخطاب"`), multi-word `AND` matching, optional
 *   book filtering (`bookSlug` / `bookId` / `bookTitle`), BM25 header-prioritized ranking
 *   (`bm25(narrator_entries_fts, 10.0, 1.0)`), and `LIMIT`/`OFFSET` pagination.
 * - Maps rows directly into the app's existing [CitationResult] and [ExtractedGrading] models.
 */
class OfflineFts5SearchEngine(
  private val dbFileProvider: () -> File
) : Closeable {

  constructor(dbFile: File) : this({ dbFile })

  private val driver = BundledSQLiteDriver()
  private val connectionLock = Any()

  @Volatile
  private var openConnection: SQLiteConnection? = null

  @Volatile
  private var openFilePath: String? = null

  companion object {
    // Matches `etl/arabic_utils.py` 1:1
    private val DIACRITICS_AND_TATWEEL_RE = Regex(
      "[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640\u200B-\u200F\uFEFF]"
    )
    private val STRAY_PUNCT_RE = Regex("[^\\u0621-\\u064A0-9A-Za-z\\s]+")
    private val WHITESPACE_RE = Regex("\\s+")
    private val HAS_ARABIC_RE = Regex("[\u0600-\u06FF]")
    private val FTS5_SPECIAL_CHARS_RE = Regex("[\"*\\-()^:+{}~'/\\\\\\[\\];,،؛؟?!]+")

    /**
     * Converts Arabic-Indic (`٠-٩`) and Extended Arabic-Indic (`۰-۹`) digits to ASCII `0-9`.
     * Mirrors `etl/arabic_utils.py#to_western_digits`.
     */
    fun toWesternDigits(text: String): String {
      if (text.isEmpty()) return ""
      val sb = StringBuilder(text.length)
      for (ch in text) {
        when (ch) {
          in '\u0660'..'\u0669' -> sb.append(('0'.code + (ch.code - '\u0660'.code)).toChar())
          in '\u06F0'..'\u06F9' -> sb.append(('0'.code + (ch.code - '\u06F0'.code)).toChar())
          else -> sb.append(ch)
        }
      }
      return sb.toString()
    }

    /**
     * Deterministic Arabic text normalization matching `etl/arabic_utils.py#normalize_arabic` 1:1:
     * - Unicode NFC normalization
     * - Arabic-Indic & Persian digits -> ASCII 0-9
     * - Strips all tashkeel/diacritics (`\u0610-\u061A`, `\u064B-\u065F`, `\u0670`, `\u06D6-\u06ED`),
     *   tatweel (`\u0640`), and zero-width marks
     * - Normalizes `أ/إ/آ/ٱ -> ا`, `ة -> ه`, `ى/ی/ے -> ي`, `ؤ -> و`, `ئ -> ي`, `ک/گ -> ك`, `ہ/ھ -> ه`
     * - Replaces stray punctuation with spaces and collapses whitespace
     */
    fun normalizeArabic(query: String): String {
      if (query.isBlank()) return ""
      val nfc = Normalizer.normalize(query, Normalizer.Form.NFC)
      val western = toWesternDigits(nfc)
      val stripped = DIACRITICS_AND_TATWEEL_RE.replace(western, "")

      val sb = StringBuilder(stripped.length)
      for (ch in stripped) {
        val mapped = when (ch) {
          '\u0623', '\u0625', '\u0622', '\u0671' -> '\u0627' // أ إ آ ٱ -> ا
          '\u0629', '\u06C1', '\u06BE' -> '\u0647'           // ة ہ ھ -> ه
          '\u0649', '\u0626', '\u06CC', '\u06D2' -> '\u064A' // ى ئ ی ے -> ي
          '\u0624' -> '\u0648'                               // ؤ -> و
          '\u06A9', '\u06AF' -> '\u0643'                     // ک گ -> ك
          else -> ch
        }
        sb.append(mapped)
      }

      val cleaned = STRAY_PUNCT_RE.replace(sb.toString(), " ")
      return WHITESPACE_RE.replace(cleaned, " ").trim()
    }

    /**
     * Builds a syntax-error-proof SQLite FTS5 `MATCH` expression from arbitrary user input.
     *
     * Rules:
     * - Strips all special FTS5 operator characters (`"`, `*`, `-`, `(`, `)`, `^`, `:`, `+`, etc.).
     * - If the user explicitly wrapped their query in quotes (`"عمر بن الخطاب"`), builds an exact
     *   FTS5 phrase query (`"عمر بن الخطاب"`).
     * - Otherwise splits normalized tokens and joins them with `AND`, individually double-quoting
     *   every token (`"عمر" AND "بن" AND "الخطاب"`) so reserved FTS5 keywords (`AND`, `OR`, `NOT`,
     *   `NEAR`) or punctuation can never trigger `SQLITE_ERROR`.
     * - If the raw query contains only Latin transliteration (e.g., `"Malik"` or `"Ali ibn al-Madini"`),
     *   resolves it to normalized Arabic via [NarratorSearchAccuracy.resolveEffectiveArabicQuery].
     */
    fun buildFts5MatchQuery(rawQuery: String): Pair<String, String> {
      val trimmed = rawQuery.trim()
      if (trimmed.isEmpty()) return "" to ""

      val isExactPhrase = (trimmed.startsWith("\"") && trimmed.endsWith("\"") && trimmed.length >= 2) ||
        (trimmed.startsWith("«") && trimmed.endsWith("»") && trimmed.length >= 2) ||
        (trimmed.startsWith("“") && trimmed.endsWith("”") && trimmed.length >= 2)

      val unwrapped = if (isExactPhrase) {
        trimmed.substring(1, trimmed.length - 1).trim()
      } else {
        trimmed
      }

      val sanitized = FTS5_SPECIAL_CHARS_RE.replace(unwrapped, " ")
      val baseNormalized = normalizeArabic(sanitized)

      val effectiveNormalized = if (baseNormalized.isNotEmpty() && HAS_ARABIC_RE.containsMatchIn(baseNormalized)) {
        baseNormalized
      } else {
        val transliterated = NarratorSearchAccuracy.resolveEffectiveArabicQuery(unwrapped)
        val normTransliterated = normalizeArabic(transliterated)
        if (normTransliterated.isNotEmpty()) normTransliterated else baseNormalized
      }

      if (effectiveNormalized.isEmpty()) return "" to ""

      val tokens = effectiveNormalized
        .split(' ')
        .map { it.replace("\"", "").trim() }
        .filter { it.isNotEmpty() }

      if (tokens.isEmpty()) return "" to ""

      val matchExpr = when {
        tokens.size == 1 -> "\"${tokens[0]}\""
        isExactPhrase -> "\"${tokens.joinToString(" ")}\""
        else -> tokens.joinToString(" AND ") { "\"$it\"" }
      }
      return effectiveNormalized to matchExpr
    }

    /**
     * Parses `grading_tags_json` from `narrator_entries_fts` into the app's existing
     * [ExtractedGrading] model. Maps ETL category `"ta_dil"` -> `"tadil"` so existing
     * UI verdict badges and text highlights render Ta'dil in emerald, Caution in gold,
     * and Jarh in crimson with zero UI changes.
     */
    internal fun parseGradingTagsJson(jsonStr: String?): List<ExtractedGrading> {
      val raw = jsonStr?.trim().orEmpty()
      if (raw.isEmpty() || raw == "[]") return emptyList()
      return runCatching {
        val array = JSONArray(raw)
        val out = ArrayList<ExtractedGrading>(array.length())
        for (i in 0 until array.length()) {
          val obj = array.optJSONObject(i) ?: continue
          val keyword = obj.optString("keyword_verbatim").trim()
          if (keyword.isEmpty()) continue
          val canonical = obj.optString("canonical_term").ifBlank { keyword }
          val rawCategory = obj.optString("category").trim().lowercase()
          val mappedCategory = when (rawCategory) {
            "ta_dil", "tadil", "praise", "positive" -> "tadil"
            "jarh", "weak", "criticism" -> "jarh"
            "caution", "neutral" -> "caution"
            else -> rawCategory.ifBlank { "caution" }
          }
          out.add(
            ExtractedGrading(
              keywordVerbatim = keyword,
              canonicalTerm = canonical,
              category = mappedCategory,
              startIndex = obj.optInt("start_index", 0),
              endIndex = obj.optInt("end_index", keyword.length)
            )
          )
        }
        out
      }.getOrDefault(emptyList())
    }
  }

  /**
   * Returns true if `rawih_index.sqlite` exists on disk and is non-empty.
   */
  fun isAvailable(): Boolean {
    val file = dbFileProvider()
    return file.exists() && file.isFile && file.length() > 4096L
  }

  /**
   * Reads installed metadata key-values from `db_meta`.
   */
  fun readDbMeta(): Map<String, String> = withReadOnlyConnection { conn ->
    val result = LinkedHashMap<String, String>()
    conn.prepare("SELECT key, value FROM db_meta;").use { stmt ->
      while (stmt.step()) {
        val k = stmt.getText(0)
        val v = stmt.getText(1)
        result[k] = v
      }
    }
    result
  }

  /**
   * Queries all installed books from the `books` and `book_volumes` tables.
   */
  fun getInstalledBooks(): List<OfflineBookRecord> = withReadOnlyConnection { conn ->
    val volumesByBookId = HashMap<Long, MutableList<Int>>()
    runCatching {
      conn.prepare(
        "SELECT book_id, volume_number FROM book_volumes ORDER BY book_id ASC, volume_number ASC;"
      ).use { stmt ->
        while (stmt.step()) {
          val bookId = stmt.getLong(0)
          val vol = stmt.getInt(1)
          volumesByBookId.getOrPut(bookId) { mutableListOf() }.add(vol)
        }
      }
    }

    val books = mutableListOf<OfflineBookRecord>()
    conn.prepare(
      """
      SELECT id, slug, title, author, edition, total_volumes, total_entries
      FROM books
      ORDER BY id ASC;
      """.trimIndent()
    ).use { stmt ->
      while (stmt.step()) {
        val id = stmt.getLong(0)
        val slug = stmt.getText(1)
        val title = stmt.getText(2)
        val author = if (stmt.isNull(3)) null else stmt.getText(3).takeIf { it.isNotBlank() }
        val edition = if (stmt.isNull(4)) null else stmt.getText(4).takeIf { it.isNotBlank() }
        val totalVolumes = stmt.getInt(5)
        val totalEntries = stmt.getInt(6)
        books.add(
          OfflineBookRecord(
            id = id,
            slug = slug,
            title = title,
            author = author,
            edition = edition,
            totalVolumes = totalVolumes,
            totalEntries = totalEntries,
            volumes = volumesByBookId[id].orEmpty()
          )
        )
      }
    }
    books
  }

  /**
   * Maps installed books directly into the existing [IndexedBookInfo] UI model used by
   * the book filter dropdown in `NarratorResearchScreen`.
   */
  fun getInstalledIndexedBooks(): List<IndexedBookInfo> {
    return getInstalledBooks().map { book ->
      val volumeLabels = if (book.volumes.isNotEmpty()) {
        book.volumes.map { it.toString() }
      } else if (book.totalVolumes > 0) {
        (1..book.totalVolumes).map { it.toString() }
      } else {
        emptyList()
      }
      IndexedBookInfo(
        bookTitle = book.title,
        volumes = volumeLabels,
        totalEntries = book.totalEntries
      )
    }
  }

  /**
   * Executes a full-text FTS5 narrator search against `narrator_entries_fts` ordered by
   * `bm25(narrator_entries_fts, 10.0, 1.0)` (heavily prioritizing narrator header matches
   * over incidental body mentions) with optional book filtering and `LIMIT`/`OFFSET` pagination.
   */
  fun searchNarrators(
    query: String,
    bookSlug: String? = null,
    bookId: Long? = null,
    bookTitle: String? = null,
    limit: Int = 100,
    offset: Int = 0
  ): OfflineSearchResult {
    val startNs = System.nanoTime()
    val cleanQuery = query.trim()
    val (normalizedQuery, ftsExpr) = buildFts5MatchQuery(cleanQuery)
    if (ftsExpr.isEmpty()) {
      return OfflineSearchResult(
        query = cleanQuery,
        normalizedQuery = normalizedQuery,
        ftsMatchExpression = "",
        totalCount = 0,
        allCitations = emptyList(),
        primaryBiographies = emptyList(),
        scholarlyMentions = emptyList(),
        executionTimeMs = (System.nanoTime() - startNs) / 1_000_000.0
      )
    }

    val safeLimit = limit.coerceIn(1, 500)
    val safeOffset = offset.coerceAtLeast(0)
    val cleanSlug = bookSlug?.trim()?.takeIf { it.isNotEmpty() }
    val cleanTitle = bookTitle?.trim()?.takeIf { it.isNotEmpty() }

    val whereBuilder = StringBuilder("WHERE narrator_entries_fts MATCH ?")
    if (cleanSlug != null) whereBuilder.append(" AND book_slug = ?")
    if (bookId != null) whereBuilder.append(" AND book_id = ?")
    if (cleanTitle != null) whereBuilder.append(" AND book_title = ?")
    val whereClause = whereBuilder.toString()

    val (totalMatches, rawRows) = withReadOnlyConnection { conn ->
      // 1. Total matching count for accurate pagination / summary display
      val countSql = "SELECT COUNT(*) FROM narrator_entries_fts $whereClause;"
      val count = conn.prepare(countSql).use { stmt ->
        var idx = 1
        stmt.bindText(idx++, ftsExpr)
        if (cleanSlug != null) stmt.bindText(idx++, cleanSlug)
        if (bookId != null) stmt.bindLong(idx++, bookId)
        if (cleanTitle != null) stmt.bindText(idx, cleanTitle)
        if (stmt.step()) stmt.getInt(0) else 0
      }

      // 2. Paginated BM25-ranked FTS5 results (10.0 weight on header_norm, 1.0 on body_norm)
      val selectSql = """
        SELECT rowid, book_id, book_slug, book_title, edition, volume, page_number,
               entry_number, header_display, body_display, grading_tags_json,
               bm25(narrator_entries_fts, 10.0, 1.0) AS rank_score
        FROM narrator_entries_fts
        $whereClause
        ORDER BY rank_score
        LIMIT ? OFFSET ?;
      """.trimIndent()

      val rows = ArrayList<CitationResult>(safeLimit.coerceAtMost(128))
      conn.prepare(selectSql).use { stmt ->
        var idx = 1
        stmt.bindText(idx++, ftsExpr)
        if (cleanSlug != null) stmt.bindText(idx++, cleanSlug)
        if (bookId != null) stmt.bindLong(idx++, bookId)
        if (cleanTitle != null) stmt.bindText(idx++, cleanTitle)
        stmt.bindLong(idx++, safeLimit.toLong())
        stmt.bindLong(idx, safeOffset.toLong())

        while (stmt.step()) {
          val rowId = stmt.getLong(0)
          val rowBookTitle = stmt.getText(3)
          val rowEdition = if (stmt.isNull(4)) null else stmt.getText(4).takeIf { it.isNotBlank() }
          val rowVolume = stmt.getInt(5).toString()
          val rowPage = stmt.getInt(6).toString()
          val rowEntryNo = if (stmt.isNull(7)) null else stmt.getText(7).takeIf { it.isNotBlank() }
          val headerDisplay = stmt.getText(8)
          val bodyDisplay = stmt.getText(9)
          val gradingJson = if (stmt.isNull(10)) null else stmt.getText(10)
          val bm25Rank = stmt.getDouble(11)

          // Convert SQLite BM25 (lower/more-negative is better) into a clean positive score
          val positiveScore = (-bm25Rank).coerceAtLeast(0.0)
          val dualPages = NarratorSearchAccuracy.resolveDualPages(
            page = rowPage,
            bodyDisplay = bodyDisplay,
            explicitPrintedPage = rowPage,
            explicitEpubPage = rowPage
          )
          val gradings = parseGradingTagsJson(gradingJson)
          val excerpt = NarratorSearchAccuracy.extractMatchedExcerpt(
            headingDisplay = headerDisplay,
            bodyDisplay = bodyDisplay,
            normalizedArabicQuery = normalizedQuery
          )
          val headerNorm = normalizeArabic(headerDisplay)
          val matchScope = if (headerContainsAllTokens(headerNorm, normalizedQuery)) {
            "primary_biography"
          } else {
            "scholarly_mention"
          }

          rows.add(
            CitationResult(
              id = rowId,
              narratorId = null,
              bookTitle = rowBookTitle,
              edition = rowEdition,
              volume = rowVolume,
              page = rowPage,
              printedPage = dualPages.printedPage,
              epubPage = dualPages.epubPage,
              entryNo = rowEntryNo,
              headingDisplay = headerDisplay,
              bodyDisplay = bodyDisplay,
              matchedExcerpt = excerpt,
              matchedQueryTerm = normalizedQuery,
              driveUrl = null,
              matchScore = positiveScore,
              matchScope = matchScope,
              extractedGradings = gradings
            )
          )
        }
      }
      count to rows
    }

    // Apply strict `علي` vs `على` disambiguation & primary/mention separation while keeping
    // non-contiguous multi-word FTS5 AND hits intact.
    val needAliCheck = NarratorSearchAccuracy.requiresAliDisambiguation(normalizedQuery)
    val filteredRows = if (needAliCheck) {
      rawRows.filter { item ->
        NarratorSearchAccuracy.passesStrictAliDisambiguation(item.headingDisplay, normalizedQuery) ||
          NarratorSearchAccuracy.passesStrictAliDisambiguation(item.bodyDisplay, normalizedQuery)
      }
    } else {
      rawRows
    }

    val primary = filteredRows.filter { it.matchScope == "primary_biography" }
    val mentions = filteredRows.filter { it.matchScope != "primary_biography" }
    val adjustedTotal = if (filteredRows.size < rawRows.size) {
      filteredRows.size
    } else {
      totalMatches.coerceAtLeast(filteredRows.size)
    }

    val elapsedMs = (System.nanoTime() - startNs) / 1_000_000.0
    return OfflineSearchResult(
      query = cleanQuery,
      normalizedQuery = normalizedQuery,
      ftsMatchExpression = ftsExpr,
      totalCount = adjustedTotal,
      allCitations = filteredRows,
      primaryBiographies = primary,
      scholarlyMentions = mentions,
      executionTimeMs = elapsedMs
    )
  }

  private fun headerContainsAllTokens(headerNorm: String, normalizedQuery: String): Boolean {
    if (headerNorm.isBlank() || normalizedQuery.isBlank()) return false
    val tokens = normalizedQuery.split(' ').filter { it.isNotBlank() }
    if (tokens.isEmpty()) return false
    return tokens.all { token -> headerNorm.contains(token) }
  }

  private fun <T> withReadOnlyConnection(block: (SQLiteConnection) -> T): T {
    synchronized(connectionLock) {
      val dbFile = dbFileProvider()
      if (!dbFile.exists() || !dbFile.isFile) {
        throw IllegalStateException("Offline SQLite FTS5 database is not installed at ${dbFile.absolutePath}")
      }
      val path = dbFile.absolutePath
      var conn = openConnection
      if (conn == null || openFilePath != path) {
        runCatching { conn?.close() }
        conn = driver.open(path, SQLITE_OPEN_READONLY)
        openConnection = conn
        openFilePath = path
      }
      return block(conn)
    }
  }

  override fun close() {
    synchronized(connectionLock) {
      runCatching { openConnection?.close() }
      openConnection = null
      openFilePath = null
    }
  }
}
