package com.example.util

/**
 * Deterministic Arabic text normalizer with 100% character-for-character parity
 * with Python `backend/services/arabic_normalizer.py::normalize_arabic` and
 * `etl/ingest_to_neon.py`.
 *
 * Rules:
 * 1. Strip all Arabic diacritics / tashkeel (\u0617-\u061A, \u064B-\u0652, \u0670) and tatweel (\u0640).
 * 2. Unify Alef variants (أ, إ, آ, ٱ -> ا).
 * 3. Normalize Alef Maqsurah (ى -> ي) and Ta Marbuta (ة -> ه).
 * 4. Collapse multiple whitespace characters into a single space and trim.
 */
object ArabicNormalizer {

  private val DIACRITICS_AND_TATWEEL = Regex("[\u0617-\u061A\u064B-\u065F\u0670\u0640\u200B-\u200F\uFEFF]")
  private val WHITESPACE = Regex("\\s+")
  private val STANDALONE_IBN = Regex("(^|[\\s\\-\\(\\[\\{،؛:\\.])ابن(?=[\\s\\-\\)\\]\\}\\.,؛:،]|$)")

  fun normalize(input: String?): String {
    if (input.isNullOrEmpty()) return ""
    val stripped = DIACRITICS_AND_TATWEEL.replace(input, "")
    val sb = StringBuilder(stripped.length)
    for (ch in stripped) {
      when (ch) {
        '\u0623', // أ Alef with Hamza above
        '\u0625', // إ Alef with Hamza below
        '\u0622', // آ Alef with Madda above
        '\u0671'  // ٱ Alef Wasla
        -> sb.append('\u0627') // ا Bare Alef
        '\u0649', // ى Alef Maqsurah -> ي
        '\u06CC'  // ی Persian/Urdu Yeh -> ي
        -> sb.append('\u064A')
        '\u0629' -> sb.append('\u0647') // ة Ta Marbuta -> ه
        '\u06A9' -> sb.append('\u0643') // ک Persian/Urdu Keheh -> ك
        else -> sb.append(ch)
      }
    }
    val collapsed = WHITESPACE.replace(sb.toString(), " ").trim()
    val ibnNormalized = STANDALONE_IBN.replace(collapsed, "$1بن")
    return WHITESPACE.replace(ibnNormalized, " ").trim()
  }
}
