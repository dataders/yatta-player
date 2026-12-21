# Yatta Player

An experimental local CLI for Yoto Make Your Own (MYO) playlists. It lists your own playlists and family players, shows playlist chapters, and publishes recordings.

See [HANDOFF.md](HANDOFF.md) for the state of the Yoto CLI and Apple TV NFC movie-card project.

## Use the Yoto Cards skill on another Mac

Clone this repository or pull the latest main branch. Open the checkout in Codex and start a new chat. The [repository skill link](.agents/skills/yoto-cards) points to the [versioned skill](skills/yoto-cards/SKILL.md), so updates arrive with Git. [Codex skill discovery](https://learn.chatgpt.com/docs/build-skills)

The workflow uses macOS, uv, Node.js 22.15 or newer with `zlib.crc32`, and the Codex PDF runtime with ReportLab, Pillow, pypdf and Poppler's `pdftoppm`. If needed, install the command-line dependencies with `brew install uv node poppler`.

Check for an existing session with `uv run yatta.py playlists`. For a fresh login use the same public client ID as on the first Mac and enable the scopes below, including `user:content:manage`.

```sh
uv run yatta.py login --write --client-id YOUR_PUBLIC_CLIENT_ID
```

Then ask Codex to run `$yoto-cards` with your MP3 folder. Include “preview only” for local artwork and labels without publishing. Audio, generated artwork, PDFs, upload caches and receipts stay in the local data directory. Finish interrupted jobs on the original Mac or move their complete job directories privately before resuming with the same account. Keep each Mac's sign-in session local.

To use the skill from **other projects** as well, optionally run this once from the repository root if you have no personal installation. This adds a second discovery location, so you may see the skill twice inside this repo.

```sh
mkdir -p "$HOME/.agents/skills" && test ! -e "$HOME/.agents/skills/yoto-cards" && ln -s "$PWD/skills/yoto-cards" "$HOME/.agents/skills/yoto-cards"
```

## Sign in and inspect an existing playlist

Create a Public Client in the [Yoto developer dashboard](https://dashboard.yoto.dev/). Register `http://127.0.0.1:8787/callback` and enable `user:content:view`, `family:devices:view`, and `offline_access`. Open the sign-in page in a browser on the same computer as the CLI. Yoto handles your account sign-in and consent. [Yoto’s CLI authentication guide](https://yoto.dev/authentication/headless-cli-auth/)

```sh
uv run yatta.py login --client-id YOUR_PUBLIC_CLIENT_ID
uv run yatta.py playlists
uv run yatta.py playlists CARD_ID
uv run yatta.py players
```

Set `YOTO_CLIENT_ID` to reuse the public ID for future sign-ins. The CLI saves tokens in the owner-only file `~/.config/yatta/session.json` and refreshes them when needed. Add `--json` to `playlists` or `players` for the full response. JSON can include account and device identifiers.

To keep the client ID in a local file, copy `.env.example` to `.env`, fill in the public client ID, and run `uv run --env-file .env yatta.py login`.

## Create a playlist from a folder

Put the audio and any custom icons in one folder. Pair files by name, for example `2 Moon.mp3` and `2 Moon.png`. Preview locally without logging in, then publish with a write-enabled login.

```sh
uv run yatta.py batch "data/Space Songs" --dry-run
uv run yatta.py login --write --client-id YOUR_PUBLIC_CLIENT_ID
uv run yatta.py batch "data/Space Songs"
```

Enable `user:content:manage` in your developer app for writes. The folder name becomes the playlist title unless you pass `--title "New Title"`. The CLI reads visible MP3, M4A and WAV files directly inside the folder in natural filename order (2 before 10). Each recording becomes one chapter. PNG, GIF and JPEG icons go through [Yoto’s automatic 16×16 conversion](https://yoto.dev/icons/uploading-icons/). Tracks without an icon use the default. If two images match one recording, remove one or specify the desired image in JSON.

### Customize the track list

Save the preview **inside the audio folder** under a new filename. Edit it to reorder tracks, rename chapters, omit recordings or reuse an icon.

```sh
uv run yatta.py batch "data/Space Songs" --dry-run > "data/Space Songs/playlist.json"
```

```json
{
  "title": "Space Songs",
  "tracks": [
    {"file": "10 Rocket.mp3", "title": "Blast off!", "icon": "rocket.png"},
    {"file": "2 Moon.mp3", "title": "To the Moon", "icon": "2 Moon.png"}
  ]
}
```

```sh
uv run yatta.py batch "data/Space Songs/playlist.json" --dry-run
uv run yatta.py batch "data/Space Songs/playlist.json"
```

Pass the JSON file explicitly to use your edits. Paths must stay within its directory, including subfolders. Only `file` is required per track. An omitted title defaults to the filename without its extension. An omitted icon in JSON always uses the default.

Batch creates a new playlist and refuses an existing title. It checks paths, extensions, input sizes and track count locally. Yoto handles decoding during upload. Limits are 100 tracks, 60 minutes and 100 MB per track, and five hours and 500 MB total after transcoding. The CLI uploads one recording at a time and saves the playlist once, after all tracks succeed. A failed run may leave uploaded media. Check `uv run yatta.py playlists` before retrying an interrupted save. A retry starts uploads over. Link the printed playlist ID to a physical card in the Yoto app.

## Make a family recording card

Enable `user:content:manage` in your Yoto developer app, then sign in again with `--write`. The single-recording commands accept a local M4A Voice Memo, MP3, or WAV. [Yoto upload guide](https://yoto.dev/myo/uploading-to-cards/)

```sh
uv run yatta.py login --write --client-id YOUR_PUBLIC_CLIENT_ID
uv run yatta.py create 'Unc on the Shelf' greeting.m4a --track-title 'A hello from Unc'
uv run yatta.py playlists CARD_ID
```

Use the printed card ID. In the Yoto app, open the playlist, link it to a blank MYO card, and play it on the player. Then append a second recording and check that it appears on the same card.

```sh
uv run yatta.py append CARD_ID follow-up.m4a --track-title 'Another hello'
uv run yatta.py playlists CARD_ID
```

Running the same append again with the same file and track title leaves the existing track in place.

## Related projects

- [yoto-cli](https://github.com/TheBestMoshe/yoto-cli) already manages playlists, tracks, icons and devices, with current browser-based OAuth. [yoto-library](https://github.com/steverice/yoto-library) syncs MYO playlists with local folders. Compare both before implementing bulk edits or sync.
- [MYO Studio](https://www.myostudio.app/kb/recording-links) and [Fiddle](https://yoto.space/) offer links that family members can use to record from a browser. Yoto also documents sending recordings as audio files. [Yoto family recording guide](https://support.yotoplay.com/en_gb/how-to-share-audio-with-your-child-remotely-SJcsOtiXzx)
- [YotoBookMaker](https://github.com/bbenkle/YotoBookMaker) uses embedded chapters, silence detection or timestamps to split audiobooks on a Mac. [AudioYotoShelf](https://github.com/O-Mutt/AudioYotoShelf) transfers chapters from Audiobookshelf.
- [Home Assistant’s Yoto integration](https://www.home-assistant.io/integrations/yoto/) covers player control and status. Yoto documents cloud MQTT for live status and control. [Yoto player API](https://yoto.dev/players-mqtt/connecting-to-players/)

## Build plan

1. **Verify the read path.** Sign in, find a playlist you remember making, and compare its chapters and order with the Yoto website. Check that the family player appears. The account and playlist calls work over HTTPS and need no Bluetooth pairing.
2. **Update existing playlists from a manifest.** Creation and offline preview are available via `batch`. For later edits, fetch the latest state, preserve the card ID and metadata, and record completed uploads so interrupted runs can resume without duplicate chapters.
3. **Import audiobooks through the same workflow.** Try a LibriVox MP3 folder and a DRM-free M4B with embedded chapters. Read tags and chapter boundaries with `ffprobe`, extract with FFmpeg, and preview a split into numbered volumes when needed. Yoto documents up to 100 tracks, 100 MB and 60 minutes per track, and 500 MB and five hours per card. Verify chapter order, resume behavior and offline playback on the player. [Yoto card limits](https://support.yotoplay.com/en_gb/how-much-audio-fits-on-a-make-your-own-card-r1ssdFimfl)
4. **Test radio independently.** Use a known-good direct MP3 stream to establish a baseline, then try KEXP’s published 160 kbps AAC-LC URL (`https://kexp.streamguys1.com/kexp160.aac`) and its 64 kbps AAC-HE v2 option. Try the Yoto website’s Add Stream option or a playlist track with `type: stream` and `format: aac`. Verify playback and reconnection on the actual player. Treat MP4 video or HLS as separate experiments. For a local MP4 you have rights to use, extract the audio and import it as a file. [KEXP live streams](https://kexp.org/streaming-urls/) · [Yoto streaming tracks](https://yoto.dev/myo/streaming-tracks/) · [Yoto’s Add Stream workflow](https://support.yotoplay.com/en_gb/how-to-add-radio-and-podcasts-BJCo_FsmMx)
5. **Pilot a family recording inbox.** Start with one Voice Memo and one contributor. If existing recording links fit, use those. A custom version would accept a phone recording or file through an expiring invite, let the playlist owner preview it, then append it through the same import flow. Keep uploads private and let the owner decide which recordings reach the card.

`ffprobe` reached KEXP’s 160 kbps feed and identified it as AAC-LC. Yoto API reads and writes passed using an existing session. The CLI’s browser login was mock-tested. Physical playback needs a live check.
