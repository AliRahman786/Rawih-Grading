import logging
import re
import shutil
import subprocess
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from backend.services.arabic_normalizer import ArabicTextNormalizer

logger = logging.getLogger("rawihgrading.ocr_service")

ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


class PageClassification:
    TEXT_LAYER = "TEXT_LAYER"
    SCANNED_IMAGE = "SCANNED_IMAGE"
    MIXED_PAGE = "MIXED_PAGE"
    MANUAL_REVIEW_REQUIRED = "MANUAL_REVIEW_REQUIRED"


@dataclass
class OcrPageResult:
    pdf_page_number: int
    extracted_text: str
    normalized_text: str
    printed_page_number: Optional[int]
    page_classification: str
    extraction_method: str  # TEXT_LAYER, OCR, MIXED_TEXT_AND_OCR, MANUAL_REVIEW_REQUIRED
    ocr_engine_name: str
    ocr_confidence: float  # 0.0 - 1.0
    needs_manual_review: bool
    failure_reason: Optional[str] = None


class ArabicOcrEngine(ABC):
    """
    Abstract interface for Arabic OCR engines (Tesseract 'ara', PaddleOCR, Cloud Vision, etc.).
    Allows swapping or chaining OCR providers without coupling the indexing pipeline to a single implementation.
    """

    @property
    @abstractmethod
    def engine_name(self) -> str:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass

    @abstractmethod
    def recognize_page(
        self,
        pdf_bytes: bytes,
        pdf_page_number: int,
        rendered_image_bytes: Optional[bytes] = None
    ) -> Tuple[str, float, Optional[str]]:
        pass


