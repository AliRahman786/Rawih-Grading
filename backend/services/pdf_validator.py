import hashlib
import logging
import re
from typing import List, Optional, Tuple
from backend.schemas.pdf_upload import PageValidationResult, PdfValidationReport

logger = logging.getLogger("rawihgrading.pdf_validator")

# Unicode block definitions for Arabic script
# Standard Arabic: \u0600-\u06FF, Arabic Supplement: \u0750-\u077F,
# Arabic Extended-A: \u08A0-\u08FF, Arabic Presentation Forms-A: \uFB50-\uFDFF,
# Arabic Presentation Forms-B: \uFE70-\uFEFF
ARABIC_REGEX = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]"
)

# Common printed page header/footer pattern in classical Islamic editions
# e.g. "الجزء الأول - ص: ١٢٣" or "صفحة 45" or standalone number at top/bottom line
PRINTED_PAGE_REGEX = re.compile(
    r"(?:ص(?:فحة)?\s*[:\.]?\s*([0-9\u0660-\u0669]+))|(?:^\s*([0-9\u0660-\u0669]+)\s*$)",
    re.MULTILINE
)

# Arabic Indic digits mapping to ASCII digits
ARABIC_INDIC_DIGITS = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9'
}

# Maximum allowed PDF size (100 MB)
MAX_PDF_SIZE_BYTES = 100 * 1024 * 1024

# Minimal file size (100 bytes)
MIN_PDF_SIZE_BYTES = 100


def parse_arabic_indic_number(num_str: str) -> Optional[int]:
    """
    Converts a number string that may contain Eastern Arabic numerals (٠-٩) or Western digits to an integer.
    """
    converted = ""
    for char in num_str:
        if char in ARABIC_INDIC_DIGITS:
            converted += ARABIC_INDIC_DIGITS[char]
        elif char.isdigit():
            converted += char
    return int(converted) if converted else None


def detect_printed_page_number(page_text: str) -> Optional[int]:
    """
    Attempts to identify the printed page number from header/footer lines.
    Returns None if not detected or ambiguous.
    """
    if not page_text:
        return None

    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    if not lines:
        return None

    # Check first 3 lines (header) and last 3 lines (footer)
    candidate_lines = lines[:3] + lines[-3:]
    for line in candidate_lines:
        match = PRINTED_PAGE_REGEX.search(line)
        if match:
            raw_num = match.group(1) or match.group(2)
            if raw_num:
                parsed = parse_arabic_indic_number(raw_num)
                if parsed and 1 <= parsed <= 5000:
                    return parsed
    return None


