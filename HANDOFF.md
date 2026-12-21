# Yatta Player handoff

## Apple TV NFC movie cards

The goal for 2027 is for kids to tap a movie card and start playback on the living-room TV without a phone or remote. The household already has an Apple TV, Plex, and 100 NFC cards. The card chip type and Plex server host still need confirmation.

- The saved Hacker News project was “An NFC movie library for my kids.” [Build guide](https://simplyexplained.com/blog/how-i-built-an-nfc-movie-library-for-my-kids/) · [Hacker News discussion](https://news.ycombinator.com/item?id=41479141)
- The proposed setup is an ESPHome reader that sends a `tag_scanned` event to Home Assistant. One automation maps each card's existing UID to a Plex library item and sends a `plex://play/…` deep link to the Apple TV through `media_player.play_media`. The cards can stay blank. Home Assistant is the recommended option. An always-on service using `pyatv` can also provide the automation. [Home Assistant Apple TV integration](https://www.home-assistant.io/integrations/apple_tv/) · [pyatv app control](https://pyatv.dev/development/apps/)
- The suggested no-solder reader is an M5Stack ATOM Lite (C008) plus RFID 2 Unit (U031-B), running Non-Iron TagReader firmware. The parts were $12.45 before shipping when checked in December 2026. Confirm card compatibility and current pricing before ordering. [Non-Iron TagReader guide](https://luka6000.github.io/non-iron-tagreader/)
- Prior sessions reached the research stage. Reader purchase, Home Assistant installation, card scanning, and playback on the household's TV remain unverified.

Start by finding where Plex runs and whether that machine can also host Home Assistant. Pair Home Assistant with the Apple TV and manually launch one Plex movie before buying reader hardware. Test with Plex closed and the Apple TV asleep, and confirm actual playback on the TV. The original author reported occasional Plex splash-screen freezes. If direct Plex playback proves unreliable, try Infuse on the Apple TV with the existing Plex library and a `?play` deep link. Once playback works, scan and map one card before labeling the rest. [Plex forum report](https://forums.plex.tv/t/apple-tv-freeze-on-splash-screen/933047) · [Infuse playback links](https://support.firecore.com/hc/en-us/articles/215090997-API-for-Third-Party-Apps-Services)

## Yoto audio CLI

- The CLI implements browser OAuth with PKCE, playlist and player listing, chapter inspection, and single-file `create` and `append`. Use `uv` and follow the [README](README.md) to configure `YOTO_CLIENT_ID` and sign in on the new machine. Keep the local session file at `~/.config/yatta/session.json` private.
- The December 5 session created and read back two Yoto MYO playlists using an authenticated session. “My Father’s Dragon” has ten ordered LibriVox chapters with distinct icons. “Golden Dance Party” has six ordered songs with distinct custom icons. Find those titles with `uv run yatta.py playlists` before creating duplicates. The original MP3s are local to the Mac checkout.
- Browser login with write access succeeded. The first three full-cast Harry Potter audiobooks were published and read back as seven playlists with custom icons and labeled covers. Check the library before recreating them. Physical card linking and player playback remain unverified.
- Use `batch FOLDER` or `batch MANIFEST.json` for single playlists. The [Yoto Cards skill](skills/yoto-cards/SKILL.md) handles automatic splits, artwork, progress bars, printing and verified publishing. The reusable workflow was tested offline with simulated publishing. See the [setup instructions](README.md#use-the-yoto-cards-skill-on-another-mac).
