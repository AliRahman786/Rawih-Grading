package com.example.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface SearchCacheDao {

  @Query(
    "SELECT * FROM search_cache WHERE normalizedQuery = :normalizedQuery AND bookFilter = :bookFilter LIMIT 1"
  )
  suspend fun getCache(normalizedQuery: String, bookFilter: String): SearchCacheEntity?

  @Query(
    "SELECT * FROM search_cache WHERE normalizedQuery = :normalizedQuery AND bookFilter = :bookFilter LIMIT 1"
  )
  fun observeCache(normalizedQuery: String, bookFilter: String): Flow<SearchCacheEntity?>

  @Insert(onConflict = OnConflictStrategy.REPLACE)
  suspend fun upsertCache(entity: SearchCacheEntity)

  @Query(
    "DELETE FROM search_cache WHERE normalizedQuery = :normalizedQuery AND bookFilter = :bookFilter"
  )
  suspend fun deleteCache(normalizedQuery: String, bookFilter: String)

  @Query("DELETE FROM search_cache")
  suspend fun clearAll()

  @Query("SELECT COUNT(*) FROM search_cache")
  fun observeCacheCount(): Flow<Int>
}
