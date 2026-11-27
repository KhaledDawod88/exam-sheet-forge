# ExamSheets

**ExamSheets builds a practice exam paper and its worked mark scheme from two JSON files: a blueprint that says how the paper is shaped, and a bank of questions with answers and solutions.**

Teachers and students both need practice papers that look like the real thing: the right sections, the right mark allocations, answer space where the working goes, a formula sheet, and a mark scheme that shows the method, not just the answer. Writing one by hand takes an evening. This repo generates one in a second and keeps it reproducible, so a course can hold a dozen variants of the same paper without any of them drifting.

![Cover](samples/preview-cover.svg)

## What comes out

One PDF with four parts:

| Part | Content |
| --- | --- |
| Cover | Course code, paper name, time allowed, total marks, candidate fields, instructions to candidates |
| Sections | One page per section (multiple choice, short answer, extended answer), each question with its mark allocation in the margin, options for multiple choice, ruled answer space for written work |
| Formula sheet | The permitted reference, on its own page, drawn from the blueprint |
| Solutions | Every question with its answer, full working, mark allocation and topic, for the marker |

The sample in `samples/` is a 60-mark, 90-minute introductory statistics midterm: 6 multiple-choice, 5 short-answer and 3 extended questions, all with solutions.

## Quick start

```bash
python3 build.py blueprint.json --svg-cover samples/preview-cover.svg
```

Requirements: Python 3.9 or newer and Chrome or Chromium. Nothing else. The build writes `build/exam-paper.html` and `build/exam-paper.pdf` and prints the page count, the total marks and the questions it picked. `--report` prints the same as JSON, which is what the CI job uses.

## The blueprint decides the shape

```json
{
  "course": {
    "code": "STAT 101", "title": "Introduction to Statistics", "paper": "Midterm examination",
    "duration_minutes": 90, "total_marks": 60,
    "instructions": ["Answer all questions. …"],
    "source": { "name": "OpenStax, Introductory Statistics 2e", "url": "…", "license": "CC BY 4.0" }
  },
  "blueprint": [
    { "section": "A", "title": "Multiple choice", "count": 6, "marks_each": 1, "difficulty": "recall" },
    { "section": "B", "title": "Short answer",    "count": 5, "marks_each": 4, "difficulty": "apply" },
    { "section": "C", "title": "Extended answer", "count": 3, "marks_each": 9, "difficulty": "analyse" }
  ],
  "seed": 20261127,
  "formula_sheet": [{ "label": "z-score", "expr": "z = (x − μ) / σ" }]
}
```

## The bank supplies the questions

Each entry carries what the paper and the marker need:

```json
{
  "id": "C1", "section": "C", "difficulty": "analyse", "marks": 9, "topic": "confidence intervals",
  "stem": "A random sample of 25 delivery times has mean 38.6 minutes …",
  "options": ["…"],
  "answer": "…",
  "solution": "Full working, with the interpretation the marker is looking for."
}
```

`options` is only for multiple choice; a written question gets ruled answer space instead.

## What the generator checks

The build refuses to be quiet about a paper that does not add up. It warns when a section asks for more questions than the bank holds, when a chosen question's marks differ from the blueprint's `marks_each`, and it reports the total marks against the course's stated total so a mismatch is visible before anyone sits the paper. Question choice is seeded, so the same blueprint and seed always produce the same paper, and changing the seed produces a variant without editing anything else.

## Adding a course

1. Copy `blueprint.json` and `bank.json` to `<course>-blueprint.json` and `<course>-bank.json`.
2. Change the course block, the blueprint and the formula sheet; write questions with `section` values that match the blueprint.
3. Run `python3 build.py <course>-blueprint.json --bank <course>-bank.json --out build/<course>.pdf`.

Keep one question per difficulty band that you actually want drawn; the generator prefers an exact difficulty match and falls back to the rest of the section's pool.

## Free tools only

Python standard library and headless Chrome. The typefaces are Source Serif 4, Inter and JetBrains Mono, all SIL Open Font License; `tools/fetch_fonts.sh` downloads them, and the CSS falls back to Georgia, Arial and DejaVu without them. No service, no key, no account.

`.github/workflows/build.yml` rebuilds the sample paper on every push that touches the blueprint, the bank, the theme or the build, and uploads the PDF as an artifact.

## Licence

MIT for the code. The sample questions are written for this repo from OpenStax *Introductory Statistics 2e* (CC BY 4.0), and the cover keeps that attribution.
