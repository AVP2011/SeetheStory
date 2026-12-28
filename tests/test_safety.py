"""Run: python -m unittest discover -s tests   (no keys, no internet)"""
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

import main
from scripts import check_secrets, dashboard
from src import content, llm, review, sources, tts, visuals, youtube

SOURCE = [{**llm.OFFLINE_SOURCE}]


class Facts(unittest.TestCase):
    def test_good_plan_passes(self):
        self.assertEqual(sources.check_plan(llm.offline_plan(), SOURCE), [])

    def test_made_up_quote_number_and_speech_fail(self):
        plan = llm.offline_plan()
        plan.scenes[1].claims[0].quote = "A sentence that the source never contained"
        plan.scenes[2].narration = 'In 1887 he said "this changes everything forever".'
        found = " | ".join(sources.check_plan(plan, SOURCE))
        for expected in ("quote is not in source", "number 1887", "quotation not found"):
            self.assertIn(expected, found)

    def test_scene_without_claim_fails(self):
        plan = llm.offline_plan()
        plan.scenes[1].claims = []
        self.assertTrue(sources.check_plan(plan, SOURCE))

    def test_second_checker_fails_closed(self):
        plan = llm.offline_plan().model_dump()
        for verdict in ({"unsupported": ["invented"]}, {}, {"unsupported": None}):
            answers = [plan, verdict] * 3
            item = {"topic": "t", "hook": "question", "structure": "journey"}
            with mock.patch.object(llm, "_ask", side_effect=answers), \
                    mock.patch.object(llm, "providers", return_value=[1]):
                with self.assertRaises(llm.FactCheckError):
                    llm.write_plan(item, SOURCE, [])


class Allowlist(unittest.TestCase):
    def test_only_https_listed_sites(self):
        for url in ("https://www.bl.uk/x", "https://lemelson.mit.edu/x", "https://spaceplace.nasa.gov/"):
            self.assertTrue(sources.allowed(url), url)
        for url in ("http://www.bl.uk/x", "https://bl.uk.evil.com/", "https://evilbl.uk/",
                    "https://user@www.bl.uk/", "file:///etc/passwd", "https://example.com/"):
            self.assertFalse(sources.allowed(url), url)

    def test_redirect_off_the_list_is_refused(self):
        response = mock.MagicMock(status_code=302, headers={"Location": "https://example.com/"})
        response.__enter__.return_value = response
        with mock.patch.object(sources.requests, "get", return_value=response) as get:
            with self.assertRaises(ValueError):
                sources.fetch("https://www.bl.uk/x")
        self.assertEqual(get.call_count, 1)

    def test_every_queued_source_is_allowed(self):
        for topic in content.topics():
            self.assertTrue(all(sources.allowed(u) for u in topic["sources"]), topic["topic"])


class Variety(unittest.TestCase):
    def test_no_repeat_and_rotation(self):
        history = []
        for _ in content.topics():
            item = content.pick(history)
            self.assertNotIn(item["topic"], [h["topic"] for h in history])
            if history:
                self.assertNotEqual(item["hook"], history[-1]["hook"])
                self.assertNotEqual(item["structure"], history[-1]["structure"])
            history.append({k: item[k] for k in ("topic", "kind", "hook", "structure")})
        with self.assertRaises(SystemExit):
            content.pick(history)


class Licences(unittest.TestCase):
    def test_only_free_licences(self):
        for ok in ("Public domain", "CC0", "CC BY 4.0", "CC BY 2.0"):
            self.assertTrue(visuals.free_licence(ok), ok)
        for bad in ("CC BY-SA 4.0", "CC BY-NC 2.0", "CC BY-ND 4.0", "Fair use", "", "GFDL"):
            self.assertFalse(visuals.free_licence(bad), bad)

    def test_sources_survive_a_long_description(self):
        text = main.build_description("x" * 9000, [{"url": "https://www.bl.uk/a"}], [], True)
        self.assertLessEqual(len(text), 4900)
        self.assertIn("https://www.bl.uk/a", text)


