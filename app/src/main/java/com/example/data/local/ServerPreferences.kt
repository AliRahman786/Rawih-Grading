package com.example.data.local

import android.content.Context
import android.content.SharedPreferences

/**
 * Persists user-configured FastAPI/Render backend base URL across app restarts.
 */
class ServerPreferences(context: Context) {
  private val prefs: SharedPreferences = context.applicationContext.getSharedPreferences(
    PREFS_NAME,
    Context.MODE_PRIVATE
  )

  fun getSavedBaseUrl(): String? {
    val saved = prefs.getString(KEY_API_BASE_URL, null)?.trim()
    return if (saved.isNullOrBlank()) null else saved
  }

  fun saveBaseUrl(url: String) {
    prefs.edit().putString(KEY_API_BASE_URL, url.trim()).apply()
  }

  fun clearSavedBaseUrl() {
    prefs.edit().remove(KEY_API_BASE_URL).apply()
  }

  companion object {
    private const val PREFS_NAME = "rawih_server_prefs"
    private const val KEY_API_BASE_URL = "api_base_url"
  }
}
