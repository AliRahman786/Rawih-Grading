package com.example.data.api

import okhttp3.MultipartBody
import okhttp3.RequestBody
import retrofit2.Response
import retrofit2.http.*

interface RawihApiService {

  // -------------------------------------------------------------
  // Health & Connectivity Verification API
  // -------------------------------------------------------------
  @GET("health")
  suspend fun pingRootHealth(): Response<ApiHealthResponse>

  @GET("api/v1/health")
  suspend fun checkHealth(): Response<ApiHealthResponse>

  // -------------------------------------------------------------
  // Authentication API
  // -------------------------------------------------------------
  @POST("api/v1/auth/login")
  suspend fun login(@Body body: LoginRequestDto): Response<AuthTokenDto>

  @POST("api/v1/auth/register")
  suspend fun register(@Body body: RegisterRequestDto): Response<AuthTokenDto>

  @POST("api/v1/auth/firebase")
  suspend fun loginWithFirebase(@Body body: FirebaseAuthRequestDto): Response<AuthTokenDto>

  @GET("api/v1/auth/me")
  suspend fun getCurrentUser(): Response<ApiUser>

  // -------------------------------------------------------------
  // Narrators & Multi-parameter Search API
  // -------------------------------------------------------------
  @GET("api/v1/narrators")
  suspend fun listNarrators(
    @Query("q") query: String? = null,
    @Query("tabaqah") tabaqah: String? = null,
    @Query("skip") skip: Int = 0,
    @Query("limit") limit: Int = 50
  ): Response<List<ApiNarrator>>

  @GET("api/v1/narrators/{id}")
  suspend fun getNarratorDetail(
    @Path("id") id: String
  ): Response<ApiNarrator>

  @GET("api/v1/search")
  suspend fun searchDeterministicCitations(
    @Query("q") query: String,
    @Query("book_title") bookTitle: String? = null,
    @Query("volume") volume: String? = null,
    @Query("limit") limit: Int = 25,
    @Query("offset") offset: Int = 0
  ): Response<ApiDeterministicSearchResponse>

  @GET("api/v1/search")
  suspend fun searchNarrators(
    @Query("q") query: String,
    @Query("book_id") bookId: String? = null,
    @Query("scholar_name") scholarName: String? = null,
    @Query("narrator_id") narratorId: String? = null,
    @Query("assessment_type") assessmentType: String? = null,
    @Query("volume_number") volumeNumber: Int? = null,
    @Query("exact_phrase") exactPhrase: Boolean = false,
    @Query("page") page: Int = 1,
    @Query("limit") limit: Int = 20
  ): Response<ApiSearchResponse>

  // -------------------------------------------------------------
  // Books, Processing Status, & Multipart PDF Upload API
  // -------------------------------------------------------------
  @GET("api/v1/books/indexed")
  suspend fun getIndexedBooks(): Response<List<ApiIndexedBook>>

  @GET("api/v1/books")
  suspend fun listBooks(
    @Query("skip") skip: Int = 0,
    @Query("limit") limit: Int = 50
  ): Response<List<ApiBook>>

  @GET("api/v1/books/{id}")
  suspend fun getBookDetail(
    @Path("id") id: String
  ): Response<ApiBook>

  @GET("api/v1/books/{book_id}/status")
  suspend fun getBookProcessingStatus(
    @Path("book_id") bookId: String
  ): Response<ApiBookStatusResponse>

  @GET("api/v1/indexing/jobs/{job_id}")
  suspend fun getIndexingJobStatus(
    @Path("job_id") jobId: String
  ): Response<ApiIndexJobStatus>

  @POST("api/v1/indexing/jobs/{job_id}/retry")
  suspend fun retryIndexingJob(
    @Path("job_id") jobId: String
  ): Response<ApiIndexJobStatus>

  @Multipart
  @POST("api/v1/admin/pdf/upload")
  suspend fun uploadBookPdf(
    @Part("book_id") bookId: RequestBody,
    @Part("volume_number") volumeNumber: RequestBody,
    @Part("number_of_volumes") numberOfVolumes: RequestBody,
    @Part("title_arabic") titleArabic: RequestBody,
    @Part("book_title_arabic") bookTitleArabic: RequestBody,
    @Part("title_english") titleEnglish: RequestBody,
    @Part("book_title_english") bookTitleEnglish: RequestBody,
    @Part("author_arabic") authorArabic: RequestBody,
    @Part("author_english") authorEnglish: RequestBody,
    @Part file: MultipartBody.Part
  ): Response<ApiPdfUploadResponse>

