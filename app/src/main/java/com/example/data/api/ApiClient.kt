package com.example.data.api

import com.squareup.moshi.Moshi
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

object ApiClient {

  // Default to standard Android emulator loopback host for local development.
  // Can be dynamically changed by the user in Settings.
  const val DEFAULT_BASE_URL = "http://10.0.2.2:8000/"

  private var currentBaseUrl: String = DEFAULT_BASE_URL
  private var authToken: String? = null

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

    chain.proceed(builder.build())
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

  fun setBaseUrl(newUrl: String) {
    val clean = newUrl.trim()
    if (clean.isNotBlank() && clean != currentBaseUrl) {
      currentBaseUrl = clean
      retrofit = buildRetrofit(currentBaseUrl)
      service = retrofit.create(RawihApiService::class.java)
    }
  }

  fun getBaseUrl(): String = currentBaseUrl

  fun setAuthToken(token: String?) {
    authToken = token
  }

  fun getAuthToken(): String? = authToken
}