class YouTube(unittest.TestCase):
    META = {"title": "t", "description": "d", "tags": []}

    def test_always_private_with_disclosures(self):
        with mock.patch.dict("os.environ", {"YOUTUBE_PRIVACY": "public", "AUTO_PUBLISH": "true"}):
            body = youtube.upload_body(self.META, synthetic=True, paid=False)
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertIs(body["status"]["containsSyntheticMedia"], True)
        self.assertIs(body["paidProductPlacementDetails"]["hasPaidProductPlacement"], False)


def make_video(root, **meta):
    folder = Path(root) / "20260101-000000"
    folder.mkdir()
    base = {"title": "<b>t</b>", "thumbnail": "thumbnail.png", "offline": False, "has_ai_visuals": True}
    (folder / "meta.json").write_text(json.dumps({**base, **meta}))
    (folder / "video.mp4").write_bytes(b"0123456789")
    return folder


class Review(unittest.TestCase):
    def test_approval_rules(self):
        with tempfile.TemporaryDirectory() as root:
            folder = make_video(root)
            with mock.patch.object(youtube, "upload", return_value=("abc", [])) as upload, \
                    mock.patch.object(review, "_prune_cache"):
                with self.assertRaises(ValueError):
                    review.approve(folder)  # AI pictures and no answer
                upload.assert_not_called()
                review.approve(folder, synthetic=False)
                with self.assertRaises(ValueError):
                    review.approve(folder, synthetic=False)  # twice
                self.assertEqual(upload.call_count, 1)

    def test_rejected_and_offline_never_upload(self):
        for meta, reject in (({}, True), ({"offline": True}, False)):
            with tempfile.TemporaryDirectory() as root, mock.patch.object(youtube, "upload") as upload:
                folder = make_video(root, **meta)
                if reject:
                    review.reject(folder)
                with self.assertRaises(ValueError):
                    review.approve(folder, synthetic=False)
                upload.assert_not_called()


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = make_video(self.tmp.name)
        patch = mock.patch.object(dashboard, "OUTPUT", Path(self.tmp.name))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)
        server = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def request(self, method, path, body=None, **headers):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def test_page_video_and_guards(self):
        status, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Approve and upload as private", page)
        self.assertNotIn(b"<b>t</b>", page)
        status, data = self.request("GET", "/file?f=20260101-000000&n=video.mp4", Range="bytes=2-4")
        self.assertEqual((status, data), (206, b"234"))
        for path in ("/file?f=..&n=video.mp4", "/file?f=20260101-000000&n=meta.json"):
            self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("GET", "/", Host="evil.example")[0], 403)
        forged = urlencode({"token": "guess", "folder": "20260101-000000"})
        self.assertEqual(self.request("POST", "/reject", forged)[0], 403)
        self.assertEqual(review.read(self.folder)["status"], "pending")
        real = urlencode({"token": dashboard.TOKEN, "folder": "20260101-000000"})
        self.assertEqual(self.request("POST", "/reject", real)[0], 200)
        self.assertEqual(review.read(self.folder)["status"], "rejected")


class Voice(unittest.TestCase):
    def test_one_failure_moves_the_whole_video_to_backup(self):
        with mock.patch.object(tts, "_edge", side_effect=[[], OSError("down")]), \
                mock.patch.object(tts, "_load_kokoro", return_value="engine"), \
                mock.patch.object(tts, "_kokoro", return_value=[]) as backup:
            _, name = tts.narrate(["a", "b"], ["1", "2"])
        self.assertEqual(backup.call_count, 2)
        self.assertIn("Kokoro", name)


class Secrets(unittest.TestCase):
    def test_repo_is_clean(self):
        self.assertEqual(check_secrets.run(), 0)


if __name__ == "__main__":
    unittest.main()
