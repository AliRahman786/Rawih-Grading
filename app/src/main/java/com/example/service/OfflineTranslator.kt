package com.example.service

import com.google.android.gms.tasks.Task
import com.google.mlkit.common.model.DownloadConditions
import com.google.mlkit.nl.translate.TranslateLanguage
import com.google.mlkit.nl.translate.Translation
import com.google.mlkit.nl.translate.Translator
import com.google.mlkit.nl.translate.TranslatorOptions
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.util.concurrent.ConcurrentHashMap
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * Supported 100% offline ML Kit translation target languages for classical Arabic Rijal texts.
 */
enum class OfflineTargetLanguage(
  val mlKitCode: String,
  val displayName: String,
  val nativeLabel: String,
  val isRtl: Boolean
) {
  ENGLISH(
    mlKitCode = TranslateLanguage.ENGLISH,
    displayName = "English",
    nativeLabel = "English",
    isRtl = false
  ),
  URDU(
    mlKitCode = TranslateLanguage.URDU,
    displayName = "Urdu",
    nativeLabel = "اردو",
    isRtl = true
  )
}

/**
 * Lifecycle state for each on-device ML Kit translation language pack.
 */
enum class ModelDownloadStatus {
  IDLE,
  DOWNLOADING,
  READY,
  FAILED
}

/**
 * Manages on-device Google ML Kit Translation clients (`ar -> en`, `ar -> ur`),
 * automatic language pack downloads via [Translator.downloadModelIfNeeded],
 * thread-safe translation caching, and sentence-aware chunking for long classical biographies.
 *
 * Strictly operates on verbatim retrieved Arabic text; never invokes LLMs or remote APIs.
 */
