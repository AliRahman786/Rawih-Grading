package com.example.ui.components

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color as AndroidColor
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.util.LruCache
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.ZoomIn
import androidx.compose.material.icons.filled.ZoomOut
import androidx.compose.material.icons.filled.ZoomOutMap
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.example.R
import com.example.data.RawihRepository
import com.example.model.ActivePdfDocument
import com.example.model.Language
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.Closeable
import java.io.File
import kotlin.math.roundToInt

/**
 * Thread-safe wrapper around Android's native [PdfRenderer] with an LRU bitmap cache.
 * Renders image-based facsimile PDF pages directly to bitmaps without performing OCR.
 */
class PdfRenderSession private constructor(
  private val fileDescriptor: ParcelFileDescriptor,
  private val renderer: PdfRenderer
) : Closeable {

  val pageCount: Int = renderer.pageCount

  private val renderMutex = Mutex()
  private var closed = false

  // Cache up to 5 rendered pages (keyed by pageIndex + bucketed render width)
  private val pageCache = object : LruCache<String, Bitmap>(5) {}

  suspend fun renderPage(pageIndex: Int, targetWidthPx: Int): Result<Bitmap> =
    withContext(Dispatchers.IO) {
      renderMutex.withLock {
        if (closed) {
          return@withContext Result.failure(IllegalStateException("PDF render session is closed."))
        }
        if (pageIndex !in 0 until pageCount) {
          return@withContext Result.failure(IndexOutOfBoundsException("Page $pageIndex out of bounds (0..${pageCount - 1})."))
        }

        val clampedWidth = targetWidthPx.coerceIn(720, 2200)
        val cacheKey = "${pageIndex}_$clampedWidth"
        pageCache.get(cacheKey)?.let { cached ->
          if (!cached.isRecycled) {
            return@withContext Result.success(cached)
          }
        }

        runCatching {
          renderer.openPage(pageIndex).use { page ->
            val aspectRatio = if (page.width > 0) {
              page.height.toFloat() / page.width.toFloat()
            } else {
              1.414f
            }
            val bitmapWidth = clampedWidth
            val bitmapHeight = (bitmapWidth * aspectRatio).roundToInt().coerceIn(320, 3400)

            val bitmap = Bitmap.createBitmap(bitmapWidth, bitmapHeight, Bitmap.Config.ARGB_8888)
            val canvas = Canvas(bitmap)
            // Always paint white paper background so scanned/transparent image PDFs remain legible
            canvas.drawColor(AndroidColor.WHITE)

            page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
            pageCache.put(cacheKey, bitmap)
            bitmap
          }
        }
      }
    }

  override fun close() {
    if (closed) return
    closed = true
    pageCache.evictAll()
    runCatching { renderer.close() }
    runCatching { fileDescriptor.close() }
  }

  companion object {
    fun open(pdfFile: File): Result<PdfRenderSession> = runCatching {
      val descriptor = ParcelFileDescriptor.open(pdfFile, ParcelFileDescriptor.MODE_READ_ONLY)
      try {
        val pdfRenderer = PdfRenderer(descriptor)
        if (pdfRenderer.pageCount <= 0) {
          pdfRenderer.close()
          descriptor.close()
          throw IllegalStateException("PDF document contains no renderable pages.")
        }
        PdfRenderSession(descriptor, pdfRenderer)
      } catch (t: Throwable) {
        runCatching { descriptor.close() }
        throw t
      }
    }
  }
}

sealed interface PdfLoadUiState {
  data object Downloading : PdfLoadUiState
  data class Ready(val file: File) : PdfLoadUiState
  data class Error(val message: String) : PdfLoadUiState
}

/**
 * Full-screen modal dialog that downloads an image-based PDF from the backend or GCS signed URL
 * and renders it interactively inside the app using [PdfDocumentViewer].
 */
