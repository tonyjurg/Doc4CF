"""A failed site build must leave the published directory intact."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doc4cf.generator import generate


class StagedGeneration(unittest.TestCase):
    @staticmethod
    def mark(out, names):
        (out / ".doc4cf-output.json").write_text(
            json.dumps({"format": 1, "files": names}), encoding="utf-8")

    def test_failure_retains_previous_site(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            out.mkdir()
            (out / "index.html").write_text("previous", encoding="utf-8")
            (out / "context_manifest.json").write_text("{}", encoding="utf-8")
            self.mark(out, ["index.html", "context_manifest.json"])

            def fail(args):
                self.assertEqual((args.output / "context_manifest.json").read_text(), "{}")
                (args.output / "index.html").write_text("partial", encoding="utf-8")
                raise ValueError("bad provider reply")

            with patch("doc4cf.generator._generate_into", side_effect=fail):
                with self.assertRaisesRegex(ValueError, "bad provider reply"):
                    generate(argparse.Namespace(output=out, context_dir=Path("unused")))
            self.assertEqual((out / "index.html").read_text(), "previous")
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), ["site"])

    def test_unmarked_nonempty_output_is_rejected(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            out.mkdir()
            (out / "index.html").write_text("user page", encoding="utf-8")
            with patch("doc4cf.generator._generate_into") as build:
                with self.assertRaisesRegex(ValueError, "not a Doc4CF build"):
                    generate(argparse.Namespace(output=out))
                build.assert_not_called()
            self.assertEqual((out / "index.html").read_text(), "user page")

    def test_marked_output_with_extra_file_is_rejected(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            out.mkdir()
            (out / "index.html").write_text("previous", encoding="utf-8")
            (out / "notes.txt").write_text("mine", encoding="utf-8")
            self.mark(out, ["index.html"])
            with self.assertRaisesRegex(ValueError, "unrecognized files"):
                generate(argparse.Namespace(output=out))
            self.assertEqual((out / "notes.txt").read_text(), "mine")

    def test_success_removes_stale_generated_pages(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            out.mkdir()
            (out / "stale.html").write_text("stale", encoding="utf-8")
            self.mark(out, ["stale.html"])

            def build(args):
                (args.output / "index.html").write_text("new", encoding="utf-8")

            with patch("doc4cf.generator._generate_into", side_effect=build):
                generate(argparse.Namespace(output=out))
            self.assertEqual((out / "index.html").read_text(), "new")
            self.assertFalse((out / "stale.html").exists())
            self.assertEqual(json.loads((out / ".doc4cf-output.json").read_text())["files"], ["index.html"])
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), ["site"])


if __name__ == "__main__":
    unittest.main()