class PdfValidationService:
    """
    Validation and quality assessment engine for Arabic classical Islamic texts.
    Enforces strict checks:
    - PDF format and size validation.
    - Page-by-page text extraction.
    - Detection of image-only pages vs text layer.
    - Detection of encoding artifacts / mojibake.
    - Calculation of Arabic character density and quality scores.
    - Preservation of physical PDF page numbers and printed page detection.
    """

    @classmethod
    def validate_and_extract(
        cls,
        pdf_bytes: bytes,
        filename: str = "uploaded_book.pdf"
    ) -> Tuple[PdfValidationReport, List[Tuple[int, Optional[int], str, int, bool]]]:
        """
        Validates the PDF bytes and extracts text page by page.
        Returns:
            Tuple of:
            1. PdfValidationReport (detailed report with ACCEPTED/PARTIALLY_ACCEPTED/REJECTED)
            2. List of extracted page tuples: (pdf_page_num, printed_page_num, text, char_count, is_valid)
        """
        rejection_reasons: List[str] = []
        warning_messages: List[str] = []
        sha256_hash = hashlib.sha256(pdf_bytes).hexdigest()
        file_size = len(pdf_bytes)

        # 1. Check PDF magic bytes (%PDF-)
        if not pdf_bytes.startswith(b"%PDF-"):
            rejection_reasons.append("Invalid file header: Not a valid PDF document (missing %PDF- header).")
            return cls._build_rejected_report(
                sha256_hash, file_size, rejection_reasons, warning_messages
            ), []

        # 2. Check file size
        if file_size < MIN_PDF_SIZE_BYTES:
            rejection_reasons.append(f"File is too small ({file_size} bytes). Minimum size is {MIN_PDF_SIZE_BYTES} bytes.")
            return cls._build_rejected_report(
                sha256_hash, file_size, rejection_reasons, warning_messages
            ), []

        if file_size > MAX_PDF_SIZE_BYTES:
            rejection_reasons.append(
                f"File size exceeds maximum limit of {MAX_PDF_SIZE_BYTES // (1024 * 1024)}MB."
            )
            return cls._build_rejected_report(
                sha256_hash, file_size, rejection_reasons, warning_messages
            ), []

        # 3. Read pages using PyMuPDF (fitz) or fallback standard extractor
        raw_pages_text: List[str] = []
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            if doc.is_encrypted:
                try:
                    # Attempt empty password decrypt
                    doc.authenticate("")
                except Exception:
                    pass
            if doc.is_encrypted:
                rejection_reasons.append("PDF is password protected and cannot be indexed.")
                return cls._build_rejected_report(
                    sha256_hash, file_size, rejection_reasons, warning_messages
                ), []

            for page_index in range(len(doc)):
                page = doc.load_page(page_index)
                text = page.get_text("text") or ""
                raw_pages_text.append(text)
            doc.close()

            if any(not ARABIC_REGEX.search(t) for t in raw_pages_text):
                native_pages, native_err = cls._native_pdf_text_extract(pdf_bytes)
                if not native_err and len(native_pages) == len(raw_pages_text):
                    for idx_p, nt in enumerate(native_pages):
                        if len(ARABIC_REGEX.findall(nt)) > len(ARABIC_REGEX.findall(raw_pages_text[idx_p])):
                            raw_pages_text[idx_p] = nt

        except ImportError:
            # Fallback text extractor if fitz is not installed in the execution container
            logger.warning("PyMuPDF (fitz) not available in container. Using native PDF text-layer parser fallback.")
            raw_pages_text, parser_err = cls._native_pdf_text_extract(pdf_bytes)
            if parser_err:
                rejection_reasons.append(parser_err)
                return cls._build_rejected_report(
                    sha256_hash, file_size, rejection_reasons, warning_messages
                ), []
        except Exception as e:
            logger.error(f"Failed to open or parse PDF: {str(e)}")
            rejection_reasons.append(f"PDF structure is corrupt or unreadable: {str(e)}")
            return cls._build_rejected_report(
                sha256_hash, file_size, rejection_reasons, warning_messages
            ), []

        total_pages = len(raw_pages_text)
        if total_pages == 0:
            rejection_reasons.append("PDF contains zero pages.")
            return cls._build_rejected_report(
                sha256_hash, file_size, rejection_reasons, warning_messages
            ), []

        # 4. Analyze each page
        page_details: List[PageValidationResult] = []
        extracted_pages_data: List[Tuple[int, Optional[int], str, int, bool]] = []

        total_chars = 0
        total_arabic_chars = 0
        pages_with_usable_text = 0
        pages_empty = 0
        pages_with_encoding_issues = 0

        for idx, text in enumerate(raw_pages_text):
            pdf_page_num = idx + 1
            cleaned_text = text.strip()
            char_count = len(cleaned_text)
            arabic_matches = ARABIC_REGEX.findall(cleaned_text)
            arabic_char_count = len(arabic_matches)

            is_empty = (char_count == 0)
            arabic_ratio = (arabic_char_count / char_count) if char_count > 0 else 0.0

            # Detect suspicious encoding
            has_replacement_char = '\ufffd' in cleaned_text
            has_null_bytes = '\x00' in cleaned_text
            # High proportion of unprintable/control characters
            non_printable_count = sum(1 for c in cleaned_text if ord(c) < 32 and c not in '\n\r\t')
            has_mojibake = (char_count > 10 and non_printable_count / char_count > 0.05)
            has_suspicious_encoding = has_replacement_char or has_null_bytes or has_mojibake

            issues: List[str] = []
            if is_empty:
                issues.append("Page is completely empty (possible scanned image or blank page).")
                pages_empty += 1
            elif char_count < 30:
                issues.append("Page contains very little text (< 30 characters).")

            if has_suspicious_encoding:
                issues.append("Suspicious encoding / unreadable characters detected.")
                pages_with_encoding_issues += 1

            if char_count > 0 and arabic_ratio < 0.30:
                issues.append(f"Low Arabic density: only {arabic_ratio * 100:.1f}% characters are Arabic script.")

            # Calculate page quality score (0.0 to 1.0)
            if is_empty:
                quality_score = 0.0
            else:
                base_score = min(char_count / 200.0, 1.0) * 0.4
                arabic_weight = arabic_ratio * 0.4
                encoding_penalty = 0.2 if has_suspicious_encoding else 0.0
                quality_score = max(0.0, min(1.0, base_score + arabic_weight + 0.2 - encoding_penalty))

            # Printed page detection
            detected_printed_page = detect_printed_page_number(cleaned_text)

            is_usable = (not is_empty) and (arabic_char_count >= 15 or arabic_ratio >= 0.25)
            if is_usable:
                pages_with_usable_text += 1

            sample_text = cleaned_text[:120].replace("\n", " ") if cleaned_text else "[EMPTY PAGE]"

            page_result = PageValidationResult(
                pdf_page_number=pdf_page_num,
                printed_page_number=detected_printed_page,
                character_count=char_count,
                arabic_character_count=arabic_char_count,
                arabic_ratio=round(arabic_ratio, 3),
                is_empty=is_empty,
                has_suspicious_encoding=has_suspicious_encoding,
                quality_score=round(quality_score, 3),
                sample_text=sample_text,
                issues=issues
            )
            page_details.append(page_result)

            extracted_pages_data.append((
                pdf_page_num,
                detected_printed_page,
                cleaned_text,
                char_count,
                is_usable
            ))

            total_chars += char_count
            total_arabic_chars += arabic_char_count

        overall_arabic_ratio = (total_arabic_chars / total_chars) if total_chars > 0 else 0.0
        usable_page_ratio = (pages_with_usable_text / total_pages) if total_pages > 0 else 0.0
        avg_quality_score = sum(p.quality_score for p in page_details) / total_pages if total_pages > 0 else 0.0

        # 5. Determine status: ACCEPTED, PARTIALLY_ACCEPTED, REJECTED
        if total_chars == 0:
            status = "REJECTED"
            rejection_reasons.append(
                "Image-only or empty PDF: No extractable text was found on any page. RawihGrading requires text-based Arabic PDFs."
            )
        elif overall_arabic_ratio < 0.20 and total_arabic_chars < 50:
            status = "REJECTED"
            rejection_reasons.append(
                f"Insufficient Arabic content: Only {overall_arabic_ratio * 100:.1f}% of characters belong to Arabic script. Only text-based Arabic Islamic books are accepted."
            )
        elif pages_with_usable_text == 0:
            status = "REJECTED"
            rejection_reasons.append(
                "No usable Arabic text pages found: Extracted pages lacked sufficient Arabic content."
            )
        elif usable_page_ratio >= 0.85 and avg_quality_score >= 0.60:
            status = "ACCEPTED"
            if pages_empty > 0:
                warning_messages.append(f"{pages_empty} page(s) were empty or contained only blank whitespace.")
            if pages_with_encoding_issues > 0:
                warning_messages.append(f"{pages_with_encoding_issues} page(s) contain potential encoding artifacts.")
        elif usable_page_ratio >= 0.40:
            status = "PARTIALLY_ACCEPTED"
            warning_messages.append(
                f"Partially accepted: {pages_with_usable_text} of {total_pages} pages ({usable_page_ratio * 100:.1f}%) contain usable Arabic text. "
                f"{pages_empty} pages are empty and {pages_with_encoding_issues} pages exhibit encoding flaws."
            )
        else:
            status = "REJECTED"
            rejection_reasons.append(
                f"Low extraction quality: Less than 40% of pages ({usable_page_ratio * 100:.1f}%) contain usable Arabic text."
            )

        report = PdfValidationReport(
            status=status,
            total_pages=total_pages,
            pages_with_usable_text=pages_with_usable_text,
            pages_empty=pages_empty,
            pages_with_encoding_issues=pages_with_encoding_issues,
            overall_quality_score=round(avg_quality_score, 3),
            overall_arabic_ratio=round(overall_arabic_ratio, 3),
            total_characters_extracted=total_chars,
            total_arabic_characters=total_arabic_chars,
            file_size_bytes=file_size,
            sha256_hash=sha256_hash,
            rejection_reasons=rejection_reasons,
            warning_messages=warning_messages,
            page_details=page_details
        )

        return report, extracted_pages_data

    @classmethod
    def _build_rejected_report(
        cls,
        sha256_hash: str,
        file_size: int,
        rejection_reasons: List[str],
        warning_messages: List[str]
    ) -> PdfValidationReport:
        return PdfValidationReport(
            status="REJECTED",
            total_pages=0,
            pages_with_usable_text=0,
            pages_empty=0,
            pages_with_encoding_issues=0,
            overall_quality_score=0.0,
            overall_arabic_ratio=0.0,
            total_characters_extracted=0,
            total_arabic_characters=0,
            file_size_bytes=file_size,
            sha256_hash=sha256_hash,
            rejection_reasons=rejection_reasons,
            warning_messages=warning_messages,
            page_details=[]
        )

    @classmethod
    def _extract_bt_text_from_stream(cls, raw_stream: bytes) -> Tuple[str, bool]:
        """
        Decompresses a PDF content stream (if Flate-encoded) and extracts text from BT ... ET blocks.
        Returns (extracted_text, had_bt_block).
        """
        import zlib
        try:
            decompressed = zlib.decompress(raw_stream)
        except Exception:
            decompressed = raw_stream

        page_text_pieces: List[str] = []
        bt_blocks = re.findall(rb"BT\s*(.*?)\s*ET", decompressed, re.DOTALL)
        for block in bt_blocks:
            tj_matches = re.findall(rb"\((.*?)\)\s*Tj", block, re.DOTALL)
            for tj in tj_matches:
                try:
                    unescaped = tj.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
                    page_text_pieces.append(unescaped.decode("utf-8", errors="ignore"))
                except Exception:
                    pass
            tj_array_matches = re.findall(rb"\[(.*?)\]\s*TJ", block, re.DOTALL)
            for array_content in tj_array_matches:
                inner_matches = re.findall(rb"\((.*?)\)", array_content, re.DOTALL)
                for inner in inner_matches:
                    try:
                        unescaped = inner.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
                        page_text_pieces.append(unescaped.decode("utf-8", errors="ignore"))
                    except Exception:
                        pass
        return ("\n".join(page_text_pieces) if page_text_pieces else ""), (b"BT" in decompressed)

    @classmethod
    def _native_pdf_text_extract(cls, pdf_bytes: bytes) -> Tuple[List[str], Optional[str]]:
        """
        Lightweight native PDF text stream parser used when PyMuPDF is not installed in the container.
        Preserves exact page count and per-page text boundaries across text-based, image-only scanned,
        and mixed (text + scanned) multi-page PDFs.
        """
        individual_obj_regex = re.compile(rb"(\d+)\s+0\s+obj\b(.*?)endobj", re.DOTALL)
        all_objs = individual_obj_regex.findall(pdf_bytes)

        page_objs: List[Tuple[int, bytes]] = []
        obj_streams = {}
        stream_body_regex = re.compile(rb"stream\r?\n(.*?)(?:\r?\nendstream)", re.DOTALL)

        for obj_id_bytes, obj_body in all_objs:
            obj_id = int(obj_id_bytes)
            if re.search(rb"/Type\s*/Page\b", obj_body):
                page_objs.append((obj_id, obj_body))
            stream_match = stream_body_regex.search(obj_body)
            if stream_match:
                obj_streams[obj_id] = stream_match.group(1)

        if not page_objs:
            page_matches = list(re.finditer(rb"/Type\s*/Page\b", pdf_bytes))
            if not page_matches and b"/Pages" not in pdf_bytes:
                return [], "Not a recognized PDF structure or damaged document."

        # If every /Type /Page object declares /Contents <id> 0 R, resolve each page's content stream in order
        if page_objs:
            per_page_texts: List[str] = []
            resolved_all = True
            for _, page_dict_bytes in page_objs:
                contents_match = re.search(rb"/Contents\s+(\d+)\s+0\s+R", page_dict_bytes)
                if contents_match:
                    content_obj_id = int(contents_match.group(1))
                    if content_obj_id in obj_streams:
                        txt, _ = cls._extract_bt_text_from_stream(obj_streams[content_obj_id])
                        per_page_texts.append(txt)
                    else:
                        per_page_texts.append("")
                else:
                    resolved_all = False
                    break
            if resolved_all and per_page_texts:
                return per_page_texts, None

        # Fallback: scan all streams in document order
        stream_regex = re.compile(rb"stream[\r\n]*(.*?)(?:[\r\n]*endstream)", re.DOTALL)
        streams = stream_regex.findall(pdf_bytes)

        pages: List[str] = []
        for s in streams:
            txt, had_bt = cls._extract_bt_text_from_stream(s)
            if txt:
                pages.append(txt)
            elif had_bt:
                pages.append("")
            elif len(streams) == 1 or not pages:
                pages.append("")

        expected_page_count = len( list(re.finditer(rb"/Type\s*/Page\b", pdf_bytes)) )
        if expected_page_count > len(pages):
            while len(pages) < expected_page_count:
                pages.append("")

        if not pages:
            pages = [""]

        return pages, None


    @staticmethod
    def compute_sha256(file_bytes: bytes) -> str:
        return hashlib.sha256(file_bytes).hexdigest()

    @classmethod
    def count_pdf_pages_without_ocr(cls, pdf_bytes: bytes) -> int:
        """
        Validates that pdf_bytes has a valid %PDF- magic header and counts physical PDF pages
        without performing any OCR, text extraction, or search indexing.
        Used exclusively for Customer Library PDF uploads.
        """
        if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file: missing %PDF- header.")

        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            count = len(doc)
            doc.close()
            if count > 0:
                return count
        except Exception:
            pass

        page_matches = re.findall(rb"/Type\s*/Page\b", pdf_bytes)
        if page_matches:
            return len(page_matches)

        count_match = re.search(rb"/Count\s+(\d+)", pdf_bytes)
        if count_match:
            try:
                parsed = int(count_match.group(1))
                if parsed > 0:
                    return parsed
            except ValueError:
                pass

        return 1

    @classmethod
    def validate_and_extract_detailed(
        cls,
        file_bytes: bytes,
        filename: str = "uploaded_book.pdf",
        enable_ocr: bool = True,
        retain_unreadable_pages_for_review: bool = False,
    ) -> Tuple[PdfValidationReport, List[Tuple[int, Optional[int], str, str, float, bool]]]:
        """
        Extended validation & extraction supporting pluggable Arabic OCR (`ArabicOcrService`)
        for scanned image-only PDFs and mixed text+image PDFs, as well as manual-review retention
        so unreadable scanned pages are never silently dropped or fabricated.
        Returns:
            `(PdfValidationReport, List[(pdf_page_num, printed_page_num, clean_text, extraction_method, ocr_confidence, needs_manual_review)])`
        """
        from backend.services.ocr_service import ArabicOcrService

        base_report, raw_pages_tuples = cls.validate_and_extract(file_bytes, filename=filename)
        if not file_bytes.startswith(b"%PDF-") or len(file_bytes) < MIN_PDF_SIZE_BYTES or len(file_bytes) > MAX_PDF_SIZE_BYTES:
            return base_report, []
        if base_report.total_pages == 0:
            return base_report, []

        ocr_engine_ready = enable_ocr and ArabicOcrService.has_available_ocr_engine()
        detailed_pages: List[Tuple[int, Optional[int], str, str, float, bool]] = []
        updated_details: List[PageValidationResult] = []

        usable_count = 0
        empty_count = 0
        ocr_count = 0
        manual_review_count = 0
        total_chars = 0
        total_arabic_chars = 0

        for idx, (pdf_pg, printed_pg, cleaned_text, char_count, is_usable) in enumerate(raw_pages_tuples):
            orig_detail = base_report.page_details[idx]
            extr_method = "TEXT_LAYER"
            ocr_conf = 1.0
            needs_review = False

            if not is_usable and ocr_engine_ready:
                ocr_res = ArabicOcrService.extract_page_with_ocr_fallback(
                    pdf_bytes=file_bytes,
                    pdf_page_number=pdf_pg,
                    direct_text=cleaned_text,
                    has_embedded_image_or_graphics=True,
                    printed_page_detector=detect_printed_page_number,
                    enable_ocr=True,
                )
                if ocr_res.extraction_method in ("OCR", "MIXED_TEXT_AND_OCR") and ocr_res.extracted_text:
                    cleaned_text = ocr_res.extracted_text
                    printed_pg = ocr_res.printed_page_number or printed_pg
                    char_count = len(cleaned_text)
                    ar_matches = ARABIC_REGEX.findall(cleaned_text)
                    ar_cnt = len(ar_matches)
                    ar_ratio = (ar_cnt / char_count) if char_count > 0 else 0.0
                    is_usable = ar_cnt >= 15 or ar_ratio >= 0.25
                    extr_method = ocr_res.extraction_method
                    ocr_conf = ocr_res.ocr_confidence
                    needs_review = ocr_res.needs_manual_review
                    if is_usable:
                        ocr_count += 1
                    orig_detail.character_count = char_count
                    orig_detail.arabic_character_count = ar_cnt
                    orig_detail.arabic_char_count = ar_cnt
                    orig_detail.arabic_ratio = round(ar_ratio, 3)
                    orig_detail.is_empty = False
                    orig_detail.is_usable = is_usable
                    orig_detail.quality_score = round(ocr_conf, 3)
                    orig_detail.printed_page_number = printed_pg
                    orig_detail.extraction_method = extr_method
                    orig_detail.ocr_confidence = ocr_conf
                    orig_detail.needs_manual_review = needs_review

            ar_cnt_final = len(ARABIC_REGEX.findall(cleaned_text))
            total_chars += len(cleaned_text)
            total_arabic_chars += ar_cnt_final

            if is_usable:
                usable_count += 1
                if needs_review:
                    manual_review_count += 1
                detailed_pages.append((pdf_pg, printed_pg, cleaned_text, extr_method, ocr_conf, needs_review))
            else:
                empty_count += 1
                manual_review_count += 1
                orig_detail.extraction_method = "MANUAL_REVIEW_REQUIRED"
                orig_detail.ocr_confidence = 0.0
                orig_detail.needs_manual_review = True
                orig_detail.is_usable = False
                placeholder = cleaned_text if cleaned_text else f"[صفحة مصورة تحتاج إلى مراجعة يدوية — صفحة PDF رقم {pdf_pg}]"
                detailed_pages.append((pdf_pg, printed_pg, placeholder, "MANUAL_REVIEW_REQUIRED", 0.0, True))

            updated_details.append(orig_detail)

        total_pages = base_report.total_pages
        overall_ar_ratio = (total_arabic_chars / total_chars) if total_chars > 0 else 0.0
        usable_ratio = usable_count / total_pages if total_pages > 0 else 0.0
        avg_q = sum(p.quality_score for p in updated_details) / total_pages if total_pages > 0 else 0.0

        rejection_reasons: List[str] = []
        warnings: List[str] = list(base_report.warning_messages)

        if usable_count == 0:
            if retain_unreadable_pages_for_review and total_pages > 0:
                status = "NEEDS_MANUAL_REVIEW"
                warnings.append("All pages require manual review or external Arabic OCR processing.")
            else:
                status = "REJECTED"
                rejection_reasons = list(base_report.rejection_reasons) or [
                    "Image-only or empty PDF: No extractable text was found on any page."
                ]
                detailed_pages = []
        elif usable_ratio >= 0.85 and avg_q >= 0.60:
            status = "ACCEPTED"
        else:
            status = "PARTIALLY_ACCEPTED"
            if not retain_unreadable_pages_for_review:
                # Filter out placeholder-only pages unless retain_unreadable_pages_for_review is True
                detailed_pages = [
                    p for p in detailed_pages if p[3] != "MANUAL_REVIEW_REQUIRED"
                ]


        return (
            PdfValidationReport(
                status=status,
                filename=filename,
                total_pages=total_pages,
                pages_with_usable_text=usable_count,
                pages_empty=empty_count,
                pages_ocr_extracted=ocr_count,
                pages_needing_manual_review=manual_review_count,
                pages_with_encoding_issues=base_report.pages_with_encoding_issues,
                overall_quality_score=round(avg_q, 3) if status != "REJECTED" else 0.0,
                overall_arabic_ratio=round(overall_ar_ratio, 3),
                total_characters_extracted=total_chars,
                total_arabic_characters=total_arabic_chars,
                file_size_bytes=base_report.file_size_bytes,
                sha256_hash=base_report.sha256_hash,
                rejection_reasons=rejection_reasons,
                warning_messages=warnings,
                warnings=warnings,
                page_details=updated_details,
            ),
            detailed_pages,
        )

