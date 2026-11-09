package com.example.data.api

import retrofit2.Response
import retrofit2.http.*

interface RawihApiService {

  // -------------------------------------------------------------
  // Authentication API
  // -------------------------------------------------------------
  @POST("api/v1/auth/login")
  suspend fun login(@Body body: LoginRequestDto): Response<AuthTokenDto>

  @POST("api/v1/auth/register")
  suspend fun register(@Body body: RegisterRequestDto): Response<AuthTokenDto>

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
  // Books & PDF Page Viewer API
  // -------------------------------------------------------------
  @GET("api/v1/books")
  suspend fun listBooks(
    @Query("skip") skip: Int = 0,
    @Query("limit") limit: Int = 50
  ): Response<List<ApiBook>>

  @GET("api/v1/books/{id}")
  suspend fun getBookDetail(
    @Path("id") id: String
  ): Response<ApiBook>

  @GET("api/v1/books/{book_id}/volumes/{volume_number}/pages/{page_number}")
  suspend fun getPdfPageView(
    @Path("book_id") bookId: String,
    @Path("volume_number") volumeNumber: Int,
    @Path("page_number") pageNumber: Int
  ): Response<ApiPdfPageView>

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
