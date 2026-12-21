import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yatta


def transcode(duration=20):
    return {"transcodedSha256": "hash", "transcodedInfo": {
        "duration": duration, "fileSize": 42, "format": "mp3", "channels": "stereo"}}


class BatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ["10.mp3", "2.MP3", "2.png", ".hidden.mp3", "notes.txt"]:
            (self.root / name).write_bytes(name.encode())
        self.source = self.root / "playlist.json"
        self.manifest = {"title": "Space", "tracks": [
            {"file": "10.mp3", "icon": "2.png", "title": "Launch"},
            {"file": "2.MP3", "icon": "2.png"}]}
        self.source.write_text(json.dumps(self.manifest))
        for name in ["access_token", "upload_audio", "request_json"]:
            mock = patch.object(yatta, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.access_token.return_value = "token"
        self.upload_audio.return_value = transcode()
        self.request_json.side_effect = self.api
        self.saved = []
        self.cards = []

    def api(self, url, **kwargs):
        if url.endswith("/content/mine"):
            return {"cards": self.cards}
        if "/displayIcons/" in url:
            return {"displayIcon": {"mediaId": "custom"}}
        self.assertEqual(url, yatta.API_URL + "/content")
        self.saved.append(kwargs["body"])
        return {"card": {"cardId": "abcde", "title": "Space"}}

    def publish(self):
        yatta.publish_batch(*yatta.load_manifest(self.source), self.root / "session")

    def test_offline_folder_preview_round_trip(self):
        out = io.StringIO()
        with patch.object(sys, "argv", ["yatta", "batch", str(self.root), "--dry-run",
                                        "--title", "Space"]), redirect_stdout(out):
            self.assertEqual(yatta.main(), 0)
        self.access_token.assert_not_called()
        self.request_json.assert_not_called()
        self.source.write_text(out.getvalue())
        self.publish()
        chapters = self.saved[0]["content"]["chapters"]
        self.assertEqual([c["title"] for c in chapters], ["2", "10"])
        self.assertEqual(chapters[1]["display"]["icon16x16"], yatta.DEFAULT_ICON)

    def test_manifest_order_icons_totals_and_single_save(self):
        self.publish()
        self.assertEqual(len(self.saved), 1)
        card = self.saved[0]
        chapters = card["content"]["chapters"]
        self.assertEqual([c["title"] for c in chapters], ["Launch", "2"])
        self.assertEqual([c["overlayLabel"] for c in chapters], ["1", "2"])
        for chapter in chapters:
            self.assertEqual(chapter["display"], {"icon16x16": "yoto:#custom"})
            self.assertEqual(chapter["tracks"][0]["display"], chapter["display"])
        self.assertEqual(card["metadata"]["media"]["duration"], 40)
        self.assertEqual(card["metadata"]["media"]["fileSize"], 84)
        uploads = [c for c in self.request_json.call_args_list if "image_upload" in c.kwargs]
        self.assertEqual(len(uploads), 1)
        self.assertEqual(uploads[0].kwargs["image_upload"], ("image/png", b"2.png"))

    def test_bad_last_track_fails_before_auth(self):
        for bad in [{"icon": "missing.gif"}, {"file": "../outside.mp3"}, {"title": " "},
                    {"icons": "2.png"}, {"file": "10.mp3", "title": "Launch"}]:
            self.manifest["tracks"][1] = {"file": "2.MP3", **bad}
            self.source.write_text(json.dumps(self.manifest))
            with self.assertRaisesRegex(yatta.YattaError, "Track 2"):
                self.publish()
        self.access_token.assert_not_called()

    def test_invalid_manifest(self):
        for value in ["{", "null", '{"title":"X","tracks":[]}',
                      json.dumps({"title": "X", "tracks": [{}] * 101})]:
            self.source.write_text(value)
            with self.assertRaises(yatta.YattaError):
                self.publish()

    def test_duplicate_title_stops_before_upload(self):
        self.cards.append({"title": "SPACE"})
        with self.assertRaisesRegex(yatta.YattaError, "already exists"):
            self.publish()
        self.upload_audio.assert_not_called()

    def test_failed_second_upload_never_saves(self):
        self.upload_audio.side_effect = [transcode(), yatta.YattaError("failed")]
        with self.assertRaisesRegex(yatta.YattaError, "Track 2"):
            self.publish()
        self.assertFalse(self.saved)

    def test_single_create_and_duplicate_append(self):
        path = self.root / "10.mp3"
        yatta.publish_recording(path, "token", title="Space", track_title=None)
        self.cards.append({"title": "Space", "cardId": "abcde"})
        with patch.object(yatta, "get_playlist", return_value={"card": self.saved[0]}):
            yatta.publish_recording(path, "token", title=None, track_title=None, card_id="abcde")
        self.assertEqual(self.upload_audio.call_count, 1)
        self.assertEqual(len(self.saved), 1)

    def test_total_duration_limit(self):
        card = yatta.new_card("Space")
        for i in range(5):
            yatta.add_chapter(card, str(i), str(i), transcode(3600))
        with self.assertRaisesRegex(yatta.YattaError, "playlist limits"):
            yatta.add_chapter(card, "6", "6", transcode(1))
