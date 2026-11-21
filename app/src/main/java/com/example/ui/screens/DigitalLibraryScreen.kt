package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.AutoStories
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.LibraryBooks
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.R
import com.example.model.DigitalLibraryVolumeItem
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.GoldContainerDark
import com.example.ui.theme.VerifiedEmerald
import com.example.util.WindowDimensions
import com.example.util.WindowWidthSizeClass

/**
 * Digital Reading Library screen displaying uploaded image-based PDF volumes fetched
 * from the RawihGrading backend in a responsive grid layout. Selecting any volume
 * opens it directly inside the app's native PDF renderer.
 */
@Composable
fun DigitalLibraryScreen(
  volumes: List<DigitalLibraryVolumeItem>,
  language: Language,
  windowDimensions: WindowDimensions = WindowDimensions(WindowWidthSizeClass.COMPACT, 400.dp, false),
  isLoading: Boolean = false,
  errorMessage: String? = null,
  onFetchVolumes: () -> Unit = {},
  onSelectVolume: (DigitalLibraryVolumeItem) -> Unit = {},
  modifier: Modifier = Modifier
) {
  var searchQuery by remember { mutableStateOf("") }
  var selectedBookId by remember { mutableStateOf<String?>(null) }
  var hasRequestedInitialLoad by remember { mutableStateOf(false) }

  // Automatically fetch available PDF volumes from the backend when opened if not yet populated
  LaunchedEffect(Unit) {
    if (!hasRequestedInitialLoad) {
      hasRequestedInitialLoad = true
      if (volumes.isEmpty() && !isLoading) {
        onFetchVolumes()
      }
    }
  }

  val distinctBooks = remember(volumes) {
    volumes
      .distinctBy { it.bookId }
      .map { it.bookId to (if (language == Language.ARABIC) it.titleArabic else it.titleEnglish) }
  }

  val filteredVolumes = remember(volumes, searchQuery, selectedBookId) {
    val q = searchQuery.trim().lowercase()
    volumes.filter { item ->
      val matchesBook = selectedBookId == null || item.bookId == selectedBookId
      val matchesQuery = q.isEmpty() ||
        item.titleArabic.lowercase().contains(q) ||
        item.titleEnglish.lowercase().contains(q) ||
        item.authorArabic.lowercase().contains(q) ||
        item.authorEnglish.lowercase().contains(q) ||
        item.volumeTitle.lowercase().contains(q) ||
        "vol ${item.volumeNumber}".contains(q) ||
        item.volumeNumber.toString() == q
      matchesBook && matchesQuery
    }
  }

  val gridColumns = remember(windowDimensions) {
    when (windowDimensions.widthClass) {
      WindowWidthSizeClass.EXPANDED -> GridCells.Fixed(4)
      WindowWidthSizeClass.MEDIUM -> GridCells.Fixed(3)
      WindowWidthSizeClass.COMPACT -> GridCells.Fixed(2)
    }
  }

  Column(
    modifier = modifier
      .fillMaxSize()
      .padding(horizontal = 16.dp, vertical = 12.dp)
      .testTag("digital_library_screen"),
    verticalArrangement = Arrangement.spacedBy(12.dp)
  ) {
    // Scholarly Digital Library Header Banner
    DigitalLibraryBanner(
      volumeCount = volumes.size,
      bookCount = distinctBooks.size,
      language = language,
      isLoading = isLoading,
      onRefresh = onFetchVolumes
    )

    // Search Input
    OutlinedTextField(
      value = searchQuery,
      onValueChange = { searchQuery = it },
      modifier = Modifier
        .fillMaxWidth()
        .testTag("digital_library_search_input"),
      placeholder = {
        Text(
          text = if (language == Language.ARABIC) {
            stringResource(R.string.digital_library_search_hint_ar)
          } else {
            stringResource(R.string.digital_library_search_hint)
          },
          style = MaterialTheme.typography.bodySmall,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis
        )
      },
      leadingIcon = {
        Icon(Icons.Default.Search, contentDescription = null, tint = ElegantGold)
      },
      trailingIcon = {
        if (searchQuery.isNotEmpty()) {
          IconButton(
            onClick = { searchQuery = "" },
            modifier = Modifier.minimumInteractiveComponentSize()
          ) {
            Icon(Icons.Default.Clear, contentDescription = "Clear Search")
          }
        }
      },
      singleLine = true,
      shape = RoundedCornerShape(12.dp)
    )

    // Optional Book Filter Chips when multiple works exist
    if (distinctBooks.size > 1) {
      LazyRow(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("digital_library_book_filter_row"),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
      ) {
        item {
          FilterChip(
            selected = selectedBookId == null,
            onClick = { selectedBookId = null },
            label = {
              Text(
                text = if (language == Language.ARABIC) "الكل (${volumes.size})" else "All Volumes (${volumes.size})",
                style = MaterialTheme.typography.labelSmall
              )
            },
            modifier = Modifier.testTag("digital_library_filter_all")
          )
        }
        items(distinctBooks, key = { it.first }) { (bookId, label) ->
          FilterChip(
            selected = selectedBookId == bookId,
            onClick = {
              selectedBookId = if (selectedBookId == bookId) null else bookId
            },
            label = {
              Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
              )
            },
            modifier = Modifier.testTag("digital_library_filter_$bookId")
          )
        }
      }
    }

    // Inline error banner if backend fetch failed
    if (!errorMessage.isNullOrBlank()) {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("digital_library_error_banner"),
        colors = CardDefaults.cardColors(containerColor = CriticismCrimson.copy(alpha = 0.14f)),
        shape = RoundedCornerShape(12.dp)
      ) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 14.dp, vertical = 10.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Icon(
            Icons.Default.CloudOff,
            contentDescription = null,
            tint = CriticismCrimson,
            modifier = Modifier.size(20.dp)
          )
          Text(
            text = errorMessage,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f)
          )
          TextButton(
            onClick = onFetchVolumes,
            modifier = Modifier.testTag("digital_library_retry_btn")
          ) {
            Text(
              text = if (language == Language.ARABIC) "إعادة" else "Retry",
              color = ElegantGold,
              fontWeight = FontWeight.Bold
            )
          }
        }
      }
    }

    // Main Content: Loading, Empty, or Responsive PDF Volumes Grid
    when {
      isLoading && volumes.isEmpty() -> {
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .weight(1f)
            .testTag("digital_library_loading"),
          contentAlignment = Alignment.Center
        ) {
          Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp)
          ) {
            CircularProgressIndicator(color = ElegantGold)
            Text(
              text = if (language == Language.ARABIC) {
                "جاري جلب مجلدات مكتبة القراءة الرقمية..."
              } else {
                "Fetching PDF volumes from Digital Library…"
              },
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }

      filteredVolumes.isEmpty() -> {
        Box(
          modifier = Modifier
            .fillMaxWidth()
            .weight(1f)
            .testTag("digital_library_empty_state"),
          contentAlignment = Alignment.Center
        ) {
          Card(
            modifier = Modifier
              .fillMaxWidth()
              .widthIn(max = 420.dp),
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f)),
            shape = RoundedCornerShape(16.dp),
            border = CardDefaults.outlinedCardBorder()
          ) {
            Column(
              modifier = Modifier
                .fillMaxWidth()
                .padding(24.dp),
              horizontalAlignment = Alignment.CenterHorizontally,
              verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
              Icon(
                Icons.Default.LibraryBooks,
                contentDescription = null,
                tint = ElegantGold.copy(alpha = 0.7f),
                modifier = Modifier.size(48.dp)
              )
              Text(
                text = if (language == Language.ARABIC) {
                  stringResource(R.string.digital_library_empty_title_ar)
                } else {
                  stringResource(R.string.digital_library_empty_title)
                },
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface,
                textAlign = TextAlign.Center
              )
              Text(
                text = if (language == Language.ARABIC) {
                  stringResource(R.string.digital_library_empty_message_ar)
                } else {
                  stringResource(R.string.digital_library_empty_message)
                },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center
              )
              FilledTonalButton(
                onClick = onFetchVolumes,
                modifier = Modifier
                  .minimumInteractiveComponentSize()
                  .testTag("digital_library_empty_refresh_btn")
              ) {
                Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(modifier = Modifier.width(6.dp))
                Text(stringResource(R.string.digital_library_refresh))
              }
            }
          }
        }
      }

      else -> {
        LazyVerticalGrid(
          columns = gridColumns,
          modifier = Modifier
            .fillMaxWidth()
            .weight(1f)
            .testTag("digital_library_volumes_grid"),
          horizontalArrangement = Arrangement.spacedBy(12.dp),
          verticalArrangement = Arrangement.spacedBy(14.dp),
          contentPadding = PaddingValues(bottom = 24.dp)
        ) {
          items(filteredVolumes, key = { it.id }) { volumeItem ->
            PdfVolumeGridCard(
              volume = volumeItem,
              language = language,
              onClick = { onSelectVolume(volumeItem) }
            )
          }

          item(span = { GridItemSpan(maxLineSpan) }) {
            Spacer(modifier = Modifier.height(12.dp))
          }
        }
      }
    }
  }
}

