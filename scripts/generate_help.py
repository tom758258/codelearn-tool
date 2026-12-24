"""Generate, preview or verify CodeLearn's two offline Desktop Help pages."""

import argparse
import html
import os
import re
import shutil
import stat
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from urllib.parse import unquote

import markdown
from markdown.extensions.toc import TocExtension, slugify_unicode

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "apps/desktop/public/help"
PREVIEW = ROOT / ".tmp_tests/generated_help"
NAMES = {"en": "desktop.html", "zh-TW": "desktop.zh-TW.html"}
FILES = (*NAMES.values(), "help.css")
TOKENS = ("{{lang}}", "{{title}}", "{{content}}")
WARNING = "<!-- Generated file. Do not edit directly. -->"


class GuideContent(HTMLParser):
    """Validate the rendered content, including Markdown's raw-HTML passthrough."""

    TAGS = {
        "h1", "h2", "h3", "h4", "h5", "h6", "p", "pre", "code",
        "a", "em", "strong", "ul", "ol", "li", "blockquote", "hr", "br",
        "table", "thead", "tbody", "tr", "th", "td",
    }

    def __init__(self):
        super().__init__()
        self.ids = set()
        self.anchors = []
        self.titles = []
        self.in_title = False
        self.h2_count = 0

    def handle_starttag(self, tag, attrs):
        if tag not in self.TAGS:
            raise ValueError(f"Unsupported Help content element: {tag}")
        attr = dict(attrs)
        if len(attr) != len(attrs):
            raise ValueError("Duplicate Help element attribute")
        for key, value in attr.items():
            if key == "id" and tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                if not value or value in self.ids:
                    raise ValueError(f"Invalid or duplicate Help anchor: {value}")
                self.ids.add(value)
            elif key == "href" and tag == "a" and value and value.startswith("#"):
                self.anchors.append(unquote(value[1:]))
            elif key == "class" and tag == "code" and re.fullmatch(r"language-[\w+-]+", value or ""):
                pass
            elif key == "style" and tag in {"th", "td"} and re.fullmatch(r"text-align: (left|right|center);?", value or ""):
                pass
            elif key == "start" and tag == "ol" and re.fullmatch(r"\d+", value or ""):
                pass
            else:
                raise ValueError(f"Unsupported or unsafe Help attribute: {tag} {key}={value}")
        if tag == "a" and "href" not in attr:
            raise ValueError("Help links must point to an existing page anchor")
        if tag in {"h2", "h3"} and "id" not in attr:
            raise ValueError("Help chapter headings must have an anchor")
        if tag == "h1":
            self.titles.append("")
            self.in_title = True
        if tag == "h2":
            self.h2_count += 1

    def handle_endtag(self, tag):
        if tag not in self.TAGS:
            raise ValueError(f"Unsupported Help content element: {tag}")
        if tag == "h1":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.titles[-1] += data

    def validate(self):
        if len(self.titles) != 1 or not self.titles[0].strip():
            raise ValueError("Help source needs exactly one nonempty H1 title")
        for anchor in self.anchors:
            if anchor not in self.ids:
                raise ValueError(f"Unknown Help page anchor: {anchor}")


def render(source, lang, template, *, expected_chapters=None):
    if lang not in NAMES:
        raise ValueError("Unsupported Help locale")
    if any(template.count(token) != 1 for token in TOKENS):
        raise ValueError("Template must contain all Help tokens exactly once")
    if set(re.findall(r"\{\{[^{}\r\n]+\}\}", template)) != set(TOKENS):
        raise ValueError("Unexpanded template placeholder in Help output")
    content = markdown.markdown(source, extensions=[
        "fenced_code", "tables", "sane_lists", TocExtension(slugify=slugify_unicode),
    ])
    guide = GuideContent()
    guide.feed(content)
    guide.close()
    guide.validate()
    if expected_chapters is not None and guide.h2_count != expected_chapters:
        raise ValueError(f"Expected {expected_chapters} Help chapters, got {guide.h2_count}")
    values = {"{{lang}}": html.escape(lang), "{{title}}": html.escape(guide.titles[0]), "{{content}}": content}
    result = re.sub(r"\{\{\w+\}\}", lambda match: values.get(match[0], match[0]), template)
    if not result.startswith("<!DOCTYPE html>\n"):
        raise ValueError("Invalid Help template document")
    for marker in (f'<html lang="{lang}">', 'id="toc"', 'id="toc-title"', 'id="help-content"'):
        if result.count(marker) != 1:
            raise ValueError(f"Help navigation or language is invalid: {marker}")
    return result.replace("<!DOCTYPE html>\n", f"<!DOCTYPE html>\n{WARNING}\n", 1)


