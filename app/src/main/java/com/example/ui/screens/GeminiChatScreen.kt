package com.example.ui.screens

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.R
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.WindowDimensions
import com.example.viewmodel.GeminiChatMessage
import com.example.viewmodel.GeminiChatStatus
import com.example.viewmodel.GeminiChatViewModel
import com.example.viewmodel.GeminiScholarModel
import java.util.Locale
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun GeminiChatScreen(
  language: Language,
  windowDimensions: WindowDimensions,
  chatViewModel: GeminiChatViewModel = viewModel()
) {
  val uiState by chatViewModel.uiState.collectAsStateWithLifecycle()
  val context = LocalContext.current
  val clipboardManager = LocalClipboardManager.current
  val coroutineScope = rememberCoroutineScope()
  val listState = rememberLazyListState()

  var inputText by remember { mutableStateOf("") }
  var showModelMenu by remember { mutableStateOf(false) }
  var voiceReplyEnabled by remember { mutableStateOf(false) }
  var isListening by remember { mutableStateOf(false) }
  var partialTranscript by remember { mutableStateOf("") }
  var voiceNotice by remember { mutableStateOf<String?>(null) }

  // Android Text-to-Speech for spoken Gemini replies
  var ttsReady by remember { mutableStateOf(false) }
  val tts = remember {
    var instance: TextToSpeech? = null
    instance = TextToSpeech(context.applicationContext) { status ->
      if (status == TextToSpeech.SUCCESS) {
        ttsReady = true
        val locale = if (language == Language.ARABIC) Locale("ar") else Locale.US
        instance?.language = locale
      }
    }
    instance
  }

  LaunchedEffect(language, ttsReady) {
    if (ttsReady) {
      val targetLocale = if (language == Language.ARABIC) Locale("ar") else Locale.US
      runCatching { tts.language = targetLocale }
    }
  }

  // Speak completed reply aloud when Voice Reply is enabled or triggered by mic
  var lastSpokenId by remember { mutableStateOf<String?>(null) }
  LaunchedEffect(uiState.latestSpokenReplyId, uiState.status, voiceReplyEnabled, ttsReady) {
    val status = uiState.status
    val targetId = uiState.latestSpokenReplyId
    if (ttsReady && status is GeminiChatStatus.Success && (voiceReplyEnabled || (targetId != null && targetId != lastSpokenId))) {
      lastSpokenId = targetId
      val cleanSpeech = status.lastReply
        .replace(Regex("[*_`#]"), " ")
        .replace(Regex("\\s+"), " ")
        .trim()
        .take(1200)
      if (cleanSpeech.isNotEmpty()) {
        runCatching {
          tts.speak(cleanSpeech, TextToSpeech.QUEUE_FLUSH, null, targetId ?: "gemini_reply")
        }
      }
    }
  }

  // Android SpeechRecognizer for hands-free voice questions
  val speechRecognizer = remember {
    if (SpeechRecognizer.isRecognitionAvailable(context)) {
      SpeechRecognizer.createSpeechRecognizer(context)
    } else {
      null
    }
  }

  fun startListeningNow() {
    if (speechRecognizer == null) {
      voiceNotice = if (language == Language.ARABIC) {
        "التعرف الصوتي غير متوفر على هذا الجهاز."
      } else {
        "Speech recognition service is unavailable on this device."
      }
      return
    }
    runCatching { tts.stop() }
    voiceNotice = null
    partialTranscript = ""
    isListening = true
    val speechLocale = if (language == Language.ARABIC) "ar-SA" else "en-US"
    val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
      putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
      putExtra(RecognizerIntent.EXTRA_LANGUAGE, speechLocale)
      putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
    }
    speechRecognizer.setRecognitionListener(object : RecognitionListener {
      override fun onReadyForSpeech(params: Bundle?) {
        isListening = true
      }

      override fun onBeginningOfSpeech() {}
      override fun onRmsChanged(rmsdB: Float) {}
      override fun onBufferReceived(buffer: ByteArray?) {}
      override fun onEndOfSpeech() {
        isListening = false
      }

      override fun onError(error: Int) {
        isListening = false
        partialTranscript = ""
        voiceNotice = when (error) {
          SpeechRecognizer.ERROR_NO_MATCH -> if (language == Language.ARABIC) "لم يُسمع صوت واضح. حاول مرة أخرى." else "Didn't catch that. Tap mic and try again."
          SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "Voice recognition network error."
          SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> context.getString(R.string.gemini_mic_permission_denied)
          else -> if (language == Language.ARABIC) "تعذر الاستماع حالياً." else "Voice capture stopped. Tap mic to retry."
        }
      }

      override fun onResults(results: Bundle?) {
        isListening = false
        val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
        val spoken = matches?.firstOrNull()?.trim().orEmpty()
        partialTranscript = ""
        if (spoken.isNotEmpty()) {
          voiceReplyEnabled = true
          chatViewModel.sendMessage(spoken, triggerVoiceReply = true)
        }
      }

      override fun onPartialResults(partialResults: Bundle?) {
        val partial = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
        if (!partial.isNullOrBlank()) {
          partialTranscript = partial
        }
      }

      override fun onEvent(eventType: Int, params: Bundle?) {}
    })
    runCatching { speechRecognizer.startListening(intent) }.onFailure { err ->
      isListening = false
      voiceNotice = err.localizedMessage ?: "Unable to start microphone."
    }
  }

  val micPermissionLauncher = rememberLauncherForActivityResult(
    contract = ActivityResultContracts.RequestPermission()
  ) { granted ->
    if (granted) {
      startListeningNow()
    } else {
      voiceNotice = context.getString(R.string.gemini_mic_permission_denied)
    }
  }

  fun handleMicToggle() {
    if (isListening) {
      isListening = false
      runCatching { speechRecognizer?.stopListening() }
      return
    }
    val hasMicPermission = ContextCompat.checkSelfPermission(
      context,
      Manifest.permission.RECORD_AUDIO
    ) == PackageManager.PERMISSION_GRANTED
    if (hasMicPermission) {
      startListeningNow()
    } else {
      micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
    }
  }

  DisposableEffect(Unit) {
    onDispose {
      runCatching { speechRecognizer?.destroy() }
      runCatching { tts.stop(); tts.shutdown() }
    }
  }

  LaunchedEffect(uiState.messages.size, uiState.messages.lastOrNull()?.text?.length) {
    if (uiState.messages.isNotEmpty()) {
      listState.animateScrollToItem(uiState.messages.lastIndex)
    }
  }

  val isBusy = uiState.status is GeminiChatStatus.Loading || uiState.status is GeminiChatStatus.Streaming
  val starterPrompts = remember(language) {
    if (language == Language.ARABIC) {
      listOf(
        "اشرح الفرق بين ثقة ثبت وصدوق في علم الجرح والتعديل",
        "ما ضوابط قبول الجرح المفسر عند ابن حجر والذهبي؟",
        "كيف نميّز بين علي بن المديني وغيره في كتب التراجم؟"
      )
    } else {
      listOf(
        "Compare Thiqah, Saduq, and Layyin in Jarh wa Ta'dil",
        "Explain the methodology of Ibn Hajar in Taqrib al-Tahdhib",
        "When does detailed Jarh take precedence over Ta'dil?"
      )
    }
  }

  Box(
    modifier = Modifier.fillMaxSize(),
    contentAlignment = Alignment.TopCenter
  ) {
    Column(
      modifier = Modifier
        .fillMaxSize()
        .widthIn(max = 780.dp)
        .padding(horizontal = if (windowDimensions.isTabletOrExpanded) 20.dp else 10.dp, vertical = 6.dp)
        .testTag("gemini_chat_screen"),
      verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      // Compact Top Header Strip: Title + Model Selector + Voice Toggle + Clear
      Surface(
        shape = RoundedCornerShape(12.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
        border = BorderStroke(1.dp, VerifiedEmerald.copy(alpha = 0.35f)),
        modifier = Modifier.fillMaxWidth()
      ) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 10.dp, vertical = 6.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.weight(1f)
          ) {
            Icon(
              imageVector = Icons.Default.AutoAwesome,
              contentDescription = null,
              tint = VerifiedEmerald,
              modifier = Modifier.size(18.dp)
            )
            Text(
              text = stringResource(
                if (language == Language.ARABIC) R.string.gemini_chat_title_ar else R.string.gemini_chat_title
              ),
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface,
              maxLines = 1,
              overflow = TextOverflow.Ellipsis
            )
          }

          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp)
          ) {
            // Model Selector Pill
            Box {
              Surface(
                onClick = { showModelMenu = true },
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.5f)),
                modifier = Modifier.testTag("gemini_model_selector_btn")
              ) {
                Row(
                  modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp),
                  verticalAlignment = Alignment.CenterVertically,
                  horizontalArrangement = Arrangement.spacedBy(3.dp)
                ) {
                  Text(
                    text = uiState.selectedModel.shortTag,
                    style = MaterialTheme.typography.labelSmall,
                    fontWeight = FontWeight.Bold,
                    color = ElegantGold,
                    maxLines = 1,
                    softWrap = false
                  )
                  Icon(
                    Icons.Default.ArrowDropDown,
                    contentDescription = "Select Gemini model",
                    tint = ElegantGold,
                    modifier = Modifier.size(16.dp)
                  )
                }
              }

              DropdownMenu(
                expanded = showModelMenu,
                onDismissRequest = { showModelMenu = false }
              ) {
                GeminiScholarModel.entries.forEach { model ->
                  DropdownMenuItem(
                    text = {
                      Text(
                        text = model.displayLabel,
                        fontWeight = if (model == uiState.selectedModel) FontWeight.Bold else FontWeight.Normal,
                        color = if (model == uiState.selectedModel) ElegantGold else MaterialTheme.colorScheme.onSurface
                      )
                    },
                    onClick = {
                      showModelMenu = false
                      chatViewModel.selectModel(model)
                    },
                    trailingIcon = {
                      if (model == uiState.selectedModel) {
                        Icon(Icons.Default.Check, contentDescription = null, tint = ElegantGold)
                      }
                    }
                  )
                }
              }
            }

            // Spoken Voice Output Toggle
            IconButton(
              onClick = {
                voiceReplyEnabled = !voiceReplyEnabled
                if (!voiceReplyEnabled) runCatching { tts.stop() }
              },
              modifier = Modifier
                .size(40.dp)
                .testTag("gemini_voice_reply_toggle")
            ) {
              Icon(
                imageVector = if (voiceReplyEnabled) Icons.AutoMirrored.Filled.VolumeUp else Icons.AutoMirrored.Filled.VolumeOff,
                contentDescription = if (voiceReplyEnabled) "Mute spoken replies" else "Speak Gemini replies aloud",
                tint = if (voiceReplyEnabled) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.size(20.dp)
              )
            }

            // Clear Conversation
            if (uiState.messages.isNotEmpty()) {
              IconButton(
                onClick = {
                  runCatching { tts.stop() }
                  chatViewModel.clearConversation()
                },
                modifier = Modifier
                  .size(40.dp)
                  .testTag("gemini_clear_chat_btn")
              ) {
                Icon(
                  Icons.Default.DeleteOutline,
                  contentDescription = "Clear chat",
                  tint = MaterialTheme.colorScheme.onSurfaceVariant,
                  modifier = Modifier.size(20.dp)
                )
              }
            }
          }
        }
      }

      // Error / Voice Status Banners (Real error surfacing — never hidden)
      val errorStatus = uiState.status as? GeminiChatStatus.Error
      if (errorStatus != null) {
        Surface(
          shape = RoundedCornerShape(10.dp),
          color = CriticismCrimson.copy(alpha = 0.14f),
          border = BorderStroke(1.dp, CriticismCrimson.copy(alpha = 0.55f)),
          modifier = Modifier
            .fillMaxWidth()
            .testTag("gemini_error_banner")
        ) {
          Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Icon(Icons.Default.ErrorOutline, contentDescription = null, tint = CriticismCrimson, modifier = Modifier.size(18.dp))
            Text(
              text = errorStatus.message,
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurface,
              modifier = Modifier.weight(1f)
            )
            IconButton(
              onClick = { chatViewModel.dismissError() },
              modifier = Modifier.size(32.dp)
            ) {
              Icon(Icons.Default.Close, contentDescription = "Dismiss error", tint = CriticismCrimson, modifier = Modifier.size(16.dp))
            }
          }
        }
      }

      if (isListening || !voiceNotice.isNullOrBlank()) {
        Surface(
          shape = RoundedCornerShape(10.dp),
          color = if (isListening) VerifiedEmerald.copy(alpha = 0.14f) else ElegantGold.copy(alpha = 0.12f),
          border = BorderStroke(1.dp, if (isListening) VerifiedEmerald.copy(alpha = 0.55f) else ElegantGold.copy(alpha = 0.45f)),
          modifier = Modifier.fillMaxWidth()
        ) {
          Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Icon(
              imageVector = if (isListening) Icons.Default.GraphicEq else Icons.Default.MicOff,
              contentDescription = null,
              tint = if (isListening) VerifiedEmerald else ElegantGold,
              modifier = Modifier.size(18.dp)
            )
            Text(
              text = when {
                isListening && partialTranscript.isNotBlank() -> partialTranscript
                isListening -> if (language == Language.ARABIC) "جاري الاستماع... تكلّم الآن" else "Listening… Speak your question now"
                else -> voiceNotice.orEmpty()
              },
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurface,
              modifier = Modifier.weight(1f)
            )
            if (!isListening) {
              IconButton(onClick = { voiceNotice = null }, modifier = Modifier.size(28.dp)) {
                Icon(Icons.Default.Close, contentDescription = "Dismiss", modifier = Modifier.size(16.dp))
              }
            }
          }
        }
      }

      // Main Chat Feed or Starter Scholar Prompts
      if (uiState.messages.isEmpty()) {
        LazyColumn(
          modifier = Modifier
            .fillMaxWidth()
            .weight(1f),
          verticalArrangement = Arrangement.spacedBy(12.dp),
          contentPadding = PaddingValues(vertical = 8.dp)
        ) {
          item {
            Card(
              shape = RoundedCornerShape(16.dp),
              colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
              border = BorderStroke(1.dp, ElegantGold.copy(alpha = 0.35f)),
              modifier = Modifier.fillMaxWidth()
            ) {
              Column(
                modifier = Modifier
                  .fillMaxWidth()
                  .padding(16.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp)
              ) {
                Box(
                  modifier = Modifier
                    .size(50.dp)
                    .clip(CircleShape)
                    .background(VerifiedEmerald.copy(alpha = 0.16f))
                    .border(1.2.dp, VerifiedEmerald.copy(alpha = 0.55f), CircleShape),
                  contentAlignment = Alignment.Center
                ) {
                  Icon(
                    imageVector = Icons.Default.AutoAwesome,
                    contentDescription = null,
                    tint = VerifiedEmerald,
                    modifier = Modifier.size(26.dp)
                  )
                }
                Text(
                  text = if (language == Language.ARABIC)
                    "مساعد Gemini لعلوم الحديث والرجال"
                  else
                    "RawihGrading Gemini Scholar Assistant",
                  style = MaterialTheme.typography.titleMedium,
                  fontWeight = FontWeight.Bold,
                  color = MaterialTheme.colorScheme.onSurface
                )
                Text(
                  text = if (language == Language.ARABIC)
                    "اسأل كتابةً أو صوتياً حول أئمة الجرح والتعديل وطبقات الرواة ومصطلح الحديث."
                  else
                    "Ask via text or voice about Jarh wa Ta'dil methodology, narrator eras, and classical Rijal terminology. Powered by Firebase AI Logic.",
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant
                )
              }
            }
          }

          item {
            Text(
              text = if (language == Language.ARABIC) "أسئلة مقترحة:" else "Suggested Scholarly Prompts:",
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }

          items(starterPrompts) { prompt ->
            Surface(
              onClick = { chatViewModel.sendMessage(prompt) },
              shape = RoundedCornerShape(12.dp),
              color = MaterialTheme.colorScheme.surface,
              border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.35f)),
              modifier = Modifier.fillMaxWidth()
            ) {
              Row(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
              ) {
                Icon(Icons.Default.TipsAndUpdates, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(18.dp))
                Text(
                  text = prompt,
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurface,
                  modifier = Modifier.weight(1f)
                )
              }
            }
          }
        }
      } else {
        LazyColumn(
          state = listState,
          modifier = Modifier
            .fillMaxWidth()
            .weight(1f)
            .testTag("gemini_messages_list"),
          verticalArrangement = Arrangement.spacedBy(10.dp),
          contentPadding = PaddingValues(vertical = 4.dp)
        ) {
          items(uiState.messages, key = { it.id }) { msg ->
            ChatBubbleItem(
              message = msg,
              language = language,
              onCopy = { textToCopy ->
                clipboardManager.setText(AnnotatedString(textToCopy))
              },
              onSpeak = { textToSpeak ->
                if (ttsReady) {
                  runCatching {
                    tts.speak(
                      textToSpeak.replace(Regex("[*_`#]"), " ").take(1200),
                      TextToSpeech.QUEUE_FLUSH,
                      null,
                      msg.id
                    )
                  }
                }
              }
            )
          }
        }
      }

      // Bottom Composer Bar: Mic Button + Compact Input + Send Button
      Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.4f)),
        modifier = Modifier.fillMaxWidth()
      ) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 6.dp, vertical = 4.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          IconButton(
            onClick = { handleMicToggle() },
            enabled = !isBusy,
            modifier = Modifier
              .size(48.dp)
              .testTag("gemini_mic_btn")
          ) {
            Icon(
              imageVector = if (isListening) Icons.Default.StopCircle else Icons.Default.Mic,
              contentDescription = if (isListening) "Stop voice input" else "Ask with voice",
              tint = if (isListening) CriticismCrimson else ElegantGold
            )
          }

          OutlinedTextField(
            value = inputText,
            onValueChange = { inputText = it },
            modifier = Modifier
              .weight(1f)
              .testTag("gemini_chat_input"),
            placeholder = {
              Text(
                text = stringResource(
                  if (language == Language.ARABIC) R.string.gemini_chat_placeholder_ar
                  else R.string.gemini_chat_placeholder
                ),
                style = MaterialTheme.typography.bodySmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
              )
            },
            singleLine = false,
            maxLines = 3,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(
              onSend = {
                if (inputText.isNotBlank() && !isBusy) {
                  val toSend = inputText
                  inputText = ""
                  chatViewModel.sendMessage(toSend, triggerVoiceReply = voiceReplyEnabled)
                }
              }
            ),
            colors = OutlinedTextFieldDefaults.colors(
              focusedBorderColor = Color.Transparent,
              unfocusedBorderColor = Color.Transparent
            )
          )

          IconButton(
            onClick = {
              if (inputText.isNotBlank() && !isBusy) {
                val toSend = inputText
                inputText = ""
                chatViewModel.sendMessage(toSend, triggerVoiceReply = voiceReplyEnabled)
              }
            },
            enabled = inputText.isNotBlank() && !isBusy,
            modifier = Modifier
              .size(48.dp)
              .testTag("gemini_send_btn")
          ) {
            if (isBusy) {
              CircularProgressIndicator(
                modifier = Modifier.size(20.dp),
                strokeWidth = 2.dp,
                color = ElegantGold
              )
            } else {
              Icon(
                imageVector = Icons.AutoMirrored.Filled.Send,
                contentDescription = "Send message",
                tint = if (inputText.isNotBlank()) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant
              )
            }
          }
        }
      }
    }
  }
}

