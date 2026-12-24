"""Focused verification of the bundled C foundations course (not app regression)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

# Every curriculum check is a Python assertion; optimization must not turn
# structure, compilation, output or exit-code validation into a false PASS.
if not __debug__:
    raise RuntimeError("Curriculum verification requires Python assertions enabled; disable optimization")

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "courses" / "c-foundations"
EXPECTED = {
    "c01-first-program": ("", "Hello, C!\n"),
    "c02-types-variables": ("", "Count: 3\nPrice: 12.5\nLevel: A\n"),
    "c03-expressions": ("", "Integer: 3\nFloating: 3.5\n"),
    "c04-input-output": ("12 8\n", "Sum: 20\n"),
    "c05-conditions": ("", "Grade: B\n"),
    "c06-loops": ("", "Sum 1..5: 15\n"),
    "c07-functions": ("", "Square of 4: 16\n"),
    "c08-arrays": ("", "Total: 36\nMax: 12\n"),
    "c09-characters-strings": ("", "Length: 3\nEqual: no\n"),
    "c10-pointers": ("", "Before: 3 7\nAfter: 7 3\n"),
    "c11-arrays-pointers": ("", "Sum: 20\n"),
    "c12-structures": ("", "Pencil x3: 45 cents\n"),
    "c13-dynamic-memory": ("", "Sum: 20\n"),
    "c14-file-io": ("", "Read back: Stock: 4\n"),
    "c15-modules": ("", "Combined: 15\n"),
    "c16-debugging": ("", "Observed total: 15\n"),
    "c17-capstone": ("", "Pencil x3: 45 cents\nNotebook x2: 120 cents\nTotal: 165 cents\n"),
}


def relative_file(root: Path, value: str) -> Path:
    parts = value.split("/")
    assert parts and all(
        part not in {"", ".", ".."} and "\\" not in part and ":" not in part
        for part in parts
    ), f"Unsafe course reference: {value}"
    result = root.joinpath(*parts)
    assert result.is_file() and not result.is_symlink(), f"Missing or linked course file: {value}"
    return result


CHALLENGES = {"c03-expressions", "c06-loops", "c08-arrays",
              "c10-pointers", "c11-arrays-pointers", "c17-capstone"}
BLOCKS = [("concepts", "content"), ("exercise", "program"),
          ("practice", "content"), ("review", "content")]
PRACTICE_SECTION = "## 題目"
SOLUTIONS_SECTION = "## 詳細解答（Detailed Solutions）"


def question_headings(text: str, section: str, label: str) -> list[tuple[str, str]]:
    """Inspect the bundled course's formal section and nonempty question bodies."""
    fence = None
    fence_language = ""
    fence_body: list[str] = []
    comment = False
    found_section = False
    in_section = False
    has_body = False
    headings: list[tuple[str, str]] = []

    def finish_question() -> None:
        if headings:
            assert has_body, f"{label}: empty body for {headings[-1][0]}"

    for line in text.splitlines():
        if fence is not None:
            closing = re.fullmatch(r" {0,3}([`~]+)[ \t]*", line)
            if closing and closing[1][0] == fence[0] and (
                set(closing[1]) == {fence[0]} and len(closing[1]) >= len(fence)
            ):
                if in_section and headings:
                    code = "\n".join(fence_body)
                    if fence_language == "c":
                        # C examples containing only comments do not constitute an answer.
                        code = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", code)
                    has_body = has_body or bool(code.strip())
                fence = None
            else:
                fence_body.append(line)
            continue

        # Ignore invisible Markdown HTML comments, including multiline comments.
        while comment or "<!--" in line:
            if comment:
                _, close, line = line.partition("-->")
                if not close:
                    break
                comment = False
            else:
                before, _, after = line.partition("<!--")
                _, close, remainder = after.partition("-->")
                line = before + remainder
                if not close:
                    comment = True
                    break

        opening = re.match(r"^ {0,3}(`{3,}|~{3,})[ \t]*(.*)$", line)
        if opening:
            fence = opening[1]
            fence_language = opening[2].strip().lower()
            fence_body = []
            continue
        if line == section:
            assert not found_section, f"{label}: repeated section {section}"
            found_section = True
            in_section = True
            continue
        if not in_section:
            continue
        if re.match(r"^ {0,3}#{1,2}(?:[ \t]+|$)", line):
            finish_question()
            in_section = False
            continue

        # Formal questions are level-three headings; finishing a question also
        # requires visible content, not just its heading.
        match = re.fullmatch(r"### (Q\d+|Challenge)｜(.+)", line)
        if match:
            finish_question()
            headings.append((match[1], match[2]))
            has_body = False
        elif headings and line.strip():
            stripped = line.strip()
            if not (
                re.match(r"^ {0,3}#{1,6}(?:[ \t]+|$)", line)
                or re.fullmatch(r"([-*_])(?:[ \t]*\1){2,}", stripped)
                or re.fullmatch(r"\*\*[^*]+[:：]\*\*", stripped)
            ):
                has_body = True

    assert fence is None, f"{label}: unterminated code fence"
    assert found_section, f"{label}: missing section {section}"
    if in_section:
        finish_question()
    return headings