@Composable
fun DigitalLibraryPdfViewerDialog(
  document: ActivePdfDocument,
  language: Language,
  onDismiss: () -> Unit,
  pdfFileProvider: (suspend (File, ActivePdfDocument, Boolean) -> Result<File>)? = null
) {
  val context = LocalContext.current
  var loadState by remember(document) { mutableStateOf<PdfLoadUiState>(PdfLoadUiState.Downloading) }
  var retryTrigger by remember(document) { mutableIntStateOf(0) }

  LaunchedEffect(document, retryTrigger) {
    loadState = PdfLoadUiState.Downloading
    val forceRefresh = retryTrigger > 0
    val loader = pdfFileProvider ?: { cacheDir, doc, force ->
      RawihRepository.downloadDigitalLibraryPdf(cacheDir, doc, forceRefresh = force)
    }
    val result = loader(context.cacheDir, document, forceRefresh)
    loadState = result.fold(
      onSuccess = { file -> PdfLoadUiState.Ready(file) },
      onFailure = { err ->
        PdfLoadUiState.Error(
          err.message ?: "Unable to load PDF volume. Verify server connectivity and try again."
        )
      }
    )
  }

  Dialog(
    onDismissRequest = onDismiss,
    properties = DialogProperties(
      usePlatformDefaultWidth = false,
      decorFitsSystemWindows = false
    )
  ) {
    BackHandler(onBack = onDismiss)

    Surface(
      modifier = Modifier
        .fillMaxSize()
        .testTag("digital_library_pdf_viewer_dialog"),
      color = MaterialTheme.colorScheme.background
    ) {
      when (val state = loadState) {
        is PdfLoadUiState.Downloading -> {
          PdfViewerLoadingScaffold(
            document = document,
            language = language,
            onClose = onDismiss
          )
        }
        is PdfLoadUiState.Error -> {
          PdfViewerErrorScaffold(
            document = document,
            errorMessage = state.message,
            language = language,
            onRetry = { retryTrigger++ },
            onClose = onDismiss
          )
        }
        is PdfLoadUiState.Ready -> {
          PdfDocumentViewer(
            pdfFile = state.file,
            titleArabic = document.bookTitleArabic,
            titleEnglish = document.bookTitleEnglish,
            volumeNumber = document.volumeNumber,
            volumeTitle = document.volumeTitle,
            initialPageNumber = document.initialPageNumber,
            language = language,
            onClose = onDismiss
          )
        }
      }
    }
  }
}

/**
 * Reusable in-app PDF viewer composable powered by Android's [PdfRenderer].
 * Supports multi-page navigation, pinch-to-zoom, pan, double-tap zoom, zoom toolbar,
 * page jump dialog, and crisp white-canvas rendering of image-based PDFs.
 */
