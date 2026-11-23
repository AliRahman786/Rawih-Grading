package com.example.data.api

import android.content.Context
import com.example.BuildConfig
import com.example.data.local.ServerPreferences
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.io.IOException
import java.net.URI
import java.util.concurrent.TimeUnit

object ApiClient {

  const val UNCONFIGURED_SENTINEL = "UNCONFIGURED_API_BASE_URL"
  const val DEVELOPMENT_BASE_URL = "http://10.0.2.2:8000/"
  const val PRODUCTION_DEFAULT_BASE_URL = "https://rawih-grading.onrender.com/"
  private const val RETROFIT_INERT_BOOTSTRAP_URL = "https://localhost/"

  private val configuredBuildUrl: String = try {
    BuildConfig::class.java.getDeclaredField("API_BASE_URL").get(null) as? String ?: ""
  } catch (_: Exception) {
    ""
  }.trim()

  private val configuredReleaseFallbackUrl: String = try {
    BuildConfig::class.java.getDeclaredField("RELEASE_API_BASE_URL").get(null) as? String ?: ""
  } catch (_: Exception) {
    ""
  }.trim()

  val DEFAULT_BASE_URL: String = when {
    configuredBuildUrl.isNotEmpty() &&
      configuredBuildUrl != UNCONFIGURED_SENTINEL &&
      validateBaseUrl(configuredBuildUrl, enforceProductionRules = !BuildConfig.DEBUG).isSuccess ->
      validateBaseUrl(configuredBuildUrl, enforceProductionRules = !BuildConfig.DEBUG).getOrThrow()
    !BuildConfig.DEBUG -> {
      val fallback = configuredReleaseFallbackUrl.ifEmpty { PRODUCTION_DEFAULT_BASE_URL }
      validateBaseUrl(fallback, enforceProductionRules = true).getOrElse { PRODUCTION_DEFAULT_BASE_URL }
    }
    BuildConfig.DEBUG -> DEVELOPMENT_BASE_URL
    else -> PRODUCTION_DEFAULT_BASE_URL
  }

  val isReleaseEndpointConfigured: Boolean
    get() = currentBaseUrl.isNotBlank() &&
      currentBaseUrl != UNCONFIGURED_SENTINEL &&
      !currentBaseUrl.contains("unconfigured-backend.invalid")

  private var currentBaseUrl: String = DEFAULT_BASE_URL
  private var authToken: String? = null
  private var serverPreferences: ServerPreferences? = null
  var onUnauthorizedCallback: (() -> Unit)? = null

  internal val moshi: Moshi = Moshi.Builder()
    .add(KotlinJsonAdapterFactory())
    .build()

  private val authInterceptor = Interceptor { chain ->
    if (!isReleaseEndpointConfigured) {
      throw IOException(
        "Backend API URL is not configured. Open Settings to enter your Google Cloud Run HTTPS URL."
      )
    }

    val original = chain.request()
    val builder = original.newBuilder()

    authToken?.let { token ->
      builder.header("Authorization", "Bearer $token")
    }
    builder.header("Accept", "application/json")
    // Preserve multipart/form-data Content-Type with boundary when uploading PDFs
    if (original.body == null || original.body?.contentType() == null) {
      builder.header("Content-Type", "application/json")
    }

    val response = chain.proceed(builder.build())
    if (response.code == 401 && authToken != null) {
      authToken = null
      onUnauthorizedCallback?.invoke()
    }
    response
  }

  private val okHttpClient: OkHttpClient = OkHttpClient.Builder()
    .addInterceptor(authInterceptor)
    .connectTimeout(60, TimeUnit.SECONDS)
    .readTimeout(60, TimeUnit.SECONDS)
    .writeTimeout(60, TimeUnit.SECONDS)
    .retryOnConnectionFailure(true)
    .build()

  private var retrofit: Retrofit = buildRetrofit(currentBaseUrl)
  var service: RawihApiService = retrofit.create(RawihApiService::class.java)
    private set

