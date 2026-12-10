#!/usr/bin/env python3
"""resume-pdf-kit: build a print-ready resume PDF from a JSON file.

Usage:
    python resume.py build examples/resume.json -o out/resume.pdf
    python resume.py build examples/resume.json --theme compact --pages 1
    python resume.py html examples/resume.json -o out/resume.html

Needs Python 3.8+ and Chrome, Chromium or Microsoft Edge (used headless to
print the PDF). No other dependencies.
"""

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
THEMES_DIR = ROOT / "themes"

# A4 and US Letter content sizes are computed from these (millimetres).
PAPER = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4)}


# --------------------------------------------------------------------------
# Inline formatting
# --------------------------------------------------------------------------

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def inline(text):
    """Escape text, then apply **bold**, *italic* and [label](url)."""
    out = html.escape(str(text), quote=True)
    out = _LINK.sub(lambda m: '<a href="%s">%s</a>' % (m.group(2), m.group(1)), out)
    out = _BOLD.sub(r"<b>\1</b>", out)
    out = _ITALIC.sub(r"<i>\1</i>", out)
    return out


# --------------------------------------------------------------------------
# Section renderers
# --------------------------------------------------------------------------

def _bullets(items):
    if not items:
        return ""
    return "<ul>" + "".join("<li>%s</li>" % inline(i) for i in items) + "</ul>"


def render_text(section):
    paras = section.get("text", "")
    if isinstance(paras, str):
        paras = [paras]
    return "".join("<p>%s</p>" % inline(p) for p in paras)


def render_list(section):
    return _bullets(section.get("items", []))


def render_table(section):
    rows = "".join(
        "<tr><td>%s</td><td>%s</td></tr>" % (inline(k), inline(v))
        for k, v in section.get("rows", [])
    )
    return '<table class="kv">%s</table>' % rows


def render_entries(section):
    parts = []
    for e in section.get("items", []):
        heading = inline(e.get("title", ""))
        if e.get("org"):
            heading += " &mdash; " + inline(e["org"])
        block = ['<div class="entry">',
                 '<div class="row"><span>%s</span><span>%s</span></div>'
                 % (heading, inline(e.get("date", "")))]
        if e.get("subtitle"):
            block.append('<div class="sub">%s</div>' % inline(e["subtitle"]))
        if e.get("text"):
            block.append("<p>%s</p>" % inline(e["text"]))
        block.append(_bullets(e.get("bullets")))
        block.append("</div>")
        parts.append("".join(block))
    return "".join(parts)


RENDERERS = {
    "text": render_text,
    "list": render_list,
    "table": render_table,
    "entries": render_entries,
}


# --------------------------------------------------------------------------
# Document
# --------------------------------------------------------------------------

def load_resume(path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not data.get("name"):
        raise ValueError("%s: 'name' is required" % path)
    for i, s in enumerate(data.get("sections", [])):
        kind = s.get("type", "text")
        if kind not in RENDERERS:
            raise ValueError("section %d (%r): unknown type %r, use one of %s"
                             % (i + 1, s.get("title"), kind, ", ".join(RENDERERS)))
    return data


def page_css(settings):
    paper = settings.get("paper", "A4")
    if paper not in PAPER:
        raise ValueError("paper must be one of %s" % ", ".join(PAPER))
    m = settings.get("margin_mm", [11, 13])
    v, h = (m, m) if isinstance(m, (int, float)) else (m[0], m[1])
    w_mm, h_mm = PAPER[paper]
    lines = [
        "@page { size: %s; margin: %smm %smm; }" % (paper, v, h),
        ":root { --accent: %s; --font-size: %spt; --content-width: %.2fmm; }"
        % (settings.get("accent", "#2f5f9e"), settings.get("font_size", 10.3), w_mm - 2 * h),
    ]
    if settings.get("font"):
        lines.append(":root { --font: %s; }" % settings["font"])
    return "\n".join(lines), (h_mm - 2 * v)


def render_html(data, theme="classic"):
    settings = data.get("settings", {})
    theme = settings.get("theme", theme) if theme is None else theme
    css_file = THEMES_DIR / ("%s.css" % theme)
    if not css_file.exists():
        names = ", ".join(sorted(p.stem for p in THEMES_DIR.glob("*.css") if p.stem != "base"))
        raise ValueError("unknown theme %r (available: %s)" % (theme, names))
    base_css = (THEMES_DIR / "base.css").read_text(encoding="utf-8")
    extra, _ = page_css(settings)

    body = ["<header>", "<h1>%s</h1>" % inline(data["name"])]
    if data.get("headline"):
        body.append('<div class="headline">%s</div>' % inline(data["headline"]))
    if data.get("contact"):
        body.append('<div class="contact">%s</div>'
                    % " &nbsp;|&nbsp; ".join(inline(c) for c in data["contact"]))
    if data.get("note"):
        body.append('<div class="note">%s</div>' % inline(data["note"]))
    body.append("</header>")

    for s in data.get("sections", []):
        cls = "section"
        if s.get("page_break_before"):
            cls += " page-break"
        body.append('<section class="%s"><h2>%s</h2>%s</section>'
                    % (cls, inline(s.get("title", "")),
                       RENDERERS[s.get("type", "text")](s)))

    return ("<!doctype html>\n<html lang=\"%s\"><head><meta charset=\"utf-8\">"
            "<title>%s</title>\n<style>\n%s\n%s\n%s\n</style></head>\n<body>\n%s\n</body></html>\n"
            % (html.escape(data.get("lang", "en")), html.escape(data["name"]),
               base_css, css_file.read_text(encoding="utf-8"), extra, "\n".join(body)))


# --------------------------------------------------------------------------
# Browser (headless print)
# --------------------------------------------------------------------------

BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
BROWSER_NAMES = ["google-chrome", "google-chrome-stable", "chromium",
                 "chromium-browser", "microsoft-edge", "msedge", "chrome"]


def find_browser(explicit=None):
    if explicit:
        return explicit
    env = os.environ.get("RESUME_BROWSER")
    if env:
        return env
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    for path in BROWSER_CANDIDATES:
        if os.path.exists(path):
            return path
    raise RuntimeError("No Chrome, Chromium or Edge found. Install one, or pass "
                       "--browser PATH / set RESUME_BROWSER.")


def _run_browser(browser, args, timeout=90):
    with tempfile.TemporaryDirectory() as profile:
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run",
               "--no-default-browser-check", "--user-data-dir=" + profile]
        if os.environ.get("CI"):
            # CI containers often block Chrome's sandbox (no user namespaces).
            cmd.append("--no-sandbox")
        cmd += args
        res = subprocess.run(cmd, capture_output=True, timeout=timeout)
    return res


