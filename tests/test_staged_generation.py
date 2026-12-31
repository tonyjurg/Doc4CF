"""A failed site build must leave the published directory intact."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from doc4cf.generator import generate


class StagedGeneration(unittest.TestCase):
    def test_failure_retains_previous_site(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            out.mkdir()
            (out / "index.html").write_text("previous", encoding="utf-8")
            (out / "context_manifest.json").write_text("{}", encoding="utf-8")

            def fail(args):
                self.assertEqual((args.output / "context_manifest.json").read_text(), "{}")
                (args.output / "index.html").write_text("partial", encoding="utf-8")
                raise ValueError("bad provider reply")

            with patch("doc4cf.generator._generate_into", side_effect=fail):
                with self.assertRaisesRegex(ValueError, "bad provider reply"):
                    generate(argparse.Namespace(output=out))
            self.assertEqual((out / "index.html").read_text(), "previous")
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), ["site"])

    def test_success_updates_site_and_preserves_other_files(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            out.mkdir()
            (out / "stale.html").write_text("stale", encoding="utf-8")

            def build(args):
                (args.output / "index.html").write_text("new", encoding="utf-8")

            with patch("doc4cf.generator._generate_into", side_effect=build):
                generate(argparse.Namespace(output=out))
            self.assertEqual((out / "index.html").read_text(), "new")
            self.assertEqual((out / "stale.html").read_text(), "stale")
            self.assertEqual(sorted(path.name for path in Path(tmp).iterdir()), ["site"])


if __name__ == "__main__":
    unittest.main()
