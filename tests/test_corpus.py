"""Regression checks for corpora with unfamiliar names and no text configuration."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from doc4cf import generate
from doc4cf import generator


class CorpusWithoutConfig(unittest.TestCase):
    def test_only_regular_tf_files_are_discovered(self):
        with TemporaryDirectory() as root:
            source = Path(root)
            (source / "word.tf").write_text("@node\n@valueType=str\n\n1\ta\n", encoding="utf-8")
            (source / "notes.md").write_text("private notes", encoding="utf-8")
            (source / "cache.npy").write_bytes(b"not a Text-Fabric feature")
            (source / "other.tf.bak").write_text("backup", encoding="utf-8")
            (source / ".cfm/1").mkdir(parents=True)
            (source / ".cfm/1/meta.json").write_text("stale cache", encoding="utf-8")

            files = generator.corpus_files(source)

            self.assertEqual(set(files), {"word"})

    def test_symlinked_feature_is_not_read(self):
        with TemporaryDirectory() as root:
            source = Path(root) / "input"
            source.mkdir()
            external = Path(root) / "external.tf"
            external.write_text("@node\n@valueType=str\n\n1\tprivate\n", encoding="utf-8")
            try:
                (source / "linked.tf").symlink_to(external)
            except OSError as exc:
                self.skipTest(f"Symlinks unavailable: {exc}")

            self.assertEqual(generator.corpus_files(source), {})

    def test_load_uses_fresh_tf_only_stage(self):
        for has_otext in (False, True):
            with self.subTest(has_otext=has_otext), TemporaryDirectory() as root:
                source = Path(root) / "input"
                output = Path(root) / "output"
                source.mkdir()
                output.mkdir()
                (source / "word.tf").write_text("original", encoding="utf-8")
                (source / ".cfm/1").mkdir(parents=True)
                (source / ".cfm/1/meta.json").write_text("stale cache", encoding="utf-8")
                (source / "cache.npy").write_bytes(b"not a Text-Fabric feature")
                (source / "notes.md").write_text("private notes", encoding="utf-8")
                files = {"word": {"kind": "node"}}
                if has_otext:
                    (source / "otext.tf").write_text("@config\n@fmt:plain={word}\n", encoding="utf-8")
                    files["otext"] = {"kind": "config"}

                seen = []

                def fake_fabric(*, locations, source=source, has_otext=has_otext, seen=seen):
                    stage = Path(locations)
                    self.assertNotEqual(stage, source)
                    self.assertEqual(sorted(p.name for p in stage.iterdir()), ["otext.tf", "word.tf"])
                    self.assertEqual((stage / "otext.tf").read_text(encoding="utf-8"),
                                     (source / "otext.tf").read_text(encoding="utf-8") if has_otext else "@config\n\n")
                    seen.append((stage, (stage / "word.tf").read_text(encoding="utf-8")))
                    return SimpleNamespace(load=lambda features: list(features))

                with patch.object(generator, "Fabric", side_effect=fake_fabric):
                    self.assertEqual(generator.load_corpus(source, files, output), ["word"])
                    (source / "word.tf").write_text("updated", encoding="utf-8")
                    self.assertEqual(generator.load_corpus(source, files, output), ["word"])

                self.assertEqual([contents for _, contents in seen], ["original", "updated"])
                self.assertNotEqual(seen[0][0], seen[1][0])
                self.assertTrue(all(not stage.exists() for stage, _ in seen))
                self.assertTrue((source / ".cfm/1/meta.json").exists())
                if not has_otext:
                    self.assertFalse((source / "otext.tf").exists())

    def test_existing_cache_cannot_override_edited_tf(self):
        with TemporaryDirectory() as root:
            source = Path(root) / "input"
            output = Path(root) / "output"
            source.mkdir()
            output.mkdir()
            (source / "otype.tf").write_text(
                "@node\n@valueType=str\n\n1-2\tword\n3\tline\n", encoding="utf-8")
            (source / "oslots.tf").write_text("@edge\n\n3\t1-2\n", encoding="utf-8")
            (source / "otext.tf").write_text("@config\n\n", encoding="utf-8")
            text = source / "text.tf"
            text.write_text("@node\n@valueType=str\n\n1\told\n2\tb\n", encoding="utf-8")

            generator.Fabric(locations=str(source)).load(["otype", "oslots", "text"])
            self.assertTrue((source / ".cfm/1/meta.json").exists())
            text.write_text("@node\n@valueType=str\n\n1\tfresh\n2\tb\n", encoding="utf-8")

            api = generator.load_corpus(source, generator.corpus_files(source), output)

            self.assertEqual(api.F.text.v(1), "fresh")

    def test_arbitrary_slot_and_text_field(self):
        with TemporaryDirectory() as root:
            source = Path(root) / "input"
            site = Path(root) / "site"
            source.mkdir()
            (source / "otype.tf").write_text(
                "@node\n@valueType=str\n@name=Inscribed objects\n\n1-3\tbead\n4\tstrand\n", encoding="utf-8")
            (source / "oslots.tf").write_text("@edge\n\n4\t1-3\n", encoding="utf-8")
            (source / "etching.tf").write_text("@node\n@valueType=str\n\na\nb\nc\n", encoding="utf-8")
            (source / "text.tf").write_text("@node\n@valueType=str\n\na\nb\nc\n", encoding="utf-8")
            generate(SimpleNamespace(corpus=source, output=site, model=None, project_home="../../index.html"))
            self.assertTrue((site / "doc4cf-logo.svg").is_file())
            for page in site.rglob("*.html"):
                prefix = "../" if page.parent.name == "features" else ""
                self.assertIn(f'<header><a class="header-logo" href="{prefix}index.html"', page.read_text(encoding="utf-8"))
            self.assertTrue((site / "features/etching.html").is_file())
            text_feature = (site / "features/text.html").read_text(encoding="utf-8")
            self.assertIn("<h1>text.tf</h1>", text_feature)
            self.assertIn('href="../../../index.html"', text_feature)
            structure = (site / "structure.html").read_text(encoding="utf-8")
            self.assertIn('class="structure-choices"', structure)
            self.assertGreater(structure.index('class="graph-download"'), structure.index('id="type-bead"'))
            self.assertIn("Inscribed objects", (site / "index.html").read_text(encoding="utf-8"))
            text = (site / "text.html").read_text(encoding="utf-8")
            self.assertIn("features/etching.html", text)
            self.assertIn("a · b · c", text)
            self.assertFalse((source / "otext.tf").exists())
            self.assertFalse((site / "features/otext.html").exists())


if __name__ == "__main__":
    unittest.main()
