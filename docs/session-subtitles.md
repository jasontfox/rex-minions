# Session subtitles

Apply the [approved left design](session-labels.png) to the task list.
Keep the existing native Rex flavor, watcher and session picker. No live
installation changes. The reference calls for smaller type where possible.
On Rex 1.1.0-preview.3 API 65, style sizing options had no effect on the
VT frame, the frame has no text-size or graphics method and print replaced
OSC sizing controls. Use regular-weight #889db9 for session text and bold
foreground for healthy task descriptions. Preserve the exact alias text
for all identifiers and ASCII mode. Do not substitute lookalike glyphs.

- Keep the current age-colored icon and optional pulse. Start the full
  readable task at column 5. The feed caps labels at 16 ASCII characters. They fit even at 24 columns.
  Clip any oversized synthetic description at the frame edge only.
  On the very next line put the session alias alone at column 7, including
  the existing uncertainty suffix or lone question mark. Remove the TASK
  and SESSION headings. Retain muted stale tasks and the warning.
- Follow the reference header with bold scope on the left and recent and
  quiet counts on the right when they fit. Otherwise stack them. Keep
  existing status, outcome, footer, resize and picker interactions. Do
  not show a redundant CODEX line. Outcomes and unavailable hints apply
  only to empty scopes. Never spend a third header line on open rows. Preserve the stale last-read diagnostic.
- Reserve header and footer first. Fit as many whole two-line tasks as
  possible, including at least one at 24×6 with open rows. Use spare lines
  for the quiet divider first and then blank spacing between tasks if all
  gaps fit, without reducing capacity. Pad before the footer. Scroll by
  task, clamp after resize/removal, and retain identity across updates.
  Never show a detached alias. Preserve the v0.5.1 removal of visible
  thread IDs, action text and numeric ages from task rows.

Check native and plain captures at 24×6, 32×16, 60×16 and 80×24, even
and odd body heights, compact scroll through the last item, quiet boundary,
uncertain sessions, repeated labels, stale recovery, motion, ASCII,
selection and reload. Inspect the actual colored result in Leaf.

## Implemented layout

![Native task list with indented session IDs](session-subtitles.png)

This 40×16 example renders a disposable Rex HTML capture with synthetic
tasks and motion off. The terminal uses one cell size. Session IDs use
regular weight and a muted color. Extra room separates tasks and sections.