@Composable
fun PdfDocumentViewer(
  pdfFile: File,
  titleArabic: String,
  titleEnglish: String,
  volumeNumber: Int,
  volumeTitle: String = "Volume $volumeNumber",
  initialPageNumber: Int = 1,
  language: Language = Language.ENGLISH,
  onClose: () -> Unit,
  modifier: Modifier = Modifier
) {
  var session by remember(pdfFile) { mutableStateOf<PdfRenderSession?>(null) }
  var openError by remember(pdfFile) { mutableStateOf<String?>(null) }

  DisposableEffect(pdfFile) {
    val result = PdfRenderSession.open(pdfFile)
    val opened = result.getOrNull()
    session = opened
    openError = result.exceptionOrNull()?.message

    onDispose {
      opened?.close()
      session = null
    }
  }

  val totalPages = session?.pageCount ?: 0
  var currentPageIndex by remember(pdfFile, totalPages) {
    val clamped = if (totalPages > 0) {
      (initialPageNumber - 1).coerceIn(0, totalPages - 1)
    } else {
      0
    }
    mutableIntStateOf(clamped)
  }

  var renderedBitmap by remember(pdfFile) { mutableStateOf<Bitmap?>(null) }
  var isRenderingPage by remember(pdfFile) { mutableStateOf(false) }
  var pageRenderError by remember(pdfFile) { mutableStateOf<String?>(null) }

  var zoomScale by remember(currentPageIndex) { mutableFloatStateOf(1f) }
  var panOffset by remember(currentPageIndex) { mutableStateOf(Offset.Zero) }
  var viewportSize by remember { mutableStateOf(IntSize.Zero) }
  var showJumpToPageDialog by remember { mutableStateOf(false) }

  val density = LocalDensity.current

  LaunchedEffect(session, currentPageIndex, viewportSize) {
    val activeSession = session ?: return@LaunchedEffect
    isRenderingPage = true
    pageRenderError = null
    val targetPx = if (viewportSize.width > 0) {
      (viewportSize.width * 1.6f).roundToInt()
    } else {
      with(density) { 420.dp.roundToPx() * 2 }
    }
    val renderRes = activeSession.renderPage(currentPageIndex, targetPx)
    renderRes.onSuccess { bmp ->
      renderedBitmap = bmp
    }.onFailure { err ->
      pageRenderError = err.message ?: "Unable to render page ${currentPageIndex + 1}."
    }
    isRenderingPage = false
  }

  Scaffold(
    modifier = modifier
      .fillMaxSize()
      .testTag("pdf_document_viewer"),
    containerColor = MaterialTheme.colorScheme.background,
    topBar = {
      PdfViewerTopBar(
        titleArabic = titleArabic,
        titleEnglish = titleEnglish,
        volumeNumber = volumeNumber,
        volumeTitle = volumeTitle,
        currentPage = currentPageIndex + 1,
        totalPages = totalPages,
        language = language,
        onPageBadgeClick = {
          if (totalPages > 1) showJumpToPageDialog = true
        },
        onClose = onClose
      )
    },
    bottomBar = {
      if (totalPages > 0) {
        PdfViewerBottomControls(
          currentPageIndex = currentPageIndex,
          totalPages = totalPages,
          zoomScale = zoomScale,
          language = language,
          onPreviousPage = {
            if (currentPageIndex > 0) currentPageIndex -= 1
          },
          onNextPage = {
            if (currentPageIndex < totalPages - 1) currentPageIndex += 1
          },
          onSliderPageChange = { targetIndex ->
            currentPageIndex = targetIndex.coerceIn(0, totalPages - 1)
          },
          onZoomOut = {
            zoomScale = (zoomScale - 0.5f).coerceAtLeast(1f)
            if (zoomScale == 1f) panOffset = Offset.Zero
          },
          onZoomReset = {
            zoomScale = 1f
            panOffset = Offset.Zero
          },
          onZoomIn = {
            zoomScale = (zoomScale + 0.5f).coerceAtMost(4f)
          }
        )
      }
    }
  ) { innerPadding ->
    Box(
      modifier = Modifier
        .fillMaxSize()
        .padding(innerPadding)
        .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f))
        .onSizeChanged { viewportSize = it }
        .pointerInput(currentPageIndex) {
          detectTapGestures(
            onDoubleTap = {
              if (zoomScale > 1.05f) {
                zoomScale = 1f
                panOffset = Offset.Zero
              } else {
                zoomScale = 2.25f
              }
            }
          )
        }
        .pointerInput(currentPageIndex) {
          detectTransformGestures { _, pan, zoom, _ ->
            val nextScale = (zoomScale * zoom).coerceIn(1f, 4f)
            zoomScale = nextScale
            if (nextScale > 1f) {
              val maxOffsetX = (viewportSize.width * (nextScale - 1f)) / 2f
              val maxOffsetY = (viewportSize.height * (nextScale - 1f)) / 2f
              panOffset = Offset(
                x = (panOffset.x + pan.x).coerceIn(-maxOffsetX, maxOffsetX),
                y = (panOffset.y + pan.y).coerceIn(-maxOffsetY, maxOffsetY)
              )
            } else {
              panOffset = Offset.Zero
            }
          }
        },
      contentAlignment = Alignment.Center
    ) {
      when {
        openError != null -> {
          Column(
            modifier = Modifier
              .padding(24.dp)
              .widthIn(max = 420.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp)
          ) {
            Icon(
              Icons.Default.ErrorOutline,
              contentDescription = null,
              tint = CriticismCrimson,
              modifier = Modifier.size(48.dp)
            )
            Text(
              text = openError ?: "Unable to open PDF document.",
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurface,
              textAlign = TextAlign.Center
            )
          }
        }
        pageRenderError != null -> {
          Column(
            modifier = Modifier
              .padding(24.dp)
              .widthIn(max = 420.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(8.dp)
          ) {
            Icon(
              Icons.Default.ErrorOutline,
              contentDescription = null,
              tint = CriticismCrimson,
              modifier = Modifier.size(40.dp)
            )
            Text(
              text = pageRenderError ?: "Failed to render page.",
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurface,
              textAlign = TextAlign.Center
            )
          }
        }
        renderedBitmap != null -> {
          val imageBitmap = remember(renderedBitmap) { renderedBitmap!!.asImageBitmap() }
          Surface(
            modifier = Modifier
              .fillMaxSize()
              .padding(horizontal = 12.dp, vertical = 10.dp)
              .graphicsLayer {
                scaleX = zoomScale
                scaleY = zoomScale
                translationX = panOffset.x
                translationY = panOffset.y
              },
            shape = RoundedCornerShape(8.dp),
            shadowElevation = 6.dp,
            color = Color.White
          ) {
            Image(
              bitmap = imageBitmap,
              contentDescription = "PDF Page ${currentPageIndex + 1} of $totalPages",
              contentScale = ContentScale.Fit,
              modifier = Modifier
                .fillMaxSize()
                .testTag("pdf_rendered_page_image")
            )
          }
        }
      }

      AnimatedVisibility(
        visible = isRenderingPage,
        enter = fadeIn(),
        exit = fadeOut()
      ) {
        Surface(
          shape = RoundedCornerShape(12.dp),
          color = MaterialTheme.colorScheme.surface.copy(alpha = 0.92f),
          tonalElevation = 6.dp
        ) {
          Row(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            CircularProgressIndicator(
              modifier = Modifier.size(20.dp),
              color = ElegantGold,
              strokeWidth = 2.dp
            )
            Text(
              text = if (language == Language.ARABIC) {
                "جاري عرض الصفحة ${currentPageIndex + 1}..."
              } else {
                "Rendering page ${currentPageIndex + 1}…"
              },
              style = MaterialTheme.typography.labelMedium,
              color = MaterialTheme.colorScheme.onSurface
            )
          }
        }
      }
    }
  }

  if (showJumpToPageDialog && totalPages > 1) {
    var pageInput by remember { mutableStateOf((currentPageIndex + 1).toString()) }
    AlertDialog(
      onDismissRequest = { showJumpToPageDialog = false },
      title = {
        Text(
          text = if (language == Language.ARABIC) "الانتقال إلى صفحة" else "Jump to PDF Page",
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.Bold
        )
      },
      text = {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text(
            text = if (language == Language.ARABIC) {
              "أدخل رقم صفحة PDF بين 1 و $totalPages:"
            } else {
              "Enter a PDF page index between 1 and $totalPages:"
            },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
          OutlinedTextField(
            value = pageInput,
            onValueChange = { input -> pageInput = input.filter { it.isDigit() } },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            modifier = Modifier
              .fillMaxWidth()
              .testTag("pdf_jump_page_input")
          )
        }
      },
      confirmButton = {
        Button(
          onClick = {
            val target = pageInput.toIntOrNull()
            if (target != null && target in 1..totalPages) {
              currentPageIndex = target - 1
            }
            showJumpToPageDialog = false
          },
          colors = ButtonDefaults.buttonColors(
            containerColor = ElegantGold,
            contentColor = Color.Black
          ),
          modifier = Modifier.testTag("pdf_jump_page_confirm_btn")
        ) {
          Text(if (language == Language.ARABIC) "انتقال" else "Go")
        }
      },
      dismissButton = {
        TextButton(onClick = { showJumpToPageDialog = false }) {
          Text(if (language == Language.ARABIC) "إلغاء" else "Cancel")
        }
      }
    )
  }
}

