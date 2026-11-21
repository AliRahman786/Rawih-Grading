package com.example

import com.example.data.RawihRepository
import com.example.data.api.ApiClient
import com.example.data.api.ApiCustomerBook
import com.example.model.CustomerLibraryBook
import com.example.model.CustomerLibraryBookVolume
import com.example.viewmodel.MainViewModel
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import java.io.File

@OptIn(ExperimentalCoroutinesApi::class)
class DigitalLibraryTest {

  private val testDispatcher = UnconfinedTestDispatcher()
  private lateinit var viewModel: MainViewModel

  @Before
  fun setUp() {
    Dispatchers.setMain(testDispatcher)
    RawihRepository.resetStateForTesting()
    ApiClient.resetToDefaultBaseUrl()
    ApiClient.setAuthToken(null)
    viewModel = MainViewModel()
  }

  @After
  fun tearDown() {
    Dispatchers.resetMain()
  }

  @Test
  fun testCustomerLibraryBackendJsonDeserialization() {
    val moshi = Moshi.Builder()
      .add(KotlinJsonAdapterFactory())
      .build()
    val adapter = moshi.adapter(ApiCustomerBook::class.java)

    val backendJson = """
      {
        "book_id": "mizan_al_itidal",
        "title_arabic": "ميزان الاعتدال",
        "title_english": "Mizan al-I'tidal",
        "author_arabic": "شمس الدين الذهبي",
        "author_english": "Al-Dhahabi",
        "death_year_hijri": 748,
        "description": "Classical Jarh wa Ta'dil compendium",
        "total_volumes": 4,
        "has_pdf_copies": true,
        "available_volumes": [
          {
            "volume_number": 1,
            "volume_title": "Volume 1",
            "total_pages": 612,
            "file_size_bytes": 14680064,
            "pdf_sha256": "abc123def456",
            "original_filename": "mizan_vol1.pdf",
            "gcs_object_name": "digital-library/mizan_al_itidal/vol_1/mizan_vol1.pdf",
            "pdf_url": "https://storage.googleapis.com/rawih-bucket/digital-library/mizan_al_itidal/vol_1/mizan_vol1.pdf?X-Goog-Signature=sig#page=1",
            "has_pdf": true
          }
        ]
      }
    """.trimIndent()

    val parsed = adapter.fromJson(backendJson)!!
    assertEquals("mizan_al_itidal", parsed.bookId)
    assertEquals("Mizan al-I'tidal", parsed.titleEnglish)
    assertEquals(1, parsed.availableVolumes.size)

    val vol = parsed.availableVolumes.first()
    assertEquals(1, vol.volumeNumber)
    assertEquals(612, vol.totalPages)
    assertEquals(14680064L, vol.fileSizeBytes)
    assertEquals(true, vol.hasPdf)
    assertEquals("mizan_vol1.pdf", vol.originalFilename)
    assertTrue(vol.pdfUrl!!.startsWith("https://storage.googleapis.com/"))
  }

