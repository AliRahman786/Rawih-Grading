import os
import sys
import unittest
import uuid
sys.path.insert(0, os.path.abspath("."))

from backend.services.gemini_service import GeminiIntegrationService, mask_api_key
from backend.schemas.gemini import GeminiVerifyResponse


class TestGeminiIntegration(unittest.TestCase):
    """
    Automated test suite verifying the Gemini BYOK integration:
    1. Key connection, masking, and security isolation.
    2. Verification states: VERIFIED, INVALID_KEY, QUOTA_EXHAUSTED.
    3. Model selection and validation.
    4. Usage tracking across operations.
    5. AI features: Arabic->English, Arabic->Roman Urdu, terminology, passage explanation, structured evidence.
    6. Non-hallucination and research integrity boundaries.
    """

    def setUp(self):
        self.session_id = f"test_session_{uuid.uuid4().hex}"
        # Clear mock transport by default
        GeminiIntegrationService._mock_transport = None

    def tearDown(self):
        GeminiIntegrationService.disconnect(self.session_id)
        GeminiIntegrationService._mock_transport = None
        GeminiIntegrationService._sessions.pop(self.session_id, None)

    def test_key_masking_security(self):
        raw_key = "AIzaSyB3489024890284092482abcdef"
        masked = mask_api_key(raw_key)
        self.assertNotIn("3489024890284092482", masked)
        self.assertTrue(masked.startswith("AIzaSy"))
        self.assertTrue(masked.endswith("cdef"))
        self.assertIn("...", masked)

    def test_connect_and_disconnect(self):
        raw_key = "AIzaSyD_TestKey1234567890Secret"
        status = GeminiIntegrationService.connect(
            api_key=raw_key,
            model_name="gemini-3.5-flash",
            session_id=self.session_id
        )
        self.assertTrue(status.is_connected)
        self.assertFalse(status.is_verified)
        self.assertNotEqual(status.masked_key, raw_key)
        self.assertEqual(status.selected_model, "gemini-3.5-flash")
        self.assertEqual(status.supported_models, ["gemini-3.5-flash", "gemini-3.5-flash-lite"])

        # Dynamic client supports both gemini-3.5-flash and gemini-3.5-flash-lite
        cfg = GeminiIntegrationService.create_dynamic_client(raw_key)
        self.assertEqual(cfg["model"], "gemini-3.5-flash")
        self.assertIn("/models/gemini-3.5-flash:generateContent", cfg["endpoint"])

        cfg_lite = GeminiIntegrationService.create_dynamic_client(raw_key, "gemini-3.5-flash-lite")
        self.assertEqual(cfg_lite["model"], "gemini-3.5-flash-lite")
        self.assertIn("/models/gemini-3.5-flash-lite:generateContent", cfg_lite["endpoint"])

        # Disconnect
        status_after = GeminiIntegrationService.disconnect(self.session_id)
        self.assertFalse(status_after.is_connected)
        self.assertIsNone(status_after.masked_key)

    def test_select_supported_models(self):
        GeminiIntegrationService.connect("AIzaSy_ValidKey12345", session_id=self.session_id)
        
        status = GeminiIntegrationService.select_model("gemini-3.5-flash", session_id=self.session_id)
        self.assertEqual(status.selected_model, "gemini-3.5-flash")

        status_lite = GeminiIntegrationService.select_model("gemini-3.5-flash-lite", session_id=self.session_id)
        self.assertEqual(status_lite.selected_model, "gemini-3.5-flash-lite")

        # Unsupported model throws ValueError
        with self.assertRaises(ValueError):
            GeminiIntegrationService.select_model("unsupported-llm-model-99", session_id=self.session_id)

    def test_verification_valid_key(self):
        GeminiIntegrationService.connect("AIzaSy_MockValidKey123", session_id=self.session_id)

        # Mock transport simulating successful Google AI Studio API ping
        def mock_caller(op, key, model, **kwargs):
            if op == "verify":
                return GeminiVerifyResponse(
                    success=True,
                    status="VERIFIED",
                    message="Connection verified.",
                    model_used=model,
                    latency_ms=85
                )
        GeminiIntegrationService._mock_transport = mock_caller

        res = GeminiIntegrationService.verify_connection(session_id=self.session_id)
        self.assertTrue(res.success)
        self.assertEqual(res.status, "VERIFIED")

        status = GeminiIntegrationService.get_status(session_id=self.session_id)
        self.assertTrue(status.is_verified)

    def test_verification_invalid_key_handling(self):
        GeminiIntegrationService.connect("AIzaSy_BadKeyInvalid", session_id=self.session_id)

        # Mock transport simulating 400 API_KEY_INVALID
        def mock_caller(op, key, model, **kwargs):
            if op == "verify":
                return GeminiVerifyResponse(
                    success=False,
                    status="INVALID_KEY",
                    message="The provided Gemini API key is invalid or unrecognized.",
                    model_used=model,
                    latency_ms=60
                )
        GeminiIntegrationService._mock_transport = mock_caller

        res = GeminiIntegrationService.verify_connection(session_id=self.session_id)
        self.assertFalse(res.success)
        self.assertEqual(res.status, "INVALID_KEY")
        self.assertIn("invalid", res.message.lower())

    def test_verification_quota_exhausted_handling(self):
        GeminiIntegrationService.connect("AIzaSy_QuotaExhaustedKey", session_id=self.session_id)

        # Mock transport simulating 429 RESOURCE_EXHAUSTED
        def mock_caller(op, key, model, **kwargs):
            if op == "verify":
                return GeminiVerifyResponse(
                    success=False,
                    status="QUOTA_EXHAUSTED",
                    message="Gemini API quota exhausted. Note: Google AI Pro consumer subscriptions do not provide Gemini Developer API credits.",
                    model_used=model,
                    latency_ms=90
                )
        GeminiIntegrationService._mock_transport = mock_caller

        res = GeminiIntegrationService.verify_connection(session_id=self.session_id)
        self.assertFalse(res.success)
        self.assertEqual(res.status, "QUOTA_EXHAUSTED")
        self.assertIn("google ai pro", res.message.lower())

    def test_arabic_to_english_translation(self):
        GeminiIntegrationService.connect("AIzaSy_MockKey", session_id=self.session_id)

        def mock_caller(op, key, model, **kwargs):
            if op == "translation_english":
                return "He is trustworthy, firm, and authoritative in Hadith."
        GeminiIntegrationService._mock_transport = mock_caller

        passage = "هو ثقة ثبت حجة في الحديث."
        resp = GeminiIntegrationService.translate_to_english(passage, session_id=self.session_id)
        self.assertEqual(resp.original_arabic, passage)
        self.assertEqual(resp.translated_text, "He is trustworthy, firm, and authoritative in Hadith.")
        self.assertIn("Does not constitute an independent Hadith verdict", resp.ai_boundary_disclaimer)

    def test_arabic_to_roman_urdu_translation(self):
        GeminiIntegrationService.connect("AIzaSy_MockKey", session_id=self.session_id)

        def mock_caller(op, key, model, **kwargs):
            if op == "translation_roman_urdu":
                return "Wo thiqah, pukhta aur hadith me hujjat hain."
        GeminiIntegrationService._mock_transport = mock_caller

        passage = "هو ثقة ثبت حجة في الحديث."
        resp = GeminiIntegrationService.translate_to_roman_urdu(passage, session_id=self.session_id)
        self.assertEqual(resp.original_arabic, passage)
        self.assertEqual(resp.translated_text, "Wo thiqah, pukhta aur hadith me hujjat hain.")

    def test_terminology_explanation(self):
        GeminiIntegrationService.connect("AIzaSy_MockKey", session_id=self.session_id)

        def mock_caller(op, key, model, **kwargs):
            if op == "terminology_explanation":
                return '{"scholarly_level": "Highest Ta\'dil", "definition_english": "Indicates supreme memorization and reliability.", "definition_roman_urdu": "Aala darje ka thiqah.", "typical_application": "Applied to leading Imams.", "classical_sources": ["Taqrib al-Tahdhib"]}'
        GeminiIntegrationService._mock_transport = mock_caller

        resp = GeminiIntegrationService.explain_terminology("ثقة ثبت", session_id=self.session_id)
        self.assertEqual(resp.term_arabic, "ثقة ثبت")
        self.assertEqual(resp.scholarly_level, "Highest Ta'dil")
        self.assertIn("supreme memorization", resp.definition_english)

    def test_passage_explanation(self):
        GeminiIntegrationService.connect("AIzaSy_MockKey", session_id=self.session_id)

        def mock_caller(op, key, model, **kwargs):
            if op == "passage_explanation":
                return '{"historical_context": "Yahya ibn Ma\'in was the premier critic of Baghdad.", "detailed_explanation": "His statement confirms the precision of the transmitter."}'
        GeminiIntegrationService._mock_transport = mock_caller

        resp = GeminiIntegrationService.explain_passage(
            passage_arabic="قال يحيى بن معين: ثقة.",
            scholar_name="Yahya ibn Ma'in",
            book_title="Tahdhib al-Tahdhib",
            volume=9,
            page=448,
            session_id=self.session_id
        )
        self.assertEqual(resp.scholar_attribution, "Yahya ibn Ma'in")
        self.assertIn("Tahdhib al-Tahdhib", resp.source_reference)
        self.assertIn("premier critic", resp.historical_context)

    def test_structured_evidence_presentation(self):
        GeminiIntegrationService.connect("AIzaSy_MockKey", session_id=self.session_id)

        def mock_caller(op, key, model, **kwargs):
            if op == "structured_evidence":
                return '{"synthesis_summary": "Unanimously praised by early masters with no recorded Jarh.", "praise_evidence": [{"scholar": "Ibn Ma\'in", "verbatim_quote": "ثقة", "commentary": "Direct praise."}], "criticism_evidence": [], "neutral_evidence": []}'
        GeminiIntegrationService._mock_transport = mock_caller

        retrieved = [
            {
                "scholar_name": "Yahya ibn Ma'in",
                "verdict_type": "TA'DIL",
                "passage_arabic": "محمد بن إسماعيل ثقة ثبت",
                "book_title": "Tahdhib al-Tahdhib",
                "volume": 9,
                "page": 448
            }
        ]

        resp = GeminiIntegrationService.structured_evidence_presentation(
            narrator_name_arabic="محمد بن إسماعيل",
            narrator_name_english="Muhammad ibn Ismail",
            retrieved_passages=retrieved,
            session_id=self.session_id
        )
        self.assertEqual(resp.total_sources_analyzed, 1)
        self.assertEqual(len(resp.praise_evidence), 1)
        self.assertIn("Unanimously praised", resp.synthesis_summary)
        self.assertIn("cannot invent narrator gradings", resp.ai_boundary_disclaimer)

    def test_usage_tracking_metrics(self):
        GeminiIntegrationService.connect("AIzaSy_TrackKey", session_id=self.session_id)

        def mock_caller(op, key, model, **kwargs):
            return "Mock response"
        GeminiIntegrationService._mock_transport = mock_caller

        GeminiIntegrationService.translate_to_english("نص عربي", session_id=self.session_id)
        GeminiIntegrationService.translate_to_roman_urdu("نص عربي", session_id=self.session_id)

        usage = GeminiIntegrationService.get_usage(session_id=self.session_id)
        self.assertEqual(usage.total_requests, 2)
        self.assertEqual(usage.successful_requests, 2)
        self.assertEqual(usage.operations_breakdown["translation_english"], 1)
        self.assertEqual(usage.operations_breakdown["translation_roman_urdu"], 1)


if __name__ == "__main__":
    unittest.main()
