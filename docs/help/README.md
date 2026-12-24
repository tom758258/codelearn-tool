# Desktop Help maintenance

The Desktop Help is a local, single-page handbook in English and Traditional Chinese.
Use [USER_GUIDE.md](../desktop/USER_GUIDE.md) and [USER_GUIDE.zh-TW.md](../desktop/USER_GUIDE.zh-TW.md) as the two editable sources. Keep their 17 main chapters, operations, limits and warnings semantically aligned. The template and stylesheet are [template.html](template.html) and [help.css](help.css), adapted from Serial Tool. The output policy follows Orchestrator Tool's preview-before-write approach.

## Generation and synchronization

From the repository root in an isolated Python environment:

```sh
python -m pip install -r scripts/requirements-help.txt
python scripts/generate_help.py
python scripts/generate_help.py --output-dir .tmp_tests/help-preview
python scripts/generate_help.py --write
python -B scripts/test_generate_help.py
python scripts/generate_help.py --check
```

- Python Markdown 3.10.2 is pinned for maintenance and the isolated CI check, not for use of the bundled application.
- The default previews under `.tmp_tests/generated_help/desktop/`. The optional output root gets a `desktop/` child; unrelated files are retained. Generation/validation happens before existing pages are replaced. Linked paths are rejected. If publication and restoration both fail, the command reports the incomplete rollback and the retained staging path (formal writes stage in `.tmp_tests/help-publication/`, outside Vite public assets); inspect the output and original files in its `previous/` directory before retrying or removing the staging directory. Do not use an active data directory as a preview destination.
- Inspect both previews, then explicitly write the tracked assets. The only approved files in `apps/desktop/public/help/` are `desktop.html`, `desktop.zh-TW.html` and `help.css`. Unexpected files are reported; review and remove obsolete files deliberately. Do not edit generated files.
- Check mode generates in a temporary directory and compares names/content (including cross-platform line ending normalization); it never repairs the tracked output. The three flags are mutually exclusive.
- Vite copies the assets into `dist/help/`; Tauri embeds them in the normal build. No generation or Python is required for a normal Vite/Tauri build or application launch.

## Page policy and window behavior

The opener supplies the current language and System/Light/Dark theme preference. There is no page-local preference or cross-language link. Use the single H1 and H2/H3 headings, valid page anchors, fenced examples, tables and lists. The generator rejects clickable external links, cross-language pages, repository-local links, images and unsupported raw HTML/resources; put official URLs in plain text or inline code. Both generated pages use the same local CSS; code copy and active navigation use the trusted template scripts. Tauri's asset code generation supplies per-page inline script hashes under its existing CSP; do not disable CSP asset modification or add `unsafe-inline` to script sources.

Only the main WebView invokes application commands. The Help label does not receive the main window capability. The native window is single-instance and nonmodal, preserves reading position for the same locale and theme, and closes independently without stopping Run/Debug. Main window destruction closes Help; cancellation does not.

## Checklist

- Verify the page titles, chapters, interface translations, examples, limits and warnings against the current product.
- Regenerate after changing either handbook or the template/CSS. Run the Python checks and synchronization check.
- Render both generated pages and test navigation, copy success/failure, theme and narrow view. Verify the actual changed operation when editing its instructions.
- For native lifecycle, security policy or packaging changes, follow the [testing guidelines](../testing-guidelines.md), including offline packaged-window interactions and real Run/Debug where applicable. Do not infer a native result from a browser simulation or build.