  private fun buildRetrofit(url: String): Retrofit {
    val targetUrl = if (url.isNotBlank() && (url.startsWith("https://") || url.startsWith("http://"))) {
      if (url.endsWith("/")) url else "$url/"
    } else {
      RETROFIT_INERT_BOOTSTRAP_URL
    }
    return Retrofit.Builder()
      .baseUrl(targetUrl)
      .client(okHttpClient)
      .addConverterFactory(MoshiConverterFactory.create(moshi))
      .build()
  }

  private fun isPrivateLanOrLoopbackHost(host: String): Boolean {
    val h = host.lowercase().trim()
    if (h == "localhost" || h == "127.0.0.1" || h == "10.0.2.2" || h == "0.0.0.0" || h.endsWith(".local")) {
      return true
    }
    if (h.startsWith("192.168.") || h.startsWith("10.")) {
      return true
    }
    val parts = h.split(".")
    if (parts.size == 4 && parts[0] == "172") {
      val secondOctet = parts[1].toIntOrNull()
      if (secondOctet != null && secondOctet in 16..31) {
        return true
      }
    }
    return false
  }

  /**
   * Validates a candidate API base URL before it can be used for network requests.
   * In production/release mode (enforceProductionRules = true):
   * - Requires HTTPS.
   * - Forbids localhost, 127.0.0.1, emulator loopback (10.0.2.2), and private LAN addresses.
   * - Forbids unconfigured sentinel or `.invalid` domains.
   */
  fun validateBaseUrl(url: String, enforceProductionRules: Boolean = !BuildConfig.DEBUG): Result<String> {
    val clean = url.trim()
    if (clean.isEmpty() || clean == UNCONFIGURED_SENTINEL) {
      return Result.failure(IllegalArgumentException("API Base URL cannot be empty or unconfigured."))
    }
    if (clean.contains("unconfigured-backend.invalid") || clean.endsWith(".invalid") || clean.endsWith(".invalid/")) {
      return Result.failure(IllegalArgumentException("BLOCKED: Invalid placeholder URL is not allowed."))
    }
    if (!clean.startsWith("https://") && !clean.startsWith("http://")) {
      return Result.failure(IllegalArgumentException("API Base URL must start with https:// or http://"))
    }
    val parsedHost = try {
      URI(clean).host ?: ""
    } catch (_: Exception) {
      ""
    }
    if (parsedHost.isBlank()) {
      return Result.failure(IllegalArgumentException("API Base URL must contain a valid hostname."))
    }
    if (enforceProductionRules) {
      if (!clean.startsWith("https://")) {
        return Result.failure(IllegalArgumentException("Production API Base URL must use HTTPS."))
      }
      if (isPrivateLanOrLoopbackHost(parsedHost)) {
        return Result.failure(
          IllegalArgumentException("Production API Base URL cannot use localhost, emulator loopback (10.0.2.2), or private LAN addresses.")
        )
      }
    }
    val normalized = if (clean.endsWith("/")) clean else "$clean/"
    return Result.success(normalized)
  }

  fun initialize(context: Context) {
    val prefs = ServerPreferences(context)
    serverPreferences = prefs
    val saved = prefs.getSavedBaseUrl()
    if (!saved.isNullOrBlank()) {
      setBaseUrl(saved, enforceProductionRules = !BuildConfig.DEBUG, persist = false)
    }
  }

  fun setBaseUrl(
    newUrl: String,
    enforceProductionRules: Boolean = !BuildConfig.DEBUG,
    persist: Boolean = true
  ): Result<String> {
    val validation = validateBaseUrl(newUrl, enforceProductionRules)
    return validation.onSuccess { validUrl ->
      if (validUrl != currentBaseUrl) {
        currentBaseUrl = validUrl
        retrofit = buildRetrofit(currentBaseUrl)
        service = retrofit.create(RawihApiService::class.java)
      }
      if (persist) {
        serverPreferences?.saveBaseUrl(validUrl)
      }
    }
  }

  fun resetToDefaultBaseUrl() {
    serverPreferences?.clearSavedBaseUrl()
    currentBaseUrl = DEFAULT_BASE_URL
    retrofit = buildRetrofit(currentBaseUrl)
    service = retrofit.create(RawihApiService::class.java)
  }

