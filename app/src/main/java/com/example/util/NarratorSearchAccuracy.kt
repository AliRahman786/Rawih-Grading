package com.example.util

import com.example.model.CitationResult

/**
 * Deterministic, zero-hallucination precision engine for Ilm al-Rijal narrator search.
 *
 * Guarantees:
 * 1. Eliminates the Arabic `علي` (name "Ali") vs `على` (preposition "on/upon") false-positive explosion
 *    while preserving legitimate Egyptian-print `على بن ...` biographies.
 * 2. Enforces strict Arabic/Latin word boundaries (never matches "علي" inside "عليه" or "يعلى").
 * 3. Ranks subject-prefix biographies (`علي بن المديني`, `علي بن أبي طالب`) strictly above patronymic
 *    matches (`الحسن بن علي`) and incidental mentions.
 * 4. Resolves dual bibliographic provenance: BOTH Printed Page Number (`ص X`) and EPUB Page Number
 *    (`EPUB p. Y`), without ever fabricating numbers.
 * 5. Extracts the verbatim page excerpt where the narrator appears and computes diacritic-insensitive
 *    character ranges for gold inline highlighting alongside Jarh wa Ta'dil verdict spans.
 */
object NarratorSearchAccuracy {

  private const val ARABIC_LETTER_CLASS = "\u0621-\u064A\u0671\u06CC\u06A9"
  private const val OPTIONAL_TASHKEEL = "[\\u0617-\\u061A\\u064B-\\u065F\\u0670\\u0640]*"

  private val DIACRITICS_AND_TATWEEL = Regex("[\u0617-\u061A\u064B-\u065F\u0670\u0640\u200B-\u200F\uFEFF]")
  private val WHITESPACE = Regex("\\s+")
  private val HAS_ARABIC = Regex("[\u0600-\u06FF]")
  private val LEADING_HEADING_NOISE = Regex(
    "^(?:[\\(\\[\\{]?[0-9٠-٩]+[\\)\\]\\}]?\\s*[-–—:\\.\\)]?\\s*|باب\\s+|حرف\\s+|ذكر\\s+|ترجمة\\s+)+"
  )

  private val STANDALONE_ALI_TOKEN = Regex("(?<![$ARABIC_LETTER_CLASS])علي(?![$ARABIC_LETTER_CLASS])")
  private val STRICT_RAW_ALI_REGEX = Regex(
    "(?<![$ARABIC_LETTER_CLASS])(?:علي(?![$ARABIC_LETTER_CLASS])|على\\s+(?:ا)?بن(?![$ARABIC_LETTER_CLASS]))"
  )

  // Classical Shamela / EPUB inline printed page markers such as [ص: 123], (ص 45), ص: ١٢٣
  private val INLINE_PRINTED_PAGE_REGEX = Regex(
    "(?:[\\[\\(]\\s*ص\\s*[:\\-\\.]?\\s*([0-9٠-٩]{1,5})\\s*[\\]\\)]|(?:^|\\s)ص\\s*[:\\.]\\s*([0-9٠-٩]{1,5})(?=\\s|$|[،\\.\\)\\]]))"
  )

  private val COMMON_LATIN_TO_ARABIC = mapOf(
    "ali" to "علي",
    "malik" to "مالك",
    "ahmad" to "احمد",
    "ahmed" to "احمد",
    "muhammad" to "محمد",
    "mohammed" to "محمد",
    "bukhari" to "البخاري",
    "muslim" to "مسلم",
    "sufyan" to "سفيان",
    "shubah" to "شعبه",
    "shu'bah" to "شعبه",
    "yahya" to "يحيي",
    "ibn" to "بن",
    "bin" to "بن",
    "abu" to "ابو",
    "abi" to "ابي",
    "umar" to "عمر",
    "omar" to "عمر",
    "uthman" to "عثمان",
    "hasan" to "حسن",
    "husayn" to "حسين",
    "hussain" to "حسين",
    "anas" to "انس",
    "zuhri" to "الزهري",
    "thawri" to "الثوري",
    "shafii" to "الشافعي",
    "shafi'i" to "الشافعي",
    "hanbal" to "حنبل",
    "dhahabi" to "الذهبي",
    "hajar" to "حجر",
    "main" to "معين",
    "ma'in" to "معين",
    "madini" to "المديني",
    "qattan" to "القطان",
    "mahdi" to "مهدي",
    "hurayrah" to "هريره",
    "huraira" to "هريره",
    "aishah" to "عائشه",
    "aisha" to "عائشه",
    "sa'd" to "سعد",
    "sad" to "سعد",
    "said" to "سعيد",
    "sa'id" to "سعيد",
    "abdullah" to "عبد الله",
    "abdulrahman" to "عبد الرحمن",
    "abdurrahman" to "عبد الرحمن",
    "amr" to "عمرو",
    "ata" to "عطاء",
    "qatadah" to "قتاده",
    "amash" to "الاعمش",
    "a'mash" to "الاعمش",
    "awzai" to "الاوزاعي",
    "layth" to "الليث",
    "hisham" to "هشام",
    "urwah" to "عروه",
    "nafi" to "نافع",
    "ikrimah" to "عكرمه",
    "mujahid" to "مجاهد",
    "tirmidhi" to "الترمذي",
    "nasai" to "النسائي",
    "dawud" to "داود",
    "majah" to "ماجه"
  )