def generate_bundle(destination):
    template = (ROOT / "docs/help/template.html").read_text(encoding="utf-8")
    destination.mkdir(parents=True, exist_ok=True)
    for lang, name in NAMES.items():
        suffix = ".zh-TW" if lang == "zh-TW" else ""
        source = (ROOT / f"docs/desktop/USER_GUIDE{suffix}.md").read_text(encoding="utf-8")
        (destination / name).write_text(
            render(source, lang, template, expected_chapters=17), encoding="utf-8", newline="\n"
        )
    css = (ROOT / "docs/help/help.css").read_text(encoding="utf-8")
    if re.search(r"\burl\s*\(|@import\b", css, re.I):
        raise ValueError("Help CSS must not load additional resources")
    (destination / "help.css").write_text(
        "/* Generated; do not edit directly. */\n" + css, encoding="utf-8", newline="\n"
    )


def is_link(path):
    try:
        attributes = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(attributes, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def safe_directory(path):
    # Do not resolve through aliases: even an intermediate symlink/junction may
    # redirect publication outside its requested directory.
    path = Path(os.path.abspath(path))
    for component in (*reversed(path.parents), path):
        if is_link(component):
            raise ValueError(f"Help output path contains a link: {component}")
        if component.exists() and not component.is_dir():
            raise ValueError(f"Help output is not a directory: {component}")
    return path


def inspect_output(output, *, exact=False):
    safe_directory(output)
    if not output.exists():
        return
    for entry in output.iterdir():
        if entry.name in FILES:
            if is_link(entry) or not entry.is_file():
                raise ValueError(f"Help output must be a regular file: {entry.name}")
        elif exact:
            raise ValueError(f"Unexpected Help output: {entry.name}")


def publish(output, *, exact=False):
    output = safe_directory(output)
    inspect_output(output, exact=exact)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Keep formal recovery data outside Vite's public directory, so an
    # interrupted publication cannot accidentally bundle an old backup.
    stage_parent = safe_directory(ROOT / ".tmp_tests/help-publication") if exact else output.parent
    stage_parent.mkdir(parents=True, exist_ok=True)
    # Generate and validate both pages before touching any previous output.
    stage = Path(mkdtemp(prefix=".help-stage-", dir=stage_parent))
    keep_stage = False
    try:
        generate_bundle(stage)
        inspect_output(output, exact=exact)
        output.mkdir(exist_ok=True)
        backup = stage / "previous"
        backup.mkdir()
        installed = []
        saved = []
        try:
            for name in FILES:
                target = output / name
                if target.exists():
                    target.replace(backup / name)
                    saved.append(name)
                (stage / name).replace(target)
                installed.append(name)
        except OSError as error:
            failures = []
            # Restore over a newly published file directly. If a restoration
            # fails, keep both any installed file and its previous bytes.
            # Independent restorations must still be attempted.
            for name in saved:
                try:
                    (backup / name).replace(output / name)
                except OSError as restore_error:
                    failures.append(f"restore {name}: {restore_error}")
            for name in installed:
                if name not in saved:
                    try:
                        (output / name).unlink()
                    except OSError as remove_error:
                        failures.append(f"remove new {name}: {remove_error}")
            if failures:
                # An automatically removed temporary directory would destroy
                # the only remaining previous versions on a double failure.
                keep_stage = True
                raise OSError(
                    f"Help publication failed: {error}; rollback incomplete: "
                    f"{'; '.join(failures)}. Inspect {output}; "
                    f"recovery files retained in {stage} (previous/ contains "
                    "any unrestored original files)."
                ) from error
            raise
    finally:
        if not keep_stage:
            shutil.rmtree(stage)


def check():
    inspect_output(OUTPUT, exact=True)
    with TemporaryDirectory(prefix="codelearn-help-") as temporary:
        generated = Path(temporary)
        generate_bundle(generated)
        for name in FILES:
            path = OUTPUT / name
            if not path.is_file() or path.read_text(encoding="utf-8") != (generated / name).read_text(encoding="utf-8"):
                raise ValueError(f"Help bundle is out of sync: {name}; run python scripts/generate_help.py --write")
    print("Desktop Help is synchronized and verified.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Verify tracked assets without changing them")
    group.add_argument("--write", action="store_true", help="Update the three tracked Help assets")
    group.add_argument("--output-dir", type=Path, help="Preview under the specified root's desktop directory")
    args = parser.parse_args()
    try:
        if args.check:
            check()
        elif args.write:
            publish(OUTPUT, exact=True)
        else:
            publish((args.output_dir if args.output_dir is not None else PREVIEW) / "desktop")
    except (ValueError, OSError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
