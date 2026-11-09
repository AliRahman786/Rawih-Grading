import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.pdf_validator import (
    PdfValidationService,
    detect_printed_page_number,
    parse_arabic_indic_number,
)
from backend.tests.sample_pdf_factory import (
    create_minimal_pdf_bytes,
    create_image_only_pdf_bytes,
)


class TestPdfValidatorService(unittest.TestCase):
    def test_printed_page_number_detection(self):
        # Eastern Arabic numerals
        ar_text = "الجزء الأول\nصفحة: ١٤٥\nقال يحيى بن معين ثقة"
        self.assertEqual(detect_printed_page_number(ar_text), 145)

        # Western digits
        en_text = "ص 42\nحدثنا مالك بن أنس"
        self.assertEqual(detect_printed_page_number(en_text), 42)

        # Standalone number at header
        header_num = "312\nترجمة الإمام الزهري"
        self.assertEqual(detect_printed_page_number(header_num), 312)

        # Parse Arabic indic digits helper
        self.assertEqual(parse_arabic_indic_number("١٢٣"), 123)
        self.assertEqual(parse_arabic_indic_number("456"), 456)
        self.assertIsNone(parse_arabic_indic_number("abc"))

    def test_valid_arabic_pdf_accepted(self):
        # 2 pages with dense classical Arabic text
        p1 = (
            "صفحة 1\n"
            "بسم الله الرحمن الرحيم\n"
            "ترجمة الإمام محمد بن مسلم بن شهاب الزهري القرشي.\n"
            "قال أحمد بن حنبل: الزهري أحسن الناس حديثا وأجود الناس إسنادا.\n"
            "وقال علي بن المديني: دار حديث البصرة والكوفة والمدينة على الزهري."
        )
        p2 = (
            "صفحة 2\n"
            "وقال أبو حاتم الرازي: أثبت أصحاب أنس هو الزهري، وهو حجة إمام عالم بالسنن والآثار.\n"
            "توفي رحمه الله سنة أربع وعشرين ومائة."
        )
        pdf_bytes = create_minimal_pdf_bytes([p1, p2])

        report, extracted = PdfValidationService.validate_and_extract(pdf_bytes, "tahdhib.pdf")

        self.assertEqual(report.status, "ACCEPTED")
        self.assertEqual(report.total_pages, 2)
        self.assertEqual(report.pages_with_usable_text, 2)
        self.assertEqual(report.pages_empty, 0)
        self.assertGreater(report.overall_arabic_ratio, 0.70)
        self.assertGreater(report.overall_quality_score, 0.70)
        self.assertEqual(len(extracted), 2)
        self.assertEqual(extracted[0][0], 1)  # PDF page 1
        self.assertEqual(extracted[0][1], 1)  # Printed page 1
        self.assertEqual(extracted[1][0], 2)  # PDF page 2
        self.assertEqual(extracted[1][1], 2)  # Printed page 2

    def test_image_only_pdf_rejected(self):
        # Scanned PDF with no text stream
        pdf_bytes = create_image_only_pdf_bytes()
        report, extracted = PdfValidationService.validate_and_extract(pdf_bytes, "scanned.pdf")

        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("Image-only" in r or "No extractable text" in r for r in report.rejection_reasons))
        self.assertEqual(report.pages_with_usable_text, 0)

    def test_non_arabic_pdf_rejected(self):
        # PDF with English text only
        p1 = "Introduction to Database Systems. Chapter 1: Relational models and schema definitions."
        pdf_bytes = create_minimal_pdf_bytes([p1])

        report, _ = PdfValidationService.validate_and_extract(pdf_bytes, "english_book.pdf")
        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("Insufficient Arabic" in r for r in report.rejection_reasons))

    def test_corrupted_bytes_rejected(self):
        # Malformed header
        junk_bytes = b"This is not a PDF at all, just plain garbage text."
        report, _ = PdfValidationService.validate_and_extract(junk_bytes, "corrupt.pdf")

        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("Invalid file header" in r for r in report.rejection_reasons))

    def test_partially_accepted_pdf(self):
        # Mixed document: 1 dense Arabic page, 1 blank page
        p1 = "صفحة 1\nقال يحيى بن معين: سفيان الثوري إمام ثبت حجة لا يسأل عن مثله في الحديث."
        p2 = ""  # blank page
        pdf_bytes = create_minimal_pdf_bytes([p1, p2])

        report, extracted = PdfValidationService.validate_and_extract(pdf_bytes, "mixed.pdf")
        self.assertIn(report.status, ["PARTIALLY_ACCEPTED", "ACCEPTED"])
        self.assertEqual(report.total_pages, 2)
        self.assertEqual(report.pages_with_usable_text, 1)
        self.assertEqual(report.pages_empty, 1)


if __name__ == "__main__":
    unittest.main()
