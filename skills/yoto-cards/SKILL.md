---
name: yoto-cards
description: Turn a local MP3 folder into private Yoto Make Your Own playlists, custom pixel art with continuous progress bars, labeled covers and printable 4×6 thermal card labels. Use for Yoto audiobook or music requests and bare MP3 folder paths in an established Yatta Player workflow. Exclude NFC movie cards and unrelated MP3 work.
---

# Yoto cards

For a full run, prepare, illustrate, publish, verify and deliver the PDFs. Treat a folder supplied for this established workflow as the input. Respect narrower requests such as preview, labels only or offline. Only publish when the user requests the full workflow or authorizes publishing. If intent is ambiguous, finish local prep and clarify before uploads. Never send a print job or change existing playlists as a side effect.

## Prepare

Use the Mac checkout at ~/Developer/yatta-player or the user's current Yatta checkout. Set S to the absolute scripts directory beside this SKILL.md and REPO to the checkout. Work in a fresh ignored directory under $REPO/data per book. Reuse its plan and receipts on retries. Run with uv and Node 22.15+ with zlib.crc32, macOS afinfo and sips. For PDFs use the PDF skill, the workspace dependency tool's bundled Python (PDFPY), and pdftoppm on PATH.

Inspect the folder, cover and track names. Group separate books independently. Use the clean book or album title and preserve edition information. For authorized publishing, check the existing library with uv run yatta.py playlists from the checkout, including likely title variants. Reuse the signed-in session. If needed, run the CLI's login --write with the public client ID from the configured environment or .env. Keep tokens private.

```sh
uv run --no-project --offline "$S/plan.py" "$FOLDER" "$JOB" "$TITLE"
cd "$JOB"
```

Use --music for songs. Music mode numbers every track, including any credits. Review plan.json for missing tracks, disc order, numbering and titles. The planner reads top-level MP3s, sorts naturally, preserves opening and end credits, and balances whole tracks within 100 tracks, 5 hours and 500 MB per card. It uses source byte sizes conservatively. For multidisc folders stage ordered copies with numeric prefixes. For tracks above 60 minutes or 100 MB, split working copies at natural breaks and remeasure. Never alter originals. Edit the plan before rendering. Each ends entry is the cumulative number of files including credits. For audiobooks give credits null numbers and other tracks consecutive numbers starting at 1 across the whole book. Match existing confirmed label splits where possible.

## Artwork and printing

Use the copied source.jpg or source.png. If absent, use embedded album art, a user-supplied image, or the imagegen skill to produce a legible original square cover with title. Inspect the cover. Set badge in plan.json to lower-left, lower-right, upper-left or upper-right to avoid important details. A single playlist keeps the plain cover.

Author art.txt in the job folder. Draw one distinct, story-specific pixel motif per track in plan order, including credits. Use bright silhouettes and simple details. One line per icon, slash-separated rows, up to 16 columns × 14 rows, no blank lines. The renderer centers each drawing and reserves the top row for gold progress, a light marker and a dark remaining segment across the book. Credits have no bar. Example lightning bolt:

```text
....yyyy/...yyyg/..yyyg/.yyyyyyy/...yyg/..yyg/.yg/g
```

Palette is . black, w ivory, y yellow, g gold, o orange, r red, d crimson, p pink, v violet, m purple, b blue, c cyan, t teal, l lime, s silver, a slate, h brown, k dark brown. See icons.cjs for exact colors.

```sh
"$PDFPY" "$S/render.py"
PYTHONPATH="$REPO" uv run --no-project --offline python -B "$S/publish.py"
```

Review preview.png, numbered cover JPEGs and both Labels PDFs. Inspect the proof-*.png pages generated with pdftoppm. Adjust art, badge placement or gamma in plan.json for contrast (default 0.8, lower lightens) and rerender before publishing. If the title disappears in the dots, set print_title to a short clear title for a white caption strip along the lower edge. cover-0.jpg is the plain print source. The PDFs use 82 × 51 mm rounded labels, two per portrait 4×6 inch sheet, with cutting guides and chapter or track ranges.

## Publish and verify

For an authorized run, from the reviewed job directory:

```sh
PYTHONPATH="$REPO" uv run --no-project --offline python -B "$S/publish.py" --publish
```

This creates new private MYO playlists only. It checks titles, caches completed uploads locally, records each card ID, then checks saved titles, audio order, icons and cover URLs. Keep a job tied to one Yoto account. Reuse it after transient errors. Stop after two failed retries. If a save is uncertain, inspect the library and compare the exact card contents to the cached references before reconciling the receipt. Never blindly repeat a save, overwrite an existing card or remove receipts to bypass a collision.

Report verified IDs, part ranges, artwork previews and absolute links to both 203 and 300 dpi PDFs. Recommend actual size at 100%. State any pending steps such as linking physical cards and testing playback. Distinguish offline outputs from published cards.
