package com.example

import com.example.data.RawihRepository
import com.example.data.api.ApiClient
import com.example.model.*
import com.example.viewmodel.MainViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class RawihViewModelTest {

  private lateinit var viewModel: MainViewModel
  private val testDispatcher = UnconfinedTestDispatcher()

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
  fun testProductionRepository_hasNoHardcodedDemoDataByDefault() {
    val state = viewModel.uiState.value
    assertTrue("Production repository must start with empty narrators list until synced from backend", state.allNarrators.isEmpty())
    assertTrue("Production repository must start with empty books list until synced from backend", state.books.isEmpty())
    assertTrue("Production repository must start with empty search history", state.searchHistory.isEmpty())
    assertEquals(NavDestination.HOME, state.currentTab)
    assertEquals(ThemeMode.DARK, state.themeMode)
    assertEquals(0, state.libraryStats.canonicalBooksCount)
  }

  @Test
  fun testApiBaseUrlValidation_enforcesHttpsAndRejectsLocalhostInProduction() {
    // Production mode must accept valid HTTPS domain
    val validProd = ApiClient.validateBaseUrl("https://api.rawihgrading.org", enforceProductionRules = true)
    assertTrue("HTTPS domain must pass production validation", validProd.isSuccess)
    assertEquals("https://api.rawihgrading.org/", validProd.getOrNull())

    // Production mode must reject HTTP
    val httpInProd = ApiClient.validateBaseUrl("http://api.rawihgrading.org", enforceProductionRules = true)
    assertTrue("HTTP URL must be rejected in production", httpInProd.isFailure)

    // Production mode must reject emulator loopback 10.0.2.2 and localhost
    val loopbackInProd = ApiClient.validateBaseUrl("https://10.0.2.2:8000", enforceProductionRules = true)
    assertTrue("10.0.2.2 must be rejected in production", loopbackInProd.isFailure)

    val localhostInProd = ApiClient.validateBaseUrl("https://localhost:8000", enforceProductionRules = true)
    assertTrue("localhost must be rejected in production", localhostInProd.isFailure)

    // Development mode allows configurable LAN / emulator addresses
    val devUrl = ApiClient.validateBaseUrl("http://192.168.1.50:8000", enforceProductionRules = false)
    assertTrue("LAN HTTP address should be allowed in development mode", devUrl.isSuccess)
    assertEquals("http://192.168.1.50:8000/", devUrl.getOrNull())
  }

  @Test
  fun testUnauthorizedCallback_clearsSessionAndSetsErrorBanner() {
    ApiClient.setAuthToken("token_valid_123")
    ApiClient.onUnauthorizedCallback?.invoke()

    val state = viewModel.uiState.value
    assertEquals(false, state.userProfile?.isLoggedIn)
    assertNotNull("Network error banner should be populated on 401 session expiry", state.networkError)
    assertTrue(state.networkError!!.contains("401"))
  }

  @Test
  fun testLanguageSwitching_andRtlSupport() {
    viewModel.setLanguage(Language.ARABIC)
    val arabicState = viewModel.uiState.value
    assertEquals(Language.ARABIC, arabicState.currentLanguage)
    assertTrue("Arabic must have RTL layout enabled", arabicState.currentLanguage.isRtl)

    viewModel.setLanguage(Language.ROMAN_URDU)
    val urduState = viewModel.uiState.value
    assertEquals(Language.ROMAN_URDU, urduState.currentLanguage)
    assertFalse("Roman Urdu is LTR", urduState.currentLanguage.isRtl)
  }

  @Test
  fun testSearchFiltering_andBookmarkToggleWithSyncedData() {
    val syncedNarrators = listOf(
      Narrator(
        id = "n_malik",
        nameArabic = "مالك بن أنس",
        nameEnglish = "Malik ibn Anas",
        kunya = "أبو عبد الله",
        generation = "Tabi' al-Tabi'in",
        generationArabic = "أتباع التابعين",
        overallGradeArabic = "ثقة ثبت",
        overallGradeEnglish = "Thiqah Thabt",
        overallGradeRomanUrdu = "Thiqah Thabt",
        deathYearHijri = 179,
        biographyEnglish = "Imam of Medina.",
        biographyArabic = "إمام دار الهجرة.",
        biographyRomanUrdu = "Imam Dar al-Hijrah.",
        isBookmarked = false,
        evaluations = emptyList()
      )
    )
    RawihRepository.resetStateForTesting(narrators = syncedNarrators)

    viewModel.updateSearchQuery("Malik")
    val state = viewModel.uiState.value
    assertEquals(1, state.filteredNarrators.size)
    assertEquals("n_malik", state.filteredNarrators.first().id)

    viewModel.toggleBookmark("n_malik")
    assertTrue("Narrator should be bookmarked after toggle", viewModel.uiState.value.allNarrators.first().isBookmarked)
  }

  @Test
  fun testPhysicalDeviceConnectivityAndFirebaseAuthValidation() {
    // Physical device connecting to Cloud Run production HTTPS endpoint
    val cloudRunRes = RawihRepository.updateBaseUrl(
      "https://rawihgrading-api-prod.a.run.app",
      enforceProductionRules = true
    )
    assertTrue("Cloud Run HTTPS URL must be accepted for physical devices", cloudRunRes.isSuccess)
    assertEquals("https://rawihgrading-api-prod.a.run.app/", ApiClient.getBaseUrl())

    // Physical device connecting to workstation LAN IP during development
    val lanRes = RawihRepository.updateBaseUrl(
      "http://192.168.1.100:8000",
      enforceProductionRules = false
    )
    assertTrue("Workstation LAN IP must be accepted in development mode", lanRes.isSuccess)
    assertEquals("http://192.168.1.100:8000/", ApiClient.getBaseUrl())

    // Release mode must reject private LAN addresses even over HTTPS
    val lanInRelease = RawihRepository.updateBaseUrl(
      "https://192.168.1.100:8000",
      enforceProductionRules = true
    )
    assertTrue("Private LAN address must be rejected in release builds", lanInRelease.isFailure)

    val classBInRelease = RawihRepository.updateBaseUrl(
      "https://172.16.0.10:8000",
      enforceProductionRules = true
    )
    assertTrue("172.16.x.x private LAN address must be rejected in release builds", classBInRelease.isFailure)
  }

  @Test
  fun testBookProcessingStatusAndEmptyPdfUploadValidation() {
    val booksWithStatus = listOf(
      IslamicBook(
        id = "tahdhib_al_kamal",
        titleArabic = "تهذيب الكمال",
        titleEnglish = "Tahdhib al-Kamal",
        titleRomanUrdu = "Tahdhib al-Kamal",
        authorArabic = "المزي",
        authorEnglish = "Al-Mizzi",
        deathYearHijri = 742,
        totalVolumes = 35,
        verifiedTextPdf = true,
        descriptionEnglish = "Biographical lexicon.",
        descriptionArabic = "كتاب في التراجم.",
        descriptionRomanUrdu = "Kitab fi al-Tarajim.",
        processingStatus = "READY"
      )
    )
    RawihRepository.resetStateForTesting(books = booksWithStatus)
    assertEquals("READY", viewModel.uiState.value.books.first().processingStatus)

    // Uploading empty bytes must fail immediately with a visible error message
    viewModel.uploadPdfVolume(
      bookId = "tahdhib_al_kamal",
      volumeNumber = 1,
      titleArabic = "تهذيب الكمال",
      titleEnglish = "Tahdhib al-Kamal",
      authorArabic = "المزي",
      authorEnglish = "Al-Mizzi",
      filename = "vol1.pdf",
      pdfBytes = ByteArray(0)
    )
    assertNotNull("Empty PDF upload should populate uploadStatusMessage", viewModel.uiState.value.uploadStatusMessage)
    assertTrue(viewModel.uiState.value.uploadStatusMessage!!.contains("empty", ignoreCase = true))
  }

  @Test
  fun testHttpErrorFormattingAndUnconfiguredUrlProtection() {
    // Verify HTTP 400, 401, 403, 404, 413, 422, and 500 error messages
    assertTrue(RawihRepository.formatHttpError(400, "PDF upload").contains("400"))
    assertTrue(RawihRepository.formatHttpError(401, "PDF upload").contains("401"))
    assertTrue(RawihRepository.formatHttpError(403, "PDF upload").contains("403"))
    assertTrue(RawihRepository.formatHttpError(404, "PDF upload").contains("404"))
    assertTrue(RawihRepository.formatHttpError(413, "PDF upload").contains("413"))
    assertTrue(RawihRepository.formatHttpError(422, "PDF upload").contains("422"))
    assertTrue(RawihRepository.formatHttpError(500, "PDF upload").contains("500"))

    // Verify placeholder/invalid URLs are rejected in both debug and release modes
    val invalidPlaceholder = ApiClient.validateBaseUrl("https://unconfigured-backend.invalid/", enforceProductionRules = false)
    assertTrue("unconfigured-backend.invalid must be rejected", invalidPlaceholder.isFailure)

    val sentinelRejected = ApiClient.validateBaseUrl(ApiClient.UNCONFIGURED_SENTINEL, enforceProductionRules = false)
    assertTrue("UNCONFIGURED_API_BASE_URL sentinel must be rejected", sentinelRejected.isFailure)
  }

  @Test
  fun testIndexingJobStatusAndOcrMetadataDeserialization() {
    val moshi = com.squareup.moshi.Moshi.Builder().build()
    val jobAdapter = moshi.adapter(com.example.data.api.ApiIndexJobStatus::class.java)
    val jobJson = """
      {
        "id": "job_ocr_145",
        "book_id": "book_scanned_jarh_1",
        "volume_id": "vol_1",
        "status": "completed",
        "retry_count": 1,
        "max_retries": 3,
        "total_pages_detected": 10,
        "pages_processed": 10,
        "ocr_pages_processed": 8,
        "pages_needing_manual_review": 1,
        "statements_extracted": 14,
        "overall_quality_score": 88,
        "started_at": "2026-11-10T09:00:00Z",
        "completed_at": "2026-11-10T09:01:15Z"
      }
    """.trimIndent()

    val parsedJob = jobAdapter.fromJson(jobJson)!!
    assertEquals("job_ocr_145", parsedJob.id)
    assertEquals("completed", parsedJob.status)
    assertEquals(1, parsedJob.retryCount)
    assertEquals(3, parsedJob.maxRetries)
    assertEquals(8, parsedJob.ocrPagesProcessed)
    assertEquals(1, parsedJob.pagesNeedingManualReview)

    val statusAdapter = moshi.adapter(com.example.data.api.ApiBookStatusResponse::class.java)
    val statusJson = """
      {
        "book_id": "book_scanned_jarh_1",
        "title_arabic": "الجرح والتعديل",
        "title_english": "Al-Jarh wa al-Ta'dil",
        "processing_status": "READY",
        "latest_job_id": "job_ocr_145",
        "job_status": "completed",
        "ocr_pages_processed": 8,
        "pages_needing_manual_review": 1,
        "volumes": [
          {
            "id": "vol_1",
            "book_id": "book_scanned_jarh_1",
            "volume_number": 1,
            "processing_status": "READY",
            "total_pages": 10
          }
        ]
      }
    """.trimIndent()

    val parsedBookStatus = statusAdapter.fromJson(statusJson)!!
    assertEquals("READY", parsedBookStatus.processingStatus)
    assertEquals("job_ocr_145", parsedBookStatus.latestJobId)
    assertEquals("completed", parsedBookStatus.jobStatus)
    assertEquals(8, parsedBookStatus.ocrPagesProcessed)
    assertEquals(1, parsedBookStatus.pagesNeedingManualReview)
    assertEquals("READY", parsedBookStatus.volumes.first().processingStatus)
  }

  @Test
  fun testEpubAndLibraryPdfValidation_andRelativeStreamUrlResolution() {
    // 1. Empty EPUB bytes rejected with clear status message
    viewModel.uploadEpubForSearch(
      bookId = "tahdhib_al_kamal",
      volumeNumber = 1,
      titleArabic = "تهذيب الكمال",
      titleEnglish = "Tahdhib al-Kamal",
      authorArabic = "المزي",
      authorEnglish = "Al-Mizzi",
      filename = "tahdhib.epub",
      epubBytes = ByteArray(0)
    )
    assertNotNull(viewModel.uiState.value.uploadStatusMessage)
    assertTrue(viewModel.uiState.value.uploadStatusMessage!!.contains("empty", ignoreCase = true))

    // 2. Empty Customer Library PDF rejected with clear status message
    viewModel.uploadLibraryPdfVolume(
      bookId = "tahdhib_al_kamal",
      volumeNumber = 1,
      titleArabic = "تهذيب الكمال",
      titleEnglish = "Tahdhib al-Kamal",
      authorArabic = "المزي",
      authorEnglish = "Al-Mizzi",
      filename = "tahdhib.pdf",
      pdfBytes = ByteArray(0)
    )
    assertNotNull(viewModel.uiState.value.uploadStatusMessage)
    assertTrue(viewModel.uiState.value.uploadStatusMessage!!.contains("empty", ignoreCase = true))

    // 3. ApiEpubUploadResponse Moshi deserialization
    val moshi = com.squareup.moshi.Moshi.Builder().build()
    val epubAdapter = moshi.adapter(com.example.data.api.ApiEpubUploadResponse::class.java)
    val epubJson = """
      {
        "book_id": "tahdhib_al_kamal",
        "volume_id": "vol_1",
        "volume_number": 1,
        "title_arabic": "تهذيب الكمال",
        "title_english": "Tahdhib al-Kamal",
        "author_arabic": "المزي",
        "author_english": "Al-Mizzi",
        "total_pages_indexed": 450,
        "chapters_indexed": 12,
        "narrators_matched": 30,
        "statements_extracted": 85,
        "citations_recorded": 85,
        "storage_backend": "google_drive",
        "status": "INDEXED"
      }
    """.trimIndent()
    val parsedEpub = epubAdapter.fromJson(epubJson)!!
    assertEquals("tahdhib_al_kamal", parsedEpub.bookId)
    assertEquals(450, parsedEpub.totalPagesIndexed)
    assertEquals("google_drive", parsedEpub.storageBackend)

    // 4. Relative Google Drive stream URL resolves cleanly against Render HTTPS base URL
    RawihRepository.updateBaseUrl("https://rawih-grading.onrender.com", enforceProductionRules = true)
    val resolvedUrl = ApiClient.resolvePdfDownloadUrl(
      bookId = "tahdhib_al_kamal",
      volumeNumber = 2,
      rawPdfUrl = "/api/v1/books/tahdhib_al_kamal/volumes/2/stream.pdf#page=14"
    )
    assertTrue(resolvedUrl.isSuccess)
    assertEquals(
      "https://rawih-grading.onrender.com/api/v1/books/tahdhib_al_kamal/volumes/2/stream.pdf",
      resolvedUrl.getOrNull()
    )
  }

  @Test
  fun testArabicNormalizer_matchesPythonNormalizerExactly() {
    val raw = "  أَحْمَـــدُ\u200f  بْنُ  إِبْرَاهِيمَ  الْأَصْبَحِيُّ  عَلَى  طَرِيقَةِ  السُّنَّةِ  "
    assertEquals(
      "احمد بن ابراهيم الاصبحي علي طريقه السنه",
      com.example.util.ArabicNormalizer.normalize(raw)
    )
    assertEquals(
      "ادم اسلام احمد اسم موسي رحمه كتاب",
      com.example.util.ArabicNormalizer.normalize("آدم إسلام أحمد ٱسم موسى رحمة کتاب")
    )
    assertEquals("", com.example.util.ArabicNormalizer.normalize("   \t\n  "))
  }

  @Test
  fun testDynamicIndexedBooks_startsEmptyAndFiltersDeterministically() {
    val initialState = viewModel.uiState.value
    assertTrue("indexedBooks must start empty with zero hardcoded books", initialState.indexedBooks.isEmpty())
    assertNull("selectedBookTitleFilter must default to null (All Indexed Books)", initialState.selectedBookTitleFilter)

    val dynamicBooks = listOf(
      IndexedBookInfo(bookTitle = "التاريخ الكبير", volumes = listOf("1", "2"), totalEntries = 1420),
      IndexedBookInfo(bookTitle = "تهذيب الكمال", volumes = listOf("1"), totalEntries = 890)
    )
    RawihRepository.resetStateForTesting(indexedBooks = dynamicBooks)

    assertEquals(2, viewModel.uiState.value.indexedBooks.size)
    viewModel.selectBookTitleFilter("التاريخ الكبير")
    assertEquals("التاريخ الكبير", viewModel.uiState.value.selectedBookTitleFilter)
    viewModel.selectBookTitleFilter(null)
    assertNull(viewModel.uiState.value.selectedBookTitleFilter)
  }

  @Test
  fun testVerbatimGradingBadges_detectsOnlyAttestedTermsWithoutHallucination() {
    val thiqahBadges = com.example.ui.components.detectVerbatimGradingBadges(
      "مالك بن أنس: إمام دار الهجرة ثقة ثبت حجة"
    )
    assertTrue(
      "Expected longest-match Thiqah Thabt Hujjah badge, got: ${thiqahBadges.map { it.labelEnglish }}",
      thiqahBadges.any { it.labelEnglish == "Thiqah Thabt Hujjah" }
    )
    assertEquals(com.example.ui.components.GradingBadgeSeverity.HIGH_TRUST, thiqahBadges.first().severity)

    val daifBadges = com.example.ui.components.detectVerbatimGradingBadges(
      "قال النسائي: ضعيف الحديث متروك"
    )
    assertTrue(
      "Expected longest-match Da'if al-Hadith badge, got: ${daifBadges.map { it.labelEnglish }}",
      daifBadges.any { it.labelEnglish == "Da'if al-Hadith" }
    )
    assertTrue(daifBadges.any { it.labelEnglish == "Matruk" })

    val neutralBadges = com.example.ui.components.detectVerbatimGradingBadges(
      "روى عن أهل المدينة وسكن الكوفة"
    )
    assertTrue("Neutral text without Jarh/Ta'dil terms must not fabricate badges", neutralBadges.isEmpty())
  }

  @Test
  fun testDeterministicSearchAndIndexedBooksMoshiDeserialization() {
    val moshi = com.squareup.moshi.Moshi.Builder().build()

    val searchAdapter = moshi.adapter(com.example.data.api.ApiDeterministicSearchResponse::class.java)
    val searchJson = """
      {
        "query": "مالك بن أنس",
        "normalized_query": "مالك بن انس",
        "book_title": "التاريخ الكبير",
        "total_count": 1,
        "execution_time_ms": 14.2,
        "limit": 25,
        "offset": 0,
        "citations": [
          {
            "id": 901,
            "narrator_id": 42,
            "book_title": "التاريخ الكبير",
            "edition": "دائرة المعارف العثمانية",
            "volume": "7",
            "page": "310",
            "entry_no": "4512",
            "heading_display": "4512 - مالك بن أنس",
            "body_display": "إمام دار الهجرة ثقة ثبت حجة.",
            "drive_url": "https://drive.google.com/file/d/abc123/view",
            "match_score": 10.0
          }
        ]
      }
    """.trimIndent()
    val parsed = searchAdapter.fromJson(searchJson)!!
    assertEquals(1, parsed.totalCount)
    assertEquals("مالك بن انس", parsed.normalizedQuery)
    assertEquals(1, parsed.citations.size)
    assertEquals("4512", parsed.citations.first().entryNo)
    assertEquals(10.0, parsed.citations.first().matchScore, 0.001)
    assertEquals("https://drive.google.com/file/d/abc123/view", parsed.citations.first().driveUrl)

    val indexedAdapter = moshi.adapter(com.example.data.api.ApiIndexedBook::class.java)
    val indexedBook = indexedAdapter.fromJson(
      """{"book_title":"التاريخ الكبير","volumes":["1","2"],"total_entries":512}"""
    )!!
    assertEquals("التاريخ الكبير", indexedBook.bookTitle)
    assertEquals(listOf("1", "2"), indexedBook.volumes)
    assertEquals(512, indexedBook.totalEntries)
  }
}

