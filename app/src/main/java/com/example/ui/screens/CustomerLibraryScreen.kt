package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.CustomerLibraryBook
import com.example.model.CustomerLibraryBookVolume
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.GoldContainerDark
import com.example.ui.theme.VerifiedEmerald
import com.example.util.WindowDimensions

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CustomerLibraryScreen(
  books: List<CustomerLibraryBook>,
  language: Language,
  windowDimensions: WindowDimensions,
  isLoading: Boolean = false,
  onRefresh: () -> Unit = {},
  onOpenPdfVolume: (bookId: String, volumeNumber: Int, startPage: Int) -> Unit = { _, _, _ -> },
  modifier: Modifier = Modifier
) {
  var selectedBookForVolumes by remember { mutableStateOf<CustomerLibraryBook?>(null) }
  var filterQuery by remember { mutableStateOf("") }

  val filteredBooks = remember(books, filterQuery) {
    if (filterQuery.isBlank()) books
    else {
      val q = filterQuery.trim().lowercase()
      books.filter {
        it.titleArabic.contains(q) ||
            it.titleEnglish.lowercase().contains(q) ||
            it.authorArabic.contains(q) ||
            it.authorEnglish.lowercase().contains(q)
      }
    }
  }

  Column(
    modifier = modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp)
  ) {
    // Header Banner: Digital Reading Library
    Card(
      modifier = Modifier
        .fillMaxWidth()
        .testTag("customer_library_header_card"),
      colors = CardDefaults.cardColors(
        containerColor = MaterialTheme.colorScheme.surfaceVariant
      ),
      shape = RoundedCornerShape(14.dp),
      border = CardDefaults.outlinedCardBorder()
    ) {
      Row(
        modifier = Modifier
          .fillMaxWidth()
          .padding(16.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        verticalAlignment = Alignment.CenterVertically
      ) {
        Box(
          modifier = Modifier
            .size(48.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(GoldContainerDark.copy(alpha = 0.5f))
            .border(1.2.dp, ElegantGold, RoundedCornerShape(10.dp)),
          contentAlignment = Alignment.Center
        ) {
          Icon(
            Icons.AutoMirrored.Filled.MenuBook,
            contentDescription = null,
            tint = ElegantGold,
            modifier = Modifier.size(26.dp)
          )
        }

        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = if (language == Language.ARABIC) "مكتبة القراءة الرقمية (Customer Library)" else "Customer Reading Library",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
          Text(
            text = if (language == Language.ARABIC)
              "مخصصة حصرياً للقراءة والمطالعة البصرية لأصول المخطوطات والكتب المطبوعة (مفصولة تماماً عن الفهرسة)"
            else
              "Exclusively for reading facsimile PDF pages. Strictly decoupled from the search engine.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }

        IconButton(
          onClick = onRefresh,
          modifier = Modifier.testTag("btn_refresh_customer_library")
        ) {
          Icon(Icons.Default.Refresh, contentDescription = "Refresh", tint = ElegantGold)
        }
      }
    }

    // Filter bar
    OutlinedTextField(
      value = filterQuery,
      onValueChange = { filterQuery = it },
      modifier = Modifier
        .fillMaxWidth()
        .testTag("customer_library_search_input"),
      placeholder = {
        Text(
          text = if (language == Language.ARABIC) "ابحث في مكتبة القراءة الرقمية..." else "Filter reading library by book title or author...",
          style = MaterialTheme.typography.bodySmall
        )
      },
      leadingIcon = {
        Icon(Icons.Default.Search, contentDescription = null, tint = ElegantGold)
      },
      trailingIcon = {
        if (filterQuery.isNotEmpty()) {
          IconButton(onClick = { filterQuery = "" }) {
            Icon(Icons.Default.Clear, contentDescription = "Clear")
          }
        }
      },
      singleLine = true,
      shape = RoundedCornerShape(12.dp)
    )

    if (isLoading) {
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .weight(1f),
        contentAlignment = Alignment.Center
      ) {
        CircularProgressIndicator(color = ElegantGold)
      }
    } else if (filteredBooks.isEmpty()) {
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .weight(1f),
        contentAlignment = Alignment.Center
      ) {
        Column(
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          Icon(
            Icons.Default.LibraryBooks,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.5f),
            modifier = Modifier.size(48.dp)
          )
          Text(
            text = if (language == Language.ARABIC) "لا توجد كتب PDF متوفرة في مكتبة القراءة حالياً" else "No PDF books found in Customer Library",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }
    } else {
      // Grid of PDF book thumbnails
      val gridColumns = if (windowDimensions.isTabletOrExpanded) {
        GridCells.Fixed(3)
      } else {
        GridCells.Fixed(2)
      }

      LazyVerticalGrid(
        columns = gridColumns,
        modifier = Modifier
          .fillMaxWidth()
          .weight(1f)
          .testTag("customer_library_books_grid"),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
        contentPadding = PaddingValues(bottom = 16.dp)
      ) {
        items(filteredBooks, key = { it.bookId }) { book ->
          CustomerBookThumbnailCard(
            book = book,
            language = language,
            onClick = {
              selectedBookForVolumes = book
            }
          )
        }
      }
    }
  }

  // Volume Selection Bottom Sheet / Dialog
  selectedBookForVolumes?.let { book ->
    ModalBottomSheet(
      onDismissRequest = { selectedBookForVolumes = null },
      shape = RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp),
      containerColor = MaterialTheme.colorScheme.surface
    ) {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
      ) {
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.Top
        ) {
          Column(modifier = Modifier.weight(1f)) {
            Text(
              text = book.titleArabic,
              style = MaterialTheme.typography.titleLarge.copy(fontFamily = FontFamily.Serif),
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = book.titleEnglish,
              style = MaterialTheme.typography.titleSmall,
              color = MaterialTheme.colorScheme.onSurface
            )
            Text(
              text = "${book.authorArabic} (${book.authorEnglish})",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
          IconButton(onClick = { selectedBookForVolumes = null }) {
            Icon(Icons.Default.Close, contentDescription = "Close")
          }
        }

        HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.3f))

        Text(
          text = if (language == Language.ARABIC) "اختر المجلد للمطالعة البصرية:" else "Select Volume to Read:",
          style = MaterialTheme.typography.labelLarge,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface
        )

        LazyColumn(
          modifier = Modifier.fillMaxWidth(),
          verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          items(book.volumes, key = { it.volumeId }) { volume ->
            VolumeListItem(
              volume = volume,
              onOpen = {
                selectedBookForVolumes = null
                onOpenPdfVolume(book.bookId, volume.volumeNumber, 1)
              }
            )
          }
        }

        Spacer(modifier = Modifier.height(16.dp))
      }
    }
  }
}