class TranslationContext(
  private val translatorFactory: (OfflineTargetLanguage) -> Translator = { target ->
    val options = TranslatorOptions.Builder()
      .setSourceLanguage(TranslateLanguage.ARABIC)
      .setTargetLanguage(target.mlKitCode)
      .build()
    Translation.getClient(options)
  },
  private val downloadConditions: DownloadConditions = DownloadConditions.Builder().build()
) {
  private val translators = ConcurrentHashMap<OfflineTargetLanguage, Translator>()
  private val translationCache = ConcurrentHashMap<String, String>()
  private val languageMutexes = mapOf(
    OfflineTargetLanguage.ENGLISH to Mutex(),
    OfflineTargetLanguage.URDU to Mutex()
  )

  private val _modelDownloadStatus = MutableStateFlow(
    mapOf(
      OfflineTargetLanguage.ENGLISH to ModelDownloadStatus.IDLE,
      OfflineTargetLanguage.URDU to ModelDownloadStatus.IDLE
    )
  )
  val modelDownloadStatus: StateFlow<Map<OfflineTargetLanguage, ModelDownloadStatus>> =
    _modelDownloadStatus.asStateFlow()

  private fun getOrCreateTranslator(targetLanguage: OfflineTargetLanguage): Translator {
    return translators.getOrPut(targetLanguage) { translatorFactory(targetLanguage) }
  }

  private fun cacheKey(arabicText: String, targetLanguage: OfflineTargetLanguage): String {
    return "${targetLanguage.mlKitCode}::${arabicText.trim()}"
  }

  /**
   * Returns a cached offline translation immediately if available, or null otherwise.
   */
  fun getCachedTranslation(arabicText: String, targetLanguage: OfflineTargetLanguage): String? {
    val clean = arabicText.trim()
    if (clean.isEmpty()) return null
    return translationCache[cacheKey(clean, targetLanguage)]
  }

  /**
   * Ensures the required ML Kit Arabic -> [targetLanguage] offline language pack is downloaded.
   * Downloads automatically on demand without requiring manual user setup.
   */
  suspend fun ensureModelDownloaded(
    targetLanguage: OfflineTargetLanguage
  ): Result<Unit> = withContext(Dispatchers.IO) {
    val mutex = languageMutexes.getValue(targetLanguage)
    mutex.withLock {
      if (_modelDownloadStatus.value[targetLanguage] == ModelDownloadStatus.READY) {
        return@withContext Result.success(Unit)
      }
      _modelDownloadStatus.update { it + (targetLanguage to ModelDownloadStatus.DOWNLOADING) }
      try {
        val translator = getOrCreateTranslator(targetLanguage)
        translator.downloadModelIfNeeded(downloadConditions).awaitResult()
        _modelDownloadStatus.update { it + (targetLanguage to ModelDownloadStatus.READY) }
        Result.success(Unit)
      } catch (ce: CancellationException) {
        _modelDownloadStatus.update { it + (targetLanguage to ModelDownloadStatus.IDLE) }
        throw ce
      } catch (e: Exception) {
        _modelDownloadStatus.update { it + (targetLanguage to ModelDownloadStatus.FAILED) }
        Result.failure(
          IllegalStateException(
            "Unable to download offline ${targetLanguage.displayName} translation pack. " +
              "Connect briefly to download the on-device ML Kit model (~30 MB), then translate 100% offline. " +
              "(${e.localizedMessage ?: e.javaClass.simpleName})",
            e
          )
        )
      }
    }
  }

  /**
   * Translates verbatim Arabic text into [targetLanguage] completely on-device using Google ML Kit.
   * Automatically triggers [ensureModelDownloaded] if the language pack is not yet cached locally.
   * Long biographical entries are deterministically chunked at paragraph/sentence boundaries.
   */
  suspend fun translateFromArabic(
    arabicText: String,
    targetLanguage: OfflineTargetLanguage
  ): Result<String> = withContext(Dispatchers.IO) {
    val cleanSource = arabicText.trim()
    if (cleanSource.isEmpty()) {
      return@withContext Result.failure(IllegalArgumentException("Source Arabic text is empty."))
    }

    val key = cacheKey(cleanSource, targetLanguage)
    translationCache[key]?.let { cached ->
      return@withContext Result.success(cached)
    }

    val downloadResult = ensureModelDownloaded(targetLanguage)
    if (downloadResult.isFailure) {
      return@withContext Result.failure(
        downloadResult.exceptionOrNull()
          ?: IllegalStateException("Offline translation model unavailable.")
      )
    }

    try {
      val translator = getOrCreateTranslator(targetLanguage)
      val chunks = OfflineTranslator.splitArabicIntoChunks(cleanSource)
      val translatedParts = ArrayList<String>(chunks.size)
      for (chunk in chunks) {
        val translatedChunk = translator.translate(chunk).awaitResult().trim()
        if (translatedChunk.isNotEmpty()) {
          translatedParts.add(translatedChunk)
        }
      }
      val fullTranslation = translatedParts.joinToString("\n")
      if (fullTranslation.isBlank()) {
        return@withContext Result.failure(
          IllegalStateException("Offline translator returned an empty result.")
        )
      }
      translationCache[key] = fullTranslation
      Result.success(fullTranslation)
    } catch (ce: CancellationException) {
      throw ce
    } catch (e: Exception) {
      Result.failure(
        IllegalStateException(
          "Offline ${targetLanguage.displayName} translation failed: ${e.localizedMessage ?: e.javaClass.simpleName}",
          e
        )
      )
    }
  }

  /**
   * Clears in-memory translated strings while keeping downloaded ML Kit models on device.
   */
  fun clearTranslationCache() {
    translationCache.clear()
  }

  /**
   * Releases native ML Kit translator resources. Safe to call on app shutdown.
   */
  fun close() {
    translators.values.forEach { translator ->
      runCatching { translator.close() }
    }
    translators.clear()
    _modelDownloadStatus.value = mapOf(
      OfflineTargetLanguage.ENGLISH to ModelDownloadStatus.IDLE,
      OfflineTargetLanguage.URDU to ModelDownloadStatus.IDLE
    )
  }
}

