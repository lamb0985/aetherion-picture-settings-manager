import base64
import unittest
from unittest.mock import patch
import app as manager
from auth import load_auth

def header(user,password):
    return {"Authorization":"Basic "+base64.b64encode(f"{user}:{password}".encode()).decode()}

class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.client=manager.app.test_client()

    def test_defaults_and_protected_routes(self):
        with patch.object(manager,"AUTH",load_auth({})), patch.object(manager,"adb") as adb:
            for url in ("/","/api/devices","/api/catalog","/api/diagnostics/logs","/api/diagnostics/middleware","/api/bulk","/api/scan","/static/app.js","/remote-client/core/rfb.js","/remote-stream"):
                with self.subTest(url=url):
                    response=self.client.get(url)
                    self.assertEqual(response.status_code,401)
                    self.assertIn("Basic",response.headers["WWW-Authenticate"])
            for url in ("/api/live/setting","/api/bulk","/api/connection/reboot","/api/connection/pair","/api/remote/key","/api/diagnostics/console"):
                self.assertEqual(self.client.post(url,json={}).status_code,401)
            adb.assert_not_called()
            self.assertEqual(self.client.get("/",headers=header("admin","admin")).status_code,200)
            self.assertEqual(self.client.get("/health").json,{"status":"ok"})

    def test_custom_credentials_and_wrong_auth(self):
        with patch.object(manager,"AUTH",load_auth({"REQUIRE_AUTH":"TRUE","AUTH_USER":"operator","AUTH_PSWD":"secret:123"})):
            for headers in ({},header("admin","admin"),header("operator","wrong"),header("wrong","secret:123"),{"Authorization":"Bearer secret:123"},{"Authorization":"Basic invalid"}):
                self.assertEqual(self.client.get("/",headers=headers).status_code,401)
            self.assertEqual(self.client.get("/",headers=header("operator","secret:123")).status_code,200)
            self.assertEqual(self.client.post("/api/connection/reboot",json={},headers={**header("operator","secret:123"),"Sec-Fetch-Site":"cross-site"}).status_code,403)

    def test_disabled(self):
        for flag in ("False","FALSE","false"):
            with patch.object(manager,"AUTH",load_auth({"REQUIRE_AUTH":flag})):
                self.assertEqual(self.client.get("/").status_code,200)
                self.assertEqual(self.client.get("/api/diagnostics/logs").status_code,200)

    def test_invalid_configuration(self):
        for env in ({"REQUIRE_AUTH":"maybe"},{"REQUIRE_AUTH":""},{"AUTH_USER":""},{"AUTH_USER":"a:b"},{"AUTH_PSWD":" "},{"AUTH_PSWD":"bad\nvalue"}):
            with self.subTest(env=env), self.assertRaises(ValueError):
                load_auth(env)

    def test_websocket_upgrade_rejected_before_socket_handler(self):
        ws_headers={"Connection":"Upgrade","Upgrade":"websocket","Sec-WebSocket-Version":"13","Sec-WebSocket-Key":"dGhlIHNhbXBsZSBub25jZQ==","Origin":"http://localhost"}
        with patch.object(manager,"AUTH",load_auth({})),patch.object(manager.remote,"running") as running:
            response=self.client.get("/remote-stream?token=example",headers=ws_headers)
            self.assertEqual(response.status_code,401)
            self.assertIn("Basic",response.headers["WWW-Authenticate"])
            running.assert_not_called()
