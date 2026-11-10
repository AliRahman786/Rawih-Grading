package com.example.service

import nl.siegmann.epublib.domain.Book
import nl.siegmann.epublib.epub.EpubReader
import org.jsoup.Jsoup
import org.jsoup.nodes.Document
import org.jsoup.nodes.Element
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileInputStream
import java.io.InputStream
import java.nio.charset.StandardCharsets
import java.util.regex.Pattern
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream

/**
 * Data class representing an original printed page marker identified within an EPUB.
 * Preserves the exact physical page number, raw marker text, and character offset.
 */
data class EpubPageMarker(
    val pageNumber: Int,
    val rawMarker: String,
    val offsetInChapter: Int
)

/**
 * Data class representing a processed chapter or section in an EPUB book.
 */
data class ProcessedEpubChapter(
    val index: Int,
    val title: String,
    val plainText: String,
    val pageMarkers: List<EpubPageMarker> = emptyList(),
    val characterCount: Int = plainText.length,
    val arabicCharacterCount: Int = 0
) {
    /**
     * Finds text segment belonging to a specific printed page number within this chapter.
     */
    fun getTextForPage(pageNumber: Int): String? {
        val markerIndex = pageMarkers.indexOfFirst { it.pageNumber == pageNumber }
        if (markerIndex == -1) return null

        val startOffset = pageMarkers[markerIndex].offsetInChapter
        val endOffset = if (markerIndex + 1 < pageMarkers.size) {
            pageMarkers[markerIndex + 1].offsetInChapter
        } else {
            plainText.length
        }
        return if (startOffset in 0..plainText.length && endOffset in startOffset..plainText.length) {
            plainText.substring(startOffset, endOffset).trim()
        } else {
            null
        }
    }
}

/**
 * Data class representing a fully extracted and parsed EPUB book for research search.
 */
data class ProcessedEpubBook(
    val title: String,
    val author: String? = null,
    val language: String? = "ar",
    val chapters: List<ProcessedEpubChapter> = emptyList(),
    val totalCharacters: Int = 0,
    val totalArabicCharacters: Int = 0,
    val allPageMarkers: List<EpubPageMarker> = emptyList()
) {
    /**
     * Resolves which chapter and page offset contains a specific printed page.
     */
    fun findChapterForPage(pageNumber: Int): ProcessedEpubChapter? {
        return chapters.firstOrNull { chapter ->
            chapter.pageMarkers.any { it.pageNumber == pageNumber }
        }
    }

    /**
     * Resolves the text content corresponding to an original printed page number.
     */
    fun getTextByPrintedPage(pageNumber: Int): String? {
        val chapter = findChapterForPage(pageNumber) ?: return null
        return chapter.getTextForPage(pageNumber)
    }
}

/**
 * Match result when searching narrator mentions in the EPUB text.
 */
data class NarratorMentionSnippet(
    val chapterIndex: Int,
    val chapterTitle: String,
    val printedPageNumber: Int?,
    val snippet: String,
    val matchedTerm: String
)

/**
 * Service class to handle read-only EPUB file processing.
 *
 * Requirements:
 * 1. Extracts plain text with paragraph preservation and Arabic character fidelity.
 * 2. Identifies chapter headings from EPUB TOC and HTML heading elements (h1-h3, title).
 * 3. Preserves original printed page number markers (EPUB 3 pagebreaks & classical Arabic [ص: 123] notation).
 * 4. Strictly read-only: does not alter, write, or compress the original EPUB file.
 * 5. Uses epublib with resilient ZipInputStream fallback.
 */
class EpubProcessingService {

    companion object {
        // Arabic-Indic numeral translation map (٠-٩ -> 0-9)
        private val ARABIC_INDIC_DIGITS = mapOf(
            '٠' to '0', '١' to '1', '٢' to '2', '٣' to '3', '٤' to '4',
            '٥' to '5', '٦' to '6', '٧' to '7', '٨' to '8', '٩' to '9'
        )

        // Matches Arabic printed page markers in Islamic literature:
        // Examples: [ص: 123], [ص: ١٢٣], (ص: 123), [ص 123], صفحة 123, ص: 123
        private val ARABIC_PRINTED_PAGE_PATTERN = Pattern.compile(
            """(?:\[|\()?\s*ص(?:فحة)?\s*[:\.]?\s*([0-9\u0660-\u0669]+)\s*(?:\]|\))?""",
            Pattern.CASE_INSENSITIVE
        )

        // EPUB 3 pagebreak element pattern:
        // <span epub:type="pagebreak" id="page145" title="145"/>
        private val PAGE_ATTR_PATTERN = Pattern.compile(
            """(?:title|data-page|id)=["'](?:page_?|p-?)?([0-9\u0660-\u0669]+)["']""",
            Pattern.CASE_INSENSITIVE
        )

        // Arabic Unicode character ranges for statistical analysis
        private val ARABIC_CHAR_PATTERN = Pattern.compile(
            """[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"""
        )

        /**
         * Converts Arabic-Indic or Western digit string into standard Int.
         */
        fun parsePageNumber(raw: String?): Int? {
            if (raw.isNullOrBlank()) return null
            val sb = StringBuilder()
            for (ch in raw.trim()) {
                val mapped = ARABIC_INDIC_DIGITS[ch]
                when {
                    mapped != null -> sb.append(mapped)
                    ch.isDigit() -> sb.append(ch)
                }
            }
            return sb.toString().toIntOrNull()
        }
    }