@Composable
private fun PdfViewerTopBar(
  titleArabic: String,
  titleEnglish: String,
  volumeNumber: Int,
  volumeTitle: String,
  currentPage: Int,
  totalPages: Int,
  language: Language,
  onPageBadgeClick: () -> Unit,
  onClose: () -> Unit
) {
  Surface(
    color = MaterialTheme.colorScheme.surface,
    tonalElevation = 4.dp,
    modifier = Modifier
      .fillMaxWidth()
      .windowInsetsPadding(WindowInsets.statusBars)
  ) {
    Column(modifier = Modifier.fillMaxWidth()) {
      Row(
        modifier = Modifier
          .fillMaxWidth()
          .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
      ) {
        IconButton(
          onClick = onClose,
          modifier = Modifier
            .minimumInteractiveComponentSize()
            .testTag("pdf_viewer_close_btn")
        ) {
          Icon(
            Icons.Default.Close,
            contentDescription = stringResource(R.string.pdf_viewer_close),
            tint = MaterialTheme.colorScheme.onSurface
          )
        }

        Column(modifier = Modifier.weight(1f)) {
          Text(
            text = if (language == Language.ARABIC) titleArabic else titleArabic.ifBlank { titleEnglish },
            style = MaterialTheme.typography.titleSmall.copy(fontFamily = FontFamily.Serif),
            fontWeight = FontWeight.Bold,
            color = ElegantGold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
          )
          Text(
            text = "$titleEnglish • $volumeTitle",
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
          )
        }

        if (totalPages > 0) {
          FilledTonalButton(
            onClick = onPageBadgeClick,
            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
            shape = RoundedCornerShape(8.dp),
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("pdf_page_indicator_btn")
          ) {
            Text(
              text = "$currentPage / $totalPages",
              style = MaterialTheme.typography.labelMedium,
              fontWeight = FontWeight.Bold
            )
          }
        }
      }

      // Facsimile reading notice strip
      Row(
        modifier = Modifier
          .fillMaxWidth()
          .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f))
          .padding(horizontal = 16.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
          Icon(
            Icons.Default.PictureAsPdf,
            contentDescription = null,
            tint = VerifiedEmerald,
            modifier = Modifier.size(14.dp)
          )
          Text(
            text = if (language == Language.ARABIC) {
              "نسخة مصورة للقراءة الرقمية • المجلد $volumeNumber"
            } else {
              "Image-Based Facsimile PDF • Volume $volumeNumber"
            },
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
          )
        }
        Text(
          text = if (language == Language.ARABIC) "تكبير باللمس" else "Pinch / double-tap zoom",
          style = MaterialTheme.typography.labelSmall,
          color = ElegantGold
        )
      }
      HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.35f))
    }
  }
}

