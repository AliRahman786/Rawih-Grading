package com.example.ui.screens

import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudUpload
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.model.CustomerLibraryBook
import com.example.model.DigitalLibraryVolumeItem
import com.example.model.IslamicBook
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import com.example.util.AppStrings
import com.example.util.WindowDimensions
import com.example.util.WindowWidthSizeClass

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BookLibraryScreen(
  books: List<IslamicBook>,
  language: Language,
  customerLibrary: List<CustomerLibraryBook> = emptyList(),
  digitalLibraryVolumes: List<DigitalLibraryVolumeItem> = emptyList(),
  isDigitalLibraryLoading: Boolean = false,
  digitalLibraryError: String? = null,
  windowDimensions: WindowDimensions = WindowDimensions(WindowWidthSizeClass.COMPACT, 400.dp, false),
  uploadStatusMessage: String? = null,
  onUploadPdfVolume: (
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    pdfBytes: ByteArray
  ) -> Unit = { _, _, _, _, _, _, _, _ -> },
  onUploadEpubForSearch: (
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    epubBytes: ByteArray
  ) -> Unit = { _, _, _, _, _, _, _, _ -> },
  onUploadLibraryPdfVolume: (
    bookId: String,
    volumeNumber: Int,
    titleArabic: String,
    titleEnglish: String,
    authorArabic: String,
    authorEnglish: String,
    filename: String,
    pdfBytes: ByteArray
  ) -> Unit = { _, _, _, _, _, _, _, _ -> },
  onRefreshBookStatus: (String) -> Unit = {},
  onRefreshCustomerLibrary: () -> Unit = {},
  onSelectDigitalLibraryVolume: (DigitalLibraryVolumeItem) -> Unit = {},
  onOpenPdfViewer: (String, Int, Int) -> Unit = { _, _, _ -> },
  onDismissUploadStatus: () -> Unit = {}
) {
  var selectedTab by remember { mutableIntStateOf(0) }
  val context = LocalContext.current
  var showUploadForm by remember { mutableStateOf(false) }
  var uploadMode by remember { mutableStateOf("EPUB_SEARCH") } // "EPUB_SEARCH" or "LIBRARY_PDF"
  var bookIdInput by remember { mutableStateOf("tahdhib_al_kamal") }
  var volumeInput by remember { mutableStateOf("1") }
  var titleArabicInput by remember { mutableStateOf("تهذيب الكمال في أسماء الرجال") }
  var titleEnglishInput by remember { mutableStateOf("Tahdhib al-Kamal") }
  var authorArabicInput by remember { mutableStateOf("جمال الدين المزي") }
  var authorEnglishInput by remember { mutableStateOf("Jamal al-Din al-Mizzi") }
  var selectedFilename by remember { mutableStateOf<String?>(null) }
  var selectedFileBytes by remember { mutableStateOf<ByteArray?>(null) }

  val filePickerLauncher = rememberLauncherForActivityResult(
    contract = ActivityResultContracts.OpenDocument()
  ) { uri: Uri? ->
    if (uri != null) {
      val fallbackExt = if (uploadMode == "EPUB_SEARCH") "book.epub" else "volume.pdf"
      val resolvedName = runCatching {
        context.contentResolver.query(uri, null, null, null, null)?.use { cursor ->
          val nameIdx = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
          if (nameIdx >= 0 && cursor.moveToFirst()) cursor.getString(nameIdx) else null
        }
      }.getOrNull() ?: fallbackExt

      val bytes = runCatching {
        context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
      }.getOrNull()

      if (bytes != null && bytes.isNotEmpty()) {
        selectedFilename = resolvedName
        selectedFileBytes = bytes
      }
    }
  }

  Column(modifier = Modifier.fillMaxSize()) {
    PrimaryTabRow(
      selectedTabIndex = selectedTab,
      modifier = Modifier
        .fillMaxWidth()
        .testTag("library_screen_tabs"),
      containerColor = MaterialTheme.colorScheme.surface
    ) {
      Tab(
        selected = selectedTab == 0,
        onClick = { selectedTab = 0 },
        text = {
          Text(
            if (language == Language.ARABIC) "مكتبة القراءة (PDF Facsimile)" else "Customer Reading Library",
            fontWeight = FontWeight.Bold,
            style = MaterialTheme.typography.labelMedium
          )
        },
        icon = {
          Icon(Icons.Default.PictureAsPdf, contentDescription = null, tint = if (selectedTab == 0) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant)
        }
      )
      Tab(
        selected = selectedTab == 1,
        onClick = { selectedTab = 1 },
        text = {
          Text(
            if (language == Language.ARABIC) "المصادر المسندة والإدارة" else "Verified Sources & Admin",
            fontWeight = FontWeight.Bold,
            style = MaterialTheme.typography.labelMedium
          )
        },
        icon = {
          Icon(Icons.Default.Shield, contentDescription = null, tint = if (selectedTab == 1) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant)
        }
      )
    }

    if (selectedTab == 0) {
      DigitalLibraryScreen(
        volumes = digitalLibraryVolumes,
        language = language,
        windowDimensions = windowDimensions,
        isLoading = isDigitalLibraryLoading,
        errorMessage = digitalLibraryError,
        onFetchVolumes = onRefreshCustomerLibrary,
        onSelectVolume = onSelectDigitalLibraryVolume
      )
    } else {
      LazyColumn(
        modifier = Modifier
          .fillMaxSize()
          .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
      ) {
    item {
      // Academic Verification Banner
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("library_notice_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(14.dp)
      ) {
        Row(
          modifier = Modifier.padding(18.dp),
          horizontalArrangement = Arrangement.spacedBy(14.dp),
          verticalAlignment = Alignment.Top
        ) {
          Box(
            modifier = Modifier
              .size(44.dp)
              .clip(RoundedCornerShape(10.dp))
              .background(VerifiedEmerald.copy(alpha = 0.15f))
              .border(1.dp, VerifiedEmerald.copy(alpha = 0.5f), RoundedCornerShape(10.dp)),
            contentAlignment = Alignment.Center
          ) {
            Icon(
              Icons.Default.Shield,
              contentDescription = null,
              tint = VerifiedEmerald,
              modifier = Modifier.size(24.dp)
            )
          }

          Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(4.dp)
          ) {
            Text(
              text = AppStrings.centralLibraryHeader(language),
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = AppStrings.textPdfOnlyRule(language),
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    if (uploadStatusMessage != null) {
      item {
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("upload_status_banner"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
          shape = RoundedCornerShape(12.dp)
        ) {
          Row(
            modifier = Modifier
              .fillMaxWidth()
              .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
          ) {
            Text(
              text = uploadStatusMessage,
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurface,
              modifier = Modifier.weight(1f)
            )
            IconButton(
              onClick = onDismissUploadStatus,
              modifier = Modifier.size(28.dp).testTag("dismiss_upload_status_btn")
            ) {
              Icon(Icons.Default.Close, contentDescription = "Dismiss Upload Status", modifier = Modifier.size(16.dp))
            }
          }
        }
      }
    }

    // Admin PDF Upload Card (Multipart Upload to FastAPI -> GCS + PostgreSQL)
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("admin_pdf_upload_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        shape = RoundedCornerShape(14.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(16.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
              Icon(Icons.Default.CloudUpload, contentDescription = null, tint = ElegantGold)
              Text(
                text = if (language == Language.ARABIC) "رفع الكتب (EPUB للبحث / PDF للقراءة)" else "Admin Book Upload (EPUB / PDF)",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
              )
            }
            TextButton(
              onClick = { showUploadForm = !showUploadForm },
              modifier = Modifier
                .minimumInteractiveComponentSize()
                .testTag("toggle_admin_upload_btn")
            ) {
              Text(
                text = if (showUploadForm) "Hide" else "Upload Book",
                color = ElegantGold
              )
            }
          }

          if (showUploadForm) {
            Row(
              modifier = Modifier
                .fillMaxWidth()
                .testTag("admin_upload_mode_toggle"),
              horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
              FilterChip(
                selected = uploadMode == "EPUB_SEARCH",
                onClick = {
                  if (uploadMode != "EPUB_SEARCH") {
                    uploadMode = "EPUB_SEARCH"
                    selectedFilename = null
                    selectedFileBytes = null
                  }
                },
                label = {
                  Text(
                    if (language == Language.ARABIC) "EPUB للبحث (.epub)" else "Search EPUB (.epub)",
                    fontWeight = FontWeight.SemiBold
                  )
                },
                colors = FilterChipDefaults.filterChipColors(
                  selectedContainerColor = ElegantGold.copy(alpha = 0.22f),
                  selectedLabelColor = ElegantGold
                ),
                modifier = Modifier
                  .weight(1f)
                  .testTag("upload_mode_epub_chip")
              )
              FilterChip(
                selected = uploadMode == "LIBRARY_PDF",
                onClick = {
                  if (uploadMode != "LIBRARY_PDF") {
                    uploadMode = "LIBRARY_PDF"
                    selectedFilename = null
                    selectedFileBytes = null
                  }
                },
                label = {
                  Text(
                    if (language == Language.ARABIC) "PDF للقراءة (.pdf)" else "Reading PDF (.pdf)",
                    fontWeight = FontWeight.SemiBold
                  )
                },
                colors = FilterChipDefaults.filterChipColors(
                  selectedContainerColor = ElegantGold.copy(alpha = 0.22f),
                  selectedLabelColor = ElegantGold
                ),
                modifier = Modifier
                  .weight(1f)
                  .testTag("upload_mode_pdf_chip")
              )
            }

            Text(
              text = if (uploadMode == "EPUB_SEARCH") {
                "Search Index EPUB: extracts Arabic passages and printed page numbers for narrator research."
              } else {
                "Customer Library PDF: stores facsimile PDF for digital reading only (never OCR-indexed)."
              },
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
              OutlinedTextField(
                value = bookIdInput,
                onValueChange = { bookIdInput = it },
                label = { Text("Book ID") },
                singleLine = true,
                modifier = Modifier.weight(1f).testTag("upload_book_id_input")
              )
              OutlinedTextField(
                value = volumeInput,
                onValueChange = { volumeInput = it },
                label = { Text("Volume #") },
                singleLine = true,
                modifier = Modifier.width(110.dp).testTag("upload_volume_input")
              )
            }

            OutlinedTextField(
              value = titleArabicInput,
              onValueChange = { titleArabicInput = it },
              label = { Text("Arabic Book Title") },
              singleLine = true,
              modifier = Modifier.fillMaxWidth().testTag("upload_title_ar_input")
            )

            OutlinedTextField(
              value = titleEnglishInput,
              onValueChange = { titleEnglishInput = it },
              label = { Text("English Book Title") },
              singleLine = true,
              modifier = Modifier.fillMaxWidth().testTag("upload_title_en_input")
            )

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
              OutlinedTextField(
                value = authorArabicInput,
                onValueChange = { authorArabicInput = it },
                label = { Text("Author (Arabic)") },
                singleLine = true,
                modifier = Modifier.weight(1f).testTag("upload_author_ar_input")
              )
              OutlinedTextField(
                value = authorEnglishInput,
                onValueChange = { authorEnglishInput = it },
                label = { Text("Author (English)") },
                singleLine = true,
                modifier = Modifier.weight(1f).testTag("upload_author_en_input")
              )
            }

            Row(
              modifier = Modifier.fillMaxWidth(),
              horizontalArrangement = Arrangement.spacedBy(8.dp),
              verticalAlignment = Alignment.CenterVertically
            ) {
              OutlinedButton(
                onClick = {
                  val mimeTypes = if (uploadMode == "EPUB_SEARCH") {
                    arrayOf("application/epub+zip", "application/zip", "application/octet-stream", "*/*")
                  } else {
                    arrayOf("application/pdf")
                  }
                  filePickerLauncher.launch(mimeTypes)
                },
                modifier = Modifier
                  .weight(1f)
                  .minimumInteractiveComponentSize()
                  .testTag("select_pdf_file_btn")
              ) {
                Icon(Icons.Default.PictureAsPdf, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                  selectedFilename ?: if (uploadMode == "EPUB_SEARCH") "Select EPUB File" else "Select PDF File"
                )
              }

              Button(
                onClick = {
                  val bytes = selectedFileBytes
                  val volNum = volumeInput.toIntOrNull() ?: 1
                  if (bytes != null && bytes.isNotEmpty()) {
                    if (uploadMode == "EPUB_SEARCH") {
                      val fname = selectedFilename ?: "book.epub"
                      onUploadEpubForSearch(
                        bookIdInput,
                        volNum,
                        titleArabicInput,
                        titleEnglishInput,
                        authorArabicInput,
                        authorEnglishInput,
                        fname,
                        bytes
                      )
                    } else {
                      val fname = selectedFilename ?: "volume.pdf"
                      onUploadLibraryPdfVolume(
                        bookIdInput,
                        volNum,
                        titleArabicInput,
                        titleEnglishInput,
                        authorArabicInput,
                        authorEnglishInput,
                        fname,
                        bytes
                      )
                    }
                  }
                },
                enabled = selectedFileBytes != null && titleArabicInput.isNotBlank() && titleEnglishInput.isNotBlank(),
                colors = ButtonDefaults.buttonColors(containerColor = ElegantGold, contentColor = Color.Black),
                modifier = Modifier
                  .minimumInteractiveComponentSize()
                  .testTag("submit_pdf_upload_btn")
              ) {
                Text(if (uploadMode == "EPUB_SEARCH") "Upload EPUB" else "Upload PDF")
              }
            }
          }
        }
      }
    }

    item {
      Text(
        text = if (language == Language.ARABIC) "المصادر المعتمدة المفهرسة (${books.size})" else "Indexed Canonical Works (${books.size})",
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface
      )
    }

    if (books.isEmpty()) {
      item {
        Card(
          modifier = Modifier
            .fillMaxWidth()
            .testTag("library_empty_card"),
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
          shape = RoundedCornerShape(14.dp),
          border = CardDefaults.outlinedCardBorder()
        ) {
          Column(
            modifier = Modifier
              .fillMaxWidth()
              .padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Text(
              text = if (language == Language.ARABIC) "لم يتم العثور على كتب مفهرسة" else "No Indexed Books Available",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
            Text(
              text = if (language == Language.ARABIC)
                "يرجى التأكد من اتصال التطبيق بخادم RawihGrading أو رفع الكتب عبر حساب المشرف."
              else
                "Connect to the RawihGrading FastAPI server in Settings or upload verified Arabic PDFs via an Administrator account.",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant
            )
          }
        }
      }
    }

    items(books, key = { it.id }) { book ->
      IslamicBookCard(
        book = book,
        language = language,
        onRefreshStatus = { onRefreshBookStatus(book.id) },
        onOpenPdfViewer = { onOpenPdfViewer(book.id, 1, 1) }
      )
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
 }
}
}

@Composable
fun IslamicBookCard(
  book: IslamicBook,
  language: Language,
  onRefreshStatus: () -> Unit = {},
  onOpenPdfViewer: () -> Unit = {}
) {
  val statusUpper = book.processingStatus.uppercase()
  val statusColor = when (statusUpper) {
    "READY" -> VerifiedEmerald
    "PARTIALLY_ACCEPTED" -> ElegantGold
    else -> CriticismCrimson
  }

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("book_card_${book.id}"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(14.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(18.dp),
      verticalArrangement = Arrangement.spacedBy(12.dp)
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
            text = when (language) {
              Language.ARABIC -> book.authorArabic
              Language.ROMAN_URDU -> "${book.titleEnglish} • ${book.authorEnglish}"
              Language.ENGLISH -> book.titleEnglish
            },
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface
          )
        }

        Box(
          modifier = Modifier
            .clip(RoundedCornerShape(6.dp))
            .background(statusColor.copy(alpha = 0.15f))
            .border(0.8.dp, statusColor.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
            .padding(horizontal = 8.dp, vertical = 4.dp)
            .testTag("book_status_badge_${book.id}")
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp)
          ) {
            Icon(Icons.Default.PictureAsPdf, contentDescription = null, tint = statusColor, modifier = Modifier.size(14.dp))
            Text(
              text = statusUpper,
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.Bold,
              color = statusColor
            )
          }
        }
      }

      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(16.dp)
      ) {
        Text(
          text = if (language == Language.ARABIC) "المؤلف: ${book.authorArabic} (ت: ${book.deathYearHijri} هـ)" else "Author: ${book.authorEnglish} (d. ${book.deathYearHijri} AH)",
          style = MaterialTheme.typography.bodySmall,
          fontWeight = FontWeight.SemiBold,
          color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Text(
          text = if (language == Language.ARABIC) "${book.totalVolumes} أجزاء" else "${book.totalVolumes} Volumes",
          style = MaterialTheme.typography.bodySmall,
          fontWeight = FontWeight.SemiBold,
          color = ElegantGold
        )
      }

      if (book.descriptionEnglish.isNotBlank() || book.descriptionArabic.isNotBlank()) {
        Text(
          text = when (language) {
            Language.ARABIC -> book.descriptionArabic
            Language.ROMAN_URDU -> book.descriptionRomanUrdu
            Language.ENGLISH -> book.descriptionEnglish
          },
          style = MaterialTheme.typography.bodyMedium,
          color = MaterialTheme.colorScheme.onSurface
        )
      }

      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically
      ) {
        OutlinedButton(
          onClick = onOpenPdfViewer,
          modifier = Modifier.testTag("open_book_pdf_btn_${book.id}")
        ) {
          Icon(Icons.Default.PictureAsPdf, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(modifier = Modifier.width(6.dp))
          Text(if (language == Language.ARABIC) "عرض الصفحة ١" else "Open Volume 1 Page 1")
        }

        TextButton(
          onClick = onRefreshStatus,
          modifier = Modifier.testTag("refresh_book_status_btn_${book.id}")
        ) {
          Icon(Icons.Default.Refresh, contentDescription = "Refresh Status", modifier = Modifier.size(16.dp), tint = ElegantGold)
          Spacer(modifier = Modifier.width(4.dp))
          Text(
            text = if (language == Language.ARABIC) "تحديث الحالة" else "Refresh Status",
            color = ElegantGold
          )
        }
      }
    }
  }
}
