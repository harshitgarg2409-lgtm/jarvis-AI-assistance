"""Offline tests: live services are mocked; no API key needed."""
import base64
import io
import json
import unittest
from unittest.mock import patch
from cloud_server import make_app, calc

PASSWORD = "test-only-not-a-real-password"
AUTH = "Basic " + base64.b64encode(("jarvis:" + PASSWORD).encode()).decode()


class CloudTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app(PASSWORD, "https://example.test")

    def call(self, path="/", *, method="GET", data=None, auth=AUTH, origin=None, content_type="application/json"):
        body = json.dumps(data).encode() if data is not None else b""
        captured = {}
        env = {"REQUEST_METHOD":method,"PATH_INFO":path,"HTTP_AUTHORIZATION":auth,
               "CONTENT_TYPE":content_type,"CONTENT_LENGTH":str(len(body)),"wsgi.input":io.BytesIO(body)}
        if origin is not None:
            env["HTTP_ORIGIN"] = origin
        def start(status, headers):
            captured.update(status=status, headers=dict(headers))
        captured["body"] = b"".join(self.app(env, start))
        return captured

    def command(self, text, **kwargs):
        return self.call("/api/command", method="POST", data={"text":text,"language":"english"}, **kwargs)

    def test_no_password_fails_closed(self):
        self.app = make_app("")
        self.assertTrue(self.call("/api/health", auth="")["status"].startswith("503"))

    def test_login(self):
        self.assertTrue(self.call(auth="")["status"].startswith("401"))
        self.assertTrue(self.call()["status"].startswith("200"))
        self.assertIn(b"Smart Cloud Mode", self.call()["body"])
        self.assertNotIn(PASSWORD.encode(), self.call()["body"])

    def test_command(self):
        self.assertEqual(json.loads(self.command("Calculate 25 * 4")["body"])["reply"], "Answer: 100")
        self.assertIn("Python is", json.loads(self.command("What is Python?")["body"])["reply"])

    def test_no_desktop_routes(self):
        for path in ["/api/confirm","/api/files/open","/api/config","/api/routines/run","/api/memory","/../config.json","/cloud_server.py"]:
            self.assertTrue(self.call(path)["status"].startswith("404"), path)
            self.assertTrue(self.call(path, method="POST", data={})["status"].startswith("404"), path)
        self.assertIn("desktop-only", json.loads(self.command("Take screenshot")["body"])["reply"])

    def test_origin_and_content(self):
        self.assertTrue(self.command("hello", origin="https://other.test")["status"].startswith("403"))
        self.assertTrue(self.command("hello", content_type="text/plain")["status"].startswith("415"))
        self.assertTrue(self.command("hello", origin="https://example.test")["status"].startswith("200"))
        self.assertTrue(self.command("x"*301)["status"].startswith("400"))

    def test_auth_for_api(self):
        self.assertTrue(self.command("hi", auth="")["status"].startswith("401"))
        self.assertTrue(self.call("/api/health", auth="")["status"].startswith("200"))

    def test_math_bounded(self):
        self.assertIsNone(calc("2 ** 99999999"))
        self.assertIsNone(calc("1 / 0"))
        self.assertIsNone(calc("__import__('os')"))
        self.assertEqual(calc("3*(2+4)"), "18")

    @patch("cloud_server.cloud_live.get_weather", return_value={"ok":True,"message":"Delhi: test weather"})
    @patch("cloud_server.cloud_live.get_news", return_value={"ok":True,"message":"Test news"})
    def test_live_routes(self, news, weather):
        self.assertIn("test weather", json.loads(self.command("Weather in Delhi")["body"])["reply"])
        self.assertIn("Test news", json.loads(self.command("Latest India news")["body"])["reply"])
        weather.assert_called_once_with("Delhi")

    def test_rate_limit(self):
        for _ in range(20):
            self.assertTrue(self.command("hello")["status"].startswith("200"))
        self.assertTrue(self.command("hello")["status"].startswith("429"))

if __name__ == "__main__":
    unittest.main()