  @Test
  fun testDigitalLibraryVolumeFlatteningAndViewerStateSelection() {
    val books = listOf(
      CustomerLibraryBook(
        bookId = "tahdhib",
        titleArabic = "تهذيب التهذيب",
        titleEnglish = "Tahdhib al-Tahdhib",
        authorArabic = "ابن حجر العسقلاني",
        authorEnglish = "Ibn Hajar al-Asqalani",
        deathYearHijri = 852,
        totalVolumes = 2,
        availablePdfVolumesCount = 2,
        volumes = listOf(
          CustomerLibraryBookVolume(
            volumeId = "tahdhib_vol_2",
            volumeNumber = 2,
            volumeTitle = "Volume 2",
            totalPages = 450,
            fileSizeFormatted = "18.2 MB",
            pdfAvailable = true,
            processingStatus = "STORED_IN_LIBRARY",
            pdfUrl = "/api/v1/books/tahdhib/volumes/2/stream.pdf"
          ),
          CustomerLibraryBookVolume(
            volumeId = "tahdhib_vol_1",
            volumeNumber = 1,
            volumeTitle = "Volume 1",
            totalPages = 510,
            fileSizeFormatted = "20.5 MB",
            pdfAvailable = true,
            processingStatus = "STORED_IN_LIBRARY",
            pdfUrl = "/api/v1/books/tahdhib/volumes/1/stream.pdf"
          ),
          CustomerLibraryBookVolume(
            volumeId = "tahdhib_vol_3",
            volumeNumber = 3,
            volumeTitle = "Volume 3 (EPUB only)",
            totalPages = 0,
            fileSizeFormatted = "PDF",
            pdfAvailable = false,
            processingStatus = "EPUB_INDEXED"
          )
        )
      )
    )

    RawihRepository.resetStateForTesting(customerLibrary = books)
    val state = viewModel.uiState.value

    // Only PDF-available volumes should appear, sorted by volumeNumber
    assertEquals(2, state.digitalLibraryVolumes.size)
    assertEquals(1, state.digitalLibraryVolumes[0].volumeNumber)
    assertEquals(2, state.digitalLibraryVolumes[1].volumeNumber)

    // Opening a selected volume populates activePdfDocument
    viewModel.openDigitalLibraryPdf(state.digitalLibraryVolumes[0], startPage = 12)
    val activeDoc = viewModel.uiState.value.activePdfDocument
    assertNotNull(activeDoc)
    assertEquals("tahdhib", activeDoc!!.bookId)
    assertEquals(1, activeDoc.volumeNumber)
    assertEquals(12, activeDoc.initialPageNumber)
    assertEquals("/api/v1/books/tahdhib/volumes/1/stream.pdf", activeDoc.pdfUrl)

    // Dismissing clears activePdfDocument
    viewModel.dismissDigitalLibraryPdf()
    assertNull(viewModel.uiState.value.activePdfDocument)
  }

  @Test
  fun testPdfUrlResolutionAndPdfMagicHeaderValidation() {
    ApiClient.setBaseUrl("https://api.rawihgrading.org", enforceProductionRules = true)

    // Signed GCS URL should preserve HTTPS URL while stripping #page fragment
    val signedRes = ApiClient.resolvePdfDownloadUrl(
      bookId = "mizan",
      volumeNumber = 1,
      rawPdfUrl = "https://storage.googleapis.com/bucket/digital-library/mizan/vol_1/mizan.pdf?sig=123#page=45"
    )
    assertTrue(signedRes.isSuccess)
    assertEquals(
      "https://storage.googleapis.com/bucket/digital-library/mizan/vol_1/mizan.pdf?sig=123",
      signedRes.getOrNull()
    )

    // Relative backend URL should resolve against configured API base URL
    val relativeRes = ApiClient.resolvePdfDownloadUrl(
      bookId = "mizan",
      volumeNumber = 2,
      rawPdfUrl = "/api/v1/books/mizan/volumes/2/stream.pdf#page=1"
    )
    assertTrue(relativeRes.isSuccess)
    assertEquals(
      "https://api.rawihgrading.org/api/v1/books/mizan/volumes/2/stream.pdf",
      relativeRes.getOrNull()
    )

    // Validate PDF magic header detection
    val validTmp = File.createTempFile("valid_test", ".pdf")
    val invalidTmp = File.createTempFile("invalid_test", ".pdf")
    try {
      validTmp.writeBytes("%PDF-1.4\n1 0 obj\n<<>>\nendobj\n".toByteArray())
      invalidTmp.writeBytes("<html><body>404 Not Found</body></html>".toByteArray())
      assertTrue(ApiClient.isValidPdfFile(validTmp))
      assertFalse(ApiClient.isValidPdfFile(invalidTmp))
    } finally {
      validTmp.delete()
      invalidTmp.delete()
    }
  }
}
