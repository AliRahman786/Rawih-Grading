package com.example.data.firebase

import android.content.Context
import com.example.R
import com.google.firebase.FirebaseApp
import com.google.firebase.Timestamp
import com.google.firebase.firestore.DocumentId
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.ServerTimestamp
import com.google.firebase.firestore.SetOptions
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.tasks.await

data class UserSyncProfile(
  @DocumentId val docId: String = "",
  val userId: String = "",
  val displayName: String = "Researcher",
  val email: String? = null,
  val preferredLanguage: String = "en",
  val bookmarkedNarratorIds: List<String> = emptyList(),
  @ServerTimestamp val createdAt: Timestamp? = null,
  @ServerTimestamp val updatedAt: Timestamp? = null
)

class UserSyncRepository(
  private val db: FirebaseFirestore
) {
  constructor(context: Context) : this(
    FirebaseFirestore.getInstance(
      FirebaseApp.getInstance(),
      context.getString(R.string.firestore_database_id)
    )
  )

  fun observeUserSyncProfile(uid: String): Flow<UserSyncProfile?> = callbackFlow {
    val path = "users/$uid"
    val registration = db.collection("users").document(uid)
      .addSnapshotListener { snapshot, error ->
        if (error != null) {
          runCatching { handleFirestoreError(error, OperationType.GET, path) }
          close(error)
          return@addSnapshotListener
        }
        val profile = snapshot?.toObject(UserSyncProfile::class.java)
        trySend(profile)
      }
    awaitClose { registration.remove() }
  }

  suspend fun upsertUserSyncProfile(profile: UserSyncProfile) {
    val uid = profile.userId.trim()
    require(uid.isNotEmpty()) { "UserSyncProfile userId must not be empty" }
    val path = "users/$uid"
    try {
      val docRef = db.collection("users").document(uid)
      val safeDisplayName = profile.displayName.trim().ifEmpty { "Researcher" }.take(120)
      val safeLang = if (profile.preferredLanguage in listOf("en", "ar", "ur")) {
        profile.preferredLanguage
      } else {
        "en"
      }
      val payload = hashMapOf<String, Any?>(
        "userId" to uid,
        "displayName" to safeDisplayName,
        "email" to profile.email,
        "preferredLanguage" to safeLang,
        "bookmarkedNarratorIds" to profile.bookmarkedNarratorIds.take(50),
        "createdAt" to (profile.createdAt ?: FieldValue.serverTimestamp()),
        "updatedAt" to FieldValue.serverTimestamp()
      )
      docRef.set(payload, SetOptions.merge()).await()
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.WRITE, path)
    }
  }

  suspend fun getUserSyncProfile(uid: String): UserSyncProfile? {
    val path = "users/$uid"
    return try {
      val snapshot = db.collection("users").document(uid).get().await()
      snapshot.toObject(UserSyncProfile::class.java)
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.GET, path)
      null
    }
  }

  suspend fun deleteUserSyncProfile(uid: String) {
    val path = "users/$uid"
    try {
      db.collection("users").document(uid).delete().await()
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.DELETE, path)
    }
  }
}