@Composable
private fun PdfViewerBottomControls(
  currentPageIndex: Int,
  totalPages: Int,
  zoomScale: Float,
  language: Language,
  onPreviousPage: () -> Unit,
  onNextPage: () -> Unit,
  onSliderPageChange: (Int) -> Unit,
  onZoomOut: () -> Unit,
  onZoomReset: () -> Unit,
  onZoomIn: () -> Unit
) {
  Surface(
    color = MaterialTheme.colorScheme.surface,
    tonalElevation = 6.dp,
    modifier = Modifier
      .fillMaxWidth()
      .windowInsetsPadding(WindowInsets.navigationBars)
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = 12.dp, vertical = 8.dp),
      verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
      if (totalPages > 1) {
        Slider(
          value = currentPageIndex.toFloat(),
          onValueChange = { onSliderPageChange(it.roundToInt()) },
          valueRange = 0f..(totalPages - 1).toFloat(),
          colors = SliderDefaults.colors(
            thumbColor = ElegantGold,
            activeTrackColor = ElegantGold
          ),
          modifier = Modifier
            .fillMaxWidth()
            .testTag("pdf_page_scrubber_slider")
        )
      }

      Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
      ) {
        // Page Navigation
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
          IconButton(
            onClick = onPreviousPage,
            enabled = currentPageIndex > 0,
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("pdf_prev_page_btn")
          ) {
            Icon(
              Icons.AutoMirrored.Filled.ArrowBack,
              contentDescription = stringResource(R.string.pdf_viewer_prev_page),
              tint = if (currentPageIndex > 0) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.35f)
            )
          }

          Text(
            text = if (language == Language.ARABIC) {
              "صفحة ${currentPageIndex + 1} من $totalPages"
            } else {
              "Page ${currentPageIndex + 1} of $totalPages"
            },
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface
          )

          IconButton(
            onClick = onNextPage,
            enabled = currentPageIndex < totalPages - 1,
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("pdf_next_page_btn")
          ) {
            Icon(
              Icons.AutoMirrored.Filled.ArrowForward,
              contentDescription = stringResource(R.string.pdf_viewer_next_page),
              tint = if (currentPageIndex < totalPages - 1) ElegantGold else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.35f)
            )
          }
        }

        // Zoom Controls
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(2.dp)
        ) {
          IconButton(
            onClick = onZoomOut,
            enabled = zoomScale > 1f,
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("pdf_zoom_out_btn")
          ) {
            Icon(
              Icons.Default.ZoomOut,
              contentDescription = stringResource(R.string.pdf_viewer_zoom_out),
              tint = if (zoomScale > 1f) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.35f)
            )
          }

          TextButton(
            onClick = onZoomReset,
            contentPadding = PaddingValues(horizontal = 6.dp, vertical = 2.dp),
            modifier = Modifier.testTag("pdf_zoom_reset_btn")
          ) {
            Icon(
              Icons.Default.ZoomOutMap,
              contentDescription = stringResource(R.string.pdf_viewer_zoom_reset),
              tint = ElegantGold,
              modifier = Modifier.size(16.dp)
            )
            Spacer(modifier = Modifier.width(3.dp))
            Text(
              text = "${(zoomScale * 100).roundToInt()}%",
              style = MaterialTheme.typography.labelSmall,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }

          IconButton(
            onClick = onZoomIn,
            enabled = zoomScale < 4f,
            modifier = Modifier
              .minimumInteractiveComponentSize()
              .testTag("pdf_zoom_in_btn")
          ) {
            Icon(
              Icons.Default.ZoomIn,
              contentDescription = stringResource(R.string.pdf_viewer_zoom_in),
              tint = if (zoomScale < 4f) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.35f)
            )
          }
        }
      }
    }
  }
}

