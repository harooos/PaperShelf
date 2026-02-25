---
name: paper-shelf
description: >
  Literature knowledge base (paper-kb) — maintenance and usage. Trigger this skill whenever
  the user wants to: add papers or PDFs to their knowledge base, convert documents via MinerU,
  write paper summaries, update INDEX.md, search or read collected papers, brainstorm based
  on literature, or run in-depth Q&A against a curated paper collection.
  Trigger keywords: knowledge base, add paper/PDF, INDEX.md, literature management, paper-kb,
  paper-shelf, read papers, summarize paper. Even without an explicit "knowledge base" mention, use this
  skill whenever the user wants to process documents, write summaries, or analyze papers from
  their collection.
---

# paper-shelf — Literature Knowledge Base

The knowledge base stores converted documents with three access layers — a global index,
per-document summaries, and full text — so that any amount of detail is available without
having to load everything at once.

## Knowledge Base Layout

```
knowledge-base/
  _staging/              ← temporary area while a paper is being processed
    <stem>/
      full.md
      images/
  papers/                ← final archive; one folder per paper
    <canonical_title>/
      full.md            ← full Markdown converted by MinerU
      summary.md         ← abstract (500–1000 words) + table of contents
      images/            ← figures referenced in full.md
  INDEX.md               ← global index; the entry point for all paper work
```

The knowledge base root defaults to `knowledge-base/` inside the project. The conversion
script is bundled with this skill at `scripts/paper_kb.py` (relative to the skill base
directory shown at the top of this context).

---

## Mode 1 — Adding Papers

Use this mode when the user wants to bring one or more papers into the knowledge base.

### Main agent responsibilities

The main agent runs all file-system writes and shell commands — because it is interactive
and can receive permission approvals. Sub-agents are read-only workers: they read full.md
and return analysis; the main agent does all writing.

**Step 1 — Convert** (parallel Bash, one background call per paper):

Run each conversion as a separate background Bash task in a single turn. If the project
has a virtual environment, activate it first (`source .venv/bin/activate`).

```bash
python3 <skill_base_dir>/scripts/paper_kb.py "<absolute_file_path>" [--language ch]
```

Use `--language ch` for Chinese documents, `--language en` for English (the default).
Detect from filename or visible context; ask the user if unclear.

Fire all N conversions in the same response turn so they run in parallel. Each outputs
`OUTPUT_DIR=<staging_dir>` on its last line. Collect all staging dirs.

If any conversion reports "Missing MinerU API key", tell the user to configure the key
(either as an environment variable `MINERU_API_KEY=your_key`, or in a `.env` file in
the project root) and get a key at https://mineru.net if they don't have one.

**Step 2 — Summarize** (parallel read-only sub-agents):

Once all conversions are done, spawn one sub-agent per paper in a single turn.
Sub-agents only use the Read tool — no Bash or Write needed, no permission issues.
Each sub-agent is given `staging_dir` and returns `{canonical_title, summary_md}`.
Sub-agents do lightweight read-only work; a smaller or faster model is sufficient if
your environment supports model selection.

**Step 3 — Write results** (main agent):

For each sub-agent result:
1. Ensure the papers directory exists: `mkdir -p "knowledge-base/papers"`
2. If `knowledge-base/papers/<canonical_title>` already exists, append the
   publication year or a short subtitle to the folder name to avoid collision.
3. Write `<staging_dir>/summary.md` with the returned `summary_md` content.
4. Move to final location:
   ```bash
   mv "<staging_dir>" "knowledge-base/papers/<canonical_title>"
   ```

**Step 4 — Update INDEX.md** (main agent):

The summary content for each paper is already in memory from the Step 2 sub-agent
return values — no need to re-read files. Using the returned `summary_md` and your
understanding of the user's research goals, write a `note` for each paper and append
entries to the appropriate `##` section in `INDEX.md`.

On first run, neither `knowledge-base/papers/` nor `knowledge-base/INDEX.md` will
exist — create them as needed (Step 3 handles the directory; create INDEX.md here if
it doesn't exist yet).

The note belongs to the main agent because it captures **why this paper matters to this
project** — context the sub-agent doesn't have.

### Sub-agent task spec

Each sub-agent is a **read-only worker**. It reads one paper's full.md and returns
analysis. It does not write any files.

```
Given: staging_dir = <staging_dir>

Steps:
1. Read <staging_dir>/full.md in full.

2. Determine the canonical folder name from the paper's actual title
   (use the paper's real title, not the filename):
   - Strip filesystem-illegal characters (/ : * ? " < > |), replace with spaces.
   - Truncate to 120 characters.

3. Compose the full text of summary.md using exactly this format:

   ---
   # Summary

   (500–1000 words. If the document has an abstract, use it as the foundation and
    expand with key details, numbers, and specifics from the body. Otherwise
    synthesize from the full text. Summarize in a way appropriate to what the
    document actually is.)

   # Table of Contents

   (This TOC is an exact-string index into full.md. For each section heading,
    record its line number in full.md — this lets the reader see where each
    section starts and gauge its length.

    Two separate concerns:
    - Heading level (##, ###): organize based on the section's structural role
      in the document — this hierarchy is yours to assign.
    - Heading text: copy character-for-character from the source, including all
      special characters, symbols, and punctuation. This is the part used for
      precise string matching.

    Example:
      ## STAR★METHODS  [line 412]
      ## • KEY RESOURCES TABLE  [line 587]

    Include up to three heading levels; omit deeper levels.)
   ---

4. Return:
   - canonical_title: <cleaned title>
   - summary_md: <full content of summary.md as a string>
```

The main agent receives this return value and performs the actual file write.

### summary.md format (reference)

Each `summary.md` has two sections — `# Summary` (500–1000 words appropriate to the
document type) and `# Table of Contents` (section headings copied character-for-character
from the original for reliable retrieval). See the sub-agent task spec above for the
full format definition.

### INDEX.md format

```markdown
## <Category>

- path: `papers/<canonical_title>/`
  note: <Why this paper is in the collection and what to focus on — written from the
         perspective of the current project. Not a neutral abstract; this is a
         project-specific reading guide.>
```

The `note` is what distinguishes this index from a bibliography: it tells the reader
(human or AI) *what angle to take* when reading the paper, not just what the paper says.

---

## Mode 2 — Reading and Using Papers

Use this mode for analysis, Q&A, brainstorming, or writing assistance based on the paper
collection. The knowledge base provides three layers of access — use them however best
fits the task:

- **`knowledge-base/INDEX.md`** — global index with `##` category sections. Each entry
  has a `path` and a `note` explaining why the paper is in the collection.

- **`papers/<title>/summary.md`** — 500–1000 word summary of the document, followed by
  a Table of Contents with exact heading strings and line numbers into `full.md`.

- **`papers/<title>/full.md`** — full converted text of the document.

---

## Conversion script reference

The script is at `<skill_base_dir>/scripts/paper_kb.py`.

Supported formats: `.pdf` `.doc` `.docx` `.ppt` `.pptx` `.png` `.jpg` `.jpeg` `.html`

```bash
python3 <skill_base_dir>/scripts/paper_kb.py "<file_path>" [options]

--kb <path>        Knowledge base root (default: knowledge-base/)
--language en|ch   Parsing language for non-HTML files (default: en)
--ocr              Enable OCR mode (for scanned documents)
--force            Re-convert even if staging output already exists

# Last stdout line on success:
OUTPUT_DIR=<absolute_staging_path>
```
