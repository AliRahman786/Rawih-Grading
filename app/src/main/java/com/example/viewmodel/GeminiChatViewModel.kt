package com.example.viewmodel

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.google.firebase.Firebase
import com.google.firebase.ai.Chat
import com.google.firebase.ai.GenerativeModel
import com.google.firebase.ai.ai
import com.google.firebase.ai.type.content
import java.util.UUID
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeout

private const val TAG = "GeminiChatViewModel"

enum class GeminiScholarModel(
  val modelId: String,
  val displayLabel: String,
  val shortTag: String
) {
  FLASH_DEFAULT(
    modelId = "gemini-3.8-flash",
    displayLabel = "Gemini 3.8 Flash (Recommended)",
    shortTag = "3.8 Flash"
  ),
  FLASH_LITE(
    modelId = "gemini-3.5-flash-lite",
    displayLabel = "Gemini 3.5 Flash-Lite (Ultra Fast)",
    shortTag = "3.5 Lite"
  ),
  ARGON_REASONING(
    modelId = "gemini-4-argon",
    displayLabel = "Gemini 4 Argon (Deep Reasoning)",
    shortTag = "4 Argon"
  )
}

data class GeminiChatMessage(
  val id: String = UUID.randomUUID().toString(),
  val isUser: Boolean,
  val text: String,
  val isStreaming: Boolean = false,
  val isError: Boolean = false,
  val modelTag: String? = null
)

sealed interface GeminiChatStatus {
  data object Idle : GeminiChatStatus
  data object Loading : GeminiChatStatus
  data object Streaming : GeminiChatStatus
  data class Success(val lastReply: String) : GeminiChatStatus
  data class Error(val message: String) : GeminiChatStatus
}

data class GeminiChatUiState(
  val selectedModel: GeminiScholarModel = GeminiScholarModel.FLASH_DEFAULT,
  val messages: List<GeminiChatMessage> = emptyList(),
  val status: GeminiChatStatus = GeminiChatStatus.Idle,
  val latestSpokenReplyId: String? = null
)

class GeminiChatViewModel : ViewModel() {

  private val systemInstructionContent by lazy {
    content {
      text(
        """
        You are the RawihGrading Scholarly Assistant, an expert in Ilm al-Rijal (علم الرجال),
        Hadith narrator criticism & validation (al-Jarh wa al-Ta'dil — الجرح والتعديل),
        and classical biographical dictionaries (Tahdhib al-Kamal, Taqrib al-Tahdhib,
        Mizan al-I'tidal, Siyar A'lam al-Nubala, al-Jarh wa al-Ta'dil of Ibn Abi Hatim).

        Strict Academic Integrity Rules:
        1. NEVER fabricate volume numbers, page numbers, or classical quotes. If you do not
           have an exact verified page reference, explicitly state that the user should verify
           the exact page in the RawihGrading EPUB Search tab.
        2. Preserve scholarly plurality (Ikhtilaf) — clearly distinguish between Ta'dil
           (validation) and Jarh (criticism) statements from different Imams (e.g., Ibn Ma'in,
           Ahmad ibn Hanbal, al-Bukhari, Abu Hatim, al-Nasa'i, Ibn Hajar, al-Dhahabi).
        3. Respond clearly in the language the user asks in (English, Arabic, or Roman Urdu),
           including original Arabic classical terms (e.g., ثقة، صدوق، ضعيف، متروك) where helpful.
        4. Keep answers structured, concise, and easy to read on mobile devices.
        """.trimIndent()
      )
    }
  }

  private val modelCache = mutableMapOf<GeminiScholarModel, GenerativeModel>()
  private var activeChatModel: GeminiScholarModel? = null
  private var activeChat: Chat? = null
  private var activeJob: Job? = null

  private val _uiState = MutableStateFlow(GeminiChatUiState())
  val uiState: StateFlow<GeminiChatUiState> = _uiState.asStateFlow()

  private fun getOrCreateModel(model: GeminiScholarModel): GenerativeModel {
    return modelCache.getOrPut(model) {
      Firebase.ai.generativeModel(
        modelName = model.modelId,
        systemInstruction = systemInstructionContent
      )
    }
  }

  private fun getOrCreateChat(model: GeminiScholarModel): Chat {
    val existing = activeChat
    if (existing != null && activeChatModel == model) {
      return existing
    }
    val history = _uiState.value.messages
      .filter { !it.isError && it.text.isNotBlank() }
      .map { msg ->
        content(role = if (msg.isUser) "user" else "model") {
          text(msg.text)
        }
      }
    val freshChat = getOrCreateModel(model).startChat(history = history)
    activeChat = freshChat
    activeChatModel = model
    return freshChat
  }