@Composable
fun CustomerBookThumbnailCard(
  book: CustomerLibraryBook,
  language: Language,
  onClick: () -> Unit,
  modifier: Modifier = Modifier
) {
  Card(
    modifier = modifier
      .fillMaxWidth()
      .clickable(onClick = onClick)
      .testTag("customer_book_${book.bookId}"),
    colors = CardDefaults.cardColors(
      containerColor = MaterialTheme.colorScheme.surfaceVariant
    ),
    shape = RoundedCornerShape(12.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(10.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
      // Leather-bound book cover thumbnail mockup
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .height(150.dp)
          .clip(RoundedCornerShape(8.dp))
          .background(
            Brush.verticalGradient(
              colors = listOf(
                Color(0xFF2C1E14),
                Color(0xFF1E140C),
                Color(0xFF130C07)
              )
            )
          )
          .border(1.dp, ElegantGold.copy(alpha = 0.5f), RoundedCornerShape(8.dp))
          .padding(8.dp)
      ) {
        // Inner gold ornamental frame
        Box(
          modifier = Modifier
            .fillMaxSize()
            .border(0.8.dp, ElegantGold.copy(alpha = 0.3f), RoundedCornerShape(4.dp))
            .padding(6.dp),
          contentAlignment = Alignment.Center
        ) {
          Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
          ) {
            Icon(
              Icons.Default.MenuBook,
              contentDescription = null,
              tint = ElegantGold,
              modifier = Modifier.size(24.dp)
            )
            Spacer(modifier = Modifier.height(6.dp))
            Text(
              text = book.titleArabic,
              style = MaterialTheme.typography.bodySmall.copy(
                fontFamily = FontFamily.Serif,
                lineHeight = 16.sp
              ),
              color = ElegantGold,
              fontWeight = FontWeight.Bold,
              textAlign = TextAlign.Center,
              maxLines = 3,
              overflow = TextOverflow.Ellipsis
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
              text = "${book.totalVolumes} مجلدات",
              style = MaterialTheme.typography.labelSmall,
              color = Color.White.copy(alpha = 0.7f),
              fontSize = 9.sp
            )
          }
        }

        // Top right PDF badge
        Box(
          modifier = Modifier
            .align(Alignment.TopEnd)
            .clip(RoundedCornerShape(4.dp))
            .background(VerifiedEmerald.copy(alpha = 0.9f))
            .padding(horizontal = 4.dp, vertical = 2.dp)
        ) {
          Text(
            text = "PDF",
            color = Color.White,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            fontSize = 9.sp
          )
        }
      }

      // Metadata info under thumbnail
      Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
          text = book.titleEnglish,
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.Bold,
          color = MaterialTheme.colorScheme.onSurface,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis
        )
        Text(
          text = book.authorEnglish,
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis
        )
      }

      // Action row: Volumes available & Open button
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Text(
          text = "${book.availablePdfVolumesCount} PDF ready",
          style = MaterialTheme.typography.labelSmall,
          color = VerifiedEmerald,
          fontWeight = FontWeight.SemiBold
        )

        FilledTonalButton(
          onClick = onClick,
          modifier = Modifier.testTag("btn_open_book_${book.bookId}"),
          contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
          shape = RoundedCornerShape(6.dp)
        ) {
          Icon(Icons.Default.PictureAsPdf, contentDescription = null, modifier = Modifier.size(12.dp))
          Spacer(modifier = Modifier.width(3.dp))
          Text(
            text = "Read",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold
          )
        }
      }
    }
  }
}