  @Multipart
  @POST("api/v1/admin/pdf/epub/upload")
  suspend fun uploadBookEpub(
    @Part("book_id") bookId: RequestBody?,
    @Part("volume_number") volumeNumber: RequestBody,
    @Part("title_arabic") titleArabic: RequestBody,
    @Part("title_english") titleEnglish: RequestBody,
    @Part("author_arabic") authorArabic: RequestBody,
    @Part("author_english") authorEnglish: RequestBody,
    @Part file: MultipartBody.Part
  ): Response<ApiEpubUploadResponse>

  @Multipart
  @POST("api/v1/admin/pdf/library")
  suspend fun uploadCustomerLibraryPdf(
    @Part("book_id") bookId: RequestBody?,
    @Part("volume_number") volumeNumber: RequestBody,
    @Part("title_arabic") titleArabic: RequestBody,
    @Part("title_english") titleEnglish: RequestBody,
    @Part("author_arabic") authorArabic: RequestBody,
    @Part("author_english") authorEnglish: RequestBody,
    @Part file: MultipartBody.Part
  ): Response<ApiBookVolume>

  @GET("api/v1/books/{book_id}/volumes/{volume_number}/pages/{page_number}")
  suspend fun getPdfPageView(
    @Path("book_id") bookId: String,
    @Path("volume_number") volumeNumber: Int,
    @Path("page_number") pageNumber: Int
  ): Response<ApiPdfPageView>

  @GET("api/v1/books/library/customer")
  suspend fun getCustomerLibrary(): Response<List<ApiCustomerBook>>

  @GET("api/v1/books/{book_id}/volumes/{volume_number}/resolve-citation")
  suspend fun resolveCitation(
    @Path("book_id") bookId: String,
    @Path("volume_number") volumeNumber: Int,
    @Query("printed_page_number") printedPageNumber: Int,
    @Query("chapter_title") chapterTitle: String? = null
  ): Response<ApiCitationResolution>


  // -------------------------------------------------------------
  // Bookmarks API
  // -------------------------------------------------------------
  @GET("api/v1/bookmarks")
  suspend fun listBookmarks(): Response<List<ApiBookmark>>

  @POST("api/v1/bookmarks")
  suspend fun addBookmark(
    @Body body: BookmarkCreateDto
  ): Response<ApiBookmark>

  @DELETE("api/v1/bookmarks/{narrator_id}")
  suspend fun removeBookmark(
    @Path("narrator_id") narratorId: String
  ): Response<Unit>

  // -------------------------------------------------------------
  // Search History API
  // -------------------------------------------------------------
  @GET("api/v1/history")
  suspend fun listSearchHistory(): Response<List<ApiSearchHistoryItem>>

  @POST("api/v1/history")
  suspend fun recordSearchHistory(
    @Body body: SearchHistoryCreateDto
  ): Response<ApiSearchHistoryItem>

  @DELETE("api/v1/history")
  suspend fun clearSearchHistory(): Response<Unit>

  // -------------------------------------------------------------
  // Gemini Settings & BYOK API
  // -------------------------------------------------------------
  @POST("api/v1/gemini/connect")
  suspend fun connectGeminiKey(
    @Body body: GeminiConnectDto
  ): Response<GeminiStatusDto>

  @POST("api/v1/gemini/verify")
  suspend fun verifyGeminiKey(): Response<GeminiVerifyDto>

  @POST("api/v1/gemini/disconnect")
  suspend fun disconnectGeminiKey(): Response<GeminiStatusDto>

  @GET("api/v1/gemini/status")
  suspend fun getGeminiStatus(): Response<GeminiStatusDto>

  @POST("api/v1/gemini/model")
  suspend fun selectGeminiModel(
    @Body body: GeminiModelSelectDto
  ): Response<GeminiStatusDto>

  @POST("api/v1/gemini/translate/english")
  suspend fun translateEnglish(
    @Body body: GeminiTranslateReqDto
  ): Response<GeminiTranslateResDto>

  @POST("api/v1/gemini/translate/roman-urdu")
  suspend fun translateRomanUrdu(
    @Body body: GeminiTranslateReqDto
  ): Response<GeminiTranslateResDto>

  @POST("api/v1/gemini/explain/terminology")
  suspend fun explainTerminology(
    @Body body: GeminiTerminologyReqDto
  ): Response<GeminiTerminologyResDto>

  @POST("api/v1/gemini/explain/passage")
  suspend fun explainPassage(
    @Body body: GeminiPassageExplainReqDto
  ): Response<GeminiPassageExplainResDto>

  @POST("api/v1/gemini/evidence/structured")
  suspend fun structureEvidence(
    @Body body: GeminiStructuredEvidenceReqDto
  ): Response<GeminiStructuredEvidenceResDto>
}
