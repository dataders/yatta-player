"""Offline checks for the personal Yoto skill."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "skills/yoto-cards/scripts"))
import plan
import publish


class Cards(unittest.TestCase):
    def test_balance(self):
        def tracks(n):
            return [dict(seconds=3500, bytes=50000000, number=k + 1) for k in range(n)]

        self.assertEqual(plan.split(tracks(8)), [4, 8])
        self.assertEqual(plan.split(tracks(12)), [4, 8, 12])
        self.assertEqual(
            plan.split([dict(seconds=1, bytes=4, number=i + 1) for i in range(102)]),
            [51, 102],
        )
        self.assertEqual(
            plan.split(
                [dict(seconds=1, bytes=99000000, number=i + 1) for i in range(6)]
            ),
            [3, 6],
        )
        self.assertEqual(
            plan.split([dict(seconds=5, bytes=40, number=None)] + tracks(1)), [2]
        )

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        Path("cache").mkdir()
        for file in ["track.mp3", "icon.png", "cover.jpg"]:
            Path(file).write_bytes(file.encode())
        self.jobs = [
            (
                {
                    "title": "Test",
                    "tracks": [dict(title="One", file="track.mp3", icon="icon.png")],
                },
                Path("cover.jpg"),
                Path("part1.receipt"),
            )
        ]
        for obj, func, result in [
            (publish, "token", "mock"),
            (publish, "library", []),
            (
                publish.y,
                "upload_audio",
                dict(
                    transcodedSha256="a",
                    transcodedInfo=dict(duration=1, fileSize=100, format="opus"),
                ),
            ),
            (publish.y, "upload_icon", "yoto:#i"),
            (
                publish.y,
                "request_json",
                dict(coverImage=dict(mediaUrl="https://example.org/img")),
            ),
            (publish.y, "save_card", ("abcde", "Test")),
            (publish.y, "get_playlist", {}),
        ]:
            p = patch.object(obj, func, return_value=result)
            setattr(self, func, p.start())
            self.addCleanup(p.stop)

    def test_resume(self):
        self.upload_icon.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            publish.publish(self.jobs)
        self.save_card.assert_not_called()
        self.upload_icon.side_effect = None
        self.get_playlist.side_effect = lambda *args: {
            "card": dict(self.save_card.call_args.args[0], cardId="abcde")
        }
        publish.publish(self.jobs)
        publish.publish(self.jobs)
        self.upload_audio.assert_called_once()
        self.save_card.assert_called_once()
        self.assertEqual(json.loads(Path("part1.receipt").read_text())["id"], "abcde")
        self.get_playlist.side_effect = lambda *args: {
            "card": dict(self.save_card.call_args.args[0], cardId="wrong")
        }
        with self.assertRaisesRegex(ValueError, "Verification"):
            publish.publish(self.jobs)

    def test_duplicate(self):
        self.library.return_value = [{"title": "TEST"}]
        with self.assertRaises(publish.y.YattaError):
            publish.publish(self.jobs)
        self.upload_audio.assert_not_called()

    def test_uncertain_save(self):
        self.save_card.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            publish.publish(self.jobs)
        with self.assertRaisesRegex(ValueError, "Uncertain"):
            publish.publish(self.jobs)
        self.save_card.assert_called_once()
