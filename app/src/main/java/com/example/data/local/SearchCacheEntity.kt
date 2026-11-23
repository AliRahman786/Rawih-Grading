package com.example.data.local

import androidx.room.Entity

/**
 * Room SQLite entity storing deterministic search responses keyed by normalized
 * Arabic query and optional book filter for instant (< 5ms) offline repeat lookups.
 */
@Entity(
  tableName = "search_cache",
  primaryKeys = ["normalizedQuery", "bookFilter"]
)
data class SearchCacheEntity(
  val normalizedQuery: String,
  val bookFilter: String,
  val responseJson: String,
  val totalCount: Int,
  val executionTimeMs: Double,
  val cachedAtEpochMs: Long
)
