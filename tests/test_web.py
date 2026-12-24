"""The page's local server, over real requests: what it answers, and what it refuses."""

import http.client
import json
import os
import re
import tempfile
import threading
import unittest
from unittest import mock
from urllib.parse import quote

import made_up
from leonida_forge import package
from leonida_forge.web import actions, server, views


class WebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.env = mock.patch.dict(os.environ, {"LEONIDA_HOME": cls.home.name})
        cls.env.start()
        cls.httpd = server.Server(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        cls.home.cleanup()

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request(method, path, body, headers)
            r = c.getresponse()
            return r.status, r.headers, r.read()
        finally:
            c.close()

    def get(self, path):
        code, _, data = self.ask("GET", path)
        return code, json.loads(data)

    def post(self, path, body, **headers):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        code, _, out = self.ask("POST", path, data, **{"X-Token": server.TOKEN, **headers})
        return code, json.loads(out)

    # ---------------------------------------------------------------- the page and its files
    def test_page_and_files(self):
        code, headers, data = self.ask("GET", "/")
        page = data.decode()
        self.assertEqual(code, 200)
        self.assertIn(server.TOKEN, page)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        for name in re.findall(r'(?:src|href)="([a-z-]+\.(?:js|css|svg))"', page) + ["dom.js", "pages.js", "guide.js", "fonts/barlow-latin-400.woff2"]:
            self.assertEqual(self.ask("GET", "/" + name)[0], 200, name)

    def test_nothing_else_is_served(self):
        for path in ("/../server.py", "/..%2fserver.py", "/fonts/../../server.py", "/index.html", "/fonts/OFL.txt", "/api/nothing", "/static/app.js"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)

    # ---------------------------------------------------------------- who may ask
    def test_other_websites_are_refused(self):
        body = b"{}"
        self.assertEqual(self.ask("POST", "/api/demo", body)[0], 403)                                      # no token
        self.assertEqual(self.ask("POST", "/api/demo", body, **{"X-Token": "guess"})[0], 403)
        self.assertEqual(self.ask("POST", "/api/demo", body, **{"X-Token": server.TOKEN, "Origin": "https://example.com"})[0], 403)
        self.assertEqual(self.ask("POST", "/api/demo", body, **{"X-Token": server.TOKEN, "Host": "evil.example"})[0], 403)
        self.assertEqual(self.ask("GET", "/", None, **{"Host": "evil.example:%d" % self.port})[0], 403)
        self.assertEqual(self.ask("POST", "/api/demo", body, **{"X-Token": server.TOKEN, "Origin": "http://127.0.0.1:%d" % self.port})[0], 200)

    # ---------------------------------------------------------------- a whole visit
    def test_open_edit_undo_export(self):
        code, save = self.post("/api/open?name=" + quote("my save.zip"), made_up.decrypted_zip(13))
        self.assertEqual((code, save["slot"], save["title"], save["changes"]), (200, 13, "Slot 13", 0))
        for name in views.SECTIONS:
            self.assertEqual(self.get("/api/section?id=%s&name=%s" % (save["id"], name))[0], 200, name)
        rows = self.get("/api/section?id=%s&name=quick" % save["id"])[1]["rows"]
        for n, r in enumerate(rows, 1):
            code, d = self.post("/api/do", {"id": save["id"], "action": r["action"], "args": r["args"]})
            self.assertEqual((code, d["save"]["changes"]), (200, n), (r["title"], d))
            self.assertFalse([f for f in d["save"]["findings"] if f["severity"] == "error"])
        after = self.get("/api/section?id=%s&name=quick" % save["id"])[1]["rows"]
        self.assertEqual([r["left"] for r in after], [0] * len(rows))
        code, d = self.post("/api/do", {"id": save["id"], "action": "fill", "args": {}})
        self.assertEqual((code, d["change"]), (200, None))                       # nothing left to fill
        self.assertEqual(self.post("/api/undo", {"id": save["id"]})[1]["save"]["changes"], len(rows) - 1)
        code, headers, data = self.ask("POST", "/api/export", json.dumps({"id": save["id"], "slot": 2}).encode(), **{"X-Token": server.TOKEN})
        self.assertEqual((code, headers["X-File-Name"]), (200, "SARC0002_edited.zip"))
        self.assertIn("sdimg_SAVEDATASARC0002/SARC0002", package.read_zip(data))
        self.assertEqual(self.post("/api/start-over", {"id": save["id"]})[1]["save"]["changes"], 0)
        self.assertIn(save["id"], [s["id"] for s in self.get("/api/start")[1]["saves"]])
        self.assertNotIn(save["id"], [s["id"] for s in self.post("/api/forget", {"id": save["id"]})[1]["saves"]])

    def test_every_list_opens(self):
        i = self.post("/api/demo", {})[1]["id"]
        car = [c for g in self.get("/api/section?id=%s&name=cars" % i)[1]["groups"] for c in g["cars"] if c["parts"]][0]
        for q in ("what=parts&car=%d" % car["key"], "what=garments&who=lucia&want=missing", "what=garments&who=jason&want=owned", "what=items&find=ammo",
                  "what=stats&find=money", "what=blocks", "what=compare"):
            code, d = self.get("/api/look?id=%s&%s" % (i, q))
            self.assertEqual(code, 200, (q, d))
            self.assertTrue(any(d.values()) or q == "what=compare", q)

    def test_choosing_a_slot(self):
        z = made_up.decrypted_zip(2, 13)
        code, d = self.post("/api/open?name=x.zip", z)
        self.assertEqual((code, [c["number"] for c in d["choose"]]), (200, [2, 13]))
        self.assertEqual(self.post("/api/open?name=x.zip&slot=SARC0002", z)[1]["slot"], 2)

    def test_mistakes_get_an_explanation(self):
        i = self.post("/api/demo", {})[1]["id"]
        for action, args in (("bank", {"amount": "lots"}), ("bank", {"amount": "999999999"}), ("plate", {"key": 1, "text": "ABC DEF"}), ("nothing", {}),
                             ("item", {"who": "nobody"}), ("hair", {"who": "lucia", "id": "00000001"}), ("outfit_build", {"who": "lucia"}), ("recipe", {"text": "bank"}),
                             ("car_add", {"model": "00000001"}), ("bank", None), ("position", {"x": "a", "y": 1, "z": 1})):
            code, d = self.post("/api/do", {"id": i, "action": action, "args": args})
            self.assertEqual(code, 400, (action, args, d))
            self.assertTrue(d["error"])
        self.assertEqual(self.get("/api/save?id=" + i)[1]["changes"], 0)
        self.assertEqual(self.get("/api/save?id=../../etc")[0], 400)
        self.assertEqual(self.post("/api/open?name=x", b"not a save")[0], 400)
        self.assertEqual(self.post("/api/do", b"[1]")[0], 400)

    def test_a_second_start_finds_the_first(self):
        self.assertEqual(server._running(self.port), server.__version__)
        self.assertEqual(server.start(self.port), (None, self.port))

    # ---------------------------------------------------------------- the edits themselves
    def test_every_edit_has_a_test_status(self):
        self.assertLessEqual({*actions.ACTIONS, "gun_kit"}, set(actions.STATUS))
        self.assertLessEqual(set(actions.STATUS.values()), {"yes", "same", "no", ""})


if __name__ == "__main__":
    unittest.main()
