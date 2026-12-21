# Yatta Player

An experimental local CLI for Yoto Make Your Own (MYO) playlists. It lists your own playlists and family players, shows playlist chapters, and publishes recordings.

See [HANDOFF.md](HANDOFF.md) for the state of the Yoto CLI and Apple TV NFC movie-card project.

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

## Make a family recording card

Enable `user:content:manage` in your Yoto developer app, then sign in again with `--write`. The CLI accepts one local M4A Voice Memo, MP3, or WAV per command. [Yoto upload guide](https://yoto.dev/myo/uploading-to-cards/)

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
2. **Create and update playlists from a local manifest.** Preview the ordered chapters and target card before upload. Start with a new test playlist and one short recording. Ask Yoto for a signed upload URL, upload, wait for transcoding, then create the playlist. Link it to a blank MYO card in the Yoto app. For later edits, fetch the latest state, preserve the existing card ID and metadata, and record completed uploads so interrupted runs can resume without duplicate chapters. Request `user:content:manage` when adding writes. [Yoto upload guide](https://yoto.dev/myo/uploading-to-cards/)
3. **Import audiobooks through the same workflow.** Try a LibriVox MP3 folder and a DRM-free M4B with embedded chapters. Read tags and chapter boundaries with `ffprobe`, extract with FFmpeg, and preview a split into numbered volumes when needed. Yoto documents up to 100 tracks, 100 MB and 60 minutes per track, and 500 MB and five hours per card. Verify chapter order, resume behavior and offline playback on the player. [Yoto card limits](https://support.yotoplay.com/en_gb/how-much-audio-fits-on-a-make-your-own-card-r1ssdFimfl)
4. **Test radio independently.** Use a known-good direct MP3 stream to establish a baseline, then try KEXP’s published 160 kbps AAC-LC URL (`https://kexp.streamguys1.com/kexp160.aac`) and its 64 kbps AAC-HE v2 option. Try the Yoto website’s Add Stream option or a playlist track with `type: stream` and `format: aac`. Verify playback and reconnection on the actual player. Treat MP4 video or HLS as separate experiments. For a local MP4 you have rights to use, extract the audio and import it as a file. [KEXP live streams](https://kexp.org/streaming-urls/) · [Yoto streaming tracks](https://yoto.dev/myo/streaming-tracks/) · [Yoto’s Add Stream workflow](https://support.yotoplay.com/en_gb/how-to-add-radio-and-podcasts-BJCo_FsmMx)
5. **Pilot a family recording inbox.** Start with one Voice Memo and one contributor. If existing recording links fit, use those. A custom version would accept a phone recording or file through an expiring invite, let the playlist owner preview it, then append it through the same import flow. Keep uploads private and let the owner decide which recordings reach the card.

`ffprobe` reached KEXP’s 160 kbps feed and identified it as AAC-LC. Yoto API reads and writes passed using an existing session. The CLI’s browser login was mock-tested. Physical playback needs a live check.
