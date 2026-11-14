package com.example.auth

import android.content.Context
import android.util.Log
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.credentials.ClearCredentialStateRequest
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.GetCredentialResponse
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.NoCredentialException
import com.example.R
import com.google.android.libraries.identity.googleid.GetGoogleIdOption
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import com.google.android.libraries.identity.googleid.GoogleIdTokenParsingException
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseUser
import com.google.firebase.auth.GoogleAuthProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import android.util.Base64
import java.security.SecureRandom

object FirebaseAuthManager {

  private fun generateSecureRandomNonce(byteLength: Int = 32): String {
    val randomBytes = ByteArray(byteLength)
    SecureRandom().nextBytes(randomBytes)
    return Base64.encodeToString(
      randomBytes,
      Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP
    )
  }

  private fun getServerClientIdOrNull(context: Context): String? {
    val resId = context.resources.getIdentifier("default_web_client_id", "string", context.packageName)
    if (resId == 0) return null
    return runCatching { context.getString(resId) }
      .getOrNull()
      ?.takeIf { it.isNotBlank() }
  }

  suspend fun attemptAutoSignIn(
    activityContext: Context,
    onSuccess: (FirebaseUser, String?) -> Unit
  ) {
    val webClientId = getServerClientIdOrNull(activityContext) ?: return
    val credentialManager = CredentialManager.create(activityContext)
    val googleIdOption = GetGoogleIdOption.Builder()
      .setFilterByAuthorizedAccounts(true)
      .setServerClientId(webClientId)
      .setAutoSelectEnabled(true)
      .setNonce(generateSecureRandomNonce())
      .build()

    val request = GetCredentialRequest.Builder()
      .addCredentialOption(googleIdOption)
      .build()

    try {
      val result = credentialManager.getCredential(request = request, context = activityContext)
      handleSignInResult(result, onSuccess = onSuccess, onError = {
        Log.d("FirebaseAuthManager", "Silent auto sign-in skipped: $it")
      })
    } catch (_: NoCredentialException) {
      // Expected on first launch; user will tap Sign in with Google button
    } catch (e: GetCredentialException) {
      Log.d("FirebaseAuthManager", "Silent sign-in unavailable: ${e.message}")
    }
  }

  fun onGoogleSignInClicked(
    activityContext: Context,
    coroutineScope: CoroutineScope,
    onSuccess: (FirebaseUser, String?) -> Unit,
    onError: (String) -> Unit
  ) {
    val webClientId = getServerClientIdOrNull(activityContext)
    if (webClientId == null) {
      onError("Google Sign-In client ID (default_web_client_id) is not configured in resources.")
      return
    }
    val credentialManager = CredentialManager.create(activityContext)
    val signInWithGoogleOption = GetSignInWithGoogleOption.Builder(
      serverClientId = webClientId
    )
      .setNonce(generateSecureRandomNonce())
      .build()

    val request = GetCredentialRequest.Builder()
      .addCredentialOption(signInWithGoogleOption)
      .build()

    coroutineScope.launch {
      try {
        val result = credentialManager.getCredential(
          request = request,
          context = activityContext
        )
        handleSignInResult(result, onSuccess = onSuccess, onError = onError)
      } catch (_: GetCredentialCancellationException) {
        // User dismissed dialog intentionally
      } catch (e: GetCredentialException) {
        Log.e("FirebaseAuthManager", "Google Sign-In failed: ${e.type}", e)
        onError("Google Sign-In failed: ${e.localizedMessage ?: e.type}")
      }
    }
  }

  private suspend fun handleSignInResult(
    result: GetCredentialResponse,
    onSuccess: (FirebaseUser, String?) -> Unit,
    onError: (String) -> Unit
  ) {
    val credential = result.credential
    if (credential is CustomCredential &&
      credential.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL
    ) {
      try {
        val googleIdTokenCredential = GoogleIdTokenCredential.createFrom(credential.data)
        val firebaseCredential = GoogleAuthProvider.getCredential(googleIdTokenCredential.idToken, null)
        val authResult = FirebaseAuth.getInstance().signInWithCredential(firebaseCredential).await()
        val user = authResult.user
        if (user != null) {
          val idToken = runCatching { user.getIdToken(false).await()?.token }.getOrNull()
          onSuccess(user, idToken)
        } else {
          onError("Firebase Auth returned null user.")
        }
      } catch (e: GoogleIdTokenParsingException) {
        Log.e("FirebaseAuthManager", "Invalid Google ID token response", e)
        onError("Invalid Google ID token response.")
      } catch (e: Exception) {
        Log.e("FirebaseAuthManager", "Firebase signInWithCredential failed", e)
        onError("Firebase authentication failed: ${e.localizedMessage ?: "Unknown error"}")
      }
    } else {
      onError("Unsupported credential type returned.")
    }
  }

  fun signOut(activityContext: Context, coroutineScope: CoroutineScope, onComplete: () -> Unit = {}) {
    runCatching { FirebaseAuth.getInstance().signOut() }
    val credentialManager = CredentialManager.create(activityContext)
    coroutineScope.launch {
      try {
        credentialManager.clearCredentialState(ClearCredentialStateRequest())
      } catch (e: Exception) {
        Log.w("FirebaseAuthManager", "Failed to clear credential state", e)
      } finally {
        onComplete()
      }
    }
  }
}

@Composable
fun GoogleSignInButton(
  onSignInSuccess: (FirebaseUser, String?) -> Unit,
  onSignInError: (String) -> Unit,
  modifier: Modifier = Modifier
) {
  val context = LocalContext.current
  val coroutineScope = rememberCoroutineScope()

  OutlinedButton(
    onClick = {
      FirebaseAuthManager.onGoogleSignInClicked(
        activityContext = context,
        coroutineScope = coroutineScope,
        onSuccess = onSignInSuccess,
        onError = onSignInError
      )
    },
    modifier = modifier
      .fillMaxWidth()
      .height(50.dp)
      .testTag("google_sign_in_btn"),
    shape = RoundedCornerShape(24.dp),
    border = BorderStroke(1.dp, Color(0xFF747775)),
    colors = ButtonDefaults.outlinedButtonColors(
      containerColor = Color.White,
      contentColor = Color(0xFF1F1F1F)
    )
  ) {
    Icon(
      imageVector = Icons.Default.AccountCircle,
      contentDescription = "Google logo",
      tint = Color(0xFF4285F4),
      modifier = Modifier.size(20.dp)
    )
    Spacer(modifier = Modifier.width(12.dp))
    Text(
      text = "Sign in with Google",
      fontSize = 14.sp,
      fontWeight = FontWeight.Medium,
      color = Color(0xFF1F1F1F)
    )
  }
}
