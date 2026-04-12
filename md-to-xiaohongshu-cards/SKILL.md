---
name: md-to-xiaohongshu-cards
description: >-
  Convert Markdown articles into Xiaohongshu (Little Red Book) style image card
  HTML pages with LaTeX formula rendering, code syntax highlighting, and
  one-click PNG export. Use when the user mentions Xiaohongshu, image cards,
  note-to-image, Markdown-to-cards, or publishing articles as social media
  visual content.
---

# Markdown to Xiaohongshu Image Cards

## Overview

Generate a single self-contained HTML file that displays article content as a
series of fixed-ratio cards. Each card is designed to be exported as an
individual PNG image suitable for posting on Xiaohongshu or similar platforms.

## Card Layout

- **Aspect ratio**: default 3:4 (width:height, portrait). User may request
  other ratios (3:5, 1:1, 4:3, etc.).
- **Structure**: a background page with centered card elements.
- **First card**: cover card — typically uses a dark/accent background with
  the article title, subtitle, and optional metadata.
- **Content cards**: consistent style throughout. Do NOT alternate between
  dark and light themes for content cards.
- **Last card**: summary or conclusion.

## Content Flow & Pagination

**Critical: content must never overflow a card's visible area.**

- Do NOT force one section per card. Content flows naturally across cards.
- Split long sections across multiple cards (label continuation cards with
  "· cont." or similar).
- Merge short adjacent sections into one card when they fit.
- Aim for ~80–90% fill per card. Prefer an extra card over cramped text.

## Design System

The visual design is configurable. The user may:

1. Provide a DESIGN.md file (see the `awesome-design-md` skill for a
   curated collection from https://github.com/VoltAgent/awesome-design-md)
2. Name a brand/style ("use the Anthropic style", "make it look like Linear")
3. Leave it unspecified — in which case, pick a clean, warm, editorial style
   with good readability as the default

Regardless of the chosen design, ensure:

- **Serif font for headings, sans-serif for body** (use Google Fonts with
  Chinese support: Noto Serif SC, Noto Sans SC, or similar)
- **Monospace font for code** (JetBrains Mono or similar)
- **Generous line-height** (≥ 1.8 for body text) for readability at export
  resolution
- **Sufficient padding** inside cards (≥ 24px) so text doesn't touch edges
- **Consistent color roles**: define CSS custom properties for background,
  surface, text, accent, border, etc.

## Technical Requirements

### Math Rendering

Use KaTeX via CDN. Include the CSS, main JS, and auto-render extension:

```
katex@0.16.9/dist/katex.min.css
katex@0.16.9/dist/katex.min.js
katex@0.16.9/dist/contrib/auto-render.min.js
```

Configure auto-render on DOMContentLoaded with both `$$...$$` (display)
and `$...$` (inline) delimiters.

### Code Blocks

- Use `white-space: pre` — without this, line breaks collapse into one line.
- Dark background with syntax-colored `<span>` elements for keywords,
  functions, comments, numbers.
- Reasonable font-size (11–12px) to fit code within card width.

### Image Export

Use html2canvas via CDN for client-side PNG export:

```
html2canvas@1.4.1/dist/html2canvas.min.js
```

Provide two export controls in a fixed toolbar:
1. **Export selected card** — click a card to select, then export that one.
2. **Export all** — batch export every card as a numbered PNG with a progress
   indicator.

Use `scale: 2.5` (or higher) for sharp output. Final image should be at
least 1080px wide for Xiaohongshu's resolution requirements.

### Component Patterns

Common Markdown elements and their card equivalents:

| Markdown | Card Component |
|----------|---------------|
| `> blockquote` | Callout box (accent left-border, tinted background) |
| `$$formula$$` | Formula block (centered, rounded container) |
| `` `code` `` block | Dark code block with `white-space: pre` |
| `**bold**` | `<strong>` with primary text color |
| Tables | Styled table with header border and semantic value colors |
| Key terms | Highlighted `<span>` with semi-transparent accent underline |

## Output

- Write the HTML file alongside the source Markdown:
  `{source-name}-小红书卡片.html`
- Open it in the browser for preview.
- All resources load via CDN — no local dependencies needed.