def print_pdf(browser, html_path, pdf_path):
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if pdf_path.exists():
        pdf_path.unlink()
    res = _run_browser(browser, ["--no-pdf-header-footer",
                                 "--print-to-pdf=" + str(pdf_path),
                                 html_path.as_uri()])
    if not pdf_path.exists():
        raise RuntimeError("browser did not write the PDF:\n"
                           + res.stderr.decode(errors="replace")[-800:])


def count_pdf_pages(pdf_path):
    data = Path(pdf_path).read_bytes()
    pages = len(re.findall(rb"/Type\s*/Page(?![s\w])", data))
    if pages:
        return pages
    counts = [int(n) for n in re.findall(rb"/Count\s+(\d+)", data)]
    return max(counts) if counts else 0


MEASURE_JS = """
<script>
window.addEventListener('load', function () {
  document.documentElement.classList.add('measure');
  var h = document.body.getBoundingClientRect().height;
  var px = 96 / 25.4;
  var m = document.createElement('meta');
  m.name = 'resume-height-mm';
  m.content = (h / px).toFixed(1);
  document.head.appendChild(m);
});
</script>
"""


def measure_height_mm(browser, html_text, workdir):
    """Height of the content laid out at the printed width, in millimetres."""
    probe = Path(workdir) / "_measure.html"
    probe.write_text(html_text.replace("</body>", MEASURE_JS + "</body>"), encoding="utf-8")
    res = _run_browser(browser, ["--virtual-time-budget=3000", "--dump-dom", probe.as_uri()])
    m = re.search(r'name="resume-height-mm" content="([\d.]+)"',
                  res.stdout.decode(errors="replace"))
    return float(m.group(1)) if m else None


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def cmd_html(args):
    data = load_resume(args.resume)
    out = Path(args.output or Path(args.resume).with_suffix(".html").name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(data, args.theme), encoding="utf-8")
    print("wrote %s" % out)
    return 0


def cmd_build(args):
    data = load_resume(args.resume)
    text = render_html(data, args.theme)
    browser = find_browser(args.browser)
    pdf = Path(args.output or Path("out") / (Path(args.resume).stem + ".pdf")).resolve()
    pdf.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "resume.html"
        html_path.write_text(text, encoding="utf-8")
        print_pdf(browser, html_path, pdf)
        pages = count_pdf_pages(pdf)
        height = None if args.no_check else measure_height_mm(browser, text, tmp)

    if args.keep_html:
        pdf.with_suffix(".html").write_text(text, encoding="utf-8")

    print("wrote %s (%d page%s)" % (pdf, pages, "" if pages == 1 else "s"))

    problems = []
    if args.pages and pages > args.pages:
        problems.append("it has %d pages, more than the %d you asked for: "
                        "cut text or lower settings.font_size" % (pages, args.pages))
    if height is not None and pages:
        _, page_h = page_css(data.get("settings", {}))
        last = height - (pages - 1) * page_h
        fill = max(0.0, min(1.0, last / page_h))
        print("last page is about %d%% full" % round(fill * 100))
        if pages > 1 and fill < args.min_fill:
            problems.append("the last page is only about %d%% full: trim a little "
                            "so it fits on %d page%s, or add content"
                            % (round(fill * 100), pages - 1, "" if pages == 2 else "s"))
    for p in problems:
        print("warning: " + p)
    return 1 if (problems and args.strict) else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="resume.py", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("resume", help="path to the resume JSON file")
    common.add_argument("-o", "--output", help="output file")
    common.add_argument("-t", "--theme", default=None,
                        help="theme name from themes/ (default: settings.theme or classic)")

    b = sub.add_parser("build", parents=[common], help="build the PDF")
    b.add_argument("--pages", type=int, help="warn if the PDF has more pages than this")
    b.add_argument("--min-fill", type=float, default=0.5,
                   help="warn if the last page is less full than this (0-1, default 0.5)")
    b.add_argument("--strict", action="store_true", help="exit with status 1 on warnings")
    b.add_argument("--no-check", action="store_true", help="skip the page-fill check")
    b.add_argument("--keep-html", action="store_true", help="also save the HTML next to the PDF")
    b.add_argument("--browser", help="path to Chrome / Chromium / Edge")
    b.set_defaults(func=cmd_build)

    h = sub.add_parser("html", parents=[common], help="only write the HTML")
    h.set_defaults(func=cmd_html)

    args = p.parse_args(argv)
    if args.theme is None:
        args.theme = "classic"
        try:
            args.theme = json.load(open(args.resume, encoding="utf-8-sig")).get(
                "settings", {}).get("theme", "classic")
        except (OSError, ValueError):
            pass
    try:
        return args.func(args)
    except (ValueError, RuntimeError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