class TesseractArabicOcrEngine(ArabicOcrEngine):
    """
    Arabic OCR engine backed by Tesseract (`tesseract` CLI) with Arabic language pack (`ara`).
    Supports page rasterization via PyMuPDF (`fitz`), Poppler (`pdftoppm`), or Ghostscript (`gs`).
    """

    _lang_cache: dict[str, bool] = {}

    def __init__(self, lang: str = "ara", dpi: int = 300):
        self.lang = lang
        self.dpi = dpi

    @property
    def engine_name(self) -> str:
        return f"tesseract:{self.lang}"

    def is_available(self) -> bool:
        if shutil.which("tesseract") is None:
            return False
        if self.lang in self._lang_cache:
            return self._lang_cache[self.lang]
        try:
            proc = subprocess.run(
                ["tesseract", "--list-langs"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            langs = {line.strip() for line in (proc.stdout or "").splitlines() if line.strip()}
            available = self.lang in langs
            self._lang_cache[self.lang] = available
            return available
        except Exception:
            return False

    def _render_pdf_page_to_png(self, pdf_bytes: bytes, pdf_page_number: int) -> Optional[bytes]:
        if pdf_page_number < 1 or not pdf_bytes:
            return None

        # Direct image stream support (PNG or JPEG)
        if pdf_page_number == 1 and (pdf_bytes.startswith(b"\x89PNG\r\n\x1a\n") or pdf_bytes.startswith(b"\xff\xd8\xff")):
            return pdf_bytes

        # 1. Try PyMuPDF (fitz) if installed
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            if 1 <= pdf_page_number <= len(doc):
                page = doc[pdf_page_number - 1]
                pix = page.get_pixmap(dpi=self.dpi)
                png_bytes = pix.tobytes("png")
                doc.close()
                if png_bytes:
                    return png_bytes
            else:
                doc.close()
        except Exception as exc:
            logger.debug(f"PyMuPDF page rendering unavailable for page {pdf_page_number}: {exc}")

        # 2. Try Poppler pdftoppm if installed
        if shutil.which("pdftoppm") is not None:
            try:
                import os
                with tempfile.TemporaryDirectory() as tmpdir:
                    pdf_path = os.path.join(tmpdir, "input.pdf")
                    out_prefix = os.path.join(tmpdir, "page")
                    with open(pdf_path, "wb") as f_pdf:
                        f_pdf.write(pdf_bytes)
                    proc = subprocess.run(
                        [
                            "pdftoppm",
                            "-png",
                            "-r",
                            str(self.dpi),
                            "-f",
                            str(pdf_page_number),
                            "-l",
                            str(pdf_page_number),
                            "-singlefile",
                            pdf_path,
                            out_prefix,
                        ],
                        capture_output=True,
                        timeout=30,
                        check=False,
                    )
                    png_path = f"{out_prefix}.png"
                    if proc.returncode == 0 and os.path.exists(png_path):
                        with open(png_path, "rb") as f_png:
                            data = f_png.read()
                        if data:
                            return data
            except Exception as exc:
                logger.debug(f"pdftoppm page rendering failed for page {pdf_page_number}: {exc}")

        # 3. Try Ghostscript (gs) if installed
        if shutil.which("gs") is not None:
            try:
                import os
                with tempfile.TemporaryDirectory() as tmpdir:
                    pdf_path = os.path.join(tmpdir, "input.pdf")
                    png_path = os.path.join(tmpdir, "page.png")
                    with open(pdf_path, "wb") as f_pdf:
                        f_pdf.write(pdf_bytes)
                    proc = subprocess.run(
                        [
                            "gs",
                            "-q",
                            "-dNOPAUSE",
                            "-dBATCH",
                            "-sDEVICE=png16m",
                            f"-r{self.dpi}",
                            f"-dFirstPage={pdf_page_number}",
                            f"-dLastPage={pdf_page_number}",
                            f"-sOutputFile={png_path}",
                            pdf_path,
                        ],
                        capture_output=True,
                        timeout=30,
                        check=False,
                    )
                    if proc.returncode == 0 and os.path.exists(png_path):
                        with open(png_path, "rb") as f_png:
                            data = f_png.read()
                        if data:
                            return data
            except Exception as exc:
                logger.debug(f"Ghostscript page rendering failed for page {pdf_page_number}: {exc}")

        return None

    def recognize_page(
        self,
        pdf_bytes: bytes,
        pdf_page_number: int,
        rendered_image_bytes: Optional[bytes] = None
    ) -> Tuple[str, float, Optional[str]]:
        if not self.is_available():
            return "", 0.0, f"Tesseract OCR with language '{self.lang}' is not installed in this environment."

        img_bytes = rendered_image_bytes or self._render_pdf_page_to_png(pdf_bytes, pdf_page_number)
        if not img_bytes:
            return "", 0.0, f"Could not render PDF page {pdf_page_number} to an image for Tesseract OCR."

        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp_img:
                tmp_img.write(img_bytes)
                tmp_img.flush()
                proc = subprocess.run(
                    ["tesseract", tmp_img.name, "stdout", "-l", self.lang, "--psm", "6"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or "Tesseract execution failed").strip()
                    return "", 0.0, err
                # Strip bidi formatting control markers while preserving all Arabic letters and diacritics
                raw_out = (proc.stdout or "").replace("\u200f", "").replace("\u200e", "").replace("\u202a", "").replace("\u202b", "").replace("\u202c", "")
                text = raw_out.strip()
                if not text:
                    return "", 0.0, "Tesseract returned empty text output."
                arabic_chars = len(ARABIC_CHAR_RE.findall(text))
                non_ws = len(re.sub(r"\s+", "", text))
                ratio = (arabic_chars / non_ws) if non_ws > 0 else 0.0
                confidence = round(min(0.95, max(0.45, ratio)), 2) if arabic_chars >= 5 else 0.25
                return text, confidence, None
        except Exception as exc:
            return "", 0.0, f"Tesseract OCR error on page {pdf_page_number}: {exc}"



class PaddleArabicOcrEngine(ArabicOcrEngine):
    """
    Optional Arabic OCR engine backed by PaddleOCR (`lang='ar'`).
    """

    def __init__(self):
        self._ocr_instance = None

    @property
    def engine_name(self) -> str:
        return "paddleocr:ar"

    def is_available(self) -> bool:
        try:
            import paddleocr  # noqa: F401
            return True
        except ImportError:
            return False

    def recognize_page(
        self,
        pdf_bytes: bytes,
        pdf_page_number: int,
        rendered_image_bytes: Optional[bytes] = None
    ) -> Tuple[str, float, Optional[str]]:
        if not self.is_available():
            return "", 0.0, "PaddleOCR is not installed."
        try:
            from paddleocr import PaddleOCR
            if self._ocr_instance is None:
                self._ocr_instance = PaddleOCR(use_angle_cls=True, lang="ar", show_log=False)

            img_bytes = rendered_image_bytes
            if not img_bytes:
                tess = TesseractArabicOcrEngine()
                img_bytes = tess._render_pdf_page_to_png(pdf_bytes, pdf_page_number)
            if not img_bytes:
                return "", 0.0, f"Unable to render page {pdf_page_number} for PaddleOCR."

            with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp_img:
                tmp_img.write(img_bytes)
                tmp_img.flush()
                result = self._ocr_instance.ocr(tmp_img.name, cls=True)
                lines: List[str] = []
                scores: List[float] = []
                for block in (result or []):
                    for line in (block or []):
                        if len(line) >= 2 and isinstance(line[1], (list, tuple)) and len(line[1]) >= 2:
                            lines.append(str(line[1][0]))
                            scores.append(float(line[1][1]))
                joined = "\n".join(lines).strip()
                avg_conf = round(sum(scores) / len(scores), 2) if scores else 0.0
                if not joined:
                    return "", 0.0, "PaddleOCR detected no Arabic text."
                return joined, avg_conf, None
        except Exception as exc:
            return "", 0.0, f"PaddleOCR error on page {pdf_page_number}: {exc}"


class CallableArabicOcrEngine(ArabicOcrEngine):
    """
    Adapter allowing custom or test-injected OCR callables `(pdf_bytes, pdf_page_number) -> (text, confidence)`.
    """

    def __init__(
        self,
        fn: Callable[[bytes, int], Tuple[str, float]],
        name: str = "custom_arabic_ocr"
    ):
        self._fn = fn
        self._name = name

    @property
    def engine_name(self) -> str:
        return self._name

    def is_available(self) -> bool:
        return self._fn is not None

    def recognize_page(
        self,
        pdf_bytes: bytes,
        pdf_page_number: int,
        rendered_image_bytes: Optional[bytes] = None
    ) -> Tuple[str, float, Optional[str]]:
        try:
            text, conf = self._fn(pdf_bytes, pdf_page_number)
            text = (text or "").strip()
            if not text:
                return "", 0.0, "Custom OCR engine returned empty text."
            return text, float(conf), None
        except Exception as exc:
            return "", 0.0, f"Custom OCR engine failed: {exc}"


class ArabicOcrService:
    """
    Coordinates page classification and Arabic OCR extraction across text-based PDFs,
    image-only scanned PDFs, mixed PDFs, and unreadable pages requiring manual review.
    """

    _custom_engine: Optional[ArabicOcrEngine] = None

    @classmethod
    def set_custom_engine(cls, engine: Optional[ArabicOcrEngine]) -> None:
        cls._custom_engine = engine

    @classmethod
    def get_active_engines(cls) -> List[ArabicOcrEngine]:
        engines: List[ArabicOcrEngine] = []
        if cls._custom_engine is not None:
            engines.append(cls._custom_engine)
        engines.append(TesseractArabicOcrEngine())
        engines.append(PaddleArabicOcrEngine())
        return [e for e in engines if e.is_available()]

    @classmethod
    def has_available_ocr_engine(cls) -> bool:
        return len(cls.get_active_engines()) > 0

    @classmethod
    def classify_page(
        cls,
        direct_text: str,
        has_embedded_image_or_graphics: bool,
        min_chars_for_direct_text: int = 20
    ) -> str:
        clean = (direct_text or "").strip()
        non_ws_len = len(re.sub(r"\s+", "", clean))
        arabic_len = len(ARABIC_CHAR_RE.findall(clean))

        if non_ws_len >= min_chars_for_direct_text and arabic_len >= 10:
            if has_embedded_image_or_graphics and non_ws_len < 60:
                return PageClassification.MIXED_PAGE
            return PageClassification.TEXT_LAYER

        if non_ws_len > 0 and has_embedded_image_or_graphics:
            return PageClassification.MIXED_PAGE

        if has_embedded_image_or_graphics or non_ws_len == 0:
            return PageClassification.SCANNED_IMAGE

        return PageClassification.MANUAL_REVIEW_REQUIRED

    @classmethod
    def extract_page_with_ocr_fallback(
        cls,
        pdf_bytes: bytes,
        pdf_page_number: int,
        direct_text: str,
        has_embedded_image_or_graphics: bool = True,
        printed_page_detector: Optional[Callable[[str], Optional[int]]] = None,
        enable_ocr: bool = True
    ) -> OcrPageResult:
        classification = cls.classify_page(direct_text, has_embedded_image_or_graphics)
        clean_direct = (direct_text or "").strip()

        if classification == PageClassification.TEXT_LAYER:
            norm = ArabicTextNormalizer.normalize_arabic(clean_direct)
            printed_pg = printed_page_detector(clean_direct) if printed_page_detector else None
            return OcrPageResult(
                pdf_page_number=pdf_page_number,
                extracted_text=clean_direct,
                normalized_text=norm,
                printed_page_number=printed_pg,
                page_classification=PageClassification.TEXT_LAYER,
                extraction_method="TEXT_LAYER",
                ocr_engine_name="native_pdf_text",
                ocr_confidence=1.0,
                needs_manual_review=False,
                failure_reason=None,
            )

        if enable_ocr and classification in (PageClassification.SCANNED_IMAGE, PageClassification.MIXED_PAGE):
            engines = cls.get_active_engines()
            last_error: Optional[str] = None
            for engine in engines:
                ocr_text, confidence, err = engine.recognize_page(pdf_bytes, pdf_page_number)
                if err:
                    last_error = err
                ocr_clean = (ocr_text or "").strip()
                arabic_count = len(ARABIC_CHAR_RE.findall(ocr_clean))
                if ocr_clean and arabic_count >= 5 and confidence >= 0.40:
                    if classification == PageClassification.MIXED_PAGE and clean_direct:
                        combined_text = f"{clean_direct}\n{ocr_clean}".strip()
                        method = "MIXED_TEXT_AND_OCR"
                    else:
                        combined_text = ocr_clean
                        method = "OCR"
                    norm = ArabicTextNormalizer.normalize_arabic(combined_text)
                    printed_pg = printed_page_detector(combined_text) if printed_page_detector else None
                    needs_review = confidence < 0.65
                    return OcrPageResult(
                        pdf_page_number=pdf_page_number,
                        extracted_text=combined_text,
                        normalized_text=norm,
                        printed_page_number=printed_pg,
                        page_classification=classification,
                        extraction_method=method,
                        ocr_engine_name=engine.engine_name,
                        ocr_confidence=round(confidence, 2),
                        needs_manual_review=needs_review,
                        failure_reason=None if not needs_review else "Low OCR confidence; queued for scholar review.",
                    )

            reason = last_error or "No Arabic OCR engine available or page scan is unreadable."
        else:
            reason = "Scanned/image page requires OCR, or text layer is unreadable."

        fallback_text = clean_direct
        norm_fallback = ArabicTextNormalizer.normalize_arabic(fallback_text) if fallback_text else ""
        printed_pg = printed_page_detector(fallback_text) if (fallback_text and printed_page_detector) else None
        return OcrPageResult(
            pdf_page_number=pdf_page_number,
            extracted_text=fallback_text,
            normalized_text=norm_fallback,
            printed_page_number=printed_pg,
            page_classification=PageClassification.MANUAL_REVIEW_REQUIRED,
            extraction_method="MANUAL_REVIEW_REQUIRED",
            ocr_engine_name="none",
            ocr_confidence=0.0,
            needs_manual_review=True,
            failure_reason=reason,
        )