@Composable
private fun PdfViewerLoadingScaffold(
  document: ActivePdfDocument,
  language: Language,
  onClose: () -> Unit
) {
  Scaffold(
    topBar = {
      PdfViewerTopBar(
        titleArabic = document.bookTitleArabic,
        titleEnglish = document.bookTitleEnglish,
        volumeNumber = document.volumeNumber,
        volumeTitle = document.volumeTitle,
        currentPage = 0,
        totalPages = 0,
        language = language,
        onPageBadgeClick = {},
        onClose = onClose
      )
    }
  ) { innerPadding ->
    Box(
      modifier = Modifier
        .fillMaxSize()
        .padding(innerPadding),
      contentAlignment = Alignment.Center
    ) {
      Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(16.dp),
        modifier = Modifier.padding(24.dp)
      ) {
        Box(
          modifier = Modifier
            .size(64.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(ElegantGold.copy(alpha = 0.14f))
            .border(1.dp, ElegantGold.copy(alpha = 0.4f), RoundedCornerShape(16.dp)),
          contentAlignment = Alignment.Center
        ) {
          Icon(
            Icons.Default.MenuBook,
            contentDescription = null,
            tint = ElegantGold,
            modifier = Modifier.size(32.dp)
          )
        }
        CircularProgressIndicator(color = ElegantGold)
        Text(
          text = if (language == Language.ARABIC) {
            stringResource(R.string.pdf_viewer_loading_ar)
          } else {
            stringResource(R.string.pdf_viewer_loading)
          },
          style = MaterialTheme.typography.titleSmall,
          fontWeight = FontWeight.SemiBold,
          color = MaterialTheme.colorScheme.onSurface
        )
        Text(
          text = "${document.bookTitleEnglish} • ${document.volumeTitle}",
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
          textAlign = TextAlign.Center
        )
      }
    }
  }
}

@Composable
private fun PdfViewerErrorScaffold(
  document: ActivePdfDocument,
  errorMessage: String,
  language: Language,
  onRetry: () -> Unit,
  onClose: () -> Unit
) {
  Scaffold(
    topBar = {
      PdfViewerTopBar(
        titleArabic = document.bookTitleArabic,
        titleEnglish = document.bookTitleEnglish,
        volumeNumber = document.volumeNumber,
        volumeTitle = document.volumeTitle,
        currentPage = 0,
        totalPages = 0,
        language = language,
        onPageBadgeClick = {},
        onClose = onClose
      )
    }
  ) { innerPadding ->
    Box(
      modifier = Modifier
        .fillMaxSize()
        .padding(innerPadding)
        .padding(24.dp),
      contentAlignment = Alignment.Center
    ) {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .widthIn(max = 460.dp)
          .testTag("pdf_viewer_error_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(16.dp),
        border = CardDefaults.outlinedCardBorder()
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(24.dp),
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
          Icon(
            Icons.Default.ErrorOutline,
            contentDescription = null,
            tint = CriticismCrimson,
            modifier = Modifier.size(44.dp)
          )
          Text(
            text = if (language == Language.ARABIC) "تعذر فتح ملف PDF" else "Unable to Open PDF Volume",
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
          Text(
            text = errorMessage,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center
          )
          Row(
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically
          ) {
            OutlinedButton(
              onClick = onClose,
              modifier = Modifier
                .minimumInteractiveComponentSize()
                .testTag("pdf_viewer_error_close_btn")
            ) {
              Text(if (language == Language.ARABIC) "إغلاق" else "Close")
            }
            Button(
              onClick = onRetry,
              colors = ButtonDefaults.buttonColors(
                containerColor = ElegantGold,
                contentColor = Color.Black
              ),
              modifier = Modifier
                .minimumInteractiveComponentSize()
                .testTag("pdf_viewer_retry_btn")
            ) {
              Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
              Spacer(modifier = Modifier.width(6.dp))
              Text(stringResource(R.string.pdf_viewer_retry))
            }
          }
        }
      }
    }
  }
}
