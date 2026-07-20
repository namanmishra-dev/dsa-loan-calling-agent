from __future__ import annotations

import csv
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pandas as pd

from app.campaign import _normalize_phone, load_contacts
from app.call_flow import _is_no, _is_yes
from app.main import app
from app.settings import get_settings, Settings, ROOT
from app.audio import _get_text_hash, get_audio_url_for_text


class TestDSACallingAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        
        # Override settings for tests
        self.settings = get_settings()
        self.test_dir = ROOT / "tests_data"
        self.test_dir.mkdir(exist_ok=True)
        
        # Point paths to test directory
        self.original_contacts_path = self.settings.contacts_path
        self.original_results_path = self.settings.results_path
        self.original_audio_cache_dir = self.settings.audio_cache_dir
        
        self.settings.contacts_path = self.test_dir / "contacts.csv"
        self.settings.results_path = self.test_dir / "call_results.csv"
        self.settings.audio_cache_dir = self.test_dir / "audio_cache"
        self.settings.audio_cache_dir.mkdir(exist_ok=True)

    def tearDown(self) -> None:
        # Clean up files in test directory
        for f in self.test_dir.glob("*"):
            if f.is_file():
                f.unlink()
            elif f.is_dir():
                for subf in f.glob("*"):
                    subf.unlink()
                f.rmdir()
        if self.test_dir.exists():
            self.test_dir.rmdir()
            
        # Restore settings
        self.settings.contacts_path = self.original_contacts_path
        self.settings.results_path = self.original_results_path
        self.settings.audio_cache_dir = self.original_audio_cache_dir

    def test_phone_normalization(self) -> None:
        # Test Indian numbers
        self.assertEqual(_normalize_phone("9876543210"), "+919876543210")
        self.assertEqual(_normalize_phone("919876543210"), "+919876543210")
        self.assertEqual(_normalize_phone("+919876543210"), "+919876543210")
        
        # Test other numbers
        self.assertEqual(_normalize_phone("+14155238886"), "+14155238886")
        self.assertEqual(_normalize_phone("14155238886"), "+14155238886")

    def test_contacts_file_ingestion(self) -> None:
        # Create a mock contacts.csv file
        df = pd.DataFrame([
            {"Name": "Rahul Sharma", "Phone": "9876543210"},
            {"Name": "Priya Patel", "Phone": "9123456789"}
        ])
        df.to_csv(self.settings.contacts_path, index=False)
        
        loaded = load_contacts(self.settings.contacts_path)
        self.assertEqual(len(loaded), 2)
        self.assertIn("name", loaded.columns)
        self.assertIn("phone", loaded.columns)
        self.assertEqual(loaded.iloc[0]["name"], "Rahul Sharma")

    def test_audio_hashing_and_caching_fallback(self) -> None:
        text = "Hello Customer. Would you like to hear about our loan offers?"
        h = _get_text_hash(text)
        
        # ElevenLabs not configured, should return None
        self.settings.elevenlabs_api_key = ""
        url = get_audio_url_for_text(text)
        self.assertIsNone(url)
        
        # Check that cache hits return local path even if API key is mock-filled
        self.settings.elevenlabs_api_key = "mock_key"
        cache_file = self.settings.audio_cache_dir / f"{h}.mp3"
        cache_file.write_bytes(b"dummy_mp3_data")
        
        url = get_audio_url_for_text(text)
        self.assertEqual(url, f"/audio/{h}.mp3")

    def test_twiml_start_response(self) -> None:
        response = self.client.get("/voice/start?name=Amit&phone=+919988776655&CallSid=CA123")
        self.assertEqual(response.status_code, 200)
        self.assertIn("<Gather", response.text)
        self.assertIn("Amit", response.text)
        self.assertTrue(response.headers["content-type"].startswith("application/xml"))
        self.assertIn("http://testserver/voice/interest", response.text)
        # Verify Polly.Aditi voice exists in fallback TwiML
        self.assertIn("voice=\"Polly.Aditi\"", response.text)

    def test_hindi_voice_answers_are_recognized(self) -> None:
        self.assertTrue(_is_yes("हाँ"))
        self.assertTrue(_is_yes("हां"))
        self.assertTrue(_is_yes("जी हाँ"))
        self.assertTrue(_is_no("ना"))
        self.assertTrue(_is_no("नहीं"))
        self.assertTrue(_is_no("नहीं जी"))

    def test_voice_webhook_falls_back_to_twiliml_on_error(self) -> None:
        with patch("app.main.twiml_start", side_effect=RuntimeError("boom")):
            response = self.client.get("/voice/start?name=Amit&phone=+919988776655&CallSid=CA123")
        self.assertEqual(response.status_code, 200)
        self.assertIn("<Response", response.text)
        self.assertIn("समस्या", response.text)

    def test_settings_api(self) -> None:
        # GET Settings
        get_res = self.client.get("/api/settings")
        self.assertEqual(get_res.status_code, 200)
        data = get_res.json()
        self.assertEqual(data["agent_name"], "Priya")
        
        # POST Settings (updating value)
        with patch.object(Path, "open", unittest.mock.mock_open()) as mock_file:
            post_res = self.client.post("/api/settings", json={"agent_name": "Rohan"})
            self.assertEqual(post_res.status_code, 200)

    def test_campaign_manager_state(self) -> None:
        status_res = self.client.get("/api/campaign/status")
        self.assertEqual(status_res.status_code, 200)
        data = status_res.json()
        self.assertFalse(data["is_running"])
        self.assertEqual(data["current_index"], 0)

    def test_voice_status_webhook_hangup(self) -> None:
        # Send a completed call webhook post. Since call sid CA999 is NOT in the logs,
        # it should automatically log it as completed with interest_level=hung_up_mid_call.
        payload = {
            "CallStatus": "completed",
            "CallSid": "CA999",
            "To": "+919999999999"
        }
        res = self.client.post("/voice/status", data=payload)
        self.assertEqual(res.status_code, 200)
        
        # Read call results file and check
        results_res = self.client.get("/api/results")
        logs = results_res.json()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["call_sid"], "CA999")
        self.assertEqual(logs[0]["interest_level"], "hung_up_mid_call")
        self.assertEqual(logs[0]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
