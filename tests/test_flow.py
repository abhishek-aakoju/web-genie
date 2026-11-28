import unittest
from io import BytesIO
from zipfile import ZipFile
from unittest.mock import patch
import mongomock
from app import create_app
from website import validate_site


class Flow(unittest.TestCase):
    def test_complete_flow(self):
        app = create_app(dict(TESTING=True, DEMO_MODE=True, PROJECT_COLLECTION=mongomock.MongoClient().db.projects))
        def session_client():
            client = app.test_client()
            assert b'sandbox="allow-scripts"' in client.get("/builder").data
            with client.session_transaction() as session:
                client.environ_base["HTTP_X_CSRF_TOKEN"] = session["csrf"]
            return client
        client = session_client()
        other = session_client()
        prompt = "Create my portfolio"
        generated = client.post("/api/generate", json={"prompt": prompt}).json
        site = generated["site"]
        self.assertTrue(generated["demo"])
        self.assertIn("Content-Security-Policy", generated["preview"])
        validate_site(dict(site, javascript=""))
        def download():
            response = client.post("/api/download", json={"site":site})
            with ZipFile(BytesIO(response.data)) as archive:
                self.assertEqual(set(archive.namelist()), {"index.html","style.css","script.js"})
                self.assertIn(b'href="style.css"', archive.read("index.html"))
                self.assertIn(b'src="script.js"', archive.read("index.html"))
        download()
        data = dict(site=site, prompt=prompt, demo=True)
        path = "/api/projects/" + client.post("/api/projects", json=data).json["id"]
        download()
        self.assertEqual(client.get(path).json["prompt"], prompt)
        self.assertEqual(other.get("/api/projects").json["projects"], [])
        for method in ("GET","DELETE","PATCH"):
            self.assertEqual(other.open(path,method=method,json={"title":"other"}).status_code,404)
        client.patch(path,json={"title":"My portfolio"})
        self.assertEqual(client.get("/api/projects").json["projects"][0]["title"],"My portfolio")
        self.assertEqual(client.post("/api/generate",json={"prompt":" "}).status_code,400)
        self.assertEqual(client.post("/api/projects",json=dict(data,site={})).status_code,400)
        with patch("app.generate_site",side_effect=ValueError("Incomplete page")):
            self.assertEqual(client.post("/api/generate",json={"prompt":prompt}).status_code,502)
        self.assertEqual(client.delete(path).status_code,200)
        self.assertEqual(client.get(path).status_code,404)
