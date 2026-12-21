"""Run in the prepared directory with the workspace PDF runtime."""

from pathlib import Path
import json, subprocess, os, tempfile
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader
from PIL import Image

scripts = Path(__file__).resolve().parent
plan = json.loads(Path("plan.json").read_text())
tracks = plan["tracks"]
ends = plan["ends"]
total = len(ends)
numbers = [t["number"] for t in tracks if t["number"] is not None]
if (
    not numbers
    or numbers != list(range(1, len(numbers) + 1))
    or not ends
    or ends != sorted(set(ends))
    or ends[-1] != len(tracks)
):
    raise ValueError("Check continuous numbering and exclusive track ends")
labels = []
start = 0
for part, end in enumerate(ends, 1):
    group = tracks[start:end]
    nums = [t["number"] for t in group if t["number"]]
    if (
        not nums
        or len(group) > 100
        or sum(t["seconds"] for t in group) > 18000
        or sum(t["bytes"] for t in group) > 500_000_000
    ):
        raise ValueError(f"Invalid split at part {part}")
    title = plan["title"] + (f" — Part {part} of {total}" if total > 1 else "")
    if not 1 <= len(title.strip()) <= 140:
        raise ValueError("Shorten title")
    manifest = dict(
        title=title,
        tracks=[{k: t[k] for k in ("title", "file", "icon")} for t in group],
    )
    Path(f"part{part}.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False)
    )
    labels.append((part, str(nums[0]) if len(nums) == 1 else f"{nums[0]} – {nums[-1]}"))
    start = end

subprocess.run(["node", scripts / "icons.cjs"], check=True)
(src,) = [p for p in (Path("source.jpg"), Path("source.png")) if p.exists()]
pdfmetrics.registerFont(
    TTFont("GeorgiaB", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf")
)
config_dir = tempfile.TemporaryDirectory()
with tempfile.TemporaryDirectory() as temp:
    tmp = Path(temp)
    config = Path(config_dir.name) / "fonts.conf"
    config.write_text(
        f"<fontconfig><dir>/System/Library/Fonts/Supplemental</dir><cachedir>{config_dir.name}</cachedir></fontconfig>"
    )
    for part in range(total + 1):
        # One plain square for printing, then a separate labeled cover per playlist.
        c = Canvas(str(tmp / "cover.pdf"), pagesize=(1000, 1000))
        c.setFillColorRGB(0.025, 0.07, 0.16)
        c.rect(0, 0, 1000, 1000, stroke=0, fill=1)
        c.drawImage(str(src), 0, 0, 1000, 1000, preserveAspectRatio=True, mask="auto")
        if part and total > 1:
            pos = plan.get("badge", "lower-left")
            x = 630 if "right" in pos else 30
            y = 820 if "upper" in pos else 74
            c.setStrokeColorRGB(0.98, 0.72, 0.2)
            c.setLineWidth(7)
            c.roundRect(x, y, 340, 120, 15, stroke=1, fill=1)
            c.setLineWidth(2)
            c.roundRect(x + 9, y + 9, 322, 102, 8, stroke=1)
            c.setFont("GeorgiaB", 69 if part < 10 else 56)
            c.setFillColorRGB(1, 0.96, 0.81)
            c.drawCentredString(x + 170, y + 35, f"PART {part}")
        c.save()
        subprocess.run(
            [
                "pdftoppm",
                "-singlefile",
                "-r",
                "72",
                "-jpeg",
                "-jpegopt",
                "quality=96",
                tmp / "cover.pdf",
                f"cover-{part}",
            ],
            check=True,
            env=dict(os.environ, FONTCONFIG_FILE=str(config)),
        )
subprocess.run(
    ["sips", "-s", "format", "bmp", "cover-0.jpg", "--out", "source.bmp"], check=True
)
subprocess.run(["node", scripts / "dots.cjs", str(plan.get("gamma", 0.8))], check=True)
for dpi in (203, 300):
    name = f"Labels-{dpi}dpi.pdf"
    c = Canvas(name, pagesize=(288, 432))
    c.setTitle(plan["title"] + " | 4 x 6 | " + str(dpi) + " dpi")

    def text(x, y, font, size, s):
        c.setFont(font, size)
        c.drawCentredString(x * mm, y * mm, s)

    def line(x, y, X, Y, weight=0.55):
        c.setLineWidth(weight)
        c.line(x * mm, y * mm, X * mm, Y * mm)

    def star(x, y, r):
        p = c.beginPath()
        for k, (dx, dy) in enumerate(
            [
                (0, 1),
                (0.21, 0.2),
                (0.85, 0),
                (0.21, -0.2),
                (0, -1),
                (-0.21, -0.2),
                (-0.85, 0),
                (-0.21, 0.2),
            ]
        ):
            (p.lineTo if k else p.moveTo)((x + dx * r) * mm, (y + dy * r) * mm)
        p.close()
        c.drawPath(p, fill=1, stroke=0)

    for i, (part, chapters) in enumerate(labels):
        if i and i % 2 == 0:
            c.showPage()
        base = 80.2 if i % 2 == 0 else 21.2
        c.saveState()
        c.translate(9.8 * mm, base * mm)
        c.setLineWidth(0.42)
        c.roundRect(0, 0, 82 * mm, 51 * mm, 2.4 * mm)
        for x, d in [(0, -1), (82, 1)]:
            for y, e in [(0, -1), (51, 1)]:
                line(x + d * 0.7, y, x + d * 3.3, y, 0.4)
                line(x, y + e * 0.7, x, y + e * 3.3, 0.4)
        snap = lambda v: round(v * dpi / 25.4) * 72 / dpi
        left = snap(11.3) - 9.8 * mm
        bottom = snap(base + 1.5) - base * mm
        w = snap(48)
        c.drawInlineImage(Image.open(f"{dpi}.png"), left, bottom, w, w)
        if plan.get("print_title"):
            caption = plan["print_title"]
            size = min(
                8, 46 * mm / pdfmetrics.stringWidth(caption, "Helvetica-Bold", 1)
            )
            if size < 5.5:
                raise ValueError("Shorten print_title for legibility")
            c.setFillGray(1)
            c.rect(left, bottom, w, 4.3 * mm, stroke=0, fill=1)
            c.setFillGray(0)
            text(25.5, 2.8, "Helvetica-Bold", size, caption)
        line(51, 2, 51, 49, 0.85)
        for y in (45.7, 15.7):
            line(54, y, 63.6, y)
            line(69.4, y, 79, y)
            star(66.5, y, 1.85)
        text(66.5, 39.3, "GeorgiaB", 11, "P A R T")
        text(
            66.5,
            23.8 if str(part)[-1] in "34579" else 20.8,
            "GeorgiaB",
            55 if part < 10 else 39,
            str(part),
        )
        text(66.5, 10.45, "Helvetica-Bold", 6.9, plan["kind"].upper())
        text(66.5, 4.65, "GeorgiaB", 11, chapters)
        c.restoreState()
    c.showPage()
    c.save()
    doc = PdfReader(name)
    assert len(doc.pages) == (total + 1) // 2 and all(
        list(page.mediabox) == [0, 0, 288, 432] for page in doc.pages
    )
    subprocess.run(
        ["pdftoppm", "-png", "-scale-to", "950", name, f"proof-{dpi}"],
        check=True, env=dict(os.environ, FONTCONFIG_FILE=str(config)),
    )
    print(name, len(doc.pages), "pages")
config_dir.cleanup()