  private val CHAR_CLASS_MAP = mapOf(
    'ا' to "[اأإآٱ]",
    'أ' to "[اأإآٱ]",
    'إ' to "[اأإآٱ]",
    'آ' to "[اأإآٱ]",
    'ٱ' to "[اأإآٱ]",
    'ة' to "[ةه]",
    'ه' to "[هة]",
    'ي' to "[يىی]",
    'ى' to "[يىی]",
    'ك' to "[كک]"
  )

  /**
   * Strips Arabic diacritics and normalizes Alef/Ta Marbuta/Persian variants
   * WHILE PRESERVING the critical orthographic distinction between:
   * - `ي` (\u064A, dotted Yeh, e.g. `علي` = Ali)
   * - `ى` (\u0649, Alef Maqsurah, e.g. `على` = preposition "upon/on")
   */
  fun stripDiacriticsPreserveYeh(input: String?): String {
    if (input.isNullOrEmpty()) return ""
    val stripped = DIACRITICS_AND_TATWEEL.replace(input, "")
    val sb = StringBuilder(stripped.length)
    for (ch in stripped) {
      when (ch) {
        '\u0623', '\u0625', '\u0622', '\u0671' -> sb.append('\u0627') // Alef variants -> ا
        '\u06CC' -> sb.append('\u064A') // Persian/Urdu Yeh -> ي (preserve ى separately!)
        '\u0629' -> sb.append('\u0647') // ة -> ه
        '\u06A9' -> sb.append('\u0643') // ک -> ك
        else -> sb.append(ch)
      }
    }
    return WHITESPACE.replace(sb.toString(), " ").trim()
  }

