# resume-pdf-kit

Write your resume once as JSON, get a clean print-ready PDF. One Python file, no dependencies besides a Chromium-based browser (Chrome, Chromium or Edge) that you almost certainly already have.

| classic | compact |
|---|---|
| ![classic theme](docs/preview-classic.png) | ![compact theme](docs/preview-compact.png) |

## Why

- **Content and layout are separate.** Keep one JSON per job you apply to; the styling never drifts.
- **Real typography.** The PDF is printed by headless Chrome, so text is selectable and ATS-friendly (no images of text).
- **Page-fill check.** After building, it tells you how full the last page is and warns if you spill onto a nearly empty extra page or go over your page limit.

## Quick start

```bash
git clone https://github.com/yzh888/resume-pdf-kit
cd resume-pdf-kit
python resume.py build examples/resume.json -o out/resume.pdf --pages 1
```

```
wrote out/resume.pdf (1 page)
last page is about 79% full
```

Copy `examples/resume.json`, put your own details in, and build again.

## Commands

```bash
python resume.py build my.json                 # -> out/my.pdf
python resume.py build my.json -t compact      # pick a theme
python resume.py build my.json --pages 2 --strict   # exit 1 if over 2 pages or last page < 50% full
python resume.py build my.json --keep-html     # also save the HTML (handy for tweaking CSS)
python resume.py html my.json -o my.html       # HTML only, open it in a browser
```

| Option | Meaning |
|---|---|
| `-o, --output` | Output path (default `out/<name>.pdf`) |
| `-t, --theme` | Theme from `themes/` (default: `settings.theme`, else `classic`) |
| `--pages N` | Warn if the PDF has more than N pages |
| `--min-fill F` | Warn if the last page is less than F full (0–1, default 0.5) |
| `--strict` | Turn warnings into exit status 1 (useful in CI) |
| `--no-check` | Skip the page-fill measurement |
| `--browser PATH` | Browser to use; or set `RESUME_BROWSER` |

## The JSON format

```jsonc
{
  "name": "Alex Chen",                      // required
  "headline": "Graduate Software Engineer",
  "contact": ["Sydney", "alex@example.com", "[github.com/alex](https://github.com/alex)"],
  "note": "**Work rights:** full. Available now.",   // highlighted line under the header
  "settings": { "theme": "classic", "paper": "A4", "accent": "#2f5f9e",
                "font_size": 10.3, "margin_mm": [11, 13] },
  "sections": [
    { "title": "Profile",  "type": "text",    "text": "One paragraph, or a list of paragraphs." },
    { "title": "Skills",   "type": "table",   "rows": [["Languages", "Python, SQL"]] },
    { "title": "Experience", "type": "entries", "items": [
        { "title": "Backend Intern", "org": "Example Ltd", "date": "2025",
          "subtitle": "optional italic line", "text": "optional paragraph",
          "bullets": ["What you did and the result, with a number."] } ] },
    { "title": "Certifications", "type": "list", "items": ["..."] }
  ]
}
```

- Section types: `text`, `list`, `table`, `entries`. Sections appear in the order you list them.
- Inline formatting anywhere: `**bold**`, `*italic*`, `[label](https://url)`. Everything else is HTML-escaped.
- `"page_break_before": true` on a section forces it onto a new page.
- `paper` is `A4` or `Letter`; `margin_mm` is one number or `[vertical, horizontal]`.

## Themes

A theme is one CSS file in `themes/`, loaded after `themes/base.css`. It can use `--accent`, `--font-size` and `--font`. Copy `classic.css` to start your own and select it with `-t yourtheme`.

## How the page-fill check works

The tool loads the same HTML a second time in headless Chrome at the printed content width, measures the content height, and compares it with the page height. It is an estimate (within a few percent), which is enough to catch the classic "one line on page 3" problem.

## License

MIT