  fun selectModel(model: GeminiScholarModel) {
    if (_uiState.value.selectedModel == model) return
    activeChat = null
    activeChatModel = null
    _uiState.update { it.copy(selectedModel = model) }
  }

  fun clearConversation() {
    activeJob?.cancel()
    activeJob = null
    activeChat = null
    activeChatModel = null
    _uiState.update {
      it.copy(
        messages = emptyList(),
        status = GeminiChatStatus.Idle,
        latestSpokenReplyId = null
      )
    }
  }

  fun dismissError() {
    if (_uiState.value.status is GeminiChatStatus.Error) {
      _uiState.update { it.copy(status = GeminiChatStatus.Idle) }
    }
  }

  fun sendMessage(rawPrompt: String, triggerVoiceReply: Boolean = false) {
    val prompt = rawPrompt.trim()
    if (prompt.isEmpty()) return

    val currentStatus = _uiState.value.status
    if (currentStatus is GeminiChatStatus.Loading || currentStatus is GeminiChatStatus.Streaming) {
      return
    }

    val chosenModel = _uiState.value.selectedModel
    val userMessage = GeminiChatMessage(isUser = true, text = prompt)
    val assistantMsgId = UUID.randomUUID().toString()
    val placeholderAssistant = GeminiChatMessage(
      id = assistantMsgId,
      isUser = false,
      text = "",
      isStreaming = true,
      modelTag = chosenModel.shortTag
    )

    _uiState.update {
      it.copy(
        messages = it.messages + userMessage + placeholderAssistant,
        status = GeminiChatStatus.Loading
      )
    }

    activeJob = viewModelScope.launch {
      val accumulated = StringBuilder()
      try {
        val chat = getOrCreateChat(chosenModel)
        withTimeout(60_000L) {
          chat.sendMessageStream(prompt).collect { chunk ->
            val piece = chunk.text.orEmpty()
            if (piece.isNotEmpty()) {
              accumulated.append(piece)
              val currentText = accumulated.toString()
              _uiState.update { state ->
                state.copy(
                  status = GeminiChatStatus.Streaming,
                  messages = state.messages.map { msg ->
                    if (msg.id == assistantMsgId) {
                      msg.copy(text = currentText, isStreaming = true)
                    } else {
                      msg
                    }
                  }
                )
              }
            }
          }
        }

        val finalText = accumulated.toString().trim()
        if (finalText.isNotEmpty()) {
          _uiState.update { state ->
            state.copy(
              status = GeminiChatStatus.Success(finalText),
              latestSpokenReplyId = if (triggerVoiceReply) assistantMsgId else state.latestSpokenReplyId,
              messages = state.messages.map { msg ->
                if (msg.id == assistantMsgId) {
                  msg.copy(text = finalText, isStreaming = false, isError = false)
                } else {
                  msg
                }
              }
            )
          }
        } else {
          val emptyMsg = "Gemini returned an empty response. Please try rephrasing your question."
          _uiState.update { state ->
            state.copy(
              status = GeminiChatStatus.Error(emptyMsg),
              messages = state.messages.filterNot { it.id == assistantMsgId }
            )
          }
        }
      } catch (e: TimeoutCancellationException) {
        Log.e(TAG, "Gemini streaming timed out after 60s", e)
        val timeoutMsg = "Request timed out after 60 seconds. Check your network and try again."
        _uiState.update { state ->
          state.copy(
            status = GeminiChatStatus.Error(timeoutMsg),
            messages = state.messages.filterNot { it.id == assistantMsgId && it.text.isBlank() }
              .map { if (it.id == assistantMsgId) it.copy(isStreaming = false) else it }
          )
        }
      } catch (e: CancellationException) {
        // Always rethrow CancellationException to preserve cooperative coroutine cancellation
        throw e
      } catch (e: Exception) {
        Log.e(TAG, "Firebase AI Logic inference failed", e)
        val errorText = e.localizedMessage?.takeIf { it.isNotBlank() }
          ?: "Gemini AI request failed. Please verify internet connectivity and try again."
        _uiState.update { state ->
          state.copy(
            status = GeminiChatStatus.Error(errorText),
            messages = state.messages.filterNot { it.id == assistantMsgId && it.text.isBlank() }
              .map { if (it.id == assistantMsgId) it.copy(isStreaming = false) else it }
          )
        }
      }
    }
  }

  override fun onCleared() {
    super.onCleared()
    activeJob?.cancel()
  }
}
