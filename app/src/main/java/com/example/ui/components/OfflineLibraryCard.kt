package com.example.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudDownload
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.OfflineBolt
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Storage
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.data.local.DownloadState
import com.example.data.local.OfflineIndexStatus
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import java.util.Locale

private fun formatFileSizeMb(bytes: Long): String {
  if (bytes <= 0L) return ""
  val mb = bytes / (1024.0 * 1024.0)
  return if (mb >= 1.0) {
    String.format(Locale.US, "%.1f MB", mb)
  } else {
    val kb = bytes / 1024.0
    String.format(Locale.US, "%.0f KB", kb)
  }
}

private fun DownloadState.isInProgress(): Boolean =
  this is DownloadState.CheckingManifest ||
    this is DownloadState.Downloading ||
    this is DownloadState.Verifying ||
    this is DownloadState.Extracting

/**
 * Full "Offline Library" management card for [com.example.ui.screens.SettingsScreen].
 * Displays installed SQLite FTS5 version, book count, database footprint, live progress bar,
 * and one-tap "Download / Check for Update" action.
 */
@Composable
fun OfflineLibraryCard(
  status: OfflineIndexStatus,
  downloadState: DownloadState,
  language: Language = Language.ENGLISH,
  onDownloadOrUpdate: () -> Unit,
  modifier: Modifier = Modifier
) {
  val isArabic = language == Language.ARABIC
  val inProgress = downloadState.isInProgress()

  val (badgeBg, badgeColor, badgeText) = when {
    inProgress -> Triple(
      ElegantGold.copy(alpha = 0.2f),
      ElegantGold,
      if (isArabic) "جارٍ التحديث…" else "Updating…"
    )
    downloadState is DownloadState.Error -> Triple(
      CriticismCrimson.copy(alpha = 0.2f),
      CriticismCrimson,
      if (isArabic) "فشل التنزيل" else "Download Error"
    )
    status.isInstalled -> Triple(
      VerifiedEmerald.copy(alpha = 0.2f),
      VerifiedEmerald,
      if (isArabic) "مثبّت دون إنترنت" else "Installed Offline"
    )
    else -> Triple(
      MaterialTheme.colorScheme.surfaceVariant,
      MaterialTheme.colorScheme.onSurfaceVariant,
      if (isArabic) "غير منزّل" else "Not Downloaded"
    )
  }

  Card(
    modifier = modifier
      .fillMaxWidth()
      .testTag("offline_library_settings_card"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(14.dp),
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
          modifier = Modifier.weight(1f),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Icon(
            imageVector = if (status.isInstalled) Icons.Default.OfflineBolt else Icons.Default.Storage,
            contentDescription = "Offline Library",
            tint = if (status.isInstalled) VerifiedEmerald else ElegantGold
          )
          Column {
            Text(
              text = if (isArabic) "المكتبة دون اتصال (SQLite FTS5)" else "Offline Library (SQLite FTS5)",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = MaterialTheme.colorScheme.onSurface
            )
            val subtitle = if (status.isInstalled) {
              val ver = status.installedVersion ?: "local"
              val sizeLabel = formatFileSizeMb(status.dbSizeBytes)
              val parts = buildList {
                add("v$ver")
                add(if (isArabic) "${status.bookCount} كتب" else "${status.bookCount} books")
                if (status.totalEntries > 0) {
                  add(if (isArabic) "${status.totalEntries} ترجمة" else "${status.totalEntries} entries")
                }
                if (sizeLabel.isNotEmpty()) add(sizeLabel)
              }
              parts.joinToString(" • ")
            } else {
              if (isArabic) {
                "غير منزّل — نزّل فهرس الرواة للبحث الفوري دون اتصال"
              } else {
                "Not downloaded • Zero-latency offline narrator search"
              }
            }
            Text(
              text = subtitle,
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              maxLines = 2,
              overflow = TextOverflow.Ellipsis
            )
          }
        }

        Spacer(modifier = Modifier.width(8.dp))

        Box(
          modifier = Modifier
            .clip(RoundedCornerShape(6.dp))
            .background(badgeBg)
            .padding(horizontal = 8.dp, vertical = 4.dp)
        ) {
          Text(
            text = badgeText,
            color = badgeColor,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold
          )
        }
      }

      // Live Progress & Status Feedback
      when (downloadState) {
        is DownloadState.CheckingManifest -> {
          Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
              text = if (isArabic) "جارٍ التحقق من أحدث إصدار…" else "Checking latest release manifest…",
              style = MaterialTheme.typography.labelMedium,
              color = ElegantGold
            )
            LinearProgressIndicator(
              modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(3.dp))
                .testTag("offline_library_progress_bar"),
              color = ElegantGold
            )
          }
        }
        is DownloadState.Downloading -> {
          val fraction = (downloadState.progressPercent.coerceIn(0, 100)) / 100f
          val sizeProgress = if (downloadState.totalBytes > 0L) {
            " (${formatFileSizeMb(downloadState.bytesDownloaded)} / ${formatFileSizeMb(downloadState.totalBytes)})"
          } else {
            ""
          }
          Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
              text = if (isArabic) {
                "جارٍ التنزيل… ${downloadState.progressPercent}%$sizeProgress"
              } else {
                "Downloading offline index… ${downloadState.progressPercent}%$sizeProgress"
              },
              style = MaterialTheme.typography.labelMedium,
              color = ElegantGold
            )
            LinearProgressIndicator(
              progress = { fraction },
              modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(3.dp))
                .testTag("offline_library_progress_bar"),
              color = ElegantGold
            )
          }
        }
        is DownloadState.Verifying -> {
          Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
              text = downloadState.stage,
              style = MaterialTheme.typography.labelMedium,
              color = ElegantGold
            )
            LinearProgressIndicator(
              modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(3.dp))
                .testTag("offline_library_progress_bar"),
              color = ElegantGold
            )
          }
        }
        is DownloadState.Extracting -> {
          val fraction = (downloadState.progressPercent.coerceIn(0, 100)) / 100f
          Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
              text = if (isArabic) {
                "جارٍ فك الضغط وتثبيت القاعدة… ${downloadState.progressPercent}%"
              } else {
                "Extracting SQLite database… ${downloadState.progressPercent}%"
              },
              style = MaterialTheme.typography.labelMedium,
              color = VerifiedEmerald
            )
            LinearProgressIndicator(
              progress = { fraction },
              modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(3.dp))
                .testTag("offline_library_progress_bar"),
              color = VerifiedEmerald
            )
          }
        }
        is DownloadState.Completed -> {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            Icon(
              Icons.Default.CheckCircle,
              contentDescription = "Installed",
              tint = VerifiedEmerald,
              modifier = Modifier.size(16.dp)
            )
            Text(
              text = if (isArabic) {
                "تم تثبيت الإصدار ${downloadState.version} (${downloadState.bookCount} كتب)"
              } else {
                "Installed v${downloadState.version} (${downloadState.bookCount} books, ${downloadState.totalEntries} entries)"
              },
              style = MaterialTheme.typography.labelMedium,
              color = VerifiedEmerald,
              fontWeight = FontWeight.SemiBold
            )
          }
        }
        is DownloadState.UpToDate -> {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            Icon(
              Icons.Default.CheckCircle,
              contentDescription = "Up to date",
              tint = VerifiedEmerald,
              modifier = Modifier.size(16.dp)
            )
            Text(
              text = if (isArabic) {
                "المكتبة محدّثة بالفعل (الإصدار ${downloadState.version})"
              } else {
                "Offline library is up to date (v${downloadState.version})"
              },
              style = MaterialTheme.typography.labelMedium,
              color = VerifiedEmerald,
              fontWeight = FontWeight.SemiBold
            )
          }
        }
        is DownloadState.Error -> {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
          ) {
            Icon(
              Icons.Default.ErrorOutline,
              contentDescription = "Download Error",
              tint = CriticismCrimson,
              modifier = Modifier.size(16.dp)
            )
            Text(
              text = downloadState.message,
              style = MaterialTheme.typography.bodySmall,
              color = CriticismCrimson
            )
          }
        }
        DownloadState.Idle -> Unit
      }

      Button(
        onClick = onDownloadOrUpdate,
        enabled = !inProgress,
        modifier = Modifier
          .fillMaxWidth()
          .defaultMinSize(minHeight = 48.dp)
          .testTag("offline_library_download_btn"),
        colors = ButtonDefaults.buttonColors(
          containerColor = if (status.isInstalled) VerifiedEmerald else ElegantGold,
          contentColor = Color.Black
        )
      ) {
        Icon(
          imageVector = if (status.isInstalled) Icons.Default.Refresh else Icons.Default.CloudDownload,
          contentDescription = null,
          modifier = Modifier.size(18.dp)
        )
        Spacer(modifier = Modifier.width(8.dp))
        Text(
          text = when {
            inProgress -> if (isArabic) "جارٍ العمل…" else "Working…"
            status.isInstalled -> if (isArabic) "التحقق من التحديث" else "Check for Update"
            else -> if (isArabic) "تنزيل المكتبة دون اتصال" else "Download Offline Library"
          },
          fontWeight = FontWeight.Bold
        )
      }
    }
  }
}