@Composable
private fun DigitalLibraryBanner(
  volumeCount: Int,
  bookCount: Int,
  language: Language,
  isLoading: Boolean,
  onRefresh: () -> Unit
) {
  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("digital_library_header_card"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
    shape = RoundedCornerShape(16.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Row(
      modifier = Modifier
        .fillMaxWidth()
        .padding(14.dp),
      horizontalArrangement = Arrangement.spacedBy(12.dp),
      verticalAlignment = Alignment.CenterVertically
    ) {
      Box(
        modifier = Modifier
          .size(48.dp)
          .clip(RoundedCornerShape(12.dp))
          .background(GoldContainerDark.copy(alpha = 0.55f))
          .border(1.2.dp, ElegantGold, RoundedCornerShape(12.dp)),
        contentAlignment = Alignment.Center
      ) {
        Icon(
          Icons.AutoMirrored.Filled.MenuBook,
          contentDescription = null,
          tint = ElegantGold,
          modifier = Modifier.size(26.dp)
        )
      }

      Column(
        modifier = Modifier.weight(1f),
        verticalArrangement = Arrangement.spacedBy(2.dp)
      ) {
        Text(
          text = if (language == Language.ARABIC) {
            stringResource(R.string.digital_library_title_ar)
          } else {
            stringResource(R.string.digital_library_title)
          },
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface
        )
        Text(
          text = if (language == Language.ARABIC) {
            stringResource(R.string.digital_library_subtitle_ar)
          } else {
            stringResource(R.string.digital_library_subtitle)
          },
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          maxLines = 2,
          overflow = TextOverflow.Ellipsis
        )
        if (volumeCount > 0) {
          Text(
            text = if (language == Language.ARABIC) {
              "$volumeCount مجلد PDF متوفر في $bookCount كتاب"
            } else {
              "$volumeCount PDF volumes ready across $bookCount works"
            },
            style = MaterialTheme.typography.labelSmall,
            color = ElegantGold,
            fontWeight = FontWeight.SemiBold
          )
        }
      }

      IconButton(
        onClick = onRefresh,
        enabled = !isLoading,
        modifier = Modifier
          .minimumInteractiveComponentSize()
          .testTag("btn_refresh_digital_library")
      ) {
        if (isLoading) {
          CircularProgressIndicator(
            modifier = Modifier.size(20.dp),
            color = ElegantGold,
            strokeWidth = 2.dp
          )
        } else {
          Icon(
            Icons.Default.Refresh,
            contentDescription = stringResource(R.string.digital_library_refresh),
            tint = ElegantGold
          )
        }
      }
    }
  }
}

@Composable
fun PdfVolumeGridCard(
  volume: DigitalLibraryVolumeItem,
  language: Language,
  onClick: () -> Unit,
  modifier: Modifier = Modifier
) {
  val accentGold = ElegantGold
  Card(
    modifier = modifier
      .fillMaxWidth()
      .clickable(enabled = volume.pdfAvailable, onClick = onClick)
      .testTag("digital_library_volume_card_${volume.id}"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(14.dp),
    border = CardDefaults.outlinedCardBorder(),
    elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(10.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      // Manuscript-style bound volume cover
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .height(152.dp)
          .clip(RoundedCornerShape(10.dp))
          .background(
            Brush.verticalGradient(
              colors = listOf(
                Color(0xFF1F2A3C),
                Color(0xFF151C2B),
                Color(0xFF0E1420)
              )
            )
          )
          .drawBehind {
            // Subtle gilded manuscript double-border ornament
            val inset = 6.dp.toPx()
            drawRoundRect(
              color = accentGold.copy(alpha = 0.45f),
              topLeft = Offset(inset, inset),
              size = Size(size.width - inset * 2, size.height - inset * 2),
              cornerRadius = CornerRadius(6.dp.toPx(), 6.dp.toPx()),
              style = Stroke(width = 1.dp.toPx())
            )
            // Book spine binding accent on the left edge
            drawRect(
              color = accentGold.copy(alpha = 0.16f),
              topLeft = Offset.Zero,
              size = Size(10.dp.toPx(), size.height)
            )
          }
          .padding(10.dp)
      ) {
        // Top-left Volume Pill
        Box(
          modifier = Modifier
            .align(Alignment.TopStart)
            .clip(RoundedCornerShape(6.dp))
            .background(ElegantGold)
            .padding(horizontal = 7.dp, vertical = 2.dp)
        ) {
          Text(
            text = if (language == Language.ARABIC) "ج ${volume.volumeNumber}" else "Vol. ${volume.volumeNumber}",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.ExtraBold,
            color = Color(0xFF0F172A),
            fontSize = 10.sp
          )
        }

        // Top-right PDF Facsimile Badge
        Box(
          modifier = Modifier
            .align(Alignment.TopEnd)
            .clip(RoundedCornerShape(6.dp))
            .background(VerifiedEmerald.copy(alpha = 0.92f))
            .padding(horizontal = 6.dp, vertical = 2.dp)
        ) {
          Text(
            text = "PDF",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = Color.White,
            fontSize = 9.sp
          )
        }

        // Center Arabic Calligraphic Title
        Column(
          modifier = Modifier
            .align(Alignment.Center)
            .padding(top = 12.dp, bottom = 6.dp, start = 6.dp, end = 4.dp),
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.Center
        ) {
          Text(
            text = volume.titleArabic,
            style = MaterialTheme.typography.bodyMedium.copy(
              fontFamily = FontFamily.Serif,
              lineHeight = 19.sp
            ),
            color = ElegantGold,
            fontWeight = FontWeight.Bold,
            textAlign = TextAlign.Center,
            maxLines = 3,
            overflow = TextOverflow.Ellipsis
          )
          if (volume.authorArabic.isNotBlank()) {
            Spacer(modifier = Modifier.height(4.dp))
            Text(
              text = volume.authorArabic,
              style = MaterialTheme.typography.labelSmall,
              color = Color.White.copy(alpha = 0.72f),
              maxLines = 1,
              overflow = TextOverflow.Ellipsis,
              textAlign = TextAlign.Center,
              fontSize = 10.sp
            )
          }
        }

        // Bottom metadata bar inside cover
        Row(
          modifier = Modifier
            .align(Alignment.BottomCenter)
            .fillMaxWidth()
            .padding(horizontal = 4.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically
        ) {
          Text(
            text = if (volume.totalPages > 0) {
              if (language == Language.ARABIC) "${volume.totalPages} ص" else "${volume.totalPages} pp."
            } else {
              "Facsimile"
            },
            style = MaterialTheme.typography.labelSmall,
            color = Color.White.copy(alpha = 0.78f),
            fontSize = 10.sp
          )
          Text(
            text = volume.fileSizeFormatted,
            style = MaterialTheme.typography.labelSmall,
            color = ElegantGold.copy(alpha = 0.9f),
            fontWeight = FontWeight.SemiBold,
            fontSize = 10.sp
          )
        }
      }

      // English Book & Volume Metadata
      Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
          text = if (language == Language.ARABIC) volume.volumeTitle else volume.titleEnglish,
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis
        )
        Text(
          text = if (language == Language.ARABIC) {
            volume.authorArabic.ifBlank { volume.titleArabic }
          } else {
            "${volume.volumeTitle} • ${volume.authorEnglish}".trimEnd(' ', '•')
          },
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis
        )
      }

      // Open / Read PDF Action Button
      FilledTonalButton(
        onClick = onClick,
        enabled = volume.pdfAvailable,
        modifier = Modifier
          .fillMaxWidth()
          .heightIn(min = 40.dp)
          .testTag("btn_open_pdf_volume_${volume.id}"),
        shape = RoundedCornerShape(8.dp),
        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
        colors = ButtonDefaults.filledTonalButtonColors(
          containerColor = ElegantGold.copy(alpha = 0.18f),
          contentColor = ElegantGold
        )
      ) {
        Icon(
          Icons.Default.AutoStories,
          contentDescription = null,
          modifier = Modifier.size(16.dp)
        )
        Spacer(modifier = Modifier.width(6.dp))
        Text(
          text = if (language == Language.ARABIC) {
            stringResource(R.string.digital_library_read_pdf_ar)
          } else {
            stringResource(R.string.digital_library_read_pdf)
          },
          style = MaterialTheme.typography.labelMedium,
          fontWeight = FontWeight.Bold
        )
      }
    }
  }
}
