package com.example.data.firebase

import android.content.Context
import com.example.R
import com.example.data.RawihRepository
import com.example.model.Evaluation
import com.example.model.EvaluationType
import com.example.model.Narrator
import com.example.model.SourceVerificationStatus
import com.google.firebase.FirebaseApp
import com.google.firebase.Timestamp
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.SetOptions
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.tasks.await

/**
 * Cloud Firestore repository for observing and persisting classical Hadith narrators
 * and their detailed Jarh wa Ta'dil (criticism and appraisal) scholarly evaluations.
 */
class FirestoreNarratorRepository(
  private val db: FirebaseFirestore
) {
  constructor(context: Context) : this(
    FirebaseFirestore.getInstance(
      FirebaseApp.getInstance(),
      context.getString(R.string.firestore_database_id)
    )
  )

  /**
   * Observes a narrator's Jarh wa Ta'dil dossier in real-time from Firestore.
   * If the narrator is not yet cached in Firestore, automatically seeds/syncs
   * the canonical baseline from RawihRepository.
   */
  fun observeNarratorDetail(narratorId: String): Flow<Narrator?> = callbackFlow {
    val cleanId = narratorId.trim()
    if (cleanId.isEmpty()) {
      trySend(null)
      close()
      return@callbackFlow
    }

    val docPath = "narrators/$cleanId"
    val docRef = db.collection("narrators").document(cleanId)

    val registration = docRef.addSnapshotListener { snapshot, error ->
      if (error != null) {
        runCatching { handleFirestoreError(error, OperationType.GET, docPath) }
        // Fall back to in-memory repository if cloud listener encounters transient error
        val fallback = RawihRepository.getNarratorById(cleanId)
        trySend(fallback)
        return@addSnapshotListener
      }

      if (snapshot != null && snapshot.exists()) {
        val narrator = mapSnapshotToNarrator(snapshot.id, snapshot.data)
        trySend(narrator)
      } else {
        // Document does not exist in Firestore yet: retrieve from baseline repository
        // and seed it to Firestore asynchronously so future queries read directly from cloud
        val baseline = RawihRepository.getNarratorById(cleanId)
        if (baseline != null) {
          trySend(baseline)
          // Fire and forget seed
          docRef.set(mapNarratorToPayload(baseline), SetOptions.merge())
        } else {
          trySend(null)
        }
      }
    }

    awaitClose { registration.remove() }
  }

  /**
   * One-shot fetch of narrator Jarh wa Ta'dil detail from Firestore.
   */
  suspend fun getNarratorDetail(narratorId: String): Narrator? {
    val cleanId = narratorId.trim()
    if (cleanId.isEmpty()) return null

    val docPath = "narrators/$cleanId"
    return try {
      val snapshot = db.collection("narrators").document(cleanId).get().await()
      if (snapshot.exists()) {
        mapSnapshotToNarrator(snapshot.id, snapshot.data)
      } else {
        val baseline = RawihRepository.getNarratorById(cleanId)
        if (baseline != null) {
          saveNarrator(baseline)
        }
        baseline
      }
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.GET, docPath)
      RawihRepository.getNarratorById(cleanId)
    }
  }

  /**
   * Persists or updates a narrator and all associated Jarh wa Ta'dil evaluations in Firestore.
   */
  suspend fun saveNarrator(narrator: Narrator) {
    val cleanId = narrator.id.trim()
    require(cleanId.isNotEmpty()) { "Narrator ID must not be empty" }

    val docPath = "narrators/$cleanId"
    try {
      val payload = mapNarratorToPayload(narrator)
      db.collection("narrators").document(cleanId).set(payload, SetOptions.merge()).await()
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.WRITE, docPath)
    }
  }

  // -------------------------------------------------------------
  // Data Mapping Helpers
  // -------------------------------------------------------------

  private fun mapNarratorToPayload(narrator: Narrator): Map<String, Any?> {
    val evaluationsPayload = narrator.evaluations.map { ev ->
      mapOf(
        "id" to ev.id,
        "scholarNameArabic" to ev.scholarNameArabic,
        "scholarNameEnglish" to ev.scholarNameEnglish,
        "type" to ev.type.name,
        "statementArabic" to ev.statementArabic,
        "statementEnglish" to ev.statementEnglish,
        "statementRomanUrdu" to ev.statementRomanUrdu,
        "bookTitleArabic" to ev.bookTitleArabic,
        "bookTitleEnglish" to ev.bookTitleEnglish,
        "volume" to ev.volume,
        "page" to ev.page,
        "printedPageNumber" to ev.printedPageNumber,
        "verificationStatus" to ev.verificationStatus.name,
        "bookId" to ev.bookId,
        "chapterTitle" to ev.chapterTitle,
        "pdfPageMappingStatus" to ev.pdfPageMappingStatus,
        "pdfViewAvailable" to ev.pdfViewAvailable
      )
    }

    return hashMapOf(
      "id" to narrator.id,
      "nameArabic" to narrator.nameArabic,
      "nameEnglish" to narrator.nameEnglish,
      "canonicalName" to narrator.canonicalName,
      "kunya" to narrator.kunya,
      "nasab" to narrator.nasab,
      "generation" to narrator.generation,
      "generationArabic" to narrator.generationArabic,
      "overallGradeArabic" to narrator.overallGradeArabic,
      "overallGradeEnglish" to narrator.overallGradeEnglish,
      "overallGradeRomanUrdu" to narrator.overallGradeRomanUrdu,
      "deathYearHijri" to narrator.deathYearHijri,
      "biographyArabic" to narrator.biographyArabic,
      "biographyEnglish" to narrator.biographyEnglish,
      "biographyRomanUrdu" to narrator.biographyRomanUrdu,
      "alternativeNames" to narrator.alternativeNames,
      "verifiedTeachers" to narrator.verifiedTeachers,
      "verifiedStudents" to narrator.verifiedStudents,
      "evaluationsCount" to narrator.evaluations.size,
      "evaluations" to evaluationsPayload,
      "updatedAt" to FieldValue.serverTimestamp()
    )
  }

  @Suppress("UNCHECKED_CAST")
  private fun mapSnapshotToNarrator(docId: String, data: Map<String, Any?>?): Narrator {
    if (data == null) {
      return RawihRepository.getNarratorById(docId)
        ?: Narrator(
          id = docId,
          nameArabic = "",
          nameEnglish = docId,
          canonicalName = docId,
          kunya = "",
          generation = "Classical",
          generationArabic = "طبقة متقدمة",
          overallGradeArabic = "",
          overallGradeEnglish = "",
          overallGradeRomanUrdu = "",
          deathYearHijri = null,
          biographyEnglish = "",
          biographyArabic = "",
          biographyRomanUrdu = "",
          evaluations = emptyList()
        )
    }

    val rawEvaluations = (data["evaluations"] as? List<Map<String, Any?>>) ?: emptyList()
    val evaluationsList = rawEvaluations.mapIndexed { index, evData ->
      val typeStr = evData["type"] as? String ?: "PRAISE"
      val evalType = try {
        EvaluationType.valueOf(typeStr)
      } catch (_: Exception) {
        EvaluationType.PRAISE
      }

      val statusStr = evData["verificationStatus"] as? String ?: "VERIFIED_SOURCE"
      val status = try {
        SourceVerificationStatus.valueOf(statusStr)
      } catch (_: Exception) {
        SourceVerificationStatus.VERIFIED_SOURCE
      }

      Evaluation(
        id = evData["id"] as? String ?: "eval_${docId}_$index",
        scholarNameArabic = evData["scholarNameArabic"] as? String ?: "",
        scholarNameEnglish = evData["scholarNameEnglish"] as? String ?: "",
        type = evalType,
        statementArabic = evData["statementArabic"] as? String ?: "",
        statementEnglish = evData["statementEnglish"] as? String ?: "",
        statementRomanUrdu = evData["statementRomanUrdu"] as? String ?: "",
        bookTitleArabic = evData["bookTitleArabic"] as? String ?: "",
        bookTitleEnglish = evData["bookTitleEnglish"] as? String ?: "",
        volume = (evData["volume"] as? Number)?.toInt() ?: 1,
        page = (evData["page"] as? Number)?.toInt() ?: 1,
        verificationStatus = status,
        bookId = evData["bookId"] as? String ?: "",
        chapterTitle = evData["chapterTitle"] as? String ?: "",
        printedPageNumber = (evData["printedPageNumber"] as? Number)?.toInt(),
        pdfPageMappingStatus = evData["pdfPageMappingStatus"] as? String ?: "EXACT_MATCH",
        pdfViewAvailable = (evData["pdfViewAvailable"] as? Boolean) ?: true
      )
    }

    return Narrator(
      id = (data["id"] as? String) ?: docId,
      nameArabic = (data["nameArabic"] as? String) ?: "",
      nameEnglish = (data["nameEnglish"] as? String) ?: "",
      canonicalName = (data["canonicalName"] as? String) ?: ((data["nameEnglish"] as? String) ?: docId),
      kunya = (data["kunya"] as? String) ?: "",
      nasab = (data["nasab"] as? String) ?: "",
      alternativeNames = (data["alternativeNames"] as? List<String>) ?: emptyList(),
      verifiedTeachers = (data["verifiedTeachers"] as? List<String>) ?: emptyList(),
      verifiedStudents = (data["verifiedStudents"] as? List<String>) ?: emptyList(),
      generation = (data["generation"] as? String) ?: "Classical",
      generationArabic = (data["generationArabic"] as? String) ?: "طبقة متقدمة",
      overallGradeArabic = (data["overallGradeArabic"] as? String) ?: "",
      overallGradeEnglish = (data["overallGradeEnglish"] as? String) ?: "",
      overallGradeRomanUrdu = (data["overallGradeRomanUrdu"] as? String) ?: "",
      deathYearHijri = (data["deathYearHijri"] as? Number)?.toInt(),
      biographyEnglish = (data["biographyEnglish"] as? String) ?: "",
      biographyArabic = (data["biographyArabic"] as? String) ?: "",
      biographyRomanUrdu = (data["biographyRomanUrdu"] as? String) ?: "",
      evaluations = evaluationsList,
      isBookmarked = false
    )
  }
}
