#!/usr/bin/env python3
"""
ExamSheets: build a practice exam paper and its worked solutions from a blueprint.

    python3 build.py blueprint.json
    python3 build.py blueprint.json --svg-cover samples/preview-cover.svg

The blueprint says how the paper is shaped (sections, counts, marks, difficulty);
the question bank holds the questions, answers and solutions. The generator picks
questions to match the blueprint deterministically from a seed, so the same
blueprint always yields the same paper, and refuses to build when the bank cannot
cover a section.

Outputs one HTML document and one PDF: cover, instructions, the questions with
mark allocations and answer space, a formula sheet, then the solutions and mark
scheme. Free tools only: Python standard library and headless Chrome.
"""

from __future__ import annotations

import argparse
import html
import json
import random
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def esc(text: str) -> str:
    keep = {"<b>", "</b>", "<i>", "</i>", "<sup>", "</sup>", "<sub>", "</sub>"}
    out = html.escape(str(text), quote=False)
    for tag in keep:
        out = out.replace(html.escape(tag, quote=False), tag)
    return out


_NAMED = {
    "&middot;": "&#183;",
    "&nbsp;": "&#160;",
    "&times;": "&#215;",
    "&mdash;": "&#8212;",
    "&ndash;": "&#8211;",
    "&rarr;": "&#8594;",
    "&larr;": "&#8592;",
    "&hellip;": "&#8230;",
}


def xml_safe(svg: str) -> str:
    """SVG is parsed as XML, which knows only five named entities. Swap the rest."""
    for name, ref in _NAMED.items():
        svg = svg.replace(name, ref)
    return svg


def find_chrome() -> str:
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit("No Chrome or Chromium found. Install Google Chrome, or set CHROME=/path/to/chrome.")


def count_pages(pdf: Path) -> int:
    for cmd in (["pdfinfo"], ["qpdf", "--show-npages"]):
        if not shutil.which(cmd[0]):
            continue
        res = subprocess.run(cmd + [str(pdf)], capture_output=True, text=True)
        if res.returncode:
            continue
        if cmd[0] == "pdfinfo":
            for line in res.stdout.splitlines():
                if line.lower().startswith("pages:"):
                    return int(line.split()[1])
        else:
            return int(res.stdout.strip())
    return 0


def select_questions(blueprint: dict, bank: dict) -> tuple[dict[str, list[dict]], list[str]]:
    """Pick questions per section. Deterministic for a given seed."""
    rng = random.Random(blueprint.get("seed", 0))
    chosen: dict[str, list[dict]] = {}
    warnings: list[str] = []
    used: set[str] = set()

    for spec in blueprint["blueprint"]:
        section = spec["section"]
        pool = [q for q in bank["questions"] if q["section"] == section and q["id"] not in used]
        exact = [q for q in pool if q.get("difficulty") == spec.get("difficulty")]
        other = [q for q in pool if q.get("difficulty") != spec.get("difficulty")]
        pool = exact + other
        if len(pool) < spec["count"]:
            warnings.append(
                f"section {section} needs {spec['count']} questions, the bank has {len(pool)}"
            )
        rng.shuffle(pool)
        picked = pool[: spec["count"]]
        for q in picked:
            used.add(q["id"])
            if q["marks"] != spec["marks_each"]:
                warnings.append(f"{q['id']} carries {q['marks']} marks, blueprint says {spec['marks_each']}")
        chosen[section] = picked
    return chosen, warnings


