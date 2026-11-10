package com.example.base

import android.content.Context
import android.util.Base64
import androidx.test.core.app.ApplicationProvider
import com.example.R
import com.google.android.gms.tasks.Tasks
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.FirebaseFirestoreSettings
import com.google.firebase.firestore.MemoryCacheSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import org.junit.After
import org.junit.Before
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File
import java.net.Socket

@RunWith(RobolectricTestRunner::class)
abstract class FirestoreEmulatorTestBase {
  protected lateinit var db: FirebaseFirestore
  protected lateinit var auth: FirebaseAuth
  protected lateinit var databaseId: String

  companion object {
    private val httpClient = OkHttpClient()
    private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()
    private var rulesLoadedForDb: String? = null

    private fun ensureRulesLoaded(projectId: String, dbId: String) {
      if (rulesLoadedForDb == dbId) return
      val rulesFile = listOf(File("firestore.rules"), File("../firestore.rules"))
        .firstOrNull { it.exists() }
        ?: throw IllegalStateException("firestore.rules not found from working dir ${File(".").absolutePath}")

      val payload = JSONObject().apply {
        put("ignore_errors", true)
        put("rules", JSONObject().apply {
          put("files", org.json.JSONArray().put(JSONObject().apply {
            put("name", "firestore.rules")
            put("content", rulesFile.readText())
          }))
        })
      }
      val url = "http://127.0.0.1:8085/emulator/v1/projects/$projectId:securityRules"
      val req = Request.Builder()
        .url(url)
        .put(payload.toString().toRequestBody(JSON_MEDIA))
        .build()
      httpClient.newCall(req).execute().use { resp ->
        check(resp.isSuccessful) {
          "Failed to load firestore.rules into emulator (HTTP ${resp.code}): ${resp.body?.string()}"
        }
      }
      rulesLoadedForDb = dbId
    }
  }

  private fun assertEmulatorReachable(host: String, port: Int, name: String) {
    val reachable = try {
      Socket(host, port).use { true }
    } catch (_: Exception) {
      false
    }
    if (!reachable) {
      if (System.getenv("REQUIRE_FIRESTORE_EMULATOR") == "true") {
        throw IllegalStateException(
          "$name emulator is NOT reachable at $host:$port. Start it before running Gradle tests."
        )
      }
      org.junit.Assume.assumeTrue(
        "$name emulator is not running at $host:$port; skipping emulator-backed rule test.",
        false
      )
    }
  }

  @Before
  open fun setUpFirebase() {
    assertEmulatorReachable("127.0.0.1", 8085, "Firestore")
    assertEmulatorReachable("127.0.0.1", 9099, "Auth")

    val context = ApplicationProvider.getApplicationContext<Context>()
    databaseId = context.getString(R.string.firestore_database_id)

    if (FirebaseApp.getApps(context).isEmpty()) {
      val options = FirebaseOptions.Builder()
        .setProjectId("demo-project")
        .setApplicationId("1:1234567890:android:abcdef")
        .setApiKey("fake-api-key-for-emulator")
        .build()
      FirebaseApp.initializeApp(context, options)
    }

    ensureRulesLoaded("demo-project", databaseId)

    auth = FirebaseAuth.getInstance()
    try {
      auth.useEmulator("127.0.0.1", 9099)
    } catch (_: IllegalStateException) {
    }

    db = FirebaseFirestore.getInstance(FirebaseApp.getInstance(), databaseId)
    try {
      db.useEmulator("127.0.0.1", 8085)
      val settings = FirebaseFirestoreSettings.Builder()
        .setLocalCacheSettings(MemoryCacheSettings.newBuilder().build())
        .build()
      db.firestoreSettings = settings
    } catch (_: IllegalStateException) {
    }

    clearEmulatorData()
    signOut()
  }

  @After
  open fun tearDownFirebase() {
    if (::auth.isInitialized) {
      try {
        auth.signOut()
      } catch (_: Exception) {
      }
    }
    if (::db.isInitialized) {
      try {
        runBlocking(Dispatchers.IO) {
          db.terminate().await()
        }
      } catch (_: Exception) {
      }
    }
    FirebaseApp.clearInstancesForTest()
  }

  protected suspend fun signInAs(uid: String, email: String = "$uid@example.com"): String {
    val header = Base64.encodeToString("""{"alg":"none","typ":"JWT"}""".toByteArray(), Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    val payload = Base64.encodeToString("""{"iss":"https://securetoken.google.com/demo-project","aud":"demo-project","sub":"$uid","user_id":"$uid","email":"$email","email_verified":true,"iat":0,"exp":4102444800}""".toByteArray(), Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    val fakeIdToken = "$header.$payload."
    val credential = com.google.firebase.auth.GoogleAuthProvider.getCredential(fakeIdToken, null)
    return withContext(Dispatchers.IO) {
      val result = auth.signInWithCredential(credential).await()
      result.user?.uid ?: auth.currentUser?.uid ?: uid
    }
  }

  protected fun signOut() {
    auth.signOut()
  }

  protected fun seedDocument(collectionPath: String, docId: String, fields: Map<String, Any?>) {
    val firestoreFields = JSONObject()
    for ((k, v) in fields) {
      val typed = when (v) {
        null -> JSONObject().put("nullValue", JSONObject.NULL)
        is String -> JSONObject().put("stringValue", v)
        is Int -> JSONObject().put("integerValue", v.toString())
        is Long -> JSONObject().put("integerValue", v.toString())
        is Double -> JSONObject().put("doubleValue", v)
        is Boolean -> JSONObject().put("booleanValue", v)
        is com.google.firebase.Timestamp -> {
          val instant = java.time.Instant.ofEpochSecond(v.seconds, v.nanoseconds.toLong())
          JSONObject().put("timestampValue", instant.toString())
        }
        else -> throw IllegalArgumentException("Unsupported seed field type for '$k': ${v::class}")
      }
      firestoreFields.put(k, typed)
    }
    val body = JSONObject().put("fields", firestoreFields).toString()
    val url = "http://127.0.0.1:8085/v1/projects/demo-project/databases/$databaseId/documents/$collectionPath?documentId=$docId"
    val request = Request.Builder()
      .url(url)
      .post(body.toRequestBody(JSON_MEDIA))
      .addHeader("Authorization", "Bearer owner")
      .build()
    httpClient.newCall(request).execute().use { resp ->
      check(resp.isSuccessful) { "Failed to seed $collectionPath/$docId: ${resp.code} ${resp.body?.string()}" }
    }
  }

  protected fun clearEmulatorData() {
    val request = Request.Builder()
      .url("http://127.0.0.1:8085/emulator/v1/projects/demo-project/databases/$databaseId/documents")
      .delete()
      .build()
    httpClient.newCall(request).execute().use { response ->
      check(response.isSuccessful) { "Failed to clear Firestore emulator data for DB $databaseId: ${response.code}" }
    }
  }
}
