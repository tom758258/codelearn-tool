"""Focused Help generation and publication checks using isolated fixtures."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import generate_help as helpgen


class HelpTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.template = (helpgen.ROOT / "docs/help/template.html").read_text(encoding="utf-8")
        self.source = "# Help & <literal>\n\n## Section\n\n### 重複\n\n### 重複\n\n"
        # Use a literal escaped heading instead of an unknown raw element.
        self.source = self.source.replace("<literal>", "&lt;literal&gt;")
        for lang in helpgen.NAMES:
            suffix = ".zh-TW" if lang == "zh-TW" else ""
            path = self.root / f"docs/desktop/USER_GUIDE{suffix}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Handbook\n\n" + "\n\n".join(f"## {i} chapter" for i in range(17)), encoding="utf-8")
        (self.root / "docs/help").mkdir()
        (self.root / "docs/help/template.html").write_text(self.template, encoding="utf-8")
        (self.root / "docs/help/help.css").write_text(":root { color: black; }", encoding="utf-8")
        self.output = self.root / "apps/desktop/public/help"
        self.preview = self.root / ".tmp_tests/generated_help"
        for name, value in (("ROOT", self.root), ("OUTPUT", self.output), ("PREVIEW", self.preview)):
            override = patch.object(helpgen, name, value)
            override.start()
            self.addCleanup(override.stop)

    def call(self, *args):
        with patch("sys.argv", ["generate_help.py", *args]):
            helpgen.main()

    def test_markdown_and_unique_anchors(self):
        source = self.source + "\nA paragraph.\n\n```c\n    if (x < 3 && y > 0) { }\n```\n\n| A | B |\n| --- | --- |\n| one | two |\n\n- item\n\n[Within](#section)\n"
        page = helpgen.render(source, "zh-TW", self.template)
        self.assertIn('<title>Help &amp; &lt;literal&gt;</title>', page)
        self.assertIn('<html lang="zh-TW">', page)
        self.assertIn('id="重複"', page)
        self.assertIn('id="重複_1"', page)
        self.assertIn('    if (x &lt; 3 &amp;&amp; y &gt; 0)', page)
        for item in ("<p>A paragraph.", "<table>", "<ul>", 'href="#section"', 'id="toc"', 'id="help-content"'):
            self.assertIn(item, page)

    def test_title_and_template_failures(self):
        for source in ["## missing", "# one\n\n# two", "#"]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                helpgen.render(source, "en", self.template)
        for template in [self.template.replace("{{title}}", ""), self.template + "{{title}}", self.template + "{{unexpected}}", self.template + "{{other-token}}"]:
            with self.subTest(template=template[-50:]), self.assertRaises(ValueError):
                helpgen.render("# Guide", "en", template)

    def test_reject_all_navigation_and_resources_except_valid_anchor(self):
        cases = [
            "[language](desktop.zh-TW.html)", "[source](USER_GUIDE.md)",
            "[external](https://example.invalid)", "<https://example.invalid>",
            "[reference][r]\n\n[r]: https://example.invalid",
            '<a href="desktop.html">English</a>', '<a href="#section" hreflang="en">English</a>',
            '<div class="help-languages">switch</div>', '![photo](a.png)', '<img src="remote.png">',
            '<iframe src="https://example.invalid"></iframe>', '<script>alert(1)</script>',
            '<p onclick="alert(1)">bad</p>', "[bad](#unknown)", "</main>", "<h2>No anchor</h2>",
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                helpgen.render("# Guide\n\n## Section\n\n" + case, "en", self.template)
        page = helpgen.render("# Guide\n\n## Section\n\nhttps://example.invalid and `https://example.invalid`\n\n[good](#section)", "en", self.template)
        self.assertIn("https://example.invalid", page)
        self.assertNotIn('href="https:', page)
        self.assertIn('href="#section"', page)
        literal = helpgen.render("# Guide\n\n```text\n{{literal}}\n```", "en", self.template)
        self.assertIn("{{literal}}", literal)

    def test_preview_modes_and_failure_preserves_previous(self):
        self.call()
        default = self.preview / "desktop"
        self.assertEqual(set(path.name for path in default.iterdir()), set(helpgen.FILES))
        self.assertFalse(self.output.exists())
        destination = self.root / "custom" / "desktop"
        destination.mkdir(parents=True)
        (destination / "unrelated.txt").write_text("preserve me")
        self.call("--output-dir", str(destination.parent))
        before = {file.name: file.read_bytes() for file in destination.iterdir()}
        self.call("--output-dir", str(destination.parent))
        self.assertEqual(before, {file.name: file.read_bytes() for file in destination.iterdir()})
        (self.root / "docs/desktop/USER_GUIDE.zh-TW.md").write_text("missing title")
        with self.assertRaises(SystemExit) as raised:
            self.call("--output-dir", str(destination.parent))
        self.assertEqual(raised.exception.code, 1)
        self.assertEqual(before, {file.name: file.read_bytes() for file in destination.iterdir()})
        self.assertFalse(self.output.exists())

    def test_link_destination_never_changes_target(self):
        target = self.root / "target"
        target.mkdir()
        protected = target / "desktop.html"
        protected.write_text("protected")
        output = self.root / "custom"
        try:
            output.symlink_to(target, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"Creating symlinks is unavailable: {error}")
        with self.assertRaises(SystemExit):
            self.call("--output-dir", str(output))
        self.assertEqual(protected.read_text(), "protected")
        output.unlink()
        (output / "desktop").mkdir(parents=True)
        (output / "desktop" / "desktop.html").symlink_to(protected)
        with self.assertRaises(SystemExit):
            self.call("--output-dir", str(output))
        self.assertEqual(protected.read_text(), "protected")

    def test_write_check_detects_without_modifying(self):
        self.call("--write")
        self.assertEqual(set(path.name for path in self.output.iterdir()), set(helpgen.FILES))
        self.call("--check")
        for name, lang in zip(helpgen.NAMES.values(), helpgen.NAMES):
            text = (self.output / name).read_text()
            self.assertIn(f'<html lang="{lang}">', text)
            self.assertEqual(text.count("<h2 id="), 17)
            self.assertIn(helpgen.WARNING, text)
        path = self.output / "desktop.html"
        original = path.read_bytes()
        path.write_bytes(original.replace(b"\n", b"\r\n"))
        self.call("--check")
        path.write_text("tampered")
        with self.assertRaises(SystemExit):
            self.call("--check")
        self.assertEqual(path.read_text(), "tampered")
        self.call("--write")
        self.assertEqual(path.read_bytes(), original)
        path.unlink()
        with self.assertRaises(SystemExit):
            self.call("--check")
        self.assertFalse(path.exists())
        self.call("--write")
        for name in ("old.html", "old.css"):
            old = self.output / name
            old.write_text("old")
            with self.assertRaises(SystemExit):
                self.call("--check")
            self.assertEqual(old.read_text(), "old")
            old.unlink()
        self.call("--check")

    def test_mutually_exclusive_flags(self):
        for args in [("--write", "--check"), ("--write", "--output-dir", str(self.root)), ("--check", "--output-dir", str(self.root))]:
            with self.subTest(args=args), self.assertRaises(SystemExit) as raised:
                self.call(*args)
            self.assertEqual(raised.exception.code, 2)
        self.assertFalse(self.output.exists())

    def test_publication_rollback_on_replacement_failure(self):
        self.call("--write")
        old = {file.name: file.read_bytes() for file in self.output.iterdir()}
        source = self.root / "docs/desktop/USER_GUIDE.md"
        source.write_text(source.read_text().replace("Handbook", "New title"))
        replace = Path.replace

        def fail(file, destination):
            if file.name == "desktop.zh-TW.html" and file.parent.name.startswith(".help-stage-"):
                raise OSError("injected install failure")
            return replace(file, destination)

        with patch.object(Path, "replace", fail), self.assertRaises(OSError):
            helpgen.publish(self.output, exact=True)
        self.assertEqual(old, {file.name: file.read_bytes() for file in self.output.iterdir()})


if __name__ == "__main__":
    unittest.main()