/**
 * App-wide entry point for 100% offline Arabic -> English & Arabic -> Urdu ML Kit translation.
 */
object OfflineTranslator {
  const val DEFAULT_MAX_CHUNK_CHARS: Int = 850

  val context: TranslationContext = TranslationContext()

  val modelDownloadStatus: StateFlow<Map<OfflineTargetLanguage, ModelDownloadStatus>>
    get() = context.modelDownloadStatus

  fun getCachedTranslation(
    arabicText: String,
    targetLanguage: OfflineTargetLanguage
  ): String? = context.getCachedTranslation(arabicText, targetLanguage)

  suspend fun ensureModelDownloaded(
    targetLanguage: OfflineTargetLanguage
  ): Result<Unit> = context.ensureModelDownloaded(targetLanguage)

  suspend fun translateFromArabic(
    arabicText: String,
    targetLanguage: OfflineTargetLanguage
  ): Result<String> = context.translateFromArabic(arabicText, targetLanguage)

  fun clearCache() = context.clearTranslationCache()

  fun close() = context.close()

  /**
   * Deterministically splits long classical Arabic biographies into translation-friendly chunks
   * while respecting paragraph breaks, Arabic/Latin punctuation, and word boundaries.
   */
  fun splitArabicIntoChunks(
    text: String,
    maxChunkChars: Int = DEFAULT_MAX_CHUNK_CHARS
  ): List<String> {
    val clean = text.trim()
    if (clean.isEmpty()) return emptyList()
    val safeLimit = maxChunkChars.coerceAtLeast(120)
    if (clean.length <= safeLimit) return listOf(clean)

    val result = mutableListOf<String>()
    val paragraphs = clean.split(Regex("\\n+")).map { it.trim() }.filter { it.isNotEmpty() }

    val currentBuilder = StringBuilder()
    fun flushBuilder() {
      val chunk = currentBuilder.toString().trim()
      if (chunk.isNotEmpty()) {
        result.add(chunk)
      }
      currentBuilder.clear()
    }

    for (paragraph in paragraphs) {
      if (paragraph.length <= safeLimit) {
        if (currentBuilder.isNotEmpty() && currentBuilder.length + 1 + paragraph.length > safeLimit) {
          flushBuilder()
        }
        if (currentBuilder.isNotEmpty()) currentBuilder.append('\n')
        currentBuilder.append(paragraph)
      } else {
        flushBuilder()
        var start = 0
        while (start < paragraph.length) {
          val remaining = paragraph.length - start
          if (remaining <= safeLimit) {
            result.add(paragraph.substring(start).trim())
            break
          }
          val windowEnd = start + safeLimit
          val slice = paragraph.substring(start, windowEnd)
          val sentenceCut = slice.lastIndexOfAny(charArrayOf('۔', '.', '،', '؛', '؟', '!', ':'))
          val splitOffset = when {
            sentenceCut >= safeLimit / 3 -> sentenceCut + 1
            else -> {
              val spaceCut = slice.lastIndexOf(' ')
              if (spaceCut > 0) spaceCut else safeLimit
            }
          }
          val piece = paragraph.substring(start, start + splitOffset).trim()
          if (piece.isNotEmpty()) {
            result.add(piece)
          }
          start += splitOffset
          while (start < paragraph.length && paragraph[start].isWhitespace()) {
            start++
          }
        }
      }
    }
    flushBuilder()
    return result
  }
}

/**
 * Awaits a Google Play Services [Task] using structured Kotlin coroutine cancellation.
 */
internal suspend fun <T> Task<T>.awaitResult(): T = suspendCancellableCoroutine { continuation ->
  addOnSuccessListener { value ->
    if (continuation.isActive) {
      continuation.resume(value)
    }
  }
  addOnFailureListener { exception ->
    if (continuation.isActive) {
      continuation.resumeWithException(exception)
    }
  }
  addOnCanceledListener {
    continuation.cancel()
  }
}
