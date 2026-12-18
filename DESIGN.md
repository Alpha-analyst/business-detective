# Design system: Alpha portfolio apps (FinAudit AI, Business Detective AI)

Direction taken from three references the owner picked: **Onverre** (hairline grid, KPI strip that doubles as a filter, one blue), **Seline** (soft canvas, white panels, sidebar with keyboard hints, bar-in-row lists, AI chat with suggestion chips) and **Humblytics** (plain tables of metric/before/after, one sparing warm accent). Patterns are borrowed; no logos, copy or illustrations are.

The one memorable element: **evidence on the page**. Every finding shows the real report page with a highlighter mark over the exact number. Everything else stays quiet.

## Color
| Token | Value | Role |
|---|---|---|
| `--ink` | #15181D | Body text, headings |
| `--ink-2` | #475467 | Secondary text |
| `--muted` | #667085 | Hints, captions, axis labels |
| `--line` | #E4E7EC | Hairlines between cells and panels |
| `--canvas` | #F6F7F9 | App background |
| `--panel` | #FFFFFF | Panels, tables |
| `--primary` | #1570EF | Buttons, links, focus ring, selected state |
| `--primary-soft` | #EAF2FE | Selected row, bar fill in lists |
| `--mark` | #FFD84D | Highlighter over evidence (only use) |
| `--error` / bg | #B42318 / #FEF3F2 | Errors, negative deltas |
| `--warn` / bg | #B54708 / #FFFAEB | Warnings |
| `--ok` / bg | #067647 / #ECFDF3 | Verified, positive deltas |
All text pairs meet 4.5:1 on their backgrounds. Light theme only for now.

## Typography
Instrument Sans (self-hosted via Fontsource), one family. Numbers use tabular figures.
Scale: 12 / 13 / 14 (app body) / 16 / 20 / 28 / 40 px. Line height 1.5 body, 1.2 headings. Weights 400, 500, 600.
App body is 14px because these are dense data screens; long reading text (help, reports) is 16px.
No all-caps labels, no monospace labels, no eyebrow text above headings.

## Spacing and shape
4px base: 4, 8, 12, 16, 24, 32, 48. Sidebar 232px. Content max 1440px.
Radius: 6px controls, 10px app panels; cells inside a panel are square, separated by `--line` hairlines (Onverre).
Shadows: none, except popovers (0 8px 24px rgba(16,24,40,.12)).

## Components
- Buttons: primary (blue fill), secondary (white, hairline), quiet (text only). Hover darkens 6%, focus ring 2px `--primary` with 2px offset, disabled 45% opacity.
- KPI strip: equal cells, big number, label with small delta or count chip; clicking a cell filters the view; selected cell has a 2px blue bottom rule.
- Lists: bar-in-row (Seline): a soft bar behind the label shows share; value right-aligned.
- Tables: hairline rows, right-aligned numbers, sticky header.
- Chips: severity and confidence use tinted background + darker text, never colour alone (always with words).
- Sidebar: product mark, nav with single-key shortcuts shown in a small key cap.
- AI chat (Business Detective): suggestion chips above the input; every answer shows the SQL and the source rows.

## Icons and imagery
Lucide icons at 16px, 1.75 stroke. No stock photos or decorative illustrations; the only imagery is real document pages and charts.