@Composable
private fun ChatBubbleItem(
  message: GeminiChatMessage,
  language: Language,
  onCopy: (String) -> Unit,
  onSpeak: (String) -> Unit
) {
  var copied by remember(message.id) { mutableStateOf(false) }
  val scope = rememberCoroutineScope()

  Row(
    modifier = Modifier.fillMaxWidth(),
    horizontalArrangement = if (message.isUser) Arrangement.End else Arrangement.Start
  ) {
    Surface(
      shape = RoundedCornerShape(
        topStart = 14.dp,
        topEnd = 14.dp,
        bottomStart = if (message.isUser) 14.dp else 4.dp,
        bottomEnd = if (message.isUser) 4.dp else 14.dp
      ),
      color = if (message.isUser) {
        ElegantGold.copy(alpha = 0.18f)
      } else {
        MaterialTheme.colorScheme.surface
      },
      border = BorderStroke(
        1.dp,
        if (message.isUser) ElegantGold.copy(alpha = 0.5f) else VerifiedEmerald.copy(alpha = 0.35f)
      ),
      modifier = Modifier.widthIn(max = 620.dp)
    ) {
      Column(
        modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
      ) {
        if (!message.isUser) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
              Icon(
                imageVector = Icons.Default.AutoAwesome,
                contentDescription = null,
                tint = VerifiedEmerald,
                modifier = Modifier.size(14.dp)
              )
              Text(
                text = "Gemini ${message.modelTag.orEmpty()}".trim(),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = VerifiedEmerald
              )
            }

            if (!message.isStreaming && message.text.isNotBlank()) {
              Row(horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                IconButton(
                  onClick = { onSpeak(message.text) },
                  modifier = Modifier.size(32.dp)
                ) {
                  Icon(
                    imageVector = Icons.AutoMirrored.Filled.VolumeUp,
                    contentDescription = "Read reply aloud",
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(16.dp)
                  )
                }
                IconButton(
                  onClick = {
                    onCopy(message.text)
                    copied = true
                    scope.launch {
                      delay(1800)
                      copied = false
                    }
                  },
                  modifier = Modifier
                    .size(32.dp)
                    .testTag("gemini_copy_msg_${message.id}")
                ) {
                  Icon(
                    imageVector = if (copied) Icons.Default.Check else Icons.Default.ContentCopy,
                    contentDescription = "Copy response",
                    tint = if (copied) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(16.dp)
                  )
                }
              }
            }
          }
        }

        if (message.isStreaming && message.text.isBlank()) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            CircularProgressIndicator(
              modifier = Modifier.size(14.dp),
              strokeWidth = 2.dp,
              color = VerifiedEmerald
            )
            Text(
              text = if (language == Language.ARABIC) "جاري التفكير..." else "Consulting Gemini…",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        } else {
          Text(
            text = message.text,
            style = MaterialTheme.typography.bodyMedium.copy(
              fontFamily = FontFamily.Default,
              lineHeight = 22.sp
            ),
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }
    }
  }
}
