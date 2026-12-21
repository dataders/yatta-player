"""Read and edit Make Your Own playlists through the public Yoto API."""

import argparse
import base64
from contextlib import contextmanager
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import webbrowser


AUTH_URL = "https://login.yotoplay.com"
API_URL = "https://api.yotoplay.com"
REDIRECT_URI = "http://127.0.0.1:8787/callback"
SCOPES = "user:content:view family:devices:view offline_access"
WRITE_SCOPE = "user:content:manage"
MAX_TRACK_BYTES = 100_000_000
DEFAULT_ICON = "yoto:#aUm9i3ex3qqAMYBv-i-O-pYMKuMJGICtR3Vhf289u2Q"
AUDIO_TYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav"}


class YattaError(Exception):
    pass


class YotoHTTPError(YattaError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, *, form=None, body=None, token=None, image_upload=None):
    request = Request(url, headers={"Accept": "application/json"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    if image_upload is not None:
        content_type, request.data = image_upload
        request.add_header("Content-Type", content_type)
    elif form is not None:
        request.data = urlencode(form).encode("ascii")
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
    elif body is not None:
        request.data = json.dumps(body).encode("utf-8")
        request.add_header("Content-Type", "application/json")

    try:
        with build_opener(NoRedirects()).open(request, timeout=20) as response:
            payload = json.load(response)
    except HTTPError as error:
        message = f"Yoto returned HTTP {error.code} for {urlsplit(url).path}."
        if form and form.get("grant_type") == "refresh_token" and error.code in (400, 401, 403):
            message += " Sign in again with `uv run yatta.py login`."
        elif token and error.code in (401, 403):
            message += " Check your developer app scopes and sign in again."
        elif (body is not None or image_upload is not None) and error.code == 400:
            try:
                detail = json.load(error).get("error", {})
                if isinstance(detail, dict):
                    detail = detail.get("message")
                if isinstance(detail, str) and detail:
                    message += " " + " ".join(detail.split())[:300]
            except (AttributeError, ValueError):
                pass
        raise YotoHTTPError(error.code, message) from error
    except (URLError, TimeoutError) as error:
        raise YattaError(f"Could not reach {urlsplit(url).hostname}.") from error
    except ValueError as error:
        raise YattaError("Yoto returned invalid JSON.") from error
    if not isinstance(payload, dict):
        raise YattaError("Yoto returned an unexpected response.")
    return payload


def authorize(client_id, scopes=SCOPES):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(32)
    params = {
        "audience": API_URL,
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": scopes,
        "state": state,
        "code_challenge": challenge.decode("ascii").rstrip("="),
        "code_challenge_method": "S256",
    }
    result = {}

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def log_message(self, format, *args):
            pass  # The callback URL contains the authorization code.

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != "/callback":
                self.send_error(404)
                return
            query = parse_qs(url.query)
            returned_state = query.get("state", [""])
            if len(returned_state) != 1 or not secrets.compare_digest(
                returned_state[0].encode(), state.encode()
            ):
                self.send_error(400, "Invalid login state")
                return
            codes = query.get("code", [])
            if "error" in query:
                result["denied"] = True
            elif len(codes) == 1:
                result["code"] = codes[0]
            else:
                self.send_error(400, "Missing or invalid authorization code")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"Return to Yatta in your terminal to see the sign-in result.\n")

    redirect = urlsplit(REDIRECT_URI)
    try:
        server = HTTPServer((redirect.hostname, redirect.port), Callback)
    except OSError as error:
        raise YattaError(f"Could not listen on {redirect.netloc}: {error.strerror}.") from error

    with server:
        login_url = f"{AUTH_URL}/authorize?{urlencode(params)}"
        print(f"Sign in to Yoto in your browser.\n{login_url}", file=sys.stderr, flush=True)
        webbrowser.open(login_url)
        deadline = time.monotonic() + 180
        while not result and time.monotonic() < deadline:
            server.timeout = max(0, deadline - time.monotonic())
            server.handle_request()

    if "denied" in result:
        raise YattaError("Yoto sign-in was declined or failed in the browser.")
    if "code" not in result:
        raise YattaError("Timed out waiting for Yoto sign-in.")
    return dict(
        grant_type="authorization_code",
        client_id=client_id,
        code_verifier=verifier,
        code=result["code"],
        redirect_uri=REDIRECT_URI,
    )


@contextmanager
def session_lock(path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save_session(path, form, *, scopes=SCOPES, required_scope=None):
    response = request_json(f"{AUTH_URL}/oauth/token", form=form)
    refresh_token = response.get("refresh_token")
    access_token = response.get("access_token")
    expires_in = response.get("expires_in")
    if not (
        isinstance(refresh_token, str) and refresh_token
        and isinstance(access_token, str) and access_token
        and isinstance(expires_in, (int, float)) and expires_in > 0
    ):
        raise YattaError("Yoto did not issue a complete session. Check that offline access is enabled.")
    granted_scopes = response.get("scope", scopes)
    if required_scope and required_scope not in granted_scopes.split():
        raise YattaError(f"Yoto did not grant {required_scope}. Check the app settings and sign in again.")
    session = {
        "client_id": form["client_id"],
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": time.time() + expires_in,
        "scope": granted_scopes,
    }
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
        try:
            json.dump(session, temp)
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(temporary_path, path)
        finally:
            temporary_path.unlink(missing_ok=True)
    return access_token


def access_token(path, *, write=False):
    # Yoto rotates refresh tokens. Read and replace the session under the same lock.
    with session_lock(path):
        try:
            session = json.loads(path.read_text())
        except FileNotFoundError as error:
            raise YattaError("Sign in first with `uv run yatta.py login`.") from error
        except ValueError as error:
            raise YattaError("The local session is unreadable. Sign in again.") from error
        scopes = session.get("scope", SCOPES)
        if write and WRITE_SCOPE not in scopes.split():
            raise YattaError("Playlist writes require `uv run yatta.py login --write` with your client ID.")
        if session["expires_at"] > time.time() + 30:
            return session["access_token"]
        return save_session(path, dict(
            grant_type="refresh_token",
            client_id=session["client_id"],
            refresh_token=session["refresh_token"],
        ), scopes=scopes)


def get_playlist(card_id, token):
    if card_id in (".", ".."):
        raise YattaError("Expected a playlist card ID from `yatta.py playlists`.")
    return request_json(f"{API_URL}/content/{quote(card_id, safe='')}", token=token)


def show_playlist(card_id, token, as_json):
    response = get_playlist(card_id, token)
    if as_json:
        print(json.dumps(response, indent=2))
        return
    card = response["card"]
    print(f"{card['cardId']}\t{card['title']}")
    for index, chapter in enumerate(card["content"].get("chapters", []), start=1):
        print(f"{index}. {chapter.get('title') or '(untitled chapter)'}")


def upload_audio(audio, content_type, token):
    endpoint = f"{API_URL}/media/transcode/audio/uploadUrl"
    upload = request_json(endpoint, token=token)["upload"]
    upload_id = upload["uploadId"]
    if upload["uploadUrl"]:
        upload_url = upload["uploadUrl"]
        if urlsplit(upload_url).scheme != "https":
            raise YattaError("Yoto returned an upload URL without HTTPS.")
        # The signed URL authorizes this PUT. Keep the account token on Yoto's API.
        request = Request(upload_url, data=audio, method="PUT", headers={"Content-Type": content_type})
        try:
            with build_opener(NoRedirects()).open(request, timeout=90):
                pass
        except HTTPError as error:
            raise YattaError(f"Audio upload failed with HTTP {error.code}.") from error
        except (URLError, TimeoutError) as error:
            raise YattaError("Could not complete the audio upload.") from error

    endpoint = f"{API_URL}/media/upload/{quote(upload_id, safe='')}/transcoded?loudnorm=false"
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            transcode = request_json(endpoint, token=token).get("transcode", {})
        except YotoHTTPError as error:
            if error.status != 404:
                raise
        else:
            if transcode.get("transcodedSha256"):
                return transcode
            if transcode.get("error") or (transcode.get("progress") or {}).get("phase") in ("error", "failed"):
                raise YattaError("Yoto could not transcode the recording.")
        time.sleep(2)
    raise YattaError("Yoto is still transcoding the recording after two minutes.")


def check_audio(path):
    content_type = AUDIO_TYPES.get(path.suffix.lower())
    if content_type is None:
        raise YattaError("Use an .m4a Voice Memo, an .mp3 file, or a .wav file.")
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_TRACK_BYTES:
        raise YattaError("Choose a nonempty audio file no larger than 100 MB.")
    return content_type


def recording_key(track_title, audio):
    return hashlib.sha256(track_title.encode() + b"\0" + audio).hexdigest()[:20]


def new_card(title):
    return {"title": title, "metadata": {}, "content": {"chapters": [], "playbackType": "linear"}}


def add_chapter(card, key, track_title, transcode, icon=DEFAULT_ICON):
    chapters = card["content"]["chapters"]
    info = transcode["transcodedInfo"]
    duration, size = info["duration"], info["fileSize"]
    if not 0 < duration <= 3600 or not 0 < size <= MAX_TRACK_BYTES:
        raise YattaError("The transcoded recording exceeds Yoto's per-track limits or is empty.")
    tracks = [track for chapter in chapters for track in chapter["tracks"]]
    media = card.setdefault("metadata", {}).setdefault("media", {})
    total_duration = sum(track.get("duration") or 0 for track in tracks) + duration
    total_size = sum(track.get("fileSize") or 0 for track in tracks) + size
    if len(tracks) >= 100 or total_duration > 18_000 or total_size > 500_000_000:
        raise YattaError("Adding this recording would exceed Yoto's playlist limits.")
    media.update(duration=total_duration, fileSize=total_size, readableFileSize=round(total_size / 1048576, 1))

    fields = {"key": key, "title": track_title, "overlayLabel": str(len(chapters) + 1),
              "duration": duration, "fileSize": size, "display": {"icon16x16": icon}}
    track = {**fields, "trackUrl": f"yoto:#{transcode['transcodedSha256']}", "type": "audio",
             "uid": "", "format": info["format"]}
    if info.get("channels") in ("mono", "stereo"):
        track["channels"] = info["channels"]
    chapters.append({**fields, "tracks": [track]})


def save_card(card, token, card_id=None):
    payload = request_json(f"{API_URL}/content", token=token, body=card)["card"]
    saved_id = payload["cardId"]
    if card_id is not None and saved_id != card_id:
        raise YattaError(f"Yoto returned a different playlist ID ({saved_id}) after the append.")
    return saved_id, payload["title"]


def check_new_title(title, cards):
    if any(card["title"].strip().casefold() == title.casefold() for card in cards):
        raise YattaError("A playlist with that title already exists. Use its card ID to append.")


def publish_recording(path, token, *, title, track_title, card_id=None):
    content_type = check_audio(path)
    track_title = (track_title if track_title is not None else path.stem).strip()
    if not track_title or (card_id is None and not 1 <= len(title.strip()) <= 140):
        raise YattaError("Supply a track title and, for a new playlist, a title of 1–140 characters.")
    if card_id is not None and not re.fullmatch(r"[a-zA-Z0-9]{5}", card_id):
        raise YattaError("Use the five-character card ID from `uv run yatta.py playlists`.")

    cards = request_json(f"{API_URL}/content/mine", token=token)["cards"]
    if card_id is None:
        title = title.strip()
        check_new_title(title, cards)
    elif all(card["cardId"] != card_id for card in cards):
        raise YattaError("That card ID is absent from your own Make Your Own playlists.")

    audio = path.read_bytes()
    key = recording_key(track_title, audio)
    if card_id is not None:
        card = get_playlist(card_id, token)["card"]
        if any(chapter["key"] == key for chapter in card["content"]["chapters"]):
            print(f"{card_id}\t{card['title']}\tTrack already present")
            return

    transcode = upload_audio(audio, content_type, token)
    if card_id is None:
        card = new_card(title)
    else:
        # Read again after transcoding so we include edits made during the upload.
        card = get_playlist(card_id, token)["card"]
    chapters = card["content"]["chapters"]
    if any(chapter["key"] == key for chapter in chapters):
        print(f"{card_id}\t{card['title']}\tTrack already present")
        return
    add_chapter(card, key, track_title, transcode)
    saved_id, saved_title = save_card(card, token, card_id)
    print(f"{saved_id}\t{saved_title}\t{track_title}")


ICON_TYPES = {".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def upload_icon(path, token):
    data = path.read_bytes()
    # Preserve pixels on native 16x16 RGBA PNGs. Yoto converts other sizes and formats.
    native = (data.startswith(b"\x89PNG\r\n\x1a\n") and
              data[16:26] == bytes([0, 0, 0, 16, 0, 0, 0, 16, 8, 6]))
    query = urlencode({"autoConvert": "false" if native else "true", "filename": path.stem})
    result = request_json(f"{API_URL}/media/displayIcons/user/me/upload?{query}",
                          token=token, image_upload=(ICON_TYPES[path.suffix.lower()], data))
    media_id = result["displayIcon"]["mediaId"]
    if not isinstance(media_id, str) or not media_id:
        raise YattaError("Yoto returned no icon media ID.")
    return f"yoto:#{media_id}"


def folder_manifest(folder):
    def natural_order(path):
        return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name.casefold())]

    files = sorted((p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")),
                   key=lambda p: p.name)
    tracks = []
    for path in sorted(files, key=natural_order):
        if path.suffix.lower() not in AUDIO_TYPES:
            continue
        track = {"file": path.name, "title": path.stem}
        icons = [p for p in files if p.stem.casefold() == path.stem.casefold()
                 and p.suffix.lower() in ICON_TYPES]
        if len(icons) > 1:
            raise YattaError(f"Multiple icons match {path.name}. Choose one in a JSON manifest.")
        if icons:
            track["icon"] = icons[0].name
        tracks.append(track)
    return {"title": folder.resolve().name, "tracks": tracks}


def local_file(root, name):
    if not isinstance(name, str) or not name.strip() or "\0" in name:
        raise YattaError("Expected a nonempty file path.")
    path = root / name
    if Path(name).is_absolute() or not path.resolve().is_relative_to(root.resolve()):
        raise YattaError(f"Use a relative path inside the playlist folder for {name}.")
    if not path.is_file() or not path.stat().st_size:
        raise YattaError(f"Missing or empty file: {name}")
    with path.open("rb") as stream:
        stream.read(1)
    return path


def load_manifest(source, title=None):
    if source.is_dir():
        root, manifest = source, folder_manifest(source)
    else:
        root = source.parent
        try:
            manifest = json.loads(source.read_text(encoding="utf-8"))
        except ValueError as error:
            raise YattaError(f"Invalid JSON in {source}: {error}") from error
    if not isinstance(manifest, dict) or manifest.keys() - {"title", "tracks"}:
        raise YattaError("Expected a JSON object with title and tracks.")
    title = manifest.get("title") if title is None else title
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 140:
        raise YattaError("Supply a playlist title of 1–140 characters.")
    tracks = manifest.get("tracks")
    if not isinstance(tracks, list) or not 1 <= len(tracks) <= 100:
        raise YattaError("Expected 1–100 tracks in the playlist.")
    seen = set()
    for index, track in enumerate(tracks, 1):
        try:
            if not isinstance(track, dict) or track.keys() - {"file", "title", "icon"}:
                raise YattaError("Expected file and optional title and icon fields.")
            path = local_file(root, track.get("file"))
            check_audio(path)
            name = track.get("title", path.stem)
            if not isinstance(name, str) or not name.strip():
                raise YattaError("Expected a nonempty track title.")
            track["title"] = name.strip()
            identity = (path.resolve(), track["title"])
            if identity in seen:
                raise YattaError(f"Duplicate recording {path.name} with the same title.")
            seen.add(identity)
            if "icon" in track:
                icon = local_file(root, track["icon"])
                if icon.suffix.lower() not in ICON_TYPES:
                    raise YattaError("Use PNG, GIF or JPEG for the icon.")
        except YattaError as error:
            raise YattaError(f"Track {index}: {error}") from error
    return root, {"title": title.strip(), "tracks": tracks}


def publish_batch(root, manifest, session):
    card = new_card(manifest["title"])
    tracks = manifest["tracks"]
    icons = {}
    keys = set()
    token = access_token(session, write=True)
    check_new_title(card["title"], request_json(f"{API_URL}/content/mine", token=token)["cards"])
    for index, track in enumerate(tracks, 1):
        path = root / track["file"]
        print(f"[{index}/{len(tracks)}] {track['title']}", file=sys.stderr, flush=True)
        try:
            audio = path.read_bytes()
            key = recording_key(track["title"], audio)
            if key in keys:
                raise YattaError("Duplicate audio with the same track title.")
            keys.add(key)
            token = access_token(session, write=True)
            transcode = upload_audio(audio, AUDIO_TYPES[path.suffix.lower()], token)
            del audio
            icon = DEFAULT_ICON
            if "icon" in track:
                image = root / track["icon"]
                if image not in icons:
                    icons[image] = upload_icon(image, access_token(session, write=True))
                icon = icons[image]
            add_chapter(card, key, track["title"], transcode, icon)
        except (YattaError, OSError) as error:
            raise YattaError(f"Track {index} ({path.name}): {error}") from error
    token = access_token(session, write=True)
    check_new_title(card["title"], request_json(f"{API_URL}/content/mine", token=token)["cards"])
    saved_id, title = save_card(card, token)
    print(f"{saved_id}\t{title}\t{len(tracks)} tracks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    login = commands.add_parser("login", help="Sign in on Yoto's website")
    login.add_argument("--client-id", default=os.environ.get("YOTO_CLIENT_ID"))
    login.add_argument("--write", action="store_true", help="Request permission to publish and edit playlists")
    for name, help_text in (("playlists", "List your MYO playlists"), ("players", "List family players")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--json", action="store_true", help="Print the API response as JSON")
        if name == "playlists":
            command.add_argument("card_id", nargs="?", help="Show the chapters of one playlist")
    create = commands.add_parser("create", help="Create a new playlist with one recording")
    create.add_argument("title", help="Title for the new playlist")
    append = commands.add_parser("append", help="Add a recording to an existing playlist")
    append.add_argument("card_id", help="Card ID of one of your playlists")
    for command in (create, append):
        command.add_argument("audio", type=Path, help="Local MP3, M4A, or WAV file")
        command.add_argument("--track-title", help="Track title, defaults to the filename without its extension")
    batch = commands.add_parser("batch", help="Create one playlist from a folder or ordered JSON manifest")
    batch.add_argument("source", type=Path, help="Folder of recordings or a JSON manifest")
    batch.add_argument("--title", help="Override the folder name or manifest title")
    batch.add_argument("--dry-run", action="store_true", help="Print editable JSON without signing in or uploading")
    args = parser.parse_args()
    session = Path.home() / ".config" / "yatta" / "session.json"

    try:
        if args.command == "login":
            if not args.client_id:
                raise YattaError("Set YOTO_CLIENT_ID or pass --client-id from dashboard.yoto.dev.")
            scopes = f"{SCOPES} {WRITE_SCOPE}" if args.write else SCOPES
            form = authorize(args.client_id, scopes)
            with session_lock(session):
                save_session(session, form, scopes=scopes, required_scope=WRITE_SCOPE if args.write else None)
            print("Signed in to Yoto.")
            return 0

        if args.command == "batch":
            root, manifest = load_manifest(args.source, args.title)
            if args.dry_run:
                print(json.dumps(manifest, indent=2, ensure_ascii=False))
            else:
                with session_lock(session.with_name("playlist.json")):
                    publish_batch(root, manifest, session)
            return 0

        if args.command in ("create", "append"):
            with session_lock(session.with_name("playlist.json")):
                token = access_token(session, write=True)
                publish_recording(args.audio, token, title=getattr(args, "title", None),
                                  track_title=args.track_title, card_id=getattr(args, "card_id", None))
            return 0

        token = access_token(session)
        if args.command == "playlists":
            if args.card_id:
                show_playlist(args.card_id, token, args.json)
                return 0
            endpoint, key = "/content/mine", "cards"
        else:
            endpoint, key = "/device-v2/devices/mine", "devices"
        response = request_json(f"{API_URL}{endpoint}", token=token)
        items = response.get(key)
        if not isinstance(items, list):
            raise YattaError(f"Yoto's response did not contain a {key} list.")
        if args.json:
            print(json.dumps(response, indent=2))
        elif not items:
            print(f"No {args.command} found.")
        elif key == "cards":
            for item in items:
                print(f"{item['cardId']}\t{item['title']}")
        else:
            for item in items:
                online = "online" if item["online"] else "offline"
                print(f"{item['deviceId']}\t{item['name']}\t{online}")
        return 0
    except (YattaError, OSError) as error:
        print(f"yatta: {error}", file=sys.stderr)
        return 1
    except (KeyError, TypeError):
        print("yatta: Unexpected session or API response. Try signing in again.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
