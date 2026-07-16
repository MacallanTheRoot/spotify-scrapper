# spotify-scrapper v0.1.0

Initial public release.

## Highlights

- Public Spotify profile discovery without user login or OAuth
- Public playlist metadata export
- JSON, CSV, and SQLite outputs
- Human-readable Markdown reports
- Profile image and playlist cover downloads
- Optional bounded follower enumeration
- Batch profile and playlist processing
- Linux and Windows CI coverage
- Python 3.12 and 3.13 support

## Security and privacy

- No Spotify user login required
- No Spotify OAuth flow
- Anonymous runtime credentials remain memory-only
- Credential-free image downloads
- CAPTCHA, login walls, and access controls are not bypassed

## Known limitations

- Spotify's public web structure may change
- Private playlists and private account data are unavailable
- Following-user identities may be inaccessible anonymously
- Exact account and playlist creation dates are not publicly exposed
- Some restricted or unavailable items may produce partial duration totals

## Installation

```bash
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m playwright install chromium
```
