package com.example.data.local

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import java.util.zip.GZIPInputStream
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject

/**
 * Single configurable GitHub repository constant (`OWNER/REPO`) hosting the latest
 * offline SQLite FTS5 release assets (`manifest.json` and `rawih_index.sqlite.gz`).
 *
 * Update this constant to your GitHub repository slug before shipping a production release.
 */
const val GITHUB_REPO = "AliRahman786/Rawih-Grading"

/**
 * Metadata for an individual classical Arabic Rijal book inside `manifest.json`.
 */
data class OfflineManifestBook(
  val id: Long,
  val slug: String,
  val title: String,
  val author: String? = null,
  val edition: String? = null,
  val totalVolumes: Int = 0,
  val totalEntries: Int = 0
)

/**
 * Parsed representation of the GitHub Release `manifest.json` produced by `etl/build_fts5_db.py`.
 */
data class OfflineIndexManifest(
  val version: String,
  val schemaVersion: Int,
  val builtAt: String,
  val dbFilename: String,
  val gzipFilename: String,
  val sha256Db: String,
  val sha256Gzip: String,
  val sizeBytesDb: Long,
  val sizeBytesGzip: Long,
  val totalEntries: Int,
  val books: List<OfflineManifestBook>
)

/**
 * Snapshot of the currently installed local offline SQLite FTS5 index.
 */
data class OfflineIndexStatus(
  val isInstalled: Boolean = false,
  val installedVersion: String? = null,
  val builtAt: String? = null,
  val bookCount: Int = 0,
  val totalEntries: Int = 0,
  val dbSizeBytes: Long = 0L,
  val books: List<OfflineManifestBook> = emptyList(),
  val updateAvailableVersion: String? = null
)

/**
 * Streaming lifecycle states emitted during offline index download, SHA-256 verification,
 * and gzip extraction.
 */
sealed class DownloadState {
  data object Idle : DownloadState()
  data object CheckingManifest : DownloadState()
  data class Downloading(
    val progressPercent: Int,
    val bytesDownloaded: Long,
    val totalBytes: Long
  ) : DownloadState()

  data class Verifying(val stage: String) : DownloadState()
  data class Extracting(val progressPercent: Int) : DownloadState()
  data class Completed(
    val version: String,
    val bookCount: Int,
    val totalEntries: Int
  ) : DownloadState()

  data class UpToDate(
    val version: String,
    val bookCount: Int
  ) : DownloadState()

  data class Error(val message: String) : DownloadState()
}

/**
 * Manages downloading, SHA-256 verification, streaming gzip extraction, and atomic installation
 * of `rawih_index.sqlite` inside `context.filesDir`.
 *
 * Designed for low-memory Android devices: streams all HTTP, digest, and gzip I/O in 64 KB
 * buffers without loading the database into heap memory.
 */
