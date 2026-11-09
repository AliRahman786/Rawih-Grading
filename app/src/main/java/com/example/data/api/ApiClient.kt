package com.example.data.api

import com.example.BuildConfig
import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

object ApiClient {

  const val PRODUCTION_BASE_URL = "https://api.rawihgrading.org/"
  const val DEVELOPMENT_BASE_URL = "http://10.0.2.2:8000/"

  val DEFAULT_BASE_URL: String = if (BuildConfig.DEBUG) {
    DEVELOPMENT_BASE_URL
  } else {
    PRODUCTION_BASE_URL
  }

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
    builder.header("Content-Type", "application/json")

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
    .writeTimeout(30, TimeUnit.SECONDS)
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

  /**
   * Validates a candidate API base URL.
   * In production (enforceProductionRules = true), requires HTTPS and forbids localhost or 10.0.2.2.
   */
  fun validateBaseUrl(url: String, enforceProductionRules: Boolean = !BuildConfig.DEBUG): Result<String> {
    val clean = url.trim()
    if (clean.isEmpty()) {
      return Result.failure(IllegalArgumentException("API Base URL cannot be empty."))
    }
    if (!clean.startsWith("https://") && !clean.startsWith("http://")) {
      return Result.failure(IllegalArgumentException("API Base URL must start with https:// or http://"))
    }
    if (enforceProductionRules) {
      if (!clean.startsWith("https://")) {
        return Result.failure(IllegalArgumentException("Production API Base URL must use HTTPS."))
      }
      val lower = clean.lowercase()
      if (lower.contains("localhost") || lower.contains("127.0.0.1") || lower.contains("10.0.2.2")) {
        return Result.failure(IllegalArgumentException("Production API Base URL cannot use localhost or emulator loopback (10.0.2.2)."))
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
    setBaseUrl(DEFAULT_BASE_URL, enforceProductionRules = false)
  }

  fun getBaseUrl(): String = currentBaseUrl

  fun setAuthToken(token: String?) {
    authToken = token
  }

  fun getAuthToken(): String? = authToken
}