/**
 * Ultra-compact "Offline Library" status strip placed at the top of the Search screen.
 * Keeps vertical height minimal so search results retain maximum viewport space.
 */
@Composable
fun OfflineLibraryCompactBanner(
  status: OfflineIndexStatus,
  downloadState: DownloadState,
  language: Language = Language.ENGLISH,
  onDownloadOrUpdate: () -> Unit,
  modifier: Modifier = Modifier
) {
  val isArabic = language == Language.ARABIC
  val inProgress = downloadState.isInProgress()

  val containerColor = when {
    downloadState is DownloadState.Error -> CriticismCrimson.copy(alpha = 0.14f)
    status.isInstalled -> VerifiedEmerald.copy(alpha = 0.12f)
    else -> ElegantGold.copy(alpha = 0.12f)
  }
  val accentColor = when {
    downloadState is DownloadState.Error -> CriticismCrimson
    status.isInstalled -> VerifiedEmerald
    else -> ElegantGold
  }

  Surface(
    modifier = modifier
      .fillMaxWidth()
      .testTag("offline_library_search_banner"),
    color = containerColor,
    shape = RoundedCornerShape(10.dp)
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = 10.dp, vertical = 4.dp),
      verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
      ) {
        Icon(
          imageVector = when {
            downloadState is DownloadState.Error -> Icons.Default.ErrorOutline
            status.isInstalled -> Icons.Default.OfflineBolt
            else -> Icons.Default.CloudDownload
          },
          contentDescription = "Offline Library Status",
          tint = accentColor,
          modifier = Modifier.size(18.dp)
        )

        val statusLine = when (downloadState) {
          is DownloadState.CheckingManifest ->
            if (isArabic) "جارٍ التحقق من تحديث المكتبة…" else "Checking offline library update…"
          is DownloadState.Downloading ->
            if (isArabic) "تنزيل المكتبة: ${downloadState.progressPercent}%" else "Downloading offline library: ${downloadState.progressPercent}%"
          is DownloadState.Verifying -> downloadState.stage
          is DownloadState.Extracting ->
            if (isArabic) "فك ضغط الفهرس: ${downloadState.progressPercent}%" else "Extracting offline index: ${downloadState.progressPercent}%"
          is DownloadState.Error -> downloadState.message
          else -> if (status.isInstalled) {
            val ver = status.installedVersion ?: "local"
            if (isArabic) {
              "المكتبة دون اتصال • $ver • ${status.bookCount} كتب"
            } else {
              "Offline Library • v$ver • ${status.bookCount} books"
            }
          } else {
            if (isArabic) {
              "المكتبة دون اتصال غير منزّلة"
            } else {
              "Offline Library: Not downloaded"
            }
          }
        }

        Text(
          text = statusLine,
          style = MaterialTheme.typography.labelMedium,
          color = MaterialTheme.colorScheme.onSurface,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis,
          modifier = Modifier.weight(1f)
        )

        if (status.isInstalled && !inProgress) {
          IconButton(
            onClick = onDownloadOrUpdate,
            modifier = Modifier
              .size(48.dp)
              .testTag("search_offline_banner_update_btn")
          ) {
            Icon(
              imageVector = Icons.Default.Refresh,
              contentDescription = "Check for Offline Library Update",
              tint = accentColor,
              modifier = Modifier.size(18.dp)
            )
          }
        } else {
          TextButton(
            onClick = onDownloadOrUpdate,
            enabled = !inProgress,
            modifier = Modifier
              .defaultMinSize(minHeight = 48.dp)
              .testTag("search_offline_banner_download_btn")
          ) {
            Text(
              text = when {
                inProgress -> if (isArabic) "جارٍ…" else "Working…"
                downloadState is DownloadState.Error -> if (isArabic) "إعادة" else "Retry"
                else -> if (isArabic) "تنزيل" else "Download"
              },
              color = accentColor,
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold
            )
          }
        }
      }

      when (downloadState) {
        is DownloadState.Downloading -> {
          LinearProgressIndicator(
            progress = { downloadState.progressPercent.coerceIn(0, 100) / 100f },
            modifier = Modifier
              .fillMaxWidth()
              .height(4.dp)
              .clip(RoundedCornerShape(2.dp))
              .testTag("search_offline_banner_progress"),
            color = ElegantGold
          )
        }
        is DownloadState.Extracting -> {
          LinearProgressIndicator(
            progress = { downloadState.progressPercent.coerceIn(0, 100) / 100f },
            modifier = Modifier
              .fillMaxWidth()
              .height(4.dp)
              .clip(RoundedCornerShape(2.dp))
              .testTag("search_offline_banner_progress"),
            color = VerifiedEmerald
          )
        }
        is DownloadState.CheckingManifest, is DownloadState.Verifying -> {
          LinearProgressIndicator(
            modifier = Modifier
              .fillMaxWidth()
              .height(4.dp)
              .clip(RoundedCornerShape(2.dp))
              .testTag("search_offline_banner_progress"),
            color = ElegantGold
          )
        }
        else -> Unit
      }
    }
  }
}
