import json
import ssl
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from nx2_control import CanvasSession, generate_test_cert, send_input, read_view, start_server


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.now = 12
        self.session = CanvasSession(lambda: self.now)
    def tick(self, secs=.05):
        self.now += secs
    def test_locked_and_local_consent(self):
        self.assertEqual(self.session.apply("abc", "A", 1)[0], 403)
        with self.assertRaises(PermissionError):
            self.session.approve(local_consent=False)
    def test_action_and_replay(self):
        token = self.session.approve(local_consent=True)
        self.assertEqual(self.session.apply(token, "RIGHT", 1), (200, {"x": 4, "y": 3, "score": 0, "color": "blue", "seq": 1}))
        self.tick()
        self.assertEqual(self.session.apply(token, "A", 1)[0], 409)
        self.assertEqual(self.session.apply(token, "A", 2)[1]["score"], 1)
    def test_revoke_reapproval(self):
        token = self.session.approve(local_consent=True)
        self.session.revoke()
        self.assertEqual(self.session.apply(token, "A", 1)[0], 403)
        token2 = self.session.approve(local_consent=True)
        self.assertNotEqual(token, token2)
        self.assertEqual(self.session.apply(token, "A", 1)[0], 403)
    def test_live_view_does_not_extend_consent(self):
        token = self.session.approve(local_consent=True)
        self.assertEqual(self.session.view("bad")[0], 403)
        self.tick(29)
        self.assertEqual(self.session.view(token)[0], 200)
        self.tick(1)
        self.assertEqual(self.session.view(token)[0], 403)
    def test_idle_expiry(self):
        token = self.session.approve(local_consent=True)
        self.tick(30)
        self.assertEqual(self.session.apply(token, "A", 1)[0], 403)
    def test_hard_expiry(self):
        token = self.session.approve(local_consent=True)
        for seq in range(1, 21):
            self.tick(14)
            self.assertEqual(self.session.apply(token, "A", seq)[0], 200)
        self.tick(20)
        self.assertEqual(self.session.apply(token, "A", 21)[0], 403)
    def test_validation(self):
        token = self.session.approve(local_consent=True)
        for action in ("EXIT_SYSTEM", "SHELL", "HOME", "FORMAT", None, ["A"]):
            self.assertEqual(self.session.apply(token, action, 1)[0], 400)
        self.assertEqual(self.session.apply(token, "A", True)[0], 400)
        self.assertEqual(self.session.apply("ż", "A", 1)[0], 403)
        self.assertEqual(self.session.snapshot()["seq"], 0)
    def test_rate_limit(self):
        token = self.session.approve(local_consent=True)
        self.assertEqual(self.session.apply(token, "B", 1)[0], 200)
        self.assertEqual(self.session.apply(token, "B", 2)[0], 429)
        self.tick()
        self.assertEqual(self.session.apply(token, "B", 2)[0], 200)


class TLSIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.cert, key = generate_test_cert(cls.temp.name)
        cls.session = CanvasSession()
        cls.server = start_server(cls.session, cls.cert, key, port=0)
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": .05}, daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()
    def setUp(self):
        self.session.revoke()
    def request(self, path, body=b"", token="", content="application/json"):
        context = ssl.create_default_context(cafile=str(self.cert))
        req = urllib.request.Request(f"https://127.0.0.1:{self.port}{path}",
            data=body, headers={"Authorization": f"Bearer {token}", "Content-Type": content})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context))
        try:
            with opener.open(req, timeout=3) as resp:
                return resp.status
        except urllib.error.HTTPError as e:
            return e.code
    def test_actual_tls_input(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(send_input(self.cert, self.port, "wrong", "A", 1)[0], 403)
        token = self.session.approve(local_consent=True)
        self.assertEqual(send_input(self.cert, self.port, "wrong", "A", 1)[0], 403)
        status, result = send_input(self.cert, self.port, token, "A", 1)
        self.assertEqual(status, 200)
        self.assertEqual(result["seq"], 1)
        self.session.revoke()
        self.assertEqual(send_input(self.cert, self.port, token, "A", 2)[0], 403)
    def test_tls_live_view(self):
        token = self.session.approve(local_consent=True)
        self.assertEqual(read_view(self.cert, self.port, "wrong")[0], 403)
        before = read_view(self.cert, self.port, token)[1]
        status, after = send_input(self.cert, self.port, token, "A", 1)
        self.assertEqual(status, 200)
        self.assertEqual(after["score"], before["score"] + 1)
        self.assertEqual(read_view(self.cert, self.port, token), (200, after))
        self.session.revoke()
        self.assertEqual(read_view(self.cert, self.port, token)[0], 403)
    def test_reject_untrusted_certificate(self):
        token = self.session.approve(local_consent=True)
        with tempfile.TemporaryDirectory() as other:
            othercert, _ = generate_test_cert(other)
            with self.assertRaises(urllib.error.URLError):
                send_input(othercert, self.port, token, "A", 1)
        self.assertEqual(self.session.snapshot()["seq"], 0)
    def test_no_paths_commands_or_big_request(self):
        token = self.session.approve(local_consent=True)
        self.assertEqual(self.request("/v1/canvas/input", b" "*129, token), 413)
        self.assertEqual(self.request("/v1/canvas/input", b'{"button":"UP","seq":1,"cmd":"test"}', token), 400)
        self.assertEqual(self.request("/v1/canvas/input", b'{"button":"UP","button":"A","seq":1}', token), 400)
        self.assertEqual(self.request("/v1/canvas/input", b'{"button":"SYSTEM","seq":1}', token), 400)
        self.assertEqual(self.request("/v1/canvas/input", b'{"button":"UP","seq":1}', token, "text/plain"), 400)
        self.assertEqual(self.request("/filesystem", b"{}", token), 404)
        self.assertEqual(self.session.snapshot()["seq"], 0)


if __name__ == "__main__":
    unittest.main()
