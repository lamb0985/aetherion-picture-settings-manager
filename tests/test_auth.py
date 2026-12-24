import base64
import unittest
from unittest.mock import MagicMock, patch
import app as manager
from auth import load_auth, SessionStore, SESSION_COOKIE, SESSION_SECONDS

def header(user,password):
    return {"Authorization":"Basic "+base64.b64encode(f"{user}:{password}".encode()).decode()}

class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        sessions=patch.object(manager,"SESSIONS",SessionStore())
        sessions.start()
        self.addCleanup(sessions.stop)
        self.client=manager.app.test_client()

    def login(self,user="admin",password="admin",client=None,headers=None):
        return (client or self.client).post("/api/login",json={"username":user,"password":password},headers=headers)

    def test_defaults_and_protected_routes(self):
        with patch.object(manager,"AUTH",load_auth({})), patch.object(manager,"adb") as adb:
            response=self.client.get("/")
            self.assertEqual(response.status_code,303)
            self.assertEqual(response.location,"/login")
            self.assertNotIn("WWW-Authenticate",response.headers)
            login=self.client.get("/login")
            self.assertEqual(login.status_code,200)
            self.assertIn(b'id="loginForm"',login.data)
            for url in ("/static/login.js","/static/style.css","/static/banner.svg"):
                asset=self.client.get(url)
                self.assertEqual(asset.status_code,200)
                asset.close()
            for url in ("/api/devices","/api/catalog","/api/diagnostics/logs","/api/diagnostics/middleware","/api/bulk","/api/scan","/static/app.js","/static/session.js","/remote-client/core/rfb.js","/remote-stream"):
                with self.subTest(url=url):
                    response=self.client.get(url)
                    self.assertEqual(response.status_code,401)
                    self.assertNotIn("WWW-Authenticate",response.headers)
                    self.assertEqual(response.headers["Cache-Control"],"no-store")
            for url in ("/api/live/setting","/api/bulk","/api/connection/reboot","/api/connection/pair","/api/remote/key","/api/diagnostics/console"):
                self.assertEqual(self.client.post(url,json={}).status_code,401)
            adb.assert_not_called()
            self.assertEqual(self.client.get("/",headers=header("admin","admin")).status_code,303)
            self.assertEqual(self.client.get("/api/catalog",headers=header("admin","admin")).status_code,401)
            self.assertEqual(self.login().status_code,200)
            dashboard=self.client.get("/")
            self.assertEqual(dashboard.status_code,200)
            self.assertIn(b'id="logout"',dashboard.data)
            self.assertEqual(self.client.get("/login").status_code,303)
            self.assertEqual(self.client.get("/health").json,{"status":"ok"})

    def test_custom_credentials_and_wrong_auth(self):
        with patch.object(manager,"AUTH",load_auth({"REQUIRE_AUTH":"TRUE","AUTH_USER":"operator","AUTH_PSWD":"secret:123"})):
            for creds in (("admin","admin"),("operator","wrong"),("wrong","secret:123")):
                response=self.login(*creds)
                self.assertEqual(response.status_code,401)
                self.assertNotIn("Set-Cookie",response.headers)
                self.assertNotIn("WWW-Authenticate",response.headers)
            self.assertEqual(self.login("operator","secret:123").status_code,200)
            self.assertEqual(self.client.get("/").status_code,200)
            for cross_origin in ({"Sec-Fetch-Site":"cross-site"},{"Origin":"https://other.example"}):
                self.assertEqual(self.client.post("/api/connection/reboot",json={},headers=cross_origin).status_code,403)
                self.assertEqual(self.client.post("/api/logout",json={},headers=cross_origin).status_code,403)
            self.assertEqual(self.client.get("/").status_code,200)

    def test_session_lifecycle_and_replay(self):
        with patch.object(manager,"AUTH",load_auth({})):
            login=self.login()
            self.assertEqual(login.status_code,200)
            cookie=login.headers["Set-Cookie"]
            for flag in ("HttpOnly","SameSite=Strict","Path=/",f"Max-Age={SESSION_SECONDS}"):
                self.assertIn(flag,cookie)
            self.assertNotIn("Secure",cookie)
            first=self.client.get_cookie(SESSION_COOKIE).value
            other=manager.app.test_client()
            self.assertEqual(self.login(client=other).status_code,200)
            self.assertEqual(self.login().status_code,200)
            second=self.client.get_cookie(SESSION_COOKIE).value
            self.assertNotEqual(first,second)
            replay=manager.app.test_client()
            replay.set_cookie(SESSION_COOKIE,first)
            self.assertEqual(replay.get("/api/diagnostics/logs").status_code,401)
            replay.set_cookie(SESSION_COOKIE,second)
            self.assertEqual(replay.get("/api/diagnostics/logs").status_code,200)
            out=self.client.post("/api/logout",json={})
            self.assertEqual(out.status_code,200)
            self.assertIn("Max-Age=0",out.headers["Set-Cookie"])
            self.assertEqual(replay.get("/api/diagnostics/logs").status_code,401)
            self.assertEqual(other.get("/api/diagnostics/logs").status_code,200)
            self.assertEqual(self.client.get("/").status_code,303)
            with patch("auth.SESSION_SECONDS",0):
                self.assertEqual(self.login().status_code,200)
            self.assertEqual(self.client.get("/api/diagnostics/logs").status_code,401)
            with patch.object(manager,"SESSIONS",SessionStore()):
                self.assertEqual(other.get("/api/diagnostics/logs").status_code,401)

    def test_proxy_cookie_and_cross_origin_login(self):
        with patch.object(manager,"AUTH",load_auth({})):
            for headers in ({"Origin":"https://other.example"},{"Sec-Fetch-Site":"cross-site"}):
                self.assertEqual(self.login(headers=headers).status_code,403)
            self.assertEqual(self.client.post("/api/login",data={"username":"admin","password":"admin"}).status_code,403)
            for headers in ({"X-Forwarded-Proto":"https"},{"CF-Visitor":'{"scheme":"https"}'}):
                response=self.login(headers=headers)
                self.assertEqual(response.status_code,200)
                self.assertIn("Secure",response.headers["Set-Cookie"])
            self.assertEqual(self.client.post("/api/logout",json={},headers={"X-Forwarded-Proto":"https"}).status_code,200)

    def test_disabled(self):
        for flag in ("False","FALSE","false"):
            with patch.object(manager,"AUTH",load_auth({"REQUIRE_AUTH":flag})):
                response=self.client.get("/")
                self.assertEqual(response.status_code,200)
                self.assertNotIn(b'id="logout"',response.data)
                self.assertEqual(self.client.get("/login").status_code,303)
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
            self.assertNotIn("WWW-Authenticate",response.headers)
            self.assertEqual(self.login().status_code,200)
            self.client.post("/api/logout",json={})
            self.assertEqual(self.client.get("/remote-stream?token=example",headers=ws_headers).status_code,401)
            running.assert_not_called()

    def test_active_websocket_stops_after_revocation(self):
        with patch.object(manager,"AUTH",load_auth({})),patch.object(manager,"REMOTE_TOKEN","stream"),patch.object(manager.remote,"running",return_value=True),patch.object(manager.remote,"target","test-device"),patch.object(manager.socket,"create_connection") as connect:
            self.login()
            token=self.client.get_cookie(SESSION_COOKIE).value
            ws=MagicMock()
            conn=connect.return_value.__enter__.return_value
            def revoke_on_receive(*args,**kwargs):
                manager.SESSIONS.revoke(token)
                return b"stale remote input"
            ws.receive.side_effect=revoke_on_receive
            conn.recv.side_effect=TimeoutError
            with manager.app.test_request_context("/remote-stream?token=stream",headers={"Cookie":f"{SESSION_COOKIE}={token}","Origin":"http://localhost"}):
                manager.app.view_functions["remote_stream"].__wrapped__(ws)
            ws.close.assert_called()
            conn.sendall.assert_not_called()
            self.assertFalse(manager.SESSIONS.valid(token,manager.AUTH))
