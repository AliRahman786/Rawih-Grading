package com.example.data.firebase

import android.content.Context
import androidx.annotation.Keep
import com.example.R
import com.example.model.Narrator
import com.google.firebase.FirebaseApp
import com.google.firebase.Timestamp
import com.google.firebase.firestore.DocumentId
import com.google.firebase.firestore.DocumentSnapshot
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.IgnoreExtraProperties
import com.google.firebase.firestore.Query
import com.google.firebase.firestore.ServerTimestamp
import com.google.firebase.firestore.SetOptions
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.tasks.await

@Keep
@IgnoreExtraProperties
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

@Keep
@IgnoreExtraProperties
data class FavoriteNarratorRecord(
  @DocumentId val docId: String = "",
  val userId: String = "",
  val narratorId: String = "",
  val nameArabic: String = "",
  val canonicalName: String = "",
  val kunya: String = "",
  val generation: String = "",
  val overallGradeArabic: String = "",
  val overallGradeEnglish: String = "",
  val deathYearHijri: Int? = null,
  @ServerTimestamp val savedAt: Timestamp? = null,
  @ServerTimestamp val updatedAt: Timestamp? = null
) {
  fun toLightweightNarrator(): Narrator = Narrator(
    id = narratorId.ifBlank { docId },
    nameArabic = nameArabic,
    nameEnglish = canonicalName.ifBlank { nameArabic },
    canonicalName = canonicalName.ifBlank { nameArabic },
    kunya = kunya,
    generation = generation.ifBlank { "Classical" },
    generationArabic = generation.ifBlank { "طبقة متقدمة" },
    overallGradeArabic = overallGradeArabic,
    overallGradeEnglish = overallGradeEnglish,
    overallGradeRomanUrdu = overallGradeEnglish,
    deathYearHijri = deathYearHijri,
    biographyEnglish = "",
    biographyArabic = "",
    biographyRomanUrdu = "",
    evaluations = emptyList(),
    isBookmarked = true
  )
}

