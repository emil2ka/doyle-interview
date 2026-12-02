# An Evening with Sir Arthur Conan Doyle

Live 3D interactive university English interview staged in Sir Arthur Conan Doyle's Windlesham study (Crowborough, Sussex · 1927).

## Pages
- `index.html` — Projector screen (3D study, characters, dynamic cinema cameras, rolling subtitles, start/end cards).
- `remote.html` — Phone remote (QR room pairing, role selection, push-to-talk Web Speech API, Levenshtein script alignment, karaoke teleprompter, microphone level meter).

## Keyboard Controls (Projector Screen Fallback)
- `Enter` — Begin interview
- `1` / `2` — Switch active speaker (Interviewer / Conan Doyle)
- `→` / `←` — Next / Previous script line (offline word-by-word subtitle & lip-sync fallback)
- `W` — Wide shot
- `E` — Finale (`THE END`)
- `H` — Hide / Show QR code
- `Q` — Toggle High / Low graphics quality
- `M` — Mute / Unmute study ambience
- `F` — Fullscreen

## Local Preview
```bash
python3 -m http.server 8000
```
Open `http://localhost:8000/` on the projector laptop and `http://localhost:8000/remote.html?room=XXXX` on a second tab or phone.
