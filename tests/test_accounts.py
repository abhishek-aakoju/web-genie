import unittest
from unittest.mock import patch
import mongomock
from app import create_app
from website import generate_site


class Accounts(unittest.TestCase):
    def test_signin_and_generation(self):
        db = mongomock.MongoClient().db
        app = create_app(dict(TESTING=True, DEMO_MODE=True, ACCOUNT_COLLECTION=db.users, PROJECT_COLLECTION=db.projects))
        client = app.test_client()
        self.assertIn("/login", client.get("/").location)
        def submit(path, password="test-password"):
            client.get("/login")
            with client.session_transaction() as s:
                data = dict(csrf=s["csrf"], email="Example@site.test", password=password)
            return client.post(path, data=data)
        self.assertEqual(submit("/register").status_code, 302)
        with client.session_transaction() as s:
            owner = s["owner_id"]
            headers = {"X-CSRF-Token":s["csrf"]}
        self.assertNotEqual(db.users.find_one()["hash"], "test-password")
        with patch("app.generate_site", wraps=generate_site) as gen:
            result = client.post("/api/generate", headers=headers, json={"prompt":"Restaurant"})
            self.assertIn("prefers-reduced-motion",gen.call_args.args[0])
            self.assertIn("studio-orbit",result.json["site"]["css"])
        self.assertEqual(submit("/logout").status_code,302)
        self.assertIn(b"Check your email",submit("/login","incorrect").data)
        self.assertEqual(submit("/login").status_code,302)
        with client.session_transaction() as s:
            self.assertEqual(owner,s["owner_id"])