@Composable
fun VolumeListItem(
  volume: CustomerLibraryBookVolume,
  onOpen: () -> Unit,
  modifier: Modifier = Modifier
) {
  Card(
    modifier = modifier
      .fillMaxWidth()
      .clickable(enabled = volume.pdfAvailable, onClick = onOpen)
      .testTag("volume_item_${volume.volumeNumber}"),
    colors = CardDefaults.cardColors(
      containerColor = MaterialTheme.colorScheme.surfaceVariant
    ),
    shape = RoundedCornerShape(8.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Row(
      modifier = Modifier
        .fillMaxWidth()
        .padding(12.dp),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically
    ) {
      Row(
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)
      ) {
        Box(
          modifier = Modifier
            .size(36.dp)
            .clip(RoundedCornerShape(6.dp))
            .background(GoldContainerDark.copy(alpha = 0.4f)),
          contentAlignment = Alignment.Center
        ) {
          Text(
            text = "${volume.volumeNumber}",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            color = ElegantGold
          )
        }
        Column {
          Text(
            text = volume.volumeTitle,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface
          )
          Text(
            text = "${volume.totalPages} Pages • ${volume.fileSizeFormatted}",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
      }

      Button(
        onClick = onOpen,
        enabled = volume.pdfAvailable,
        modifier = Modifier.testTag("btn_read_volume_${volume.volumeNumber}"),
        colors = ButtonDefaults.buttonColors(
          containerColor = ElegantGold,
          contentColor = Color.Black
        ),
        shape = RoundedCornerShape(6.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
      ) {
        Icon(Icons.Default.AutoStories, contentDescription = null, modifier = Modifier.size(14.dp))
        Spacer(modifier = Modifier.width(4.dp))
        Text("Open", style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold)
      }
    }
  }
}
