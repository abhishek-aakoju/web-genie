import os
import unittest
from unittest.mock import patch

from app import create_app
from website import generate_site


PRODUCTION_ENV = {
    "WEB_GENIE_PRODUCTION": "1",
    "FLASK_SECRET_KEY": "test-secret-" * 4,
    "MONGODB_URI": "mongodb://127.0.0.1:27017/web_genie",
}


class ProductionSettings(unittest.TestCase):
    @patch.dict(os.environ, PRODUCTION_ENV, clear=True)
    def test_demo_starts_without_provider_credentials(self):
        app = create_app()
        with app.test_client() as client:
            health = client.get("/healthz")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.get_json(), {"status": "ok"})
            login = client.get("/login", base_url="https://example.test")
            self.assertIn("; Secure;", login.headers["Set-Cookie"])
        self.assertTrue(app.config["DEMO_MODE"])

    def test_invalid_production_settings_prevent_startup(self):
        cases = (
            ({"FLASK_SECRET_KEY": " " * 32}, "FLASK_SECRET_KEY"),
            ({"MONGODB_URI": "localhost:27017"}, "MONGODB_URI"),
            ({"DEMO_MODE": "true"}, "DEMO_MODE"),
            ({"DEMO_MODE": "0", "AI_PROVIDER": "other"}, "AI_PROVIDER"),
            ({"DEMO_MODE": "0", "OPENAI_API_KEY": "test-key"}, "OPENAI_MODEL"),
            (
                {"DEMO_MODE": "0", "AI_PROVIDER": "gemini", "GEMINI_API_KEY": "test-key"},
                "GEMINI_MODEL",
            ),
        )
        for overrides, setting in cases:
            with self.subTest(setting=setting):
                with patch.dict(os.environ, PRODUCTION_ENV | overrides, clear=True):
                    with self.assertRaisesRegex(RuntimeError, setting):
                        create_app()

    def test_live_generation_uses_configured_provider(self):
        site = generate_site("Portfolio", True, None, None)
        for provider in ("openai", "gemini"):
            prefix = provider.upper()
            settings = PRODUCTION_ENV | {
                "DEMO_MODE": "0",
                "AI_PROVIDER": provider,
                f"{prefix}_API_KEY": "test-key",
                f"{prefix}_MODEL": "test-model",
            }
            with self.subTest(provider=provider):
                with patch.dict(os.environ, settings, clear=True):
                    app = create_app()
                with app.test_client() as client, patch("app.generate_site", return_value=site) as generate:
                    origin = "https://example.test"
                    client.get("/builder", base_url=origin)
                    with client.session_transaction(base_url=origin) as session:
                        headers = {"X-CSRF-Token": session["csrf"]}
                    response = client.post(
                        "/api/generate", base_url=origin, headers=headers, json={"prompt": "Portfolio"}
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertFalse(response.get_json()["demo"])
                    self.assertEqual(generate.call_args.args[2:], ("test-key", "test-model"))
                    self.assertEqual(generate.call_args.kwargs["provider"], provider)