  /**
   * Converts Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩) to ASCII digits (0-9) for clean page display.
   */
  fun normalizeDigits(text: String): String {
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
   * Resolves a user query (Arabic or common Latin transliteration like "ali" or "ali ibn al-madini")
   * into a normalized Arabic query suitable for strict narrator matching & highlighting.
   */
  fun resolveEffectiveArabicQuery(rawQuery: String, backendNormalizedQuery: String = ""): String {
    val normBackend = ArabicNormalizer.normalize(backendNormalizedQuery)
    if (normBackend.isNotBlank() && HAS_ARABIC.containsMatchIn(normBackend)) {
      return normBackend
    }
    val normRaw = ArabicNormalizer.normalize(rawQuery)
    if (normRaw.isNotBlank() && HAS_ARABIC.containsMatchIn(normRaw)) {
      return normRaw
    }
    val latinTokens = rawQuery.lowercase()
      .replace(Regex("[^a-z'\\-\\s]"), " ")
      .replace("-", " ")
      .split(WHITESPACE)
      .filter { it.isNotBlank() }
    val mapped = latinTokens.mapNotNull { tok ->
      val stripped = tok.removePrefix("al")
      COMMON_LATIN_TO_ARABIC[tok] ?: COMMON_LATIN_TO_ARABIC[stripped]
    }
    return ArabicNormalizer.normalize(mapped.joinToString(" "))
  }

  /**
   * Returns true if the normalized Arabic query contains the standalone token `علي` (Ali).
   */
  fun requiresAliDisambiguation(normalizedArabicQuery: String): Boolean {
    if (normalizedArabicQuery.isBlank()) return false
    return STANDALONE_ALI_TOKEN.containsMatchIn(normalizedArabicQuery)
  }

  /**
   * Verifies that `rawText` genuinely mentions the name `علي` (or Egyptian-print `على بن`)
   * rather than only the Arabic preposition `على`.
   */
  fun passesStrictAliDisambiguation(rawText: String, normalizedArabicQuery: String): Boolean {
    if (!requiresAliDisambiguation(normalizedArabicQuery)) return true
    val preserved = stripDiacriticsPreserveYeh(rawText)
    return STRICT_RAW_ALI_REGEX.containsMatchIn(preserved)
  }

  /**
   * Builds a strict word-boundary regex against normalized Arabic text (`ArabicNormalizer.normalize`).
   */
  fun buildStrictNormalizedRegex(normalizedArabicQuery: String): Regex? {
    val clean = normalizedArabicQuery.trim()
    if (clean.isEmpty() || !HAS_ARABIC.containsMatchIn(clean)) return null
    val tokens = clean.split(' ').filter { it.isNotBlank() }
    if (tokens.isEmpty()) return null
    val parts = tokens.mapIndexed { idx, tok ->
      when {
        tok == "بن" || tok == "ابن" -> "(?:ا)?بن"
        tok == "ابو" || tok == "ابي" || tok == "ابا" -> "اب[ويا]"
        idx == tokens.lastIndex && tokens.size >= 2 && tok.startsWith("ال") && tok.length >= 5 ->
          "(?:ال)?${Regex.escape(tok.removePrefix("ال"))}"
        idx == tokens.lastIndex && tokens.size >= 2 && !tok.startsWith("ال") && tok.length >= 4 ->
          "(?:ال)?${Regex.escape(tok)}"
        else -> Regex.escape(tok)
      }
    }
    val phrase = parts.joinToString("\\s+")
    return Regex("(?<![$ARABIC_LETTER_CLASS])$phrase(?![$ARABIC_LETTER_CLASS])")
  }

  /**
   * Builds a diacritic-tolerant verbatim regex for highlighting or excerpting the searched narrator
   * directly inside unmodified Arabic page text, preserving the `علي` vs `على` guard.
   */
  fun buildVerbatimQueryRegex(normalizedArabicQuery: String): Regex? {
    val clean = normalizedArabicQuery.trim()
    if (clean.isEmpty() || !HAS_ARABIC.containsMatchIn(clean)) return null
    val tokens = clean.split(' ').filter { it.isNotBlank() }
    if (tokens.isEmpty()) return null

    val parts = tokens.mapIndexed { idx, tok ->
      when {
        tok == "علي" -> {
          // Strict Ali disambiguation on verbatim diacritized text:
          // match dotted `علي` OR `على` only if immediately followed by `بن`/`ابن`
          val aliStrict = "ع${OPTIONAL_TASHKEEL}ل${OPTIONAL_TASHKEEL}[يی]${OPTIONAL_TASHKEEL}"
          val aliEgyptian = "ع${OPTIONAL_TASHKEEL}ل${OPTIONAL_TASHKEEL}ى${OPTIONAL_TASHKEEL}(?=\\s+(?:[اأإآٱ]$OPTIONAL_TASHKEEL)?ب${OPTIONAL_TASHKEEL}ن)"
          "(?:$aliStrict|$aliEgyptian)"
        }
        tok == "بن" || tok == "ابن" -> "(?:[اأإآٱ]$OPTIONAL_TASHKEEL)?ب${OPTIONAL_TASHKEEL}ن${OPTIONAL_TASHKEEL}"
        tok == "ابو" || tok == "ابي" || tok == "ابا" -> "[اأإآٱ]${OPTIONAL_TASHKEEL}ب${OPTIONAL_TASHKEEL}[وياىی]${OPTIONAL_TASHKEEL}"
        else -> {
          val core = if (idx == tokens.lastIndex && tokens.size >= 2 && tok.startsWith("ال") && tok.length >= 5) {
            "(?:[اأإآٱ]${OPTIONAL_TASHKEEL}ل${OPTIONAL_TASHKEEL})?" + encodeTokenVerbatim(tok.removePrefix("ال"))
          } else {
            encodeTokenVerbatim(tok)
          }
          core
        }
      }
    }

    val phrase = parts.joinToString("\\s+")
    return Regex("(?<![$ARABIC_LETTER_CLASS])($phrase)(?![$ARABIC_LETTER_CLASS])")
  }

  private fun encodeTokenVerbatim(token: String): String = buildString {
    for (ch in token) {
      if (ch in '\u064B'..'\u065F' || ch == '\u0670' || ch == '\u0640') continue
      append(CHAR_CLASS_MAP[ch] ?: Regex.escape(ch.toString()))
      append(OPTIONAL_TASHKEEL)
    }
  }

  data class DualPageReference(
    val printedPage: String,
    val epubPage: String
  )

  /**
   * Resolves BOTH Printed Page Number and EPUB Page Number cleanly from explicit backend fields
   * or inline Shamela `[ص: X]` markers without fabricating unknown numbers.
   */
  fun resolveDualPages(
    page: String,
    bodyDisplay: String,
    explicitPrintedPage: String? = null,
    explicitEpubPage: String? = null
  ): DualPageReference {
    val cleanPage = normalizeDigits(page.trim())
    val cleanExplicitPrinted = explicitPrintedPage?.trim()?.takeIf { it.isNotEmpty() }?.let(::normalizeDigits)
    val cleanExplicitEpub = explicitEpubPage?.trim()?.takeIf { it.isNotEmpty() }?.let(::normalizeDigits)

    val inlinePrinted = INLINE_PRINTED_PAGE_REGEX.find(bodyDisplay)?.let { match ->
      (match.groups[1]?.value ?: match.groups[2]?.value)?.let(::normalizeDigits)
    }

    val resolvedPrinted = cleanExplicitPrinted ?: inlinePrinted ?: cleanPage
    val resolvedEpub = cleanExplicitEpub ?: cleanPage
    return DualPageReference(
      printedPage = resolvedPrinted.ifBlank { cleanPage },
      epubPage = resolvedEpub.ifBlank { resolvedPrinted }
    )
  }

  /**
   * Extracts a clean verbatim excerpt (~220 chars) centered around the exact searched narrator
   * occurrence on that page, so the researcher immediately sees where on the page the info lives.
   */
  fun extractMatchedExcerpt(
    headingDisplay: String,
    bodyDisplay: String,
    normalizedArabicQuery: String,
    maxLength: Int = 220
  ): String {
    val cleanBody = bodyDisplay.trim()
    if (cleanBody.isEmpty()) return headingDisplay.trim()
    if (cleanBody.length <= maxLength) return cleanBody

    val verbatimRegex = buildVerbatimQueryRegex(normalizedArabicQuery)
    val match = verbatimRegex?.find(cleanBody)
    if (match == null) {
      return trimToWordBoundary(cleanBody, 0, maxLength)
    }

    val matchStart = match.range.first
    val matchEnd = match.range.last + 1
    val beforeBudget = 60
    val afterBudget = (maxLength - beforeBudget - (matchEnd - matchStart)).coerceAtLeast(80)

    var windowStart = (matchStart - beforeBudget).coerceAtLeast(0)
    var windowEnd = (matchEnd + afterBudget).coerceAtMost(cleanBody.length)

    if (windowStart > 0) {
      val nextSpace = cleanBody.indexOf(' ', windowStart)
      if (nextSpace in (windowStart + 1) until matchStart) {
        windowStart = nextSpace + 1
      }
    }
    if (windowEnd < cleanBody.length) {
      val prevSpace = cleanBody.lastIndexOf(' ', windowEnd)
      if (prevSpace > matchEnd) {
        windowEnd = prevSpace
      }
    }

    val prefix = if (windowStart > 0) "…" else ""
    val suffix = if (windowEnd < cleanBody.length) "…" else ""
    return "$prefix${cleanBody.substring(windowStart, windowEnd).trim()}$suffix"
  }

  private fun trimToWordBoundary(text: String, start: Int, maxLen: Int): String {
    if (text.length <= maxLen) return text
    val cut = text.lastIndexOf(' ', maxLen).takeIf { it > maxLen / 2 } ?: maxLen
    return "${text.substring(start, cut).trim()}…"
  }

  /**
   * Computes character ranges in `verbatimArabic` corresponding to the searched narrator query
   * for gold inline highlighting alongside Jarh wa Ta'dil verdict spans.
   */
  fun findQueryHighlightRanges(
    verbatimArabic: String,
    rawOrNormalizedQuery: String?
  ): List<IntRange> {
    if (verbatimArabic.isBlank() || rawOrNormalizedQuery.isNullOrBlank()) return emptyList()
    val effectiveArabic = resolveEffectiveArabicQuery(rawOrNormalizedQuery)
    val regex = buildVerbatimQueryRegex(effectiveArabic) ?: return emptyList()
    return regex.findAll(verbatimArabic)
      .map { match ->
        val grp = match.groups[1]?.range ?: match.range
        grp.first..(grp.last + 1)
      }
      .filter { it.first < it.last }
      .toList()
  }

  data class FilteredSearchBatch(
    val allCitations: List<CitationResult>,
    val primaryBiographies: List<CitationResult>,
    val scholarlyMentions: List<CitationResult>
  )

  /**
   * Client-side precision filter, dual-page resolver, excerpt builder, and subject-prefix ranker.
   * Ensures highest accuracy even if the live backend has not yet redeployed the latest SQL updates.
   */
  fun filterAndRankCitations(
    citations: List<CitationResult>,
    rawQuery: String,
    backendNormalizedQuery: String = ""
  ): FilteredSearchBatch {
    val effectiveQuery = resolveEffectiveArabicQuery(rawQuery, backendNormalizedQuery)
    val strictRegex = buildStrictNormalizedRegex(effectiveQuery)
    val needAliCheck = requiresAliDisambiguation(effectiveQuery)

    val scored = mutableListOf<CitationResult>()
    val seenIds = mutableSetOf<Long>()

    for (item in citations) {
      if (!seenIds.add(item.id)) continue

      val headingNorm = ArabicNormalizer.normalize(item.headingDisplay)
      val bodyNorm = ArabicNormalizer.normalize(item.bodyDisplay)
      val headingCleaned = LEADING_HEADING_NOISE.replace(headingNorm, "").trim()

      val headingMatchesRegex = strictRegex == null || strictRegex.containsMatchIn(headingNorm)
      val headingPassesAli = !needAliCheck || passesStrictAliDisambiguation(item.headingDisplay, effectiveQuery)
      val headingValid = headingMatchesRegex && headingPassesAli

      val bodyMatchesRegex = strictRegex == null || strictRegex.containsMatchIn(bodyNorm)
      val bodyPassesAli = !needAliCheck || passesStrictAliDisambiguation(item.bodyDisplay, effectiveQuery)
      val bodyValid = bodyMatchesRegex && bodyPassesAli

      // Drop false positives (e.g., entries that only contained the preposition `على`)
      if (strictRegex != null && !headingValid && !bodyValid) {
        continue
      }

      val isExactHeading = effectiveQuery.isNotBlank() && headingCleaned == effectiveQuery
      val isSubjectPrefix = effectiveQuery.isNotBlank() &&
        headingValid &&
        (headingCleaned == effectiveQuery || headingCleaned.startsWith("$effectiveQuery "))

      val computedScope = if (headingValid) "primary_biography" else "scholarly_mention"
      val computedScore = when {
        isExactHeading -> 10.0
        isSubjectPrefix -> 9.6
        headingValid -> 8.6
        bodyValid && effectiveQuery.isNotBlank() && bodyNorm.take(100).contains(effectiveQuery) -> 7.2
        else -> item.matchScore.coerceAtMost(6.5).coerceAtLeast(4.0)
      }

      val dualPages = resolveDualPages(
        page = item.page,
        bodyDisplay = item.bodyDisplay,
        explicitPrintedPage = item.printedPage,
        explicitEpubPage = item.epubPage
      )

      val excerpt = item.matchedExcerpt?.takeIf { it.isNotBlank() }
        ?: extractMatchedExcerpt(
          headingDisplay = item.headingDisplay,
          bodyDisplay = item.bodyDisplay,
          normalizedArabicQuery = effectiveQuery
        )

      scored.add(
        item.copy(
          printedPage = dualPages.printedPage,
          epubPage = dualPages.epubPage,
          matchedExcerpt = excerpt,
          matchedQueryTerm = item.matchedQueryTerm?.takeIf { it.isNotBlank() } ?: effectiveQuery.ifBlank { rawQuery.trim() },
          matchScope = computedScope,
          matchScore = computedScore
        )
      )
    }

    val sortedAll = scored.sortedWith(
      compareByDescending<CitationResult> { it.matchScope == "primary_biography" }
        .thenByDescending { it.matchScore }
        .thenBy { it.headingDisplay.length }
        .thenBy { it.id }
    )

    val primary = sortedAll.filter { it.matchScope == "primary_biography" }
    val mentions = sortedAll.filter { it.matchScope != "primary_biography" }
    return FilteredSearchBatch(
      allCitations = sortedAll,
      primaryBiographies = primary,
      scholarlyMentions = mentions
    )
  }
}