class OfflineIndexManager(
  private val context: Context,
  private val githubRepo: String = GITHUB_REPO,
  private val manifestUrlOverride: String? = null,
  private val gzipUrlOverride: String? = null,
  private val httpClient: OkHttpClient = defaultDownloadClient()
) {

  companion object {
    const val DB_FILENAME = "rawih_index.sqlite"
    const val GZIP_TMP_FILENAME = "rawih_index.sqlite.gz.tmp"
    const val DB_TMP_FILENAME = "rawih_index.sqlite.tmp"

    private const val PREFS_NAME = "rawih_offline_index_prefs"
    private const val KEY_VERSION = "installed_version"
    private const val KEY_SCHEMA_VERSION = "installed_schema_version"
    private const val KEY_BUILT_AT = "installed_built_at"
    private const val KEY_TOTAL_ENTRIES = "installed_total_entries"
    private const val KEY_BOOKS_JSON = "installed_books_json"
    private const val KEY_SHA256_DB = "installed_sha256_db"

    private const val STREAM_BUFFER_SIZE = 64 * 1024 // 64 KB streaming chunks

    fun manifestUrlForRepo(repo: String = GITHUB_REPO): String =
      "https://github.com/$repo/releases/latest/download/manifest.json"

    fun gzipUrlForRepo(repo: String = GITHUB_REPO): String =
      "https://github.com/$repo/releases/latest/download/rawih_index.sqlite.gz"

    fun defaultDownloadClient(): OkHttpClient = OkHttpClient.Builder()
      .followRedirects(true)
      .followSslRedirects(true)
      .connectTimeout(20, TimeUnit.SECONDS)
      .readTimeout(90, TimeUnit.SECONDS)
      .writeTimeout(30, TimeUnit.SECONDS)
      .retryOnConnectionFailure(true)
      .build()

    internal fun parseManifestJson(rawJson: String): OfflineIndexManifest {
      val root = JSONObject(rawJson)
      val version = root.optString("version").trim()
      if (version.isEmpty()) {
        throw IllegalArgumentException("Offline manifest is missing required 'version' field.")
      }
      val sha256Db = root.optString("sha256_db").trim().lowercase()
      val sha256Gzip = root.optString("sha256_gzip").trim().lowercase()
      if (sha256Db.length != 64 || sha256Gzip.length != 64) {
        throw IllegalArgumentException("Offline manifest contains invalid SHA-256 checksums.")
      }

      val booksList = parseBooksArray(root.optJSONArray("books"))
      return OfflineIndexManifest(
        version = version,
        schemaVersion = root.optInt("schema_version", 1),
        builtAt = root.optString("built_at").trim(),
        dbFilename = root.optString("db_filename", DB_FILENAME).ifBlank { DB_FILENAME },
        gzipFilename = root.optString("gzip_filename", "$DB_FILENAME.gz").ifBlank { "$DB_FILENAME.gz" },
        sha256Db = sha256Db,
        sha256Gzip = sha256Gzip,
        sizeBytesDb = root.optLong("size_bytes_db", 0L).coerceAtLeast(0L),
        sizeBytesGzip = root.optLong("size_bytes_gzip", 0L).coerceAtLeast(0L),
        totalEntries = root.optInt("total_entries", 0).coerceAtLeast(0),
        books = booksList
      )
    }

    internal fun parseBooksArray(array: JSONArray?): List<OfflineManifestBook> {
      if (array == null) return emptyList()
      val result = ArrayList<OfflineManifestBook>(array.length())
      for (i in 0 until array.length()) {
        val obj = array.optJSONObject(i) ?: continue
        val title = obj.optString("title").trim()
        if (title.isEmpty()) continue
        result.add(
          OfflineManifestBook(
            id = obj.optLong("id", (i + 1).toLong()),
            slug = obj.optString("slug").trim(),
            title = title,
            author = obj.optString("author").takeIf { it.isNotBlank() && it != "null" },
            edition = obj.optString("edition").takeIf { it.isNotBlank() && it != "null" },
            totalVolumes = obj.optInt("total_volumes", 0).coerceAtLeast(0),
            totalEntries = obj.optInt("total_entries", 0).coerceAtLeast(0)
          )
        )
      }
      return result
    }

    internal fun serializeBooksArray(books: List<OfflineManifestBook>): String {
      val arr = JSONArray()
      for (book in books) {
        val obj = JSONObject()
        obj.put("id", book.id)
        obj.put("slug", book.slug)
        obj.put("title", book.title)
        if (!book.author.isNullOrBlank()) obj.put("author", book.author)
        if (!book.edition.isNullOrBlank()) obj.put("edition", book.edition)
        obj.put("total_volumes", book.totalVolumes)
        obj.put("total_entries", book.totalEntries)
        arr.put(obj)
      }
      return arr.toString()
    }

    internal fun bytesToHex(bytes: ByteArray): String {
      val hexChars = "0123456789abcdef"
      val out = StringBuilder(bytes.size * 2)
      for (b in bytes) {
        val v = b.toInt() and 0xFF
        out.append(hexChars[v ushr 4])
        out.append(hexChars[v and 0x0F])
      }
      return out.toString()
    }
  }

  private val prefs: SharedPreferences by lazy {
    context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
  }

  val manifestUrl: String
    get() = manifestUrlOverride ?: manifestUrlForRepo(githubRepo)

  val gzipDbUrl: String
    get() = gzipUrlOverride ?: gzipUrlForRepo(githubRepo)

  fun getDatabaseFile(): File = File(context.applicationContext.filesDir, DB_FILENAME)

  fun isIndexInstalled(): Boolean {
    val dbFile = getDatabaseFile()
    return dbFile.exists() && dbFile.isFile && dbFile.length() > 4096L
  }

  fun getInstalledStatus(updateAvailableVersion: String? = null): OfflineIndexStatus {
    val dbFile = getDatabaseFile()
    val installed = isIndexInstalled()
    if (!installed) {
      return OfflineIndexStatus(
        isInstalled = false,
        updateAvailableVersion = updateAvailableVersion
      )
    }

    val version = prefs.getString(KEY_VERSION, null)?.takeIf { it.isNotBlank() } ?: "local"
    val builtAt = prefs.getString(KEY_BUILT_AT, null)?.takeIf { it.isNotBlank() }
    val totalEntries = prefs.getInt(KEY_TOTAL_ENTRIES, 0)
    val booksJson = prefs.getString(KEY_BOOKS_JSON, null)
    val books = runCatching {
      if (booksJson.isNullOrBlank()) emptyList() else parseBooksArray(JSONArray(booksJson))
    }.getOrDefault(emptyList())

    return OfflineIndexStatus(
      isInstalled = true,
      installedVersion = version,
      builtAt = builtAt,
      bookCount = books.size,
      totalEntries = totalEntries,
      dbSizeBytes = dbFile.length(),
      books = books,
      updateAvailableVersion = updateAvailableVersion
    )
  }

  /**
   * Fetches and parses `manifest.json` from the configured GitHub Release endpoint.
   */
  suspend fun fetchLatestManifest(): Result<OfflineIndexManifest> = withContext(Dispatchers.IO) {
    runCatching {
      val request = Request.Builder()
        .url(manifestUrl)
        .header("Accept", "application/json")
        .header("User-Agent", "RawihGrading-Android")
        .get()
        .build()

      httpClient.newCall(request).execute().use { response ->
        if (!response.isSuccessful) {
          val hint = if (response.code == 404 && githubRepo == "OWNER/REPO") {
            " Update GITHUB_REPO in OfflineIndexManager.kt to your repository slug."
          } else {
            ""
          }
          throw IOException("Failed to fetch offline index manifest (HTTP ${response.code}).$hint")
        }
        val bodyStr = response.body?.string()?.trim().orEmpty()
        if (bodyStr.isEmpty()) {
          throw IOException("Offline index manifest response was empty.")
        }
        parseManifestJson(bodyStr)
      }
    }
  }

  /**
   * Checks whether a newer release version is available compared to the installed index.
   */
  suspend fun checkForUpdate(): Result<OfflineIndexStatus> = withContext(Dispatchers.IO) {
    fetchLatestManifest().map { remote ->
      val current = getInstalledStatus()
      val newerVersion = if (!current.isInstalled || current.installedVersion != remote.version) {
        remote.version
      } else {
        null
      }
      current.copy(updateAvailableVersion = newerVersion)
    }
  }

  /**
   * Streams the latest compressed offline SQLite FTS5 index from GitHub Releases, verifies
   * both compressed (`sha256_gzip`) and decompressed (`sha256_db`) SHA-256 digests, invokes
   * [onBeforeReplaceDb] to close any active SQLite connection, and atomically installs
   * `rawih_index.sqlite` inside `context.filesDir`.
   */
  fun downloadAndInstallIndex(
    forceRedownload: Boolean = false,
    onBeforeReplaceDb: () -> Unit = {}
  ): Flow<DownloadState> = flow {
    emit(DownloadState.CheckingManifest)

    val manifest = fetchLatestManifest().getOrElse { err ->
      emit(DownloadState.Error(err.message ?: "Unable to reach GitHub Releases manifest."))
      return@flow
    }

    val currentStatus = getInstalledStatus()
    if (!forceRedownload &&
      currentStatus.isInstalled &&
      currentStatus.installedVersion == manifest.version
    ) {
      emit(
        DownloadState.UpToDate(
          version = manifest.version,
          bookCount = currentStatus.bookCount.coerceAtLeast(manifest.books.size)
        )
      )
      return@flow
    }

    val filesDir = context.applicationContext.filesDir
    if (!filesDir.exists()) {
      filesDir.mkdirs()
    }
    val gzTmpFile = File(filesDir, GZIP_TMP_FILENAME)
    val dbTmpFile = File(filesDir, DB_TMP_FILENAME)
    val targetDbFile = getDatabaseFile()

    try {
      // Clean stale temp files from any interrupted previous run
      if (gzTmpFile.exists()) gzTmpFile.delete()
      if (dbTmpFile.exists()) dbTmpFile.delete()

      // 1. Streaming HTTP download of rawih_index.sqlite.gz -> rawih_index.sqlite.gz.tmp
      val downloadUrl = gzipDbUrl
      val request = Request.Builder()
        .url(downloadUrl)
        .header("User-Agent", "RawihGrading-Android")
        .get()
        .build()

      val gzSha256Actual = httpClient.newCall(request).execute().use { response ->
        if (!response.isSuccessful) {
          throw IOException("Failed to download offline database (HTTP ${response.code}).")
        }
        val body = response.body ?: throw IOException("Empty download stream for offline database.")
        val expectedTotalBytes = body.contentLength().takeIf { it > 0L } ?: manifest.sizeBytesGzip

        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(STREAM_BUFFER_SIZE)
        var bytesDownloaded = 0L
        var lastEmittedPercent = -1

        emit(DownloadState.Downloading(progressPercent = 0, bytesDownloaded = 0L, totalBytes = expectedTotalBytes))

        BufferedInputStream(body.byteStream(), STREAM_BUFFER_SIZE).use { input ->
          BufferedOutputStream(FileOutputStream(gzTmpFile), STREAM_BUFFER_SIZE).use { output ->
            while (true) {
              val read = input.read(buffer)
              if (read == -1) break
              output.write(buffer, 0, read)
              digest.update(buffer, 0, read)
              bytesDownloaded += read

              val percent = if (expectedTotalBytes > 0L) {
                ((bytesDownloaded * 100L) / expectedTotalBytes).toInt().coerceIn(0, 100)
              } else {
                0
              }
              if (percent != lastEmittedPercent) {
                lastEmittedPercent = percent
                emit(
                  DownloadState.Downloading(
                    progressPercent = percent,
                    bytesDownloaded = bytesDownloaded,
                    totalBytes = expectedTotalBytes
                  )
                )
              }
            }
            output.flush()
          }
        }
        bytesToHex(digest.digest())
      }

      // 2. Verify compressed archive SHA-256 against manifest.sha256_gzip
      emit(DownloadState.Verifying("Verifying compressed archive SHA-256…"))
      if (!gzSha256Actual.equals(manifest.sha256Gzip, ignoreCase = true)) {
        throw IOException(
          "Compressed archive checksum mismatch (expected ${manifest.sha256Gzip.take(12)}…, got ${gzSha256Actual.take(12)}…)."
        )
      }

      // 3. Stream-decompress via GZIPInputStream -> rawih_index.sqlite.tmp + compute SHA-256
      emit(DownloadState.Extracting(progressPercent = 0))
      val dbSha256Actual = run {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(STREAM_BUFFER_SIZE)
        var bytesWritten = 0L
        var lastPercent = -1
        val expectedDbBytes = manifest.sizeBytesDb

        GZIPInputStream(
          BufferedInputStream(FileInputStream(gzTmpFile), STREAM_BUFFER_SIZE),
          STREAM_BUFFER_SIZE
        ).use { gzipIn ->
          BufferedOutputStream(FileOutputStream(dbTmpFile), STREAM_BUFFER_SIZE).use { dbOut ->
            while (true) {
              val read = gzipIn.read(buffer)
              if (read == -1) break
              dbOut.write(buffer, 0, read)
              digest.update(buffer, 0, read)
              bytesWritten += read

              val percent = if (expectedDbBytes > 0L) {
                ((bytesWritten * 100L) / expectedDbBytes).toInt().coerceIn(0, 100)
              } else {
                50
              }
              if (percent != lastPercent) {
                lastPercent = percent
                emit(DownloadState.Extracting(progressPercent = percent))
              }
            }
            dbOut.flush()
          }
        }
        bytesToHex(digest.digest())
      }

      // 4. Verify decompressed SQLite DB SHA-256 against manifest.sha256_db
      emit(DownloadState.Verifying("Verifying SQLite FTS5 database integrity…"))
      if (!dbSha256Actual.equals(manifest.sha256Db, ignoreCase = true)) {
        throw IOException(
          "Decompressed database checksum mismatch (expected ${manifest.sha256Db.take(12)}…, got ${dbSha256Actual.take(12)}…)."
        )
      }

      // 5. Close any open SQLite connection and atomically install rawih_index.sqlite
      onBeforeReplaceDb()
      deleteSidecarFiles(targetDbFile)
      atomicReplaceFile(source = dbTmpFile, destination = targetDbFile)

      // Clean up compressed archive temporary file
      if (gzTmpFile.exists()) {
        gzTmpFile.delete()
      }

      // 6. Persist installed version and books metadata locally in SharedPreferences
      persistInstalledManifest(manifest)

      emit(
        DownloadState.Completed(
          version = manifest.version,
          bookCount = manifest.books.size,
          totalEntries = manifest.totalEntries
        )
      )
    } catch (e: Exception) {
      if (gzTmpFile.exists()) gzTmpFile.delete()
      if (dbTmpFile.exists()) dbTmpFile.delete()
      emit(DownloadState.Error(e.message ?: "Offline library installation failed."))
    }
  }.flowOn(Dispatchers.IO)

  /**
   * Removes the locally installed offline index and clears persisted metadata.
   */
  fun clearInstalledIndex(onBeforeDeleteDb: () -> Unit = {}) {
    onBeforeDeleteDb()
    val dbFile = getDatabaseFile()
    deleteSidecarFiles(dbFile)
    if (dbFile.exists()) dbFile.delete()
    prefs.edit().clear().apply()
  }

  private fun persistInstalledManifest(manifest: OfflineIndexManifest) {
    prefs.edit()
      .putString(KEY_VERSION, manifest.version)
      .putInt(KEY_SCHEMA_VERSION, manifest.schemaVersion)
      .putString(KEY_BUILT_AT, manifest.builtAt)
      .putInt(KEY_TOTAL_ENTRIES, manifest.totalEntries)
      .putString(KEY_SHA256_DB, manifest.sha256Db)
      .putString(KEY_BOOKS_JSON, serializeBooksArray(manifest.books))
      .apply()
  }

  private fun deleteSidecarFiles(dbFile: File) {
    listOf("-wal", "-shm", "-journal").forEach { suffix ->
      val sidecar = File("${dbFile.absolutePath}$suffix")
      if (sidecar.exists()) {
        runCatching { sidecar.delete() }
      }
    }
  }

  private fun atomicReplaceFile(source: File, destination: File) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      try {
        Files.move(
          source.toPath(),
          destination.toPath(),
          StandardCopyOption.ATOMIC_MOVE,
          StandardCopyOption.REPLACE_EXISTING
        )
        return
      } catch (_: Exception) {
        // Fallback below if filesystem does not support ATOMIC_MOVE across mounts
      }
      Files.move(
        source.toPath(),
        destination.toPath(),
        StandardCopyOption.REPLACE_EXISTING
      )
      return
    }

    if (destination.exists() && !destination.delete()) {
      throw IOException("Unable to remove previous offline index before update.")
    }
    if (!source.renameTo(destination)) {
      throw IOException("Unable to atomically install rawih_index.sqlite.")
    }
  }
}
