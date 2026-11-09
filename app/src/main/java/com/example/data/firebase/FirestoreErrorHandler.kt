package com.example.data.firebase

import android.util.Log
import com.google.firebase.auth.FirebaseAuth
import org.json.JSONArray
import org.json.JSONObject

enum class OperationType {
  CREATE,
  UPDATE,
  DELETE,
  LIST,
  GET,
  WRITE
}

fun handleFirestoreError(error: Exception, operationType: OperationType, path: String?) {
  val auth = runCatching { FirebaseAuth.getInstance() }.getOrNull()
  val currentUser = auth?.currentUser

  val providerInfoArray = JSONArray()
  currentUser?.providerData?.forEach { userInfo ->
    val providerObj = JSONObject().apply {
      put("providerId", userInfo.providerId)
      put("displayName", userInfo.displayName)
      put("email", userInfo.email)
      put("photoUrl", userInfo.photoUrl?.toString())
    }
    providerInfoArray.put(providerObj)
  }

  val authInfoObj = JSONObject().apply {
    put("userId", currentUser?.uid)
    put("email", currentUser?.email)
    put("emailVerified", currentUser?.isEmailVerified)
    put("isAnonymous", currentUser?.isAnonymous)
    put("tenantId", currentUser?.tenantId)
    put("providerInfo", providerInfoArray)
  }

  val errInfo = JSONObject().apply {
    put("error", error.message ?: error.toString())
    put("operationType", operationType.name.lowercase())
    put("path", path)
    put("authInfo", authInfoObj)
  }

  val jsonString = errInfo.toString()
  Log.e("FirestoreError", jsonString, error)
  throw RuntimeException(jsonString, error)
}