class UserSyncRepository(
  private val db: FirebaseFirestore
) {
  constructor(context: Context) : this(
    FirebaseFirestore.getInstance(
      FirebaseApp.getInstance(),
      context.getString(R.string.firestore_database_id)
    )
  )

  companion object {
    private val VALID_DOC_ID_REGEX = Regex("[^a-zA-Z0-9_\\-]")

    /**
     * Normalizes narrator IDs to match Firestore security rule `isValidId` (`^[a-zA-Z0-9_\-]+$`, 1..128 chars).
     */
    fun sanitizeFavoriteDocId(rawId: String): String {
      val cleaned = rawId.trim().replace(VALID_DOC_ID_REGEX, "_").trim('_')
      return cleaned.ifEmpty { "narrator_${rawId.hashCode().toUInt()}" }.take(128)
    }
  }

  fun observeUserSyncProfile(uid: String): Flow<UserSyncProfile?> = callbackFlow {
    val cleanUid = uid.trim()
    if (cleanUid.isEmpty()) {
      trySend(null)
      close()
      return@callbackFlow
    }
    val path = "users/$cleanUid"
    val registration = db.collection("users").document(cleanUid)
      .addSnapshotListener { snapshot, error ->
        if (error != null) {
          runCatching { handleFirestoreError(error, OperationType.GET, path) }
          close(error)
          return@addSnapshotListener
        }
        val profile = snapshot?.toObject(
          UserSyncProfile::class.java,
          DocumentSnapshot.ServerTimestampBehavior.ESTIMATE
        )
        trySend(profile)
      }
    awaitClose { registration.remove() }
  }

  /**
   * Observes the authenticated user's per-user Firestore Favorites list at `/users/{uid}/favorites`.
   */
  fun observeFavorites(uid: String): Flow<List<FavoriteNarratorRecord>> = callbackFlow {
    val cleanUid = uid.trim()
    if (cleanUid.isEmpty()) {
      trySend(emptyList())
      close()
      return@callbackFlow
    }
    val path = "users/$cleanUid/favorites"
    val registration = db.collection("users")
      .document(cleanUid)
      .collection("favorites")
      .orderBy("savedAt", Query.Direction.DESCENDING)
      .addSnapshotListener { snapshot, error ->
        if (error != null) {
          runCatching { handleFirestoreError(error, OperationType.LIST, path) }
          close(error)
          return@addSnapshotListener
        }
        val records = snapshot?.documents.orEmpty().mapNotNull { doc ->
          runCatching {
            doc.toObject(
              FavoriteNarratorRecord::class.java,
              DocumentSnapshot.ServerTimestampBehavior.ESTIMATE
            )
          }.getOrNull()
        }
        trySend(records)
      }
    awaitClose { registration.remove() }
  }

  /**
   * Saves a narrator to the user's Firestore Favorites list (`/users/{uid}/favorites/{narratorId}`).
   */
  suspend fun saveFavoriteNarrator(uid: String, narrator: Narrator): Result<Unit> {
    val cleanUid = uid.trim()
    if (cleanUid.isEmpty()) {
      return Result.failure(IllegalStateException("Sign in with Google to save Favorites in Firestore."))
    }
    val safeNarratorId = sanitizeFavoriteDocId(narrator.id)
    val path = "users/$cleanUid/favorites/$safeNarratorId"
    return try {
      val safeArabic = narrator.nameArabic.trim().ifEmpty { narrator.canonicalName.trim().ifEmpty { safeNarratorId } }.take(200)
      val safeCanonical = narrator.canonicalName.trim().ifEmpty { safeArabic }.take(200)
      val existing = db.collection("users")
        .document(cleanUid)
        .collection("favorites")
        .document(safeNarratorId)
        .get()
        .await()

      val payload = hashMapOf<String, Any?>(
        "userId" to cleanUid,
        "narratorId" to safeNarratorId,
        "nameArabic" to safeArabic,
        "canonicalName" to safeCanonical,
        "kunya" to narrator.kunya.trim().take(150),
        "generation" to narrator.generation.trim().take(120),
        "overallGradeArabic" to narrator.overallGradeArabic.trim().take(200),
        "overallGradeEnglish" to narrator.overallGradeEnglish.trim().take(200),
        "deathYearHijri" to narrator.deathYearHijri?.takeIf { it in 0..2000 },
        "savedAt" to (existing.getTimestamp("savedAt") ?: FieldValue.serverTimestamp()),
        "updatedAt" to FieldValue.serverTimestamp()
      ).filterValues { it != null }

      db.collection("users")
        .document(cleanUid)
        .collection("favorites")
        .document(safeNarratorId)
        .set(payload, SetOptions.merge())
        .await()

      // Keep bounded summary list on /users/{uid} aligned if profile exists
      runCatching {
        val userDoc = db.collection("users").document(cleanUid).get().await()
        if (userDoc.exists()) {
          val currentIds = (userDoc.get("bookmarkedNarratorIds") as? List<*>)
            ?.mapNotNull { it as? String }
            .orEmpty()
          val updatedIds = (listOf(safeNarratorId) + currentIds.filter { it != safeNarratorId }).take(50)
          db.collection("users").document(cleanUid).update(
            mapOf(
              "bookmarkedNarratorIds" to updatedIds,
              "updatedAt" to FieldValue.serverTimestamp()
            )
          ).await()
        }
      }
      Result.success(Unit)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      runCatching { handleFirestoreError(e, OperationType.WRITE, path) }
      Result.failure(e)
    }
  }

  /**
   * Removes a narrator from the user's Firestore Favorites list (`/users/{uid}/favorites/{narratorId}`).
   */
  suspend fun removeFavoriteNarrator(uid: String, narratorId: String): Result<Unit> {
    val cleanUid = uid.trim()
    if (cleanUid.isEmpty()) {
      return Result.failure(IllegalStateException("Sign in with Google to update Favorites in Firestore."))
    }
    val safeNarratorId = sanitizeFavoriteDocId(narratorId)
    val path = "users/$cleanUid/favorites/$safeNarratorId"
    return try {
      db.collection("users")
        .document(cleanUid)
        .collection("favorites")
        .document(safeNarratorId)
        .delete()
        .await()

      runCatching {
        val userDoc = db.collection("users").document(cleanUid).get().await()
        if (userDoc.exists()) {
          val currentIds = (userDoc.get("bookmarkedNarratorIds") as? List<*>)
            ?.mapNotNull { it as? String }
            .orEmpty()
          val updatedIds = currentIds.filter { it != safeNarratorId && it != narratorId }
          db.collection("users").document(cleanUid).update(
            mapOf(
              "bookmarkedNarratorIds" to updatedIds,
              "updatedAt" to FieldValue.serverTimestamp()
            )
          ).await()
        }
      }
      Result.success(Unit)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      runCatching { handleFirestoreError(e, OperationType.DELETE, path) }
      Result.failure(e)
    }
  }

  suspend fun upsertUserSyncProfile(profile: UserSyncProfile): Result<Unit> {
    val uid = profile.userId.trim()
    if (uid.isEmpty()) return Result.failure(IllegalArgumentException("UserSyncProfile userId must not be empty"))
    val path = "users/$uid"
    return try {
      val docRef = db.collection("users").document(uid)
      val existing = docRef.get().await()
      val safeDisplayName = profile.displayName.trim().ifEmpty { "Researcher" }.take(120)
      val safeLang = if (profile.preferredLanguage in listOf("en", "ar", "ur")) {
        profile.preferredLanguage
      } else {
        "en"
      }
      val existingBookmarks = (existing.get("bookmarkedNarratorIds") as? List<*>)
        ?.mapNotNull { it as? String }
        .orEmpty()
      val mergedBookmarks = if (profile.bookmarkedNarratorIds.isNotEmpty()) {
        profile.bookmarkedNarratorIds.take(50)
      } else {
        existingBookmarks.take(50)
      }
      val payload = hashMapOf<String, Any?>(
        "userId" to uid,
        "displayName" to safeDisplayName,
        "email" to profile.email,
        "preferredLanguage" to safeLang,
        "bookmarkedNarratorIds" to mergedBookmarks,
        "createdAt" to (existing.getTimestamp("createdAt") ?: profile.createdAt ?: FieldValue.serverTimestamp()),
        "updatedAt" to FieldValue.serverTimestamp()
      ).filterValues { it != null }
      docRef.set(payload, SetOptions.merge()).await()
      Result.success(Unit)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      runCatching { handleFirestoreError(e, OperationType.WRITE, path) }
      Result.failure(e)
    }
  }

  suspend fun getUserSyncProfile(uid: String): UserSyncProfile? {
    val cleanUid = uid.trim()
    if (cleanUid.isEmpty()) return null
    val path = "users/$cleanUid"
    return try {
      val snapshot = db.collection("users").document(cleanUid).get().await()
      snapshot.toObject(
        UserSyncProfile::class.java,
        DocumentSnapshot.ServerTimestampBehavior.ESTIMATE
      )
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      runCatching { handleFirestoreError(e, OperationType.GET, path) }
      null
    }
  }

  suspend fun deleteUserSyncProfile(uid: String): Result<Unit> {
    val cleanUid = uid.trim()
    if (cleanUid.isEmpty()) return Result.failure(IllegalArgumentException("UID must not be empty"))
    val path = "users/$cleanUid"
    return try {
      db.collection("users").document(cleanUid).delete().await()
      Result.success(Unit)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      runCatching { handleFirestoreError(e, OperationType.DELETE, path) }
      Result.failure(e)
    }
  }
}
