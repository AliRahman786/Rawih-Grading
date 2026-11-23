package com.example.data.local

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

@Database(
  entities = [SearchCacheEntity::class],
  version = 1,
  exportSchema = false
)
abstract class RawihDatabase : RoomDatabase() {
  abstract fun searchCacheDao(): SearchCacheDao

  companion object {
    @Volatile
    private var INSTANCE: RawihDatabase? = null

    fun getInstance(context: Context): RawihDatabase {
      return INSTANCE ?: synchronized(this) {
        INSTANCE ?: Room.databaseBuilder(
          context.applicationContext,
          RawihDatabase::class.java,
          "rawih_search_cache.db"
        )
          .fallbackToDestructiveMigration(dropAllTables = true)
          .build()
          .also { INSTANCE = it }
      }
    }
  }
}