    /**
     * Processes an EPUB file from a local File instance (read-only).
     */
    fun processEpub(file: File): ProcessedEpubBook {
        require(file.exists() && file.canRead()) { "EPUB file does not exist or cannot be read: ${file.absolutePath}" }
        FileInputStream(file).use { input ->
            return processEpub(input, fallbackTitle = file.nameWithoutExtension)
        }
    }

    /**
     * Processes an EPUB from a byte array (read-only).
     */
    fun processEpub(bytes: ByteArray, fallbackTitle: String = "Untitled"): ProcessedEpubBook {
        ByteArrayInputStream(bytes).use { input ->
            return processEpub(input, fallbackTitle = fallbackTitle)
        }
    }

    /**
     * Primary extraction method: processes an EPUB from an InputStream without modifying the source.
     */
    fun processEpub(inputStream: InputStream, fallbackTitle: String = "Untitled"): ProcessedEpubBook {
        // Read stream into byte buffer to allow epublib and zip fallback without consuming input
        val buffer = inputStream.readBytes()
        if (buffer.isEmpty()) {
            return ProcessedEpubBook(title = fallbackTitle)
        }

        return try {
            processWithEpubLib(buffer, fallbackTitle)
        } catch (t: Throwable) {
            // Fallback to resilient Zip stream extraction if epublib meets non-standard archive or missing runtime bindings
            processWithZipFallback(ByteArrayInputStream(buffer), fallbackTitle)
        }
    }

    /**
     * Primary parser using epublib-core and Jsoup.
     */
    private fun processWithEpubLib(buffer: ByteArray, fallbackTitle: String): ProcessedEpubBook {
        val epubReader = EpubReader()
        val book: Book = epubReader.readEpub(ByteArrayInputStream(buffer))

        val metadataTitle = book.title?.takeIf { it.isNotBlank() } ?: fallbackTitle
        val author = book.metadata?.authors?.firstOrNull()?.let { "${it.firstname ?: ""} ${it.lastname ?: ""}".trim() }
            ?.takeIf { it.isNotBlank() }
        val language = book.metadata?.language ?: "ar"

        val chapters = mutableListOf<ProcessedEpubChapter>()
        val allPageMarkers = mutableListOf<EpubPageMarker>()
        var chapterIndex = 1

        val spine = book.spine
        if (spine != null && spine.spineReferences.isNotEmpty()) {
            for (spineRef in spine.spineReferences) {
                val resource = spineRef.resource ?: continue
                val htmlBytes = resource.data ?: continue
                val htmlContent = String(htmlBytes, StandardCharsets.UTF_8)

                val chapter = extractChapterFromHtml(
                    htmlContent = htmlContent,
                    chapterIndex = chapterIndex,
                    defaultTitle = resource.title ?: "Chapter $chapterIndex"
                )

                if (chapter.plainText.isNotBlank()) {
                    chapters.add(chapter)
                    allPageMarkers.addAll(chapter.pageMarkers)
                    chapterIndex++
                }
            }
        }

        // If spine was empty, try reading from resources or fallback to Zip stream
        if (chapters.isEmpty()) {
            return processWithZipFallback(ByteArrayInputStream(buffer), fallbackTitle)
        }

        val totalChars = chapters.sumOf { it.characterCount }
        val totalArabicChars = chapters.sumOf { it.arabicCharacterCount }

        return ProcessedEpubBook(
            title = metadataTitle,
            author = author,
            language = language,
            chapters = chapters,
            totalCharacters = totalChars,
            totalArabicCharacters = totalArabicChars,
            allPageMarkers = allPageMarkers
        )
    }

