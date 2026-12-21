"""Prepare one local audiobook or music collection on macOS."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess


def split(tracks):
    # Minimize card count first, then squared duration to balance the parts.
    costs = [(0, 0, [])]
    for end in range(1, len(tracks) + 1):
        seconds = size = 0
        choices = []
        for start in range(end - 1, max(-1, end - 101), -1):
            t = tracks[start]
            seconds += t["seconds"]
            size += t["bytes"]
            if seconds > 18000 or size > 500_000_000:
                break
            if not t["number"] or not tracks[end - 1]["number"]:
                if not any(x["number"] for x in tracks[start:end]):
                    continue
            count, score, cuts = costs[start]
            if count < float("inf"):
                choices.append((count + 1, score + seconds**2, cuts + [end]))
        costs.append(min(choices, default=(float("inf"), 0, [])))
    if not costs[-1][2]:
        raise ValueError("Cannot split without isolating credits. Review the tracks.")
    return costs[-1][2]


def prepare(folder, out, title, music=False):
    def natural(p):
        return [
            int(x) if x.isdecimal() else x
            for x in re.split(r"(\d+)", p.name.casefold())
        ]

    paths = sorted(
        (
            p
            for p in folder.iterdir()
            if p.suffix.lower() == ".mp3" and not p.name.startswith(".") and p.is_file()
        ),
        key=natural,
    )
    if not paths or not title.strip():
        raise ValueError("Provide a title and a folder with MP3s.")
    tracks = []
    number = 0
    for i, p in enumerate(paths, 1):
        if p.is_symlink():
            raise ValueError(f"Review symlink {p}")
        info = subprocess.check_output(["afinfo", str(p.resolve())], text=True)
        duration = re.search(r"estimated duration:\s*([\d.]+)", info)
        seconds = float(duration[1]) if duration else 0
        size = p.stat().st_size
        if not 0 < seconds <= 3600 or not 0 < size <= 100_000_000:
            raise ValueError(
                f"Check duration and size or split this track first: {p.name}"
            )
        name = re.sub(r"^\d+\s*[-._–—]\s*", "", p.stem).strip()
        credit = not music and re.fullmatch(
            r"(opening|closing|end|intro|outro) credits?", name, re.I
        )
        if not credit:
            number += 1
            if not music and not re.match(r"chapter\s+", name, re.I):
                name = f"Chapter {number} — {name}"
        tracks.append(
            dict(
                source=p.name,
                file=f"audio/{i:04}.mp3",
                title=name,
                seconds=seconds,
                bytes=size,
                number=None if credit else number,
                icon=f"icons/{i}.png",
            )
        )
    plan = dict(
        title=title.strip(),
        kind="Tracks" if music else "Chapters",
        tracks=tracks,
        ends=split(tracks),
    )
    out.mkdir(parents=True, exist_ok=False)
    for d in ["audio", "icons", "cache"]:
        (out / d).mkdir()
    for p, t in zip(paths, tracks):
        shutil.copyfile(p, out / t["file"])
    covers = [
        p
        for p in folder.iterdir()
        if p.name.lower() in ("folder.jpg", "cover.jpg", "cover.png", "folder.png")
        and p.is_file()
        and not p.is_symlink()
    ]
    if covers:
        src = sorted(covers, key=lambda p: (p.stem.lower() != "folder", p.name))[0]
        shutil.copyfile(src, out / ("source" + src.suffix.lower()))
    (out / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False))
    print(len(paths), "tracks, end positions including credits:", plan["ends"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("title")
    ap.add_argument("--music", action="store_true")
    prepare(**vars(ap.parse_args()))
