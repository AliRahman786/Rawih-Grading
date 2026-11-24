package com.example.service

import com.example.model.AiFeatureResult
import com.example.model.Evaluation
import com.example.model.Narrator
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Verification payload returned by [GeminiService.verifyConnection].
 */
data class GeminiVerificationResult(
  val success: Boolean,
  val status: String,
  val message: String,
  val modelUsed: String = GeminiService.DEFAULT_MODEL
)

/**
 * BYOK (Bring Your Own Key) Android Gemini API service explicitly targeting `gemini-3.5-flash`.
 *
 * Security & Scholarly Integrity Invariants:
 * 1. Exclusively targets [DEFAULT_MODEL] (`gemini-3.5-flash`).
 * 2. Dynamically accepts the user's API key from the Settings profile — never hardcodes or logs keys.
 * 3. Sends the API key strictly via the `x-goog-api-key` HTTP header (never in query parameters).
 * 4. Strictly prohibited from live narrator search or fabricating narrator gradings/citations.
 */
class GeminiService(
  private val httpClient: OkHttpClient = defaultHttpClient()
) {

  companion object {
    const val DEFAULT_MODEL: String = "gemini-3.5-flash"
    const val FLASH_LITE_MODEL: String = "gemini-3.5-flash-lite"
    val SUPPORTED_MODELS: List<String> = listOf(DEFAULT_MODEL, FLASH_LITE_MODEL)

    private const val GEMINI_API_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()

    const val AI_BOUNDARY_DISCLAIMER: String =
      "Critical Research Rule: AI-generated explanation based solely on retrieved source passage. " +
        "Gemini ($DEFAULT_MODEL / $FLASH_LITE_MODEL) cannot invent narrator gradings or citations."

    private const val SCHOLARLY_SYSTEM_INSTRUCTION: String =
      "You are an academic research assistant for Ilm al-Rijal (Hadith narrator biography & Jarh wa Ta'dil). " +
        "STRICT RULES: " +
        "1. NEVER invent, guess, or fabricate narrator gradings, chains, page numbers, or classical book citations. " +
        "2. Operate EXCLUSIVELY on the exact verbatim Arabic passage provided in the prompt. " +
        "3. Preserve classical scholarly nuance (e.g., Thiqah, Saduq, Da'if, Matruk, Layyin al-Hadith) accurately. " +
        "4. If the provided passage is insufficient, explicitly state that the source text does not specify it."

    fun defaultHttpClient(): OkHttpClient = OkHttpClient.Builder()
      .connectTimeout(20, TimeUnit.SECONDS)
      .readTimeout(45, TimeUnit.SECONDS)
      .writeTimeout(20, TimeUnit.SECONDS)
      .build()

    /**
     * Enforces supported Gemini 3.5 models (`gemini-3.5-flash`, `gemini-3.5-flash-lite`).
     */
    fun resolveModel(requestedModel: String?): String {
      val clean = requestedModel?.trim().orEmpty()
      if (clean.isEmpty()) return DEFAULT_MODEL
      require(clean in SUPPORTED_MODELS) {
        "Unsupported Gemini model '$clean'. RawihGrading supports: ${SUPPORTED_MODELS.joinToString(", ")}"
      }
      return clean
    }

    /**
     * Builds the REST endpoint URL for the specified Gemini model without embedding API keys in the URL.
     */
    fun buildGenerateContentUrl(modelName: String = DEFAULT_MODEL): String {
      val resolved = resolveModel(modelName)
      return "$GEMINI_API_BASE_URL/$resolved:generateContent"
    }

    /**
     * Masks an API key for safe display in Settings UI (never returns the raw secret).
     */
    fun maskApiKey(apiKey: String): String {
      val clean = apiKey.trim()
      return if (clean.length > 10) {
        "${clean.take(6)}...${clean.takeLast(4)}"
      } else if (clean.isNotEmpty()) {
        "********"
      } else {
        ""
      }
    }
  }

  /**
   * Verifies that the user-supplied BYOK API key can authenticate against `gemini-3.5-flash`
   * or `gemini-3.5-flash-lite` without running out of thinking tokens.
   */
  suspend fun verifyConnection(
    apiKey: String,
    modelName: String = DEFAULT_MODEL
  ): GeminiVerificationResult = withContext(Dispatchers.IO) {
    val cleanKey = apiKey.trim()
    if (cleanKey.isBlank()) {
      return@withContext GeminiVerificationResult(
        success = false,
        status = "NOT_CONFIGURED",
        message = "No API key provided. Enter your Google AI Studio developer key in Settings."
      )
    }

    val resolvedModel = runCatching { resolveModel(modelName) }.getOrElse { err ->
      return@withContext GeminiVerificationResult(
        success = false,
        status = "INVALID_MODEL",
        message = err.message ?: "Unsupported Gemini model."
      )
    }

    val result = executePrompt(
      apiKey = cleanKey,
      prompt = "Reply with OK.",
      modelName = resolvedModel,
      maxOutputTokens = 256,
      includeSystemInstruction = false,
      allowEmptyOkOnHttp200 = true
    )

    result.fold(
      onSuccess = {
        GeminiVerificationResult(
          success = true,
          status = "VERIFIED",
          message = "API key verified successfully with $resolvedModel.",
          modelUsed = resolvedModel
        )
      },
      onFailure = { error ->
        val msg = error.message ?: "Unable to verify Gemini API key."
        val status = when {
          msg.contains("401") || msg.contains("403") || msg.contains("API key", ignoreCase = true) -> "INVALID_KEY"
          msg.contains("429") || msg.contains("quota", ignoreCase = true) -> "QUOTA_EXCEEDED"
          else -> "ERROR"
        }
        GeminiVerificationResult(
          success = false,
          status = status,
          message = msg,
          modelUsed = resolvedModel
        )
      }
    )
  }

  /**
   * Translates a verbatim Arabic scholarly statement using the user's BYOK key.
   */
  suspend fun translatePassage(
    apiKey: String,
    evaluation: Evaluation,
    targetLanguage: String,
    modelName: String = DEFAULT_MODEL
  ): Result<AiFeatureResult> {
    val resolvedModel = runCatching { resolveModel(modelName) }.getOrElse { return Result.failure(it) }
    val normalizedTarget = if (targetLanguage.equals("roman_urdu", ignoreCase = true) ||
      targetLanguage.contains("urdu", ignoreCase = true)
    ) "Roman Urdu" else "English"

    val prompt = buildString {
      appendLine("Translate the following verbatim classical Arabic Jarh wa Ta'dil statement into accurate academic $normalizedTarget.")
      appendLine("Scholar: ${evaluation.scholarNameEnglish}")
      appendLine("Source: ${evaluation.bookTitleEnglish}")
      appendLine("Verbatim Arabic Statement:")
      appendLine(evaluation.statementArabic)
      appendLine()
      append("Provide only the faithful translation without adding external claims or fabricated gradings.")
    }

    return executePrompt(apiKey = apiKey, prompt = prompt, modelName = resolvedModel).map { output ->
      AiFeatureResult(
        title = "$normalizedTarget Translation • ${evaluation.scholarNameEnglish}",
        originalArabicQuote = evaluation.statementArabic,
        aiContent = output,
        targetLanguage = normalizedTarget,
        modelUsed = resolvedModel,
        disclaimer = AI_BOUNDARY_DISCLAIMER
      )
    }
  }

  /**
   * Explains a classical Jarh wa Ta'dil technical term using the active Gemini 3.5 model.
   */
  suspend fun explainTerminology(
    apiKey: String,
    termArabic: String,
    termEnglish: String,
    modelName: String = DEFAULT_MODEL
  ): Result<AiFeatureResult> {
    val resolvedModel = runCatching { resolveModel(modelName) }.getOrElse { return Result.failure(it) }
    val prompt = buildString {
      appendLine("Explain the classical Ilm al-Rijal / Jarh wa Ta'dil term below in structured academic form.")
      appendLine("Arabic Term: $termArabic")
      if (termEnglish.isNotBlank()) appendLine("Transliteration: $termEnglish")
      append("Include: (1) Scholarly Rank/Level, (2) English Definition, (3) Roman Urdu Definition, and (4) Classical Usage Notes.")
    }

    return executePrompt(apiKey = apiKey, prompt = prompt, modelName = resolvedModel).map { output ->
      AiFeatureResult(
        title = "Terminology Analysis • $termArabic",
        originalArabicQuote = termArabic,
        aiContent = output,
        targetLanguage = "Academic English & Roman Urdu",
        modelUsed = resolvedModel,
        disclaimer = AI_BOUNDARY_DISCLAIMER
      )
    }
  }

  /**
   * Explains a verified retrieved classical Arabic passage strictly grounded in the provided excerpt.
   */
  suspend fun explainPassage(
    apiKey: String,
    evaluation: Evaluation,
    modelName: String = DEFAULT_MODEL
  ): Result<AiFeatureResult> {
    val resolvedModel = runCatching { resolveModel(modelName) }.getOrElse { return Result.failure(it) }
    val prompt = buildString {
      appendLine("Explain the following verified classical Arabic Rijal passage strictly based on its wording.")
      appendLine("Scholar: ${evaluation.scholarNameEnglish}")
      appendLine("Book: ${evaluation.bookTitleEnglish} (Vol. ${evaluation.volume}, p. ${evaluation.page})")
      appendLine("Verbatim Arabic Passage:")
      appendLine(evaluation.statementArabic)
      appendLine()
      append("Provide concise linguistic and methodological context without adding outside citations.")
    }

    return executePrompt(apiKey = apiKey, prompt = prompt, modelName = resolvedModel).map { output ->
      AiFeatureResult(
        title = "Passage Explanation • ${evaluation.scholarNameEnglish}",
        originalArabicQuote = evaluation.statementArabic,
        aiContent = output,
        targetLanguage = "Scholarly English",
        modelUsed = resolvedModel,
        disclaimer = AI_BOUNDARY_DISCLAIMER
      )
    }
  }

  /**
   * Organizes already-retrieved scholarly evaluations into a structured comparison without inventing facts.
   */
  suspend fun structureEvidence(
    apiKey: String,
    narrator: Narrator,
    modelName: String = DEFAULT_MODEL
  ): Result<AiFeatureResult> {
    if (narrator.evaluations.isEmpty()) {
      return Result.failure(
        IllegalStateException("INSUFFICIENT VERIFIED EVIDENCE: No retrieved scholarly statements exist for ${narrator.nameEnglish}.")
      )
    }
    val resolvedModel = runCatching { resolveModel(modelName) }.getOrElse { return Result.failure(it) }
    val prompt = buildString {
      appendLine("Synthesize ONLY the verified retrieved statements below for narrator ${narrator.nameEnglish} (${narrator.nameArabic}).")
      appendLine("Do NOT add any scholar, book, or grading not listed below.")
      narrator.evaluations.forEachIndexed { index, ev ->
        appendLine("${index + 1}. [${ev.type.name}] ${ev.scholarNameEnglish} (${ev.bookTitleEnglish}, Vol.${ev.volume} p.${ev.page}): ${ev.statementArabic}")
      }
      append("Summarize Praise (Ta'dil), Criticism (Jarh), and Neutral points cleanly.")
    }

    return executePrompt(apiKey = apiKey, prompt = prompt, modelName = resolvedModel).map { output ->
      AiFeatureResult(
        title = "Structured Evidence Synthesis • ${narrator.nameEnglish}",
        originalArabicQuote = narrator.nameArabic,
        aiContent = output,
        targetLanguage = "Structured Academic Summary",
        modelUsed = resolvedModel,
        disclaimer = AI_BOUNDARY_DISCLAIMER
      )
    }
  }

  /**
   * Executes a single text generation request against the Gemini API using dynamic BYOK credentials.
   */
  suspend fun executePrompt(
    apiKey: String,
    prompt: String,
    modelName: String = DEFAULT_MODEL,
    maxOutputTokens: Int = 2048,
    includeSystemInstruction: Boolean = true,
    allowEmptyOkOnHttp200: Boolean = false
  ): Result<String> = withContext(Dispatchers.IO) {
    val cleanKey = apiKey.trim()
    if (cleanKey.isBlank()) {
      return@withContext Result.failure(
        IllegalStateException("No Gemini API key configured. Enter your API key in Settings.")
      )
    }

    val resolvedModel = runCatching { resolveModel(modelName) }.getOrElse {
      return@withContext Result.failure(it)
    }

    val requestPayload = JSONObject().apply {
      if (includeSystemInstruction) {
        put(
          "systemInstruction",
          JSONObject().put(
            "parts",
            JSONArray().put(JSONObject().put("text", SCHOLARLY_SYSTEM_INSTRUCTION))
          )
        )
      }
      put(
        "contents",
        JSONArray().put(
          JSONObject()
            .put("role", "user")
            .put("parts", JSONArray().put(JSONObject().put("text", prompt)))
        )
      )
      put(
        "generationConfig",
        JSONObject()
          .put("temperature", 0.1)
          .put("maxOutputTokens", maxOutputTokens)
      )
    }

    val request = Request.Builder()
      .url(buildGenerateContentUrl(resolvedModel))
      .addHeader("x-goog-api-key", cleanKey)
      .addHeader("Content-Type", "application/json")
      .post(requestPayload.toString().toRequestBody(JSON_MEDIA_TYPE))
      .build()

    try {
      httpClient.newCall(request).execute().use { response ->
        val rawBody = response.body?.string().orEmpty()
        if (!response.isSuccessful) {
          val apiMessage = extractApiErrorMessage(rawBody)
          return@withContext Result.failure(
            IllegalStateException(
              "Gemini API error (HTTP ${response.code}) on $resolvedModel: ${apiMessage ?: "Request failed."}"
            )
          )
        }

        val generatedText = extractGeneratedText(rawBody)
        if (!generatedText.isNullOrBlank()) {
          return@withContext Result.success(generatedText.trim())
        }

        // Thinking models (gemini-3.5-flash / gemini-3.5-flash-lite) may consume all tokens in
        // internal reasoning on short verification pings yet still return HTTP 200 with valid
        // candidates/usageMetadata confirming authentication succeeded.
        if (allowEmptyOkOnHttp200 && hasValidGeminiEnvelope(rawBody)) {
          return@withContext Result.success("OK")
        }

        val finishReason = extractFinishReason(rawBody)
        val detail = if (!finishReason.isNullOrBlank()) " (finishReason=$finishReason)" else ""
        Result.failure(
          IllegalStateException("Gemini ($resolvedModel) returned an empty response$detail.")
        )
      }
    } catch (e: Exception) {
      Result.failure(
        IllegalStateException(
          "Network error contacting Gemini ($resolvedModel): ${e.localizedMessage ?: e.javaClass.simpleName}",
          e
        )
      )
    }
  }

  private fun hasValidGeminiEnvelope(rawJson: String): Boolean {
    return runCatching {
      val root = JSONObject(rawJson)
      val hasCandidates = (root.optJSONArray("candidates")?.length() ?: 0) > 0
      val hasUsage = root.optJSONObject("usageMetadata") != null
      hasCandidates || hasUsage
    }.getOrDefault(false)
  }

  private fun extractFinishReason(rawJson: String): String? {
    return runCatching {
      val root = JSONObject(rawJson)
      val candidates = root.optJSONArray("candidates") ?: return null
      if (candidates.length() == 0) return null
      candidates.getJSONObject(0).optString("finishReason", "").takeIf { it.isNotBlank() }
    }.getOrNull()
  }

  private fun extractGeneratedText(rawJson: String): String? {
    return runCatching {
      val root = JSONObject(rawJson)
      val candidates = root.optJSONArray("candidates") ?: return null
      if (candidates.length() == 0) return null
      val visibleBuffer = StringBuilder()
      val fallbackBuffer = StringBuilder()
      for (cIdx in 0 until candidates.length()) {
        val content = candidates.getJSONObject(cIdx).optJSONObject("content") ?: continue
        val parts = content.optJSONArray("parts") ?: continue
        for (i in 0 until parts.length()) {
          val part = parts.getJSONObject(i)
          val text = part.optString("text", "")
          if (text.isEmpty()) continue
          if (part.optBoolean("thought", false)) {
            fallbackBuffer.append(text)
          } else {
            visibleBuffer.append(text)
          }
        }
        if (visibleBuffer.isNotEmpty()) break
      }
      when {
        visibleBuffer.isNotEmpty() -> visibleBuffer.toString()
        fallbackBuffer.isNotEmpty() -> fallbackBuffer.toString()
        else -> null
      }
    }.getOrNull()
  }

  private fun extractApiErrorMessage(rawJson: String): String? {
    return runCatching {
      val root = JSONObject(rawJson)
      root.optJSONObject("error")?.optString("message")?.takeIf { it.isNotBlank() }
    }.getOrNull()
  }
}
