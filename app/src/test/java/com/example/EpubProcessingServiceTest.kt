package com.example

import com.example.service.EpubProcessingService
import com.example.service.ProcessedEpubBook
import com.example.service.ProcessedEpubChapter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.nio.charset.StandardCharsets
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

class EpubProcessingServiceTest {

    private val service = EpubProcessingService()

    @Test
    fun testParsePageNumber_westernAndArabicIndic() {
        assertEquals(145, EpubProcessingService.parsePageNumber("145"))
        assertEquals(145, EpubProcessingService.parsePageNumber("١٤٥"))
        assertEquals(230, EpubProcessingService.parsePageNumber("  ص: ٢٣٠  "))
        assertEquals(54, EpubProcessingService.parsePageNumber("page-54"))
        assertEquals(null, EpubProcessingService.parsePageNumber(""))
        assertEquals(null, EpubProcessingService.parsePageNumber(null))
    }

    @Test
    fun testExtractChapterHeading_priorityTags() {
        val htmlH1 = """
            <html>
                <head><title>Document Title</title></head>
                <body>
                    <h1>باب في ترجمة مالك بن أنس الإمام</h1>
                    <p>قال البخاري في التاريخ الكبير...</p>
                </body>
            </html>
        """.trimIndent()

        val chapter = service.extractChapterFromHtml(htmlH1, 1, "Default Chapter")
        assertEquals("باب في ترجمة مالك بن أنس الإمام", chapter.title)
        assertTrue(chapter.plainText.contains("قال البخاري في التاريخ الكبير"))
        assertTrue(chapter.arabicCharacterCount > 20)
    }

    @Test
    fun testPreservePageNumberMarkers_epub3AndArabicNotation() {
        val htmlWithMarkers = """
            <html xmlns:epub="http://www.idpf.org/2007/ops">
                <body>
                    <h2>طبقات المحدثين</h2>
                    <span epub:type="pagebreak" id="page100" title="100"/>
                    <p>حدثنا سفيان بن عيينة قال: سمعت الزهري يقول ما رأيت مثل مالك بن أنس قط.</p>
                    <span epub:type="pagebreak" id="page101" title="101"/>
                    <p>وقال يحيى بن معين: مالك بن أنس ثقة مأمون حجة في الحديث [ص: 102].</p>
                </body>
            </html>
        """.trimIndent()

        val chapter = service.extractChapterFromHtml(htmlWithMarkers, 1, "Tabawat")
        assertEquals("طبقات المحدثين", chapter.title)

        // Markers 100, 101, and 102 must be preserved
        val markerNumbers = chapter.pageMarkers.map { it.pageNumber }
        assertTrue("Expected page 100 to be preserved", markerNumbers.contains(100))
        assertTrue("Expected page 101 to be preserved", markerNumbers.contains(101))
        assertTrue("Expected page 102 to be preserved", markerNumbers.contains(102))

        val textPage100 = chapter.getTextForPage(100)
        assertNotNull(textPage100)
        assertTrue(textPage100!!.contains("سفيان بن عيينة"))
    }

    @Test
    fun testProcessEpub_inMemoryZipArchive_preservesOriginal() {
        // Construct a synthetic minimal EPUB in memory
        val baos = ByteArrayOutputStream()
        ZipOutputStream(baos).use { zos ->
            // 1. mimetype
            zos.putNextEntry(ZipEntry("mimetype"))
            zos.write("application/epub+zip".toByteArray(StandardCharsets.US_ASCII))
            zos.closeEntry()

            // 2. OPF package metadata
            zos.putNextEntry(ZipEntry("OEBPS/content.opf"))
            val opfContent = """
                <?xml version="1.0" encoding="utf-8"?>
                <package xmlns="http://www.idpf.org/2007/opf" version="3.0">
                    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
                        <dc:title>تهذيب التهذيب</dc:title>
                        <dc:creator>ابن حجر العسقلاني</dc:creator>
                        <dc:language>ar</dc:language>
                    </metadata>
                </package>
            """.trimIndent()
            zos.write(opfContent.toByteArray(StandardCharsets.UTF_8))
            zos.closeEntry()

            // 3. Chapter XHTML with printed page markers
            zos.putNextEntry(ZipEntry("OEBPS/chapter01.xhtml"))
            val xhtmlContent = """
                <?xml version="1.0" encoding="utf-8"?>
                <!DOCTYPE html>
                <html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
                    <head><title>المقدمة</title></head>
                    <body>
                        <h1>مقدمة الحافظ ابن حجر العسقلاني</h1>
                        <span epub:type="pagebreak" title="1"/>
                        <p>بسم الله الرحمن الرحيم الحمد لله رب العالمين وصلى الله على محمد وآله.</p>
                        <span epub:type="pagebreak" title="2"/>
                        <p>أما بعد فهذا مختصر كتاب تهذيب الكمال في أسماء الرجال للحافظ المزي [ص: 3].</p>
                    </body>
                </html>
            """.trimIndent()
            zos.write(xhtmlContent.toByteArray(StandardCharsets.UTF_8))
            zos.closeEntry()
        }

        val originalBytes = baos.toByteArray()
        val originalCopy = originalBytes.clone()

        // Process EPUB
        val processedBook: ProcessedEpubBook = service.processEpub(originalBytes)

        // Verify book metadata
        assertEquals("تهذيب التهذيب", processedBook.title)
        assertEquals("ابن حجر العسقلاني", processedBook.author)
        assertEquals(1, processedBook.chapters.size)

        val chapter = processedBook.chapters.first()
        assertEquals("مقدمة الحافظ ابن حجر العسقلاني", chapter.title)
        assertTrue(chapter.arabicCharacterCount > 30)

        // Verify page markers preserved
        val markerPages = chapter.pageMarkers.map { it.pageNumber }
        assertTrue(markerPages.contains(1))
        assertTrue(markerPages.contains(2))
        assertTrue(markerPages.contains(3))

        // Verify narrator search helper
        val searchResults = service.searchNarratorMentions(processedBook, "المزي")
        assertEquals(1, searchResults.size)
        assertEquals("مقدمة الحافظ ابن حجر العسقلاني", searchResults.first().chapterTitle)
        assertEquals(2, searchResults.first().printedPageNumber)

        // CRITICAL: Guarantee original input bytes were untouched and identical
        assertTrue("Input bytes must not be modified", originalBytes.contentEquals(originalCopy))
    }
}