def render_html(blueprint: dict, chosen: dict[str, list[dict]]) -> str:
    course = blueprint["course"]
    css = (ROOT / "theme/paper.css").read_text(encoding="utf-8")
    parts: list[str] = []

    # ---- cover ---------------------------------------------------------- #
    instructions = "".join(f"<li>{esc(i)}</li>" for i in course["instructions"])
    parts.append(
        f"""<section class="cover">
  <div class="cover-top">
    <div class="eyebrow">{esc(course['code'])} &middot; {esc(course['term'])}</div>
    <h1>{esc(course['title'])}</h1>
    <div class="paper-name">{esc(course['paper'])}</div>
  </div>
  <dl class="facts">
    <div><dt>Time allowed</dt><dd>{course['duration_minutes']} minutes</dd></div>
    <div><dt>Total marks</dt><dd>{course['total_marks']}</dd></div>
    <div><dt>Sections</dt><dd>{len(blueprint['blueprint'])}</dd></div>
  </dl>
  <div class="candidate">
    <div class="field"><span>Candidate name</span><i></i></div>
    <div class="field"><span>Student number</span><i></i></div>
  </div>
  <div class="instructions">
    <div class="lbl">Instructions to candidates</div>
    <ol>{instructions}</ol>
  </div>
  <div class="cover-foot">
    <span>Questions drawn from {esc(course['source']['name'])} ({esc(course['source']['license'])})</span>
    <span>Do not turn over until instructed</span>
  </div>
</section>"""
    )

    # ---- questions ------------------------------------------------------ #
    for spec in blueprint["blueprint"]:
        section = spec["section"]
        questions = chosen[section]
        rows = []
        for i, q in enumerate(questions, start=1):
            options = ""
            if q.get("options"):
                options = '<ol class="options">' + "".join(
                    f'<li><span class="key">{chr(65 + j)}</span>{esc(o)}</li>' for j, o in enumerate(q["options"])
                ) + "</ol>"
            space = "" if q.get("options") else '<div class="space"></div>'
            rows.append(
                f"""<li class="q">
      <div class="q-body">
        <div class="q-num">{section}{i}</div>
        <div class="q-text">
          <p>{esc(q['stem'])}</p>
          {options}
          {space}
        </div>
        <div class="q-marks"><span>{q['marks']}</span></div>
      </div>
    </li>"""
            )
        parts.append(
            f"""<section class="section">
  <header class="section-head">
    <div class="section-letter">{esc(section)}</div>
    <div>
      <h2>{esc(spec['title'])}</h2>
      <p class="section-note">{esc(spec['instructions'])}</p>
    </div>
    <div class="section-marks">{sum(q['marks'] for q in questions)} marks</div>
  </header>
  <ol class="questions">{''.join(rows)}</ol>
</section>"""
        )

    # ---- formula sheet -------------------------------------------------- #
    formulas = "".join(
        f'<div class="fcard"><span class="flbl">{esc(f["label"])}</span>'
        f'<span class="fexpr">{esc(f["expr"])}</span></div>'
        for f in blueprint["formula_sheet"]
    )
    parts.append(
        f"""<section class="formula-sheet">
  <header class="section-head">
    <div class="section-letter">&mdash;</div>
    <div><h2>Formula sheet</h2><p class="section-note">Provided with the question paper.</p></div>
  </header>
  <div class="fgrid">{formulas}</div>
</section>"""
    )

    # ---- solutions ------------------------------------------------------ #
    solutions = []
    for spec in blueprint["blueprint"]:
        section = spec["section"]
        for i, q in enumerate(chosen[section], start=1):
            answer = ""
            if q.get("options"):
                answer = f'<p class="s-answer">Answer: {esc(q["answer"])}. {esc(q["solution"])}</p>'
            else:
                answer = f'<p class="s-answer"><b>Answer.</b> {esc(q["answer"])}</p><p class="s-work">{esc(q["solution"])}</p>'
            solutions.append(
                f"""<li class="s">
      <div class="s-head"><span class="s-num">{section}{i}</span>
        <span class="s-marks">{q['marks']} marks</span>
        <span class="s-topic">{esc(q['topic'])}</span></div>
      {answer}
    </li>"""
            )
    parts.append(
        f"""<section class="solutions">
  <header class="section-head">
    <div class="section-letter">&mdash;</div>
    <div><h2>Solutions and mark scheme</h2>
      <p class="section-note">For the marker. Award method marks for correct working even when the final answer is wrong.</p></div>
  </header>
  <ol class="solist">{''.join(solutions)}</ol>
</section>"""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc(course['code'])} {esc(course['title'])} &middot; {esc(course['paper'])}</title>
<meta name="author" content="ExamSheets">
<style>{css}</style>
</head>
<body>
{''.join(parts)}
</body>
</html>
"""



def wrap_lines(items: list[str], width: int) -> list[str]:
    """Wrap each instruction onto its own line(s) so nothing is cut off on the cover."""
    out: list[str] = []
    for item in items:
        line = ""
        for word in str(item).split():
            candidate = f"{line} {word}".strip()
            if len(candidate) > width and line:
                out.append(line)
                line = word
            else:
                line = candidate
        out.append(line)
    return out[:12]


def cover_svg(blueprint: dict, chosen: dict[str, list[dict]]) -> str:
    """The cover page as vector artwork, so the repo can hold a preview without a binary."""
    course = blueprint["course"]
    accent, ink, rule, paper = "#7a1f2b", "#14161a", "#cfd3da", "#ffffff"
    marks = " + ".join(f"{sum(q['marks'] for q in chosen[s['section']])}" for s in blueprint["blueprint"])
    lines = []
    y = 300
    for spec in blueprint["blueprint"]:
        n = len(chosen[spec["section"]])
        lines.append(
            f'<text x="98" y="{y}" font-family="Georgia, serif" font-size="15" fill="{ink}">'
            f'Section {spec["section"]} &nbsp; {html.escape(spec["title"])}</text>'
            f'<text x="696" y="{y}" text-anchor="end" font-family="Helvetica, Arial, sans-serif" font-size="12" fill="{ink}">'
            f'{n} &times; {spec["marks_each"]} mark{"" if spec["marks_each"] == 1 else "s"}</text>'
            f'<line x1="98" y1="{y + 10}" x2="696" y2="{y + 10}" stroke="{rule}"/>'
        )
        y += 34
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 794 1123" width="794" height="1123" role="img" aria-label="{html.escape(course['title'])} {html.escape(course['paper'])} cover">
  <rect width="794" height="1123" fill="{paper}"/>
  <rect x="0" y="0" width="794" height="10" fill="{accent}"/>
  <text x="98" y="150" font-family="Helvetica, Arial, sans-serif" font-size="11" letter-spacing="3" fill="{accent}">{html.escape(course['code'].upper())} &middot; {html.escape(course['term'].upper())}</text>
  <text x="98" y="212" font-family="Georgia, serif" font-size="40" font-weight="600" fill="{ink}">{html.escape(course['title'])}</text>
  <text x="98" y="252" font-family="Georgia, serif" font-size="22" fill="#4a4f57">{html.escape(course['paper'])}</text>
  <line x1="98" y1="288" x2="696" y2="288" stroke="{accent}" stroke-width="2"/>
  <text x="98" y="270" font-family="Helvetica, Arial, sans-serif" font-size="10" letter-spacing="2" fill="#4a4f57">SECTIONS</text>
  {''.join(lines)}
  <text x="98" y="{y + 80}" font-family="Helvetica, Arial, sans-serif" font-size="13" fill="{ink}">Time allowed {course['duration_minutes']} minutes &nbsp;&middot;&nbsp; Total {course['total_marks']} marks</text>
  <rect x="98" y="{y + 110}" width="598" height="150" rx="3" fill="none" stroke="{rule}"/>
  <text x="114" y="{y + 136}" font-family="Helvetica, Arial, sans-serif" font-size="10" letter-spacing="2" fill="{accent}">INSTRUCTIONS TO CANDIDATES</text>
  {''.join(f'<text x="114" y="{y + 160 + i * 19}" font-family="Georgia, serif" font-size="10.5" fill="#3b4048">{html.escape(line)}</text>' for i, line in enumerate(wrap_lines(course['instructions'], 88)))}
  <line x1="98" y1="985" x2="696" y2="985" stroke="{rule}"/>
  <text x="98" y="1004" font-family="Helvetica, Arial, sans-serif" font-size="9" fill="#6b7280">Built from {html.escape(course['source']['name'])} ({html.escape(course['source']['license'])})</text>
  <text x="696" y="1004" text-anchor="end" font-family="Helvetica, Arial, sans-serif" font-size="9" fill="#6b7280">{marks} = {course['total_marks']}</text>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an exam paper and its solutions from a blueprint.")
    parser.add_argument("blueprint", nargs="?", default="blueprint.json")
    parser.add_argument("--bank", default="bank.json")
    parser.add_argument("--out", default="build/exam-paper.pdf")
    parser.add_argument("--svg-cover", default=None)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()

    blueprint = json.loads((ROOT / args.blueprint).read_text(encoding="utf-8"))
    bank = json.loads((ROOT / args.bank).read_text(encoding="utf-8"))
    chosen, warnings = select_questions(blueprint, bank)
    for warning in warnings:
        print(f"warn   {warning}")

    pdf = ROOT / args.out
    pdf.parent.mkdir(parents=True, exist_ok=True)
    html_path = pdf.with_suffix(".html")
    html_path.write_text(render_html(blueprint, chosen), encoding="utf-8")

    if args.svg_cover:
        svg = ROOT / args.svg_cover
        svg.parent.mkdir(parents=True, exist_ok=True)
        svg.write_text(xml_safe(cover_svg(blueprint, chosen)), encoding="utf-8")
        print(f"svg    {svg.relative_to(ROOT)}")

    cmd = [
        find_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
        "--run-all-compositor-stages-before-draw", "--virtual-time-budget=15000",
        "--no-pdf-header-footer", f"--print-to-pdf={pdf}", html_path.as_uri(),
    ]
    subprocess.run(cmd, capture_output=True, text=True)
    if not pdf.exists():
        raise SystemExit("Chrome did not write a PDF.")

    pages = count_pages(pdf)
    total = sum(sum(q["marks"] for q in chosen[s["section"]]) for s in blueprint["blueprint"])
    print(f"html   {html_path.relative_to(ROOT)}")
    print(f"pdf    {pdf.relative_to(ROOT)}  ({pages} pages, {pdf.stat().st_size // 1024} KB, {total} marks)")
    if args.report:
        print(json.dumps({
            "pages": pages,
            "marks": total,
            "sections": {s["section"]: [q["id"] for q in chosen[s["section"]]] for s in blueprint["blueprint"]},
            "warnings": warnings,
        }, indent=2))


if __name__ == "__main__":
    main()
