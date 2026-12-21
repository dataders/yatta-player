"""Preflight a rendered set. Only --publish can upload to Yoto."""

import argparse
import hashlib
import json
from pathlib import Path
import yatta as y

session = Path.home() / ".config/yatta/session.json"


def token():
    return y.access_token(session, write=True)


def library():
    return y.request_json(y.API_URL + "/content/mine", token=token())["cards"]


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False))
    temp.replace(path)


def cached(path, category, fn):
    key = hashlib.sha256(path.read_bytes()).hexdigest()
    ref = Path("cache") / (key + "." + category)
    if not ref.exists():
        write(ref, fn())
    return json.loads(ref.read_text())


def signature(card):
    return (
        card["title"],
        card["metadata"]["cover"]["imageL"],
        [
            (
                c["title"],
                c["display"]["icon16x16"],
                [
                    (t["title"], t["trackUrl"], t["display"]["icon16x16"])
                    for t in c["tracks"]
                ],
            )
            for c in card["content"]["chapters"]
        ],
    )


def build(m, cover):
    card = y.new_card(m["title"])
    for t in m["tracks"]:
        print(t["title"], flush=True)
        path = Path(t["file"])
        image = Path(t["icon"])

        def audio():
            r = y.upload_audio(path.read_bytes(), "audio/mpeg", token())
            return {k: r[k] for k in ("transcodedInfo", "transcodedSha256")}

        result = cached(path, "audio", audio)
        icon = cached(image, "icon", lambda: y.upload_icon(image, token()))
        y.add_chapter(
            card,
            y.recording_key(t["title"], path.read_bytes()),
            t["title"],
            result,
            icon,
        )

    def upload():
        url = (
            y.API_URL
            + "/media/coverImage/user/me/upload?autoconvert=true&coverType=default"
        )
        return y.request_json(
            url, token=token(), image_upload=("image/jpeg", cover.read_bytes())
        )["coverImage"]["mediaUrl"]

    url = cached(cover, "cover", upload)
    if not url.startswith("https://"):
        raise ValueError("No HTTPS cover returned")
    card["metadata"]["cover"] = {"imageL": url}
    return card


def preflight():
    plan = json.loads(Path("plan.json").read_text())
    jobs = []
    seen = set()
    start = 0
    count = len(plan["ends"])
    for i, end in enumerate(plan["ends"], 1):
        _, m = y.load_manifest(Path(f"part{i}.json"))
        expected = plan["title"] + (f" — Part {i} of {count}" if count > 1 else "")
        group = plan["tracks"][start:end]
        if m["title"] != expected or m["tracks"] != [
            {k: t[k] for k in ("file", "title", "icon")} for t in group
        ]:
            raise ValueError("Plan changed. Render again.")
        cover = y.local_file(Path("."), f"cover-{i}.jpg")
        for t in m["tracks"]:
            key = y.recording_key(t["title"], Path(t["file"]).read_bytes())
            if key in seen:
                raise ValueError("Duplicate recording: " + t["title"])
            seen.add(key)
        print(
            m["title"],
            len(group),
            "tracks",
            round(sum(t["seconds"] for t in group) / 60, 1),
            "min",
        )
        jobs.append((m, cover, Path(f"part{i}.receipt")))
        start = end
    if not jobs or start != len(plan["tracks"]):
        raise ValueError("Incomplete plan")
    return jobs


def publish(jobs):
    existing = library()
    for m, _, receipt in jobs:
        if not receipt.exists():
            y.check_new_title(m["title"], existing)
        else:
            saved = json.loads(receipt.read_text())
            if not saved["id"]:
                raise ValueError(
                    "Uncertain prior save. Inspect library and reconcile before retrying."
                )
            if saved["title"] != m["title"]:
                raise ValueError("Receipt title mismatch")
    for m, cover, receipt in jobs:
        card = build(m, cover)
        if receipt.exists():
            cid = json.loads(receipt.read_text())["id"]
        else:
            y.check_new_title(m["title"], library())
            write(receipt, dict(title=m["title"], id=None))
            cid, _ = y.save_card(card, token())
            write(receipt, dict(title=m["title"], id=cid))
        result = y.get_playlist(cid, token())["card"]
        if result["cardId"] != cid or signature(result) != signature(card):
            raise ValueError(
                f"Verification failed for {cid}. Inspect before making changes."
            )
        print("Verified", cid, m["title"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    jobs = preflight()
    if args.publish:
        with y.session_lock(session.with_name("playlist.json")):
            publish(jobs)