    /**
     * Resilient fallback parser that directly reads the EPUB container using ZipInputStream.
     */
    private fun processWithZipFallback(inputStream: InputStream, fallbackTitle: String): ProcessedEpubBook {
        val chapters = mutableListOf<ProcessedEpubChapter>()
        val allPageMarkers = mutableListOf<EpubPageMarker>()
        var bookTitle = fallbackTitle
        var author: String? = null
        var chapterIndex = 1

        val htmlEntries = mutableListOf<Pair<String, ByteArray>>()

        ZipInputStream(inputStream).use { zis ->
            var entry: ZipEntry? = zis.nextEntry
            while (entry != null) {
                val name = entry.name.lowercase()
                if (name.endsWith(".xhtml") || name.endsWith(".html") || name.endsWith(".htm")) {
                    val bytes = zis.readBytes()
                    htmlEntries.add(entry.name to bytes)
                } else if (name.endsWith(".opf")) {
                    val opfBytes = zis.readBytes()
                    val opfDoc = Jsoup.parse(String(opfBytes, StandardCharsets.UTF_8))
                    val titleElem = opfDoc.selectFirst("dc|title, title")
                    if (titleElem != null && titleElem.text().isNotBlank()) {
                        bookTitle = titleElem.text().trim()
                    }
                    val creatorElem = opfDoc.selectFirst("dc|creator, creator")
                    if (creatorElem != null && creatorElem.text().isNotBlank()) {
                        author = creatorElem.text().trim()
                    }
                }
                zis.closeEntry()
                entry = zis.nextEntry
            }
        }

        // Sort HTML entries naturally
        htmlEntries.sortBy { it.first }

        for ((entryName, bytes) in htmlEntries) {
            val htmlContent = String(bytes, StandardCharsets.UTF_8)
            val chapter = extractChapterFromHtml(
                htmlContent = htmlContent,
                chapterIndex = chapterIndex,
                defaultTitle = entryName.substringAfterLast("/").substringBeforeLast(".")
            )

            if (chapter.plainText.isNotBlank()) {
                chapters.add(chapter)
                allPageMarkers.addAll(chapter.pageMarkers)
                chapterIndex++
            }
        }

        val totalChars = chapters.sumOf { it.characterCount }
        val totalArabicChars = chapters.sumOf { it.arabicCharacterCount }

        return ProcessedEpubBook(
            title = bookTitle,
            author = author,
            language = "ar",
            chapters = chapters,
            totalCharacters = totalChars,
            totalArabicCharacters = totalArabicChars,
            allPageMarkers = allPageMarkers
        )
    }

    /**
     * Extracts plain text, detects chapter headings, and preserves page markers from an HTML document.
     */
    fun extractChapterFromHtml(
        htmlContent: String,
        chapterIndex: Int,
        defaultTitle: String
    ): ProcessedEpubChapter {
        val document: Document = Jsoup.parse(htmlContent)

        // 1. Identify chapter heading
        val chapterTitle = extractChapterHeading(document) ?: defaultTitle

        // 2. Identify page markers and extract plain text while preserving offsets
        val (plainText, pageMarkers) = extractTextWithPageMarkers(document)

        // 3. Count Arabic characters
        val arabicCount = countArabicCharacters(plainText)

        return ProcessedEpubChapter(
            index = chapterIndex,
            title = chapterTitle,
            plainText = plainText,
            pageMarkers = pageMarkers,
            characterCount = plainText.length,
            arabicCharacterCount = arabicCount
        )
    }

    /**
     * Identifies the primary chapter heading using priority tag order:
     * 1. <h1>
     * 2. <h2>
     * 3. <h3>
     * 4. <title>
     * 5. Elements with class containing "chapter" or "title"
     */
    fun extractChapterHeading(document: Document): String? {
        val headingTags = listOf("h1", "h2", "h3", ".chapter-title", ".chapter", ".title", "title")
        for (selector in headingTags) {
            val element = document.selectFirst(selector)
            if (element != null) {
                val text = element.text().trim()
                if (text.isNotBlank() && text.length <= 200) {
                    return text
                }
            }
        }
        return null
    }