  fun getBaseUrl(): String = currentBaseUrl

  fun setAuthToken(token: String?) {
    authToken = token
  }

  fun getAuthToken(): String? = authToken

  private val pdfDownloadClient: OkHttpClient = OkHttpClient.Builder()
    .connectTimeout(60, TimeUnit.SECONDS)
    .readTimeout(60, TimeUnit.SECONDS)
    .writeTimeout(60, TimeUnit.SECONDS)
    .followRedirects(true)
    .followSslRedirects(true)
    .retryOnConnectionFailure(true)
    .build()

  /**
   * Resolves a PDF download URL from either an absolute signed GCS URL or a backend-relative path.
   * Strips any `#page=N` fragment prior to HTTP retrieval.
   */
  fun resolvePdfDownloadUrl(
    bookId: String,
    volumeNumber: Int,
    rawPdfUrl: String?
  ): Result<String> {
    val cleaned = rawPdfUrl?.trim()?.substringBefore("#").orEmpty()
    if (cleaned.startsWith("https://") || cleaned.startsWith("http://")) {
      return Result.success(cleaned)
    }
    if (!isReleaseEndpointConfigured) {
      return Result.failure(
        IOException("Backend API URL is not configured. Open Settings to enter your server URL.")
      )
    }
    val base = currentBaseUrl.trimEnd('/')
    val relativePath = if (cleaned.isNotEmpty()) {
      if (cleaned.startsWith("/")) cleaned else "/$cleaned"
    } else {
      "/api/v1/books/$bookId/volumes/$volumeNumber/stream.pdf"
    }
    return Result.success("$base$relativePath")
  }

  /**
   * Downloads a PDF binary stream to [destinationFile].
   * Attaches the backend Bearer token ONLY when requesting from the configured API host
   * (so GCS V4 signed URLs are never broken by an extraneous Authorization header).
   */
  fun downloadPdfToFile(
    downloadUrl: String,
    destinationFile: java.io.File
  ): Result<java.io.File> {
    return runCatching {
      val requestBuilder = okhttp3.Request.Builder()
        .url(downloadUrl)
        .get()
        .header("Accept", "application/pdf, application/octet-stream")

      val targetHost = runCatching { URI(downloadUrl).host?.lowercase() }.getOrNull()
      val backendHost = runCatching { URI(currentBaseUrl).host?.lowercase() }.getOrNull()
      if (!targetHost.isNullOrBlank() && targetHost == backendHost) {
        authToken?.let { token ->
          requestBuilder.header("Authorization", "Bearer $token")
        }
      }

      pdfDownloadClient.newCall(requestBuilder.build()).execute().use { response ->
        if (!response.isSuccessful) {
          throw IOException("Failed to download PDF (HTTP ${response.code}).")
        }
        val body = response.body ?: throw IOException("Server returned an empty PDF response.")
        destinationFile.parentFile?.mkdirs()
        val tempFile = java.io.File(destinationFile.parentFile, "${destinationFile.name}.tmp")
        body.byteStream().use { input ->
          tempFile.outputStream().use { output ->
            input.copyTo(output, bufferSize = 16 * 1024)
          }
        }
        if (!isValidPdfFile(tempFile)) {
          tempFile.delete()
          throw IOException("Downloaded file is not a valid PDF document.")
        }
        if (destinationFile.exists()) {
          destinationFile.delete()
        }
        if (!tempFile.renameTo(destinationFile)) {
          tempFile.copyTo(destinationFile, overwrite = true)
          tempFile.delete()
        }
        destinationFile
      }
    }
  }

  fun isValidPdfFile(file: java.io.File): Boolean {
    if (!file.exists() || file.length() < 5L) return false
    val header = ByteArray(5)
    return runCatching {
      file.inputStream().use { it.read(header) } == 5 &&
        header[0] == '%'.code.toByte() &&
        header[1] == 'P'.code.toByte() &&
        header[2] == 'D'.code.toByte() &&
        header[3] == 'F'.code.toByte() &&
        header[4] == '-'.code.toByte()
    }.getOrDefault(false)
  }
}
