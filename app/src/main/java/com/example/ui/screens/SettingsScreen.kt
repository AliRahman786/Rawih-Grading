package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.example.data.api.ApiClient
import com.example.data.local.DownloadState
import com.example.data.local.OfflineIndexStatus
import com.example.model.GeminiConfig
import com.example.model.Language
import com.example.model.ThemeMode
import com.example.ui.components.OfflineLibraryCard
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
  currentLanguage: Language,
  currentThemeMode: ThemeMode,
  geminiConfig: GeminiConfig = GeminiConfig(),
  apiBaseUrl: String = ApiClient.PRODUCTION_DEFAULT_BASE_URL,
  onLanguageSelected: (Language) -> Unit,
  onThemeModeSelected: (ThemeMode) -> Unit,
  onConnectGeminiKey: (String, String) -> Unit = { _, _ -> },
  onVerifyGeminiConnection: () -> Unit = {},
  onDisconnectGemini: () -> Unit = {},
  onSelectGeminiModel: (String) -> Unit = {},
  onUpdateApiBaseUrl: (String) -> Unit = {},
  onRefreshBackendData: () -> Unit = {},
  offlineIndexStatus: OfflineIndexStatus = OfflineIndexStatus(),
  offlineDownloadState: DownloadState = DownloadState.Idle,
  onDownloadOrUpdateOfflineIndex: () -> Unit = {}
) {
  var enteredApiKey by remember { mutableStateOf("") }
  var isKeyVisible by remember { mutableStateOf(false) }
  var selectedModel by remember(geminiConfig.selectedModel) { mutableStateOf(geminiConfig.selectedModel) }
  var enteredBaseUrl by remember(apiBaseUrl) { mutableStateOf(apiBaseUrl) }
  var connectionStatusText by remember { mutableStateOf<String?>(null) }

  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    // -------------------------------------------------------------
    // Standalone Offline SQLite FTS5 Library Section
    // -------------------------------------------------------------
    item {
      OfflineLibraryCard(
        status = offlineIndexStatus,
        downloadState = offlineDownloadState,
        language = currentLanguage,
        onDownloadOrUpdate = onDownloadOrUpdateOfflineIndex
      )
    }

    // -------------------------------------------------------------
    // Backend API Base URL Configuration Section
    // -------------------------------------------------------------
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("settings_backend_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            Icon(Icons.Default.CloudSync, contentDescription = null, tint = ElegantGold)
            Column {
              Text(
                text = "FastAPI Backend Connection",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
              Text(
                text = "Configurable API Base URL • Retrofit & Coroutines",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )
            }
          }

          Text(
            text = "Enter your deployed Render HTTPS URL (e.g. https://rawih-grading.onrender.com/) or staging endpoint. Saved URLs persist across app restarts.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )

          OutlinedTextField(
            value = enteredBaseUrl,
            onValueChange = { enteredBaseUrl = it },
            label = { Text("Render / FastAPI Base URL") },
            placeholder = { Text("https://rawih-grading.onrender.com/") },
            singleLine = true,
            modifier = Modifier
              .fillMaxWidth()
              .testTag("api_base_url_input")
          )

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Button(
              onClick = {
                onUpdateApiBaseUrl(enteredBaseUrl)
                onRefreshBackendData()
                connectionStatusText = "Saved & synced Base URL: $enteredBaseUrl"
              },
              modifier = Modifier
                .weight(1f)
                .testTag("save_api_url_btn"),
              colors = ButtonDefaults.buttonColors(containerColor = ElegantGold, contentColor = Color.Black)
            ) {
              Icon(Icons.Default.Save, contentDescription = null, modifier = Modifier.size(16.dp))
              Spacer(modifier = Modifier.width(6.dp))
              Text("Save & Sync")
            }

            OutlinedButton(
              onClick = {
                val defaultUrl = ApiClient.PRODUCTION_DEFAULT_BASE_URL
                enteredBaseUrl = defaultUrl
                onUpdateApiBaseUrl(defaultUrl)
                onRefreshBackendData()
                connectionStatusText = "Reset to Render production host ($defaultUrl)"
              },
              modifier = Modifier.testTag("reset_api_url_btn")
            ) {
              Text("Reset")
            }
          }

          connectionStatusText?.let { status ->
            Text(
              text = status,
              style = MaterialTheme.typography.labelSmall,
              color = VerifiedEmerald,
              fontWeight = FontWeight.SemiBold
            )
          }
        }
      }
    }

    // -------------------------------------------------------------
    // Gemini AI Assistant (Optional BYOK) Section
    // -------------------------------------------------------------
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("settings_gemini_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
              Icon(Icons.Filled.AutoAwesome, contentDescription = null, tint = ElegantGold)
              Column {
                Text(
                  text = "Gemini AI Research (Optional BYOK)",
                  style = MaterialTheme.typography.titleMedium,
                  fontWeight = FontWeight.Bold,
                  color = MaterialTheme.colorScheme.onSurface
                )
                Text(
                  text = "Bring Your Own Key • Secure Backend Integration",
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant
                )
              }
            }

            // Live status badge
            val (badgeBg, badgeText, statusLabel) = when {
              geminiConfig.verificationStatus == "VERIFIED" ->
                Triple(VerifiedEmerald.copy(alpha = 0.2f), VerifiedEmerald, "Verified & Active")
              geminiConfig.verificationStatus == "INVALID_KEY" ->
                Triple(CriticismCrimson.copy(alpha = 0.2f), CriticismCrimson, "Invalid Key")
              geminiConfig.verificationStatus == "QUOTA_EXHAUSTED" ||
                geminiConfig.verificationStatus == "QUOTA_EXCEEDED" ->
                Triple(CriticismCrimson.copy(alpha = 0.2f), CriticismCrimson, "Quota Exhausted")
              geminiConfig.verificationStatus == "INVALID_MODEL" ->
                Triple(CriticismCrimson.copy(alpha = 0.2f), CriticismCrimson, "Model Error")
              geminiConfig.verificationStatus == "ERROR" ->
                Triple(CriticismCrimson.copy(alpha = 0.2f), CriticismCrimson, "Verification Error")
              geminiConfig.verificationStatus == "UNVERIFIED" || geminiConfig.isConnected ->
                Triple(ElegantGold.copy(alpha = 0.2f), ElegantGold, "Connected • Unverified")
              else ->
                Triple(MaterialTheme.colorScheme.surfaceVariant, MaterialTheme.colorScheme.onSurfaceVariant, "Not Configured")
            }

            Box(
              modifier = Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(badgeBg)
                .padding(horizontal = 8.dp, vertical = 4.dp)
            ) {
              Text(
                text = statusLabel,
                color = badgeText,
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold
              )
            }
          }

          HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))

          if (geminiConfig.isConnected) {
            // Connected State View
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
              ) {
                Row(
                  verticalAlignment = Alignment.CenterVertically,
                  horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                  Icon(Icons.Outlined.Key, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(18.dp))
                  Text(
                    text = "Connected Key: ${geminiConfig.maskedKey ?: "********"}",
                    style = MaterialTheme.typography.bodyMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface
                  )
                }

                Text(
                  text = "Model: ${geminiConfig.selectedModel}",
                  style = MaterialTheme.typography.labelSmall,
                  color = ElegantGold
                )
              }

              // Model selector
              Text(
                text = "Select Active Gemini Model:",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
              ) {
                geminiConfig.supportedModels.forEach { modelName ->
                  val isSelected = modelName == geminiConfig.selectedModel
                  FilterChip(
                    selected = isSelected,
                    onClick = { onSelectGeminiModel(modelName) },
                    label = { Text(modelName, style = MaterialTheme.typography.labelSmall) }
                  )
                }
              }

              // Verification message and usage metrics
              val isErrorStatus = geminiConfig.verificationStatus in setOf(
                "INVALID_KEY",
                "QUOTA_EXHAUSTED",
                "QUOTA_EXCEEDED",
                "INVALID_MODEL",
                "ERROR"
              )
              Text(
                text = geminiConfig.verificationMessage,
                style = MaterialTheme.typography.bodySmall,
                color = if (isErrorStatus) {
                  CriticismCrimson
                } else if (geminiConfig.verificationStatus == "VERIFIED") {
                  VerifiedEmerald
                } else {
                  MaterialTheme.colorScheme.onSurfaceVariant
                }
              )

              // Usage statistics
              Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
              ) {
                Row(
                  modifier = Modifier
                    .fillMaxWidth()
                    .padding(10.dp),
                  horizontalArrangement = Arrangement.SpaceAround
                ) {
                  Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                      text = "${geminiConfig.totalRequests}",
                      style = MaterialTheme.typography.titleMedium,
                      fontWeight = FontWeight.Bold,
                      color = ElegantGold
                    )
                    Text("Total Operations", style = MaterialTheme.typography.labelSmall)
                  }
                  Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                      text = "~${geminiConfig.estimatedTokens}",
                      style = MaterialTheme.typography.titleMedium,
                      fontWeight = FontWeight.Bold,
                      color = ElegantGold
                    )
                    Text("Estimated Tokens", style = MaterialTheme.typography.labelSmall)
                  }
                }
              }

              // Action buttons
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
              ) {
                Button(
                  onClick = onVerifyGeminiConnection,
                  enabled = !geminiConfig.isVerifying,
                  modifier = Modifier
                    .weight(1f)
                    .testTag("verify_gemini_btn"),
                  colors = ButtonDefaults.buttonColors(containerColor = ElegantGold, contentColor = Color.Black)
                ) {
                  if (geminiConfig.isVerifying) {
                    CircularProgressIndicator(modifier = Modifier.size(16.dp), color = Color.Black, strokeWidth = 2.dp)
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Verifying...")
                  } else {
                    Icon(Icons.Default.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(6.dp))
                    Text("Verify API")
                  }
                }

                OutlinedButton(
                  onClick = onDisconnectGemini,
                  modifier = Modifier
                    .weight(1f)
                    .testTag("disconnect_gemini_btn"),
                  colors = ButtonDefaults.outlinedButtonColors(contentColor = CriticismCrimson)
                ) {
                  Icon(Icons.Default.PowerSettingsNew, contentDescription = null, modifier = Modifier.size(16.dp))
                  Spacer(modifier = Modifier.width(6.dp))
                  Text("Disconnect")
                }
              }
            }
          } else {
            // Disconnected / Input State
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
              Text(
                text = "Enter your Google AI Studio API key to enable academic translation, classical terminology analysis, and structured evidence synthesis.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )

              OutlinedTextField(
                value = enteredApiKey,
                onValueChange = { enteredApiKey = it },
                label = { Text("Google AI Studio API Key") },
                placeholder = { Text("AIzaSy...") },
                visualTransformation = if (isKeyVisible) VisualTransformation.None else PasswordVisualTransformation(),
                trailingIcon = {
                  IconButton(onClick = { isKeyVisible = !isKeyVisible }) {
                    Icon(
                      imageVector = if (isKeyVisible) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                      contentDescription = if (isKeyVisible) "Hide key" else "Show key"
                    )
                  }
                },
                singleLine = true,
                modifier = Modifier
                  .fillMaxWidth()
                  .testTag("gemini_api_key_input")
              )

              // Model selection (gemini-3.5-flash & gemini-3.5-flash-lite)
              Text(
                text = "Target Model:",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )
              Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
              ) {
                geminiConfig.supportedModels.forEach { model ->
                  FilterChip(
                    selected = selectedModel == model,
                    onClick = { selectedModel = model },
                    label = { Text(model, style = MaterialTheme.typography.labelSmall) },
                    modifier = Modifier.testTag("gemini_model_chip_$model")
                  )
                }
              }

              Button(
                onClick = {
                  if (enteredApiKey.isNotBlank()) {
                    onConnectGeminiKey(enteredApiKey, selectedModel)
                    onVerifyGeminiConnection()
                  }
                },
                enabled = enteredApiKey.isNotBlank(),
                modifier = Modifier
                  .fillMaxWidth()
                  .heightIn(min = 48.dp)
                  .testTag("connect_gemini_btn"),
                colors = ButtonDefaults.buttonColors(containerColor = ElegantGold, contentColor = Color.Black)
              ) {
                Icon(Icons.Default.Link, contentDescription = null)
                Spacer(modifier = Modifier.width(8.dp))
                Text("Connect & Verify API Key ($selectedModel)")
              }
            }
          }

          // Regulatory & Research Integrity Disclaimers
          Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))
          ) {
            Column(
              modifier = Modifier.padding(12.dp),
              verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
              Text(
                text = "Critical Research & Translation Rules:",
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = ElegantGold
              )
              Text(
                text = "• 100% Offline Translation (ML Kit): On-demand English & Urdu (اردو) translation works offline on-device without any API key. Language packs auto-download once on first request.\n" +
                    "• Gemini BYOK (gemini-3.5-flash & gemini-3.5-flash-lite): Optional academic terminology & context analysis uses your own Google AI Studio API key.\n" +
                    "• Zero Hallucination Boundary: Live search & Jarh wa Ta'dil grading extraction never invoke LLMs. Verbatim classical Arabic citations are always displayed primary.\n" +
                    "• Key Privacy: Keys are never shared, bundled, or written to logs.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
              )
            }
          }
        }
      }
    }

    item {
      // Language Section
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("settings_language_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            Icon(Icons.Default.Translate, contentDescription = null, tint = ElegantGold)
            Text(
              text = AppStrings.languageTitle(currentLanguage),
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
          }

          Language.values().forEach { lang ->
            val isSelected = lang == currentLanguage
            OutlinedCard(
              onClick = { onLanguageSelected(lang) },
              modifier = Modifier
                .fillMaxWidth()
                .testTag("lang_option_${lang.code}"),
              colors = CardDefaults.outlinedCardColors(
                containerColor = if (isSelected) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.surface
              ),
              border = if (isSelected) CardDefaults.outlinedCardBorder().copy(brush = androidx.compose.ui.graphics.SolidColor(ElegantGold)) else CardDefaults.outlinedCardBorder()
            ) {
              Row(
                modifier = Modifier
                  .fillMaxWidth()
                  .padding(14.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
              ) {
                Column {
                  Text(
                    text = lang.displayName,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                    color = MaterialTheme.colorScheme.onSurface
                  )
                  if (lang.isRtl) {
                    Text(
                      text = "Right-to-Left (RTL) Layout",
                      style = MaterialTheme.typography.bodySmall,
                      color = ElegantGold
                    )
                  }
                }

                if (isSelected) {
                  Icon(Icons.Default.CheckCircle, contentDescription = "Selected", tint = ElegantGold)
                }
              }
            }
          }
        }
      }
    }

    item {
      // Theme Mode Section
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("settings_theme_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            Icon(Icons.Default.Palette, contentDescription = null, tint = ElegantGold)
            Text(
              text = AppStrings.appearanceTitle(currentLanguage),
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
          }

          listOf(
            Triple(ThemeMode.DARK, AppStrings.themeDark(currentLanguage), Icons.Default.DarkMode),
            Triple(ThemeMode.LIGHT, AppStrings.themeLight(currentLanguage), Icons.Default.LightMode),
            Triple(ThemeMode.SYSTEM, AppStrings.themeSystem(currentLanguage), Icons.Default.BrightnessAuto)
          ).forEach { (mode, label, icon) ->
            val isSelected = mode == currentThemeMode
            OutlinedCard(
              onClick = { onThemeModeSelected(mode) },
              modifier = Modifier
                .fillMaxWidth()
                .testTag("theme_option_${mode.name.lowercase()}"),
              colors = CardDefaults.outlinedCardColors(
                containerColor = if (isSelected) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.surface
              ),
              border = if (isSelected) CardDefaults.outlinedCardBorder().copy(brush = androidx.compose.ui.graphics.SolidColor(ElegantGold)) else CardDefaults.outlinedCardBorder()
            ) {
              Row(
                modifier = Modifier
                  .fillMaxWidth()
                  .padding(14.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
              ) {
                Row(
                  verticalAlignment = Alignment.CenterVertically,
                  horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                  Icon(icon, contentDescription = null, tint = if (isSelected) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant)
                  Text(
                    text = label,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                    color = MaterialTheme.colorScheme.onSurface
                  )
                }

                if (isSelected) {
                  Icon(Icons.Default.CheckCircle, contentDescription = "Selected", tint = ElegantGold)
                }
              }
            }
          }
        }
      }
    }

    item {
      // Technical Architecture Overview
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("settings_architecture_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(14.dp)
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Icon(Icons.Default.Engineering, contentDescription = null, tint = ElegantGold)
            Text(
              text = "System Foundation & Spec",
              style = MaterialTheme.typography.titleSmall,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }

          Text(
            text = "• Package: com.rawihgrading.app\n" +
                "• Architecture: MVVM with Kotlin Coroutines & StateFlow\n" +
                "• UI Toolkit: Jetpack Compose Material 3\n" +
                "• Design: Deep Nocturnal Navy (#070D1D) & Classical Gold (#D4AF37)\n" +
                "• Locales: Arabic (RTL), English (LTR), Roman Urdu\n" +
                "• AI Engine: Optional Gemini BYOK (Translation, Terminology, Structured Evidence)\n" +
                "• Decoupled Backend: Python + FastAPI + PyMuPDF + PostgreSQL",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
}
