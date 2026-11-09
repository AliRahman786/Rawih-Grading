package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.auth.GoogleSignInButton
import com.example.model.Language
import com.example.model.UserProfile
import com.example.ui.theme.DeepNavyContainer
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
import com.google.firebase.auth.FirebaseUser

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun UserProfileScreen(
  userProfile: UserProfile?,
  bookmarkedCount: Int,
  language: Language,
  firebaseUserEmail: String? = null,
  onNavigateToBookmarks: () -> Unit,
  onNavigateToHistory: () -> Unit,
  onNavigateToSettings: () -> Unit,
  onLogin: (String, String) -> Unit = { _, _ -> },
  onRegister: (String, String, String) -> Unit = { _, _, _ -> },
  onGoogleSignInSuccess: (FirebaseUser, String?) -> Unit = { _, _ -> },
  onGoogleSignInError: (String) -> Unit = {},
  onLogout: () -> Unit = {}
) {
  var isRegisterMode by remember { mutableStateOf(false) }
  var emailInput by remember { mutableStateOf("") }
  var passwordInput by remember { mutableStateOf("") }
  var nameInput by remember { mutableStateOf("") }
  var googleAuthError by remember { mutableStateOf<String?>(null) }

  val profile = userProfile ?: UserProfile(
    name = "Student of Hadith Sciences",
    titleRole = "Asma-ur-Rijal & Isnad Researcher",
    institution = "Center for Classical Hadith Studies",
    memberSinceHijri = "1445 AH",
    narratorsStudiedCount = 142,
    bookmarksCount = bookmarkedCount,
    notesCount = 18,
    isPreviewSession = false,
    isLoggedIn = false
  )

  val isAuthenticated = profile.isLoggedIn || firebaseUserEmail != null

  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    // -------------------------------------------------------------
    // Authentication / Session Status Card
    // -------------------------------------------------------------
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("auth_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
              Icon(
                if (isAuthenticated) Icons.Default.LockOpen else Icons.Default.Lock,
                contentDescription = null,
                tint = ElegantGold
              )
              Text(
                text = if (isAuthenticated) "Authenticated Session" else "Researcher Authentication",
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
            }

            Box(
              modifier = Modifier
                .clip(RoundedCornerShape(4.dp))
                .background(if (isAuthenticated) VerifiedEmerald.copy(alpha = 0.2f) else MaterialTheme.colorScheme.surfaceVariant)
                .padding(horizontal = 8.dp, vertical = 4.dp)
            ) {
              Text(
                text = if (isAuthenticated) "CONNECTED" else "LOCAL / GUEST",
                style = MaterialTheme.typography.labelSmall,
                color = if (isAuthenticated) VerifiedEmerald else MaterialTheme.colorScheme.onSurfaceVariant,
                fontWeight = FontWeight.Bold
              )
            }
          }

          if (isAuthenticated) {
            Text(
              text = "Logged in as ${firebaseUserEmail ?: profile.email ?: profile.name}. Cloud profile, remote bookmarks, and search history sync automatically.",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Button(
              onClick = onLogout,
              modifier = Modifier
                .fillMaxWidth()
                .testTag("logout_btn"),
              colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.surfaceVariant, contentColor = MaterialTheme.colorScheme.onSurface)
            ) {
              Icon(Icons.Default.PowerSettingsNew, contentDescription = null, modifier = Modifier.size(16.dp))
              Spacer(modifier = Modifier.width(6.dp))
              Text("Log Out")
            }
          } else {
            Text(
              text = if (isRegisterMode) "Register a new researcher account or sign in with Google to synchronize your study notes across devices." else "Sign in with Google (Firebase Auth) or your RawihGrading credentials to access cloud-synchronized bookmarks and search queries.",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            GoogleSignInButton(
              onSignInSuccess = { user, idToken ->
                googleAuthError = null
                onGoogleSignInSuccess(user, idToken)
              },
              onSignInError = { err ->
                googleAuthError = err
                onGoogleSignInError(err)
              }
            )

            googleAuthError?.let { errText ->
              Text(
                text = errText,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
                modifier = Modifier.testTag("google_auth_error_text")
              )
            }

            HorizontalDivider(
              modifier = Modifier.padding(vertical = 4.dp),
              color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f)
            )

            if (isRegisterMode) {
              OutlinedTextField(
                value = nameInput,
                onValueChange = { nameInput = it },
                label = { Text("Full Name") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth().testTag("auth_name_input")
              )
            }

            OutlinedTextField(
              value = emailInput,
              onValueChange = { emailInput = it },
              label = { Text("Email Address") },
              singleLine = true,
              modifier = Modifier.fillMaxWidth().testTag("auth_email_input")
            )

            OutlinedTextField(
              value = passwordInput,
              onValueChange = { passwordInput = it },
              label = { Text("Password") },
              singleLine = true,
              visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
              modifier = Modifier.fillMaxWidth().testTag("auth_password_input")
            )

            Button(
              onClick = {
                val cleanEmail = emailInput.trim()
                val cleanPass = passwordInput.trim()
                val cleanName = if (nameInput.isBlank()) "Researcher" else nameInput.trim()
                if (isRegisterMode) {
                  if (cleanEmail.isNotEmpty() && cleanPass.isNotEmpty()) {
                    onRegister(cleanEmail, cleanPass, cleanName)
                  }
                } else {
                  if (cleanEmail.isNotEmpty() && cleanPass.isNotEmpty()) {
                    onLogin(cleanEmail, cleanPass)
                  }
                }
              },
              enabled = emailInput.isNotBlank() && passwordInput.isNotBlank(),
              modifier = Modifier.fillMaxWidth().testTag("auth_submit_btn"),
              colors = ButtonDefaults.buttonColors(containerColor = ElegantGold, contentColor = Color.Black)
            ) {
              Text(if (isRegisterMode) "Create Account" else "Sign In")
            }

            TextButton(
              onClick = { isRegisterMode = !isRegisterMode },
              modifier = Modifier.fillMaxWidth().testTag("toggle_auth_mode_btn")
            ) {
              Text(
                text = if (isRegisterMode) "Already have an account? Sign In" else "New researcher? Create an account",
                color = ElegantGold
              )
            }
          }
        }
      }
    }

    item {
      // Researcher Profile Card
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("profile_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(20.dp),
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          // Researcher Seal Avatar
          Box(
            modifier = Modifier
              .size(80.dp)
              .clip(CircleShape)
              .background(DeepNavyContainer)
              .border(2.dp, ElegantGold, CircleShape),
            contentAlignment = Alignment.Center
          ) {
            Icon(
              Icons.Default.School,
              contentDescription = null,
              tint = ElegantGold,
              modifier = Modifier.size(40.dp)
            )
          }

          Text(
            text = profile.name,
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )

          Text(
            text = profile.titleRole,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.Medium,
            color = ElegantGold
          )

          Text(
            text = "${profile.institution} • Since ${profile.memberSinceHijri}",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }
    }

    // Explicit Scholarly Integrity Disclaimer (Requirement)
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("profile_preview_disclaimer"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(12.dp)
      ) {
        Row(
          modifier = Modifier.padding(14.dp),
          horizontalArrangement = Arrangement.spacedBy(10.dp),
          verticalAlignment = Alignment.Top
        ) {
          Icon(
            Icons.Default.Info,
            contentDescription = null,
            tint = ElegantGold,
            modifier = Modifier.size(20.dp)
          )
          Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(
              text = if (language == Language.ARABIC) "تنبيه منهجي وفصل للبيانات" else "Methodological Distinction Notice",
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = AppStrings.uiPreviewNotice(language),
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    // Research Activity Statistics
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("profile_stats_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Text(
            text = if (language == Language.ARABIC) "نشاط البحث والمتابعة" else "Research Session Metrics",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )

          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceAround
          ) {
            ProfileStatBlock(
              value = "${profile.narratorsStudiedCount}",
              label = if (language == Language.ARABIC) "رواة تم بحثهم" else "Narrators Studied"
            )
            ProfileStatBlock(
              value = "$bookmarkedCount",
              label = if (language == Language.ARABIC) "في المفضلة" else "Bookmarked"
            )
            ProfileStatBlock(
              value = "${profile.notesCount}",
              label = if (language == Language.ARABIC) "تدوينات علمية" else "Study Notes"
            )
          }
        }
      }
    }

    // Research Focus Areas
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("profile_interests_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Text(
            text = if (language == Language.ARABIC) "مجالات الاهتمام الحديثي" else "Active Fields of Scrutiny",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )

          Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth()
          ) {
            listOf("Asma-ur-Rijal", "Jarh Mufassar", "Kutub al-Sitta", "Tabi'in").forEach { tag ->
              SuggestionChip(
                onClick = {},
                label = { Text(tag, style = MaterialTheme.typography.labelSmall) }
              )
            }
          }
        }
      }
    }

    // Quick Navigation Links
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("profile_links_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(modifier = Modifier.padding(8.dp)) {
          ListItem(
            headlineContent = { Text(AppStrings.bookmarksTitle(language), fontWeight = FontWeight.SemiBold) },
            leadingContent = { Icon(Icons.Default.Bookmark, contentDescription = null, tint = ElegantGold) },
            trailingContent = { Icon(Icons.Default.ChevronRight, contentDescription = null) },
            modifier = Modifier.clickable(onClick = onNavigateToBookmarks)
          )
          HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))
          ListItem(
            headlineContent = { Text(AppStrings.searchHistoryTitle(language), fontWeight = FontWeight.SemiBold) },
            leadingContent = { Icon(Icons.Default.History, contentDescription = null, tint = ElegantGold) },
            trailingContent = { Icon(Icons.Default.ChevronRight, contentDescription = null) },
            modifier = Modifier.clickable(onClick = onNavigateToHistory)
          )
          HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))
          ListItem(
            headlineContent = { Text(AppStrings.navSettings(language), fontWeight = FontWeight.SemiBold) },
            leadingContent = { Icon(Icons.Default.Settings, contentDescription = null, tint = ElegantGold) },
            trailingContent = { Icon(Icons.Default.ChevronRight, contentDescription = null) },
            modifier = Modifier.clickable(onClick = onNavigateToSettings)
          )
        }
      }
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
}

@Composable
fun ProfileStatBlock(
  value: String,
  label: String
) {
  Column(horizontalAlignment = Alignment.CenterHorizontally) {
    Text(
      text = value,
      style = MaterialTheme.typography.headlineSmall,
      fontWeight = FontWeight.Bold,
      color = ElegantGold
    )
    Text(
      text = label,
      style = MaterialTheme.typography.labelSmall,
      color = MaterialTheme.colorScheme.onSurfaceVariant
    )
  }
}