def check_structure(course: Path) -> list[dict]:
    manifest = json.loads((course / "course.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "c-foundations", "Unexpected course ID"
    assert manifest["version"] == "1.0", "Expected course version 1.0"
    chapters = manifest["chapters"]
    assert [chapter["id"] for chapter in chapters] == list(EXPECTED), (
        "Unexpected chapter IDs, count or order"
    )
    markdown_paths: set[Path] = set()
    for chapter in chapters:
        cid = chapter["id"]
        assert chapter["title"].strip(), cid
        blocks = chapter["blocks"]
        assert len({block["id"] for block in blocks}) == len(blocks), (
            f"{cid}: duplicate block ID"
        )
        assert [(block["id"], block["kind"]) for block in blocks] == BLOCKS, (
            f"{cid}: incorrect block ID, kind or order"
        )
        texts = {}
        for block in (blocks[0], blocks[2], blocks[3]):
            value = block["markdown"]
            expected = f"chapters/{cid}/{block['id']}.md"
            assert value == expected, f"{cid}: expected markdown reference {expected}, got {value}"
            markdown = relative_file(course, value)
            assert markdown not in markdown_paths, f"{cid}: duplicate markdown reference {value}"
            markdown_paths.add(markdown)
            texts[block["id"]] = markdown.read_text(encoding="utf-8")
            assert len(texts[block["id"]]) > 250, f"{cid}: incomplete markdown {value}"
        expected_ids = ["Q1", "Q2", "Q3", "Q4"]
        if cid in CHALLENGES:
            expected_ids.append("Challenge")
        questions = question_headings(texts["practice"], PRACTICE_SECTION, f"{cid} practice")
        answers = question_headings(texts["review"], SOLUTIONS_SECTION, f"{cid} review")
        for label, headings in (("practice", questions), ("review", answers)):
            ids = [qid for qid, _ in headings]
            assert len(set(ids)) == len(ids), f"{cid} {label}: duplicate question heading {ids}"
            assert ids == expected_ids, f"{cid} {label}: expected {expected_ids}, got {ids}"
        assert questions == answers, f"{cid}: practice and solution headings differ"
    assert len(markdown_paths) == 51, f"Expected 51 reading blocks, got {len(markdown_paths)}"
    assert set(course.rglob("*.md")) == markdown_paths, "Unreferenced or missing course Markdown"
    return chapters


def check() -> None:
    chapters = check_structure(COURSE)
    with tempfile.TemporaryDirectory(prefix="codelearn-course-check-") as directory:
        work = Path(directory)
        for chapter in chapters:
            cid = chapter["id"]
            blocks = chapter["blocks"]
            block = blocks[1]
            source_dir = COURSE / block["directory"]
            assert source_dir.is_dir() and not source_dir.is_symlink(), cid
            sources = [relative_file(source_dir, name) for name in block["files"]]
            assert len(sources) == len(set(sources)), cid
            assert all(file.suffix in {".c", ".h"} for file in sources), cid
            targets = block["targets"]
            to_compile = [relative_file(source_dir, name) for name in
                          [targets["primary"], *targets["additional"]]]
            assert all(file in sources and file.suffix == ".c" for file in to_compile), cid
            assert len(to_compile) == len(set(to_compile)), cid
            for include in targets["includes"]:
                if include != ".":
                    assert (source_dir / include).is_dir(), cid

            run_dir = work / cid
            run_dir.mkdir()
            binary = run_dir / ("program.exe" if os.name == "nt" else "program")
            build = subprocess.run(
                [os.getenv("CODELEARN_TEST_GCC") or "gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-g",
                 *map(str, to_compile), "-I", str(source_dir), "-o", str(binary)],
                text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=30,
            )
            assert build.returncode == 0, f"{cid} compile failed:\n{build.stderr}"
            stdin, expected = EXPECTED[cid]
            run = subprocess.run([str(binary)], input=stdin, text=True, encoding="utf-8",
                                 capture_output=True, timeout=10, cwd=run_dir)
            assert run.returncode == 0 and run.stdout == expected, (
                f"{cid} output mismatch: code={run.returncode}, out={run.stdout!r}, "
                f"err={run.stderr!r}, expected={expected!r}"
            )
            if cid == "c04-input-output":
                invalid = subprocess.run([str(binary)], input="abc\n", text=True, encoding="utf-8",
                                         capture_output=True, timeout=10, cwd=run_dir)
                assert invalid.returncode == 1 and invalid.stdout == "Invalid input\n", (
                    f"C04 invalid input mismatch: {invalid}"
                )
    print(f"Verified {len(chapters)} chapters, 51 reading blocks, "
          f"68 core questions and 6 challenges with matching solutions, and "
          f"{len(EXPECTED)} compiled and executed C programs.")


if __name__ == "__main__":
    check()