    /**
     * Traverses the HTML DOM, converting block elements to newlines, extracting text,
     * and preserving exact page number markers.
     */
    private fun extractTextWithPageMarkers(document: Document): Pair<String, List<EpubPageMarker>> {
        val textBuilder = StringBuilder()
        val markers = mutableListOf<EpubPageMarker>()
        val seenPageNumbers = mutableSetOf<Int>()

        fun processElement(element: Element) {
            // Check if this element is an EPUB 3 pagebreak
            val isEpubPagebreak = element.attr("epub:type").equals("pagebreak", ignoreCase = true) ||
                    element.className().contains("pagebreak", ignoreCase = true) ||
                    element.className().contains("page-number", ignoreCase = true) ||
                    element.id().matches(Regex("""page[_-]?[0-9\u0660-\u0669]+""", RegexOption.IGNORE_CASE))

            if (isEpubPagebreak) {
                val rawNum = element.attr("title").takeIf { it.isNotBlank() }
                    ?: element.attr("data-page").takeIf { it.isNotBlank() }
                    ?: element.id().replace(Regex("[^0-9\u0660-\u0669]"), "")
                    ?: element.text().takeIf { it.isNotBlank() }

                val pageNum = parsePageNumber(rawNum)
                if (pageNum != null && pageNum !in seenPageNumbers) {
                    seenPageNumbers.add(pageNum)
                    markers.add(
                        EpubPageMarker(
                            pageNumber = pageNum,
                            rawMarker = element.outerHtml(),
                            offsetInChapter = textBuilder.length
                        )
                    )
                }
            }

            // Also check for inline text in child text nodes or inline markers
            for (node in element.childNodes()) {
                when (node) {
                    is org.jsoup.nodes.TextNode -> {
                        val text = node.text()
                        if (text.isNotBlank()) {
                            // Check for classical Arabic inline markers like [ص: 145]
                            val matcher = ARABIC_PRINTED_PAGE_PATTERN.matcher(text)
                            while (matcher.find()) {
                                val inlineNum = parsePageNumber(matcher.group(1))
                                if (inlineNum != null && inlineNum !in seenPageNumbers) {
                                    seenPageNumbers.add(inlineNum)
                                    markers.add(
                                        EpubPageMarker(
                                            pageNumber = inlineNum,
                                            rawMarker = matcher.group(0) ?: "",
                                            offsetInChapter = textBuilder.length + matcher.start()
                                        )
                                    )
                                }
                            }
                            textBuilder.append(text)
                        }
                    }
                    is Element -> {
                        val isBlock = node.isBlock
                        if (isBlock && textBuilder.isNotEmpty() && !textBuilder.endsWith("\n")) {
                            textBuilder.append("\n")
                        }
                        processElement(node)
                        if (isBlock && textBuilder.isNotEmpty() && !textBuilder.endsWith("\n")) {
                            textBuilder.append("\n")
                        }
                    }
                }
            }
        }

        val body = document.body() ?: document
        processElement(body)

        // Clean consecutive whitespace while preserving paragraph line breaks
        val cleanedText = cleanPreservedText(textBuilder.toString())
        return cleanedText to markers
    }

    /**
     * Cleans whitespace while preserving single and double linebreaks.
     */
    private fun cleanPreservedText(raw: String): String {
        return raw.lines()
            .map { it.trim().replace(Regex("[ \t]+"), " ") }
            .filter { it.isNotBlank() }
            .joinToString("\n\n")
    }

    /**
     * Counts characters in standard Arabic Unicode blocks.
     */
    private fun countArabicCharacters(text: String): Int {
        val matcher = ARABIC_CHAR_PATTERN.matcher(text)
        var count = 0
        while (matcher.find()) {
            count++
        }
        return count
    }

    /**
     * Searches for occurrences of a narrator or scholarly term within an extracted book.
     */
    fun searchNarratorMentions(book: ProcessedEpubBook, query: String): List<NarratorMentionSnippet> {
        if (query.isBlank()) return emptyList()
        val results = mutableListOf<NarratorMentionSnippet>()
        val cleanQuery = query.trim()

        for (chapter in book.chapters) {
            val text = chapter.plainText
            var index = text.indexOf(cleanQuery, ignoreCase = true)
            while (index != -1) {
                // Find nearest page marker before this index
                val printedPage = chapter.pageMarkers
                    .lastOrNull { it.offsetInChapter <= index }
                    ?.pageNumber

                // Extract snippet around match
                val snippetStart = (index - 60).coerceAtLeast(0)
                val snippetEnd = (index + cleanQuery.length + 60).coerceAtMost(text.length)
                val snippet = "..." + text.substring(snippetStart, snippetEnd).trim() + "..."

                results.add(
                    NarratorMentionSnippet(
                        chapterIndex = chapter.index,
                        chapterTitle = chapter.title,
                        printedPageNumber = printedPage,
                        snippet = snippet,
                        matchedTerm = cleanQuery
                    )
                )

                index = text.indexOf(cleanQuery, startIndex = index + cleanQuery.length, ignoreCase = true)
            }
        }
        return results
    }

    private fun Book.toByteStreamOrEmpty(): ByteArray {
        return try {
            val baos = java.io.ByteArrayOutputStream()
            nl.siegmann.epublib.epub.EpubWriter().write(this, baos)
            baos.toByteArray()
        } catch (e: Exception) {
            ByteArray(0)
        }
    }
}
