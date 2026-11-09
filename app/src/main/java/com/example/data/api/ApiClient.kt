package com.example.data.api

import com.example.BuildConfig
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.net.URI
import java.util.concurrent.TimeUnit

object ApiClient {

  const val UNCONFIGURED_RELEASE_PLACEHOLDER_URL = "https://unconfigured-backend.invalid/"
  const val DEVELOPMENT_BASE_URL = "http://10.0.2.2:8000/"

  private val configuredBuildUrl: String = try {
    BuildConfig::class.java.getDeclaredField("API_BASE_URL").get(null) as? String ?: ""
  } catch (_: Exception) {
    ""
  }.trim()

  val DEFAULT_BASE_URL: String = when {
    configuredBuildUrl.isNotEmpty() && validateBaseUrl(configuredBuildUrl, enforceProductionRules = !BuildConfig.DEBUG).isSuccess ->
      validateBaseUrl(configuredBuildUrl, enforceProductionRules = !BuildConfig.DEBUG).getOrThrow()
    BuildConfig.DEBUG -> DEVELOPMENT_BASE_URL
    else -> UNCONFIGURED_RELEASE_PLACEHOLDER_URL
  }

  val isReleaseEndpointConfigured: Boolean
    get() = currentBaseUrl != UNCONFIGURED_RELEASE_PLACEHOLDER_URL &&
        !currentBaseUrl.contains("unconfigured-backend.invalid")

  private var currentBaseUrl: String = DEFAULT_BASE_URL
  private var authToken: String? = null
  var onUnauthorizedCallback: (() -> Unit)? = null

  private val moshi: Moshi = Moshi.Builder()
    .add(KotlinJsonAdapterFactory())
    .build()

  private val authInterceptor = Interceptor { chain ->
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
    .connectTimeout(15, TimeUnit.SECONDS)
    .readTimeout(30, TimeUnit.SECONDS)
    .writeTimeout(60, TimeUnit.SECONDS)
    .retryOnConnectionFailure(true)
    .build()

  private var retrofit: Retrofit = buildRetrofit(currentBaseUrl)
  var service: RawihApiService = retrofit.create(RawihApiService::class.java)
    private set

  private fun buildRetrofit(url: String): Retrofit {
    val sanitizedUrl = if (url.endsWith("/")) url else "$url/"
    return Retrofit.Builder()
      .baseUrl(sanitizedUrl)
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
   * Validates a candidate API base URL.
   * In production/release mode (enforceProductionRules = true):
   * - Requires HTTPS.
   * - Forbids localhost, 127.0.0.1, emulator loopback (10.0.2.2), and private LAN addresses.
   * - Forbids unverified placeholder domains.
   */
  fun validateBaseUrl(url: String, enforceProductionRules: Boolean = !BuildConfig.DEBUG): Result<String> {
    val clean = url.trim()
    if (clean.isEmpty()) {
      return Result.failure(IllegalArgumentException("API Base URL cannot be empty."))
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
      if (parsedHost.contains("unconfigured-backend.invalid")) {
        return Result.failure(
          IllegalArgumentException("BLOCKED: Production API Base URL is not configured.")
        )
      }
    }
    val normalized = if (clean.endsWith("/")) clean else "$clean/"
    return Result.success(normalized)
  }

  fun setBaseUrl(newUrl: String, enforceProductionRules: Boolean = !BuildConfig.DEBUG): Result<String> {
    val validation = validateBaseUrl(newUrl, enforceProductionRules)
    return validation.onSuccess { validUrl ->
      if (validUrl != currentBaseUrl) {
        currentBaseUrl = validUrl
        retrofit = buildRetrofit(currentBaseUrl)
        service = retrofit.create(RawihApiService::class.java)
      }
    }
  }

  fun resetToDefaultBaseUrl() {
    currentBaseUrl = DEFAULT_BASE_URL
    retrofit = buildRetrofit(currentBaseUrl)
    service = retrofit.create(RawihApiService::class.java)
  }

  fun getBaseUrl(): String = currentBaseUrl

  fun setAuthToken(token: String?) {
    authToken = token
  }

  fun getAuthToken(): String? = authToken
}
