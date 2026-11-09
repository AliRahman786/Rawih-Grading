package com.example.data.firebase

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.example.base.FirestoreEmulatorTestBase
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test

class UserSyncRepositoryRuleTest : FirestoreEmulatorTestBase() {

  private lateinit var repository: UserSyncRepository

  @Before
  fun setUp() {
    val context = ApplicationProvider.getApplicationContext<Context>()
    repository = UserSyncRepository(context)
  }

  @Test
  fun upsertAndGetUserSyncProfile_succeedsForOwner() = runBlocking {
    val uid = signInAs("user_123", "researcher@example.com")

    val profile = UserSyncProfile(
      userId = uid,
      displayName = "Imam Researcher",
      email = "researcher@example.com",
      preferredLanguage = "ar",
      bookmarkedNarratorIds = listOf("n_malik")
    )
    repository.upsertUserSyncProfile(profile)

    val fetched = repository.getUserSyncProfile(uid)
    assertNotNull(fetched)
    assertEquals(uid, fetched?.userId)
    assertEquals("researcher@example.com", fetched?.email)
    assertEquals("Imam Researcher", fetched?.displayName)
    assertEquals("ar", fetched?.preferredLanguage)
    assertEquals(listOf("n_malik"), fetched?.bookmarkedNarratorIds)
  }

  @Test
  fun upsertUserSyncProfile_failsWithPermissionDeniedWhenUidMismatch() = runBlocking {
    signInAs("user_123", "researcher@example.com")

    val spoofedProfile = UserSyncProfile(
      userId = "other_user_999",
      displayName = "Spoof",
      email = "researcher@example.com",
      preferredLanguage = "en"
    )
    try {
      repository.upsertUserSyncProfile(spoofedProfile)
      fail("Expected permission denied RuntimeException from handleFirestoreError")
    } catch (e: RuntimeException) {
      val msg = e.message ?: ""
      assertTrue("Expected structured JSON error with PERMISSION_DENIED, got: $msg", msg.contains("PERMISSION_DENIED"))
      assertTrue("Expected path to reference other_user_999, got: $msg", msg.contains("other_user_999"))
    }
  }

  @Test
  fun getUserSyncProfile_failsForUnauthenticatedCaller() = runBlocking {
    val now = com.google.firebase.Timestamp.now()
    seedDocument(
      collectionPath = "users",
      docId = "user_123",
      fields = mapOf(
        "userId" to "user_123",
        "displayName" to "Seeded Researcher",
        "email" to "researcher@example.com",
        "preferredLanguage" to "en",
        "createdAt" to now,
        "updatedAt" to now
      )
    )
    signOut()

    try {
      repository.getUserSyncProfile("user_123")
      fail("Expected permission denied RuntimeException for unauthenticated read")
    } catch (e: RuntimeException) {
      val msg = e.message ?: ""
      assertTrue("Expected PERMISSION_DENIED, got: $msg", msg.contains("PERMISSION_DENIED"))
    }
  }
}
