<div align="center">

# Spotify Scrapper

### Public Spotify profile and playlist metadata, exported from the command line.

Export metadata from public Spotify profiles and playlists without signing in to a Spotify account or using Spotify OAuth.

[![Python 3.12–3.13](https://img.shields.io/badge/Python-3.12%E2%80%933.13-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Version 0.1.0](https://img.shields.io/badge/Version-0.1.0-0A7EA4)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CLI: Typer](https://img.shields.io/badge/CLI-Typer%200.26.8-7B2CBF)](pyproject.toml)
[![Browser: Playwright](https://img.shields.io/badge/Browser-Playwright%201.61.0-2EAD33?logo=playwright&logoColor=white)](pyproject.toml)
[![Exports](https://img.shields.io/badge/Exports-JSON%20%7C%20CSV%20%7C%20SQLite-4C566A)](#output-formats)
[![Platforms](https://img.shields.io/badge/Platforms-Linux%20%7C%20Windows-5E81AC)](#platform-support)
[![Spotify login](https://img.shields.io/badge/Spotify%20login%20%2F%20OAuth-not%20required-1DB954?logo=spotify&logoColor=white)](#privacy-and-security-model)

<a href="#english">English</a> · <a href="#turkce">Türkçe</a>

Developed by [macallantheroot](https://github.com/macallantheroot/)

</div>

> [!IMPORTANT]
> No Spotify user login or OAuth flow is used. Spotify's public web application may still create short-lived anonymous runtime credentials. The exporter keeps those values in memory and does not write them to exports, logs, fixtures, screenshots, or debug dumps.

---

<a id="english"></a>

## 🌐 English Documentation

### What is Spotify Scrapper?

Spotify Scrapper is a Python 3.12/3.13 CLI for collecting metadata that Spotify exposes through its unauthenticated public web experience. It handles one playlist, one public profile, a mixed UTF-8 input file, or a direct batch of profile and playlist references.

Repository: `spotify-scrapper`  
Python package: `spotify_public_exporter`  
CLI: `spe` / `spotify-public-exporter`

The application uses a fresh Playwright-managed Chromium session. Profile discovery reads the matching public user entity and its structured playlist section. Playlist extraction captures Spotify's own anonymous `fetchPlaylist` request at runtime, then reuses that in-memory request template for bounded pagination. It does not recreate or hard-code Spotify token, TOTP, persisted-query, cookie, or web-player-version values.

The project exports metadata only. It does not download audio, previews, album artwork, episode artwork, artist images, or private data.

---

### ✨ Features

| | Feature | What it does |
|---|---|---|
| 👤 | **Public profile discovery** | Normalizes an HTTPS Spotify profile URL and discovers the playlists in the profile's structured public-playlist section. |
| 🧾 | **Profile schema 1.1** | Exports identity, public counts, avatar sources, relationship states, discovery status, and published playlists without fabricating absent fields. |
| 🎵 | **Playlist schema 1.0** | Exports playlist metadata, ordered occurrences, item details, duration diagnostics, and extraction completeness. |
| 📚 | **Complete pagination checks** | Uses sequential pages, offset validation, repeated-page fingerprints, declared counts, and revision consistency checks. |
| 🔁 | **Occurrence preservation** | Keeps duplicate tracks as separate playlist occurrences using position and occurrence UID; track ID is not a deduplication key. |
| 🕒 | **Exact available `added_at` values** | Preserves public ISO 8601 item timestamps and adds a UTC-readable representation when valid. |
| 👥 | **Optional follower collection** | `--include-followers` opens the dedicated public follower route only when requested. |
| 🛑 | **Follower bounds** | Stops at the declared count, `--max-followers`, scroll/time/no-growth bounds, or an access-control condition. |
| 🔗 | **Publication relationships** | Distinguishes profile-owned playlists, externally owned playlists published on the profile, and unknown ownership. |
| 🖼️ | **Optional profile image** | `-P` downloads the selected highest-resolution public avatar as unchanged JPEG, PNG, or WebP bytes. |
| 🎨 | **Optional playlist cover** | `-c` downloads only the playlist cover; it is independent from profile-image downloading. |
| 📄 | **JSON, CSV, and SQLite** | Writes UTF-8 JSON, occurrence-oriented CSV, or a normalized SQLite database. Batch mode also supports `--format all`. |
| 📖 | **Readable Markdown companions** | `-r` / `--readable` adds deterministic profile, playlist, and batch reports without replacing the selected machine format. |
| 📦 | **Batch processing** | Merges profiles and direct playlist references, exports each unique playlist once, preserves provenance, and writes a manifest. |
| 📝 | **Mixed UTF-8 input files** | Accepts profile URLs, playlist URLs, playlist URIs, labels, blank lines, and comment lines. |
| 💾 | **Atomic outputs** | Stages profile, manifest, JSON, CSV, SQLite, and image files before replacing the final path. |
| 🔐 | **Hardened image transport** | Uses independent credential-free HTTPS requests, redirect and MIME validation, size/time bounds, and SHA-256. |
| 🧹 | **Credential-redacted diagnostics** | Expected errors are concise by default; sensitive browser values are not included in output or diagnostics. |
| 🖥️ | **Cross-platform CLI** | Uses package entry points and `pathlib` for Kali/Linux and Windows-safe paths and filenames. |
| ⌨️ | **Long and short commands** | Provides `spotify-public-exporter`, `spe`, module invocation, six long commands, and six short aliases. |
| 🧩 | **Shell completion** | Preserves Typer completion support for Bash, Zsh, and PowerShell. |

---

### 🔍 What can be exported?

#### Public metadata coverage

| Availability | Data | Export behavior |
|---|---|---|
| **Direct** | User ID, Spotify URI, canonical profile URL, display name, entity type, verification flag when exposed, anonymous-session market | Stored from the matching public Spotify user entity or public session state. |
| **Direct** | Exact or formatted follower/following counts when displayed | Counts remain distinct from relationship identity collections. |
| **Direct** | Public playlist count, profile image sources, structured public playlists | Playlist display order is preserved. |
| **Direct** | Playlist ID, name, description, owner, cover URL, save/follower count, declared item count, revision ID | Missing public values remain `null`. |
| **Direct** | Occurrence position/UID, item URI/URL/type/name, creators, album/show, release date, duration, explicit flag, `added_at`, added-by user, local/restriction state | Tracks, episodes, local tracks, unavailable items, and unknown items are represented separately. |
| **Derived** | Owned public-playlist count and externally owned published-playlist count | Calculated only after owner IDs are reliably resolved; otherwise the values remain unknown. |
| **Derived** | Item-type counts, human-readable durations, total duration, completeness, canonical URLs | Derived fields are kept separate from direct Spotify values. |
| **Derived estimate** | `estimated_creation_date` | Earliest valid public item `added_at`; never exported as exact `creation_date`. |
| **Conditional** | Follower identities | Collected only with `--include-followers`; may be partial. |
| **Conditional** | Profile image file | Downloaded only with `-P` / `--download-profile-image`. |
| **Conditional** | Playlist cover file | Downloaded only with `-c` / `--download-cover`. |
| **Unavailable** | Exact profile/account creation date, profile modification date, profile-image modification date | Exported as `null`; never estimated. |
| **Unavailable unless explicitly exposed** | Biography, description, about/status text, external/social links | SEO text, Open Graph descriptions, headings, alt text, playlist names, and playlist descriptions are not used as profile text. |
| **Unavailable unless explicitly exposed** | Username distinct from display name; explicit public-visibility flag | Remains `null` rather than being inferred from the URL or the fact that the page loaded. |
| **Unavailable when Spotify denies the route** | Following-user identities | A visible following count does not imply that the identities are anonymously accessible. |
| **Unavailable** | Private playlists, email, subscription type, account country, private listening history | Not requested or inferred. |
| **Unavailable** | Exact playlist creation date and playlist last-modification timestamp | `creation_date` and `last_modified_at` remain `null`. |
| **Unavailable when absent** | ISRC | Remains `null`; it is not inferred from another identifier. |

Unavailable data is not synthesized. The output uses `null`, an empty collection, an explicit status, or a warning as appropriate.

---

<a id="privacy-and-security-model"></a>

### 🔐 Privacy and security model

- The application works through Spotify's public web experience and processes public metadata only.
- No Spotify user login, OAuth consent, personal access token, saved browser profile, exported cookie, username, or password is required.
- Spotify may issue short-lived anonymous authorization/client values during normal public web operation. They remain inside the fresh browser context and the in-memory request template.
- Runtime tokens, cookies, complete captured headers, and browser-session values are not written to exports, logs, fixtures, screenshots, or debug dumps.
- Playlist requests replay only an allowlisted runtime header subset captured from Spotify's own anonymous browser request. Values are never hard-coded.
- Profile images and playlist covers use separate standard-library HTTPS requests. Browser cookies, Bearer values, client-token headers, captured headers, and anonymous session state are not forwarded to image CDNs.
- Redirects are bounded and every destination must remain HTTPS. HTTPS-to-HTTP downgrades are rejected.
- Image responses must be JPEG, PNG, or WebP and must stay within configurable size and timeout limits. Original bytes are preserved and SHA-256 is recorded.
- Output files are staged and atomically replaced. Interrupted temporary files are removed.
- CAPTCHA pages, login walls, HTTP 401/403/429 responses, route changes, missing structures, and partial collections are reported. The application does not bypass them.
- There is no telemetry and extracted data is not sent to third-party services.

Verbose mode may include Python diagnostics for unexpected failures, but the project's redaction rules still apply.

> Documentation examples use synthetic identifiers and do not contain real Spotify user or playlist data.

---

### 📦 Installation

#### Requirements

- Python `>=3.12,<3.14` — Python 3.12 and 3.13
- Playwright-managed Chromium
- Runtime Python dependencies: Playwright 1.61.0, Pydantic 2.13.4, and Typer 0.26.8

After obtaining the project source from a trusted location, enter its directory and install it locally.

#### Kali / Debian / Ubuntu

```bash
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install .
python -m playwright install chromium

spe --help
```

If Chromium's Linux system libraries are missing, Playwright can optionally install them:

```bash
python -m playwright install --with-deps chromium
```

That command may invoke the platform package manager and require elevated permissions. The application never runs package-manager commands automatically. Kali may receive a Playwright warning about an Ubuntu fallback browser build; that warning alone is not an extraction failure.

Development installation:

```bash
python -m pip install -e ".[dev]"
python -m playwright install chromium
python -m pytest -q
```

#### Windows PowerShell

```powershell
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install .
python -m playwright install chromium

spe --help
```

Python 3.13 can be selected instead when installed. Development setup:

```powershell
python -m pip install -e ".[dev]"
python -m playwright install chromium
python -m pytest -q
```

#### Windows Command Prompt

```bat
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install .
python -m playwright install chromium
spe --help
```

#### Build and install a wheel

The development extra includes the `build` package:

```bash
python -m pip install -e ".[dev]"
python -m build --wheel
python -m pip install dist/spotify_public_exporter-0.1.0-py3-none-any.whl
```

The README does not claim PyPI availability; installation is from the local repository or a locally built wheel.

---

### 🚀 Quick start

```bash
# Inspect one playlist without writing files
spe i "https://open.spotify.com/playlist/PLAYLIST_ID"

# Discover a public profile and print JSON
spe dp "https://open.spotify.com/user/USER_ID"

# Export one playlist as JSON
spe e "https://open.spotify.com/playlist/PLAYLIST_ID" -o ./exports
```

All three entry methods invoke the same Typer application:

```console
spe --help
spotify-public-exporter --help
python -m spotify_public_exporter --help
```

The installed version is available through each entry method:

```console
spe --version
spotify-public-exporter --version
python -m spotify_public_exporter --version
```

---

### 🎮 CLI reference

#### Commands and aliases

| Long command | Alias | Input | Behavior |
|---|---:|---|---|
| `inspect` | `i` | Public playlist URL or `spotify:playlist:` URI | Prints a completeness summary and writes no files. |
| `export` | `e` | Public playlist URL or `spotify:playlist:` URI | Exports one playlist as JSON, CSV, or SQLite. |
| `discover-profile` | `dp` | Public HTTPS Spotify user-profile URL | Prints profile schema 1.1 JSON or a concise summary; optionally writes `profile.json`. |
| `export-profile` | `ep` | Public HTTPS Spotify user-profile URL | Discovers the profile and exports each unique displayed playlist through the standard extractor. |
| `export-file` | `ef` | UTF-8 mixed-reference file | Discovers profiles, merges direct playlists, and runs a failure-isolated batch. |
| `export-batch` | `eb` | One or more profile URLs, playlist URLs, or playlist URIs | Runs a batch directly from positional references. |

#### Verified options

Options are command-specific; use `spe COMMAND --help` for the authoritative set.

| Option | Commands | Meaning |
|---|---|---|
| `-o, --output PATH` | `e`, `dp`, `ep`, `ef`, `eb` | Output directory. `dp` has no implicit output unless `-P` is requested. |
| `-f, --format FORMAT` | `e`, `ep`, `ef`, `eb` | `json`, `csv`, or `sqlite`; batch commands additionally accept `all`. Default: `json`. |
| `-c, --download-cover` | `e`, `ep`, `ef`, `eb` | Download playlist cover images only. |
| `--max-cover-bytes INTEGER` | `e`, `ep`, `ef`, `eb` | Maximum accepted playlist-cover size. Default: 10 MiB. |
| `--cover-timeout FLOAT` | `e`, `ep`, `ef`, `eb` | Playlist-cover request timeout in seconds. Default: 20. |
| `-P, --download-profile-image` | `dp`, `ep`, `ef`, `eb` | Download selected profile images only. |
| `--max-profile-image-bytes INTEGER` | `dp`, `ep`, `ef`, `eb` | Maximum accepted profile-image size. Default: 10 MiB. |
| `--profile-image-timeout FLOAT` | `dp`, `ep`, `ef`, `eb` | Profile-image request timeout in seconds. Default: 20. |
| `--include-followers` | `dp`, `ep`, `ef`, `eb` | Opt in to public follower-identity collection. |
| `--max-followers INTEGER` | `dp`, `ep`, `ef`, `eb` | Maximum unique follower identities to collect. Default: 500. |
| `-s, --summary` | `dp` | Print a concise profile summary instead of the full JSON document. |
| `-r, --readable` | all commands | Print readable Markdown for `i`/`dp`, or add Markdown companion reports to normal exports. |
| `-H, --headed` | all commands | Show Chromium for debugging; headless is the default. |
| `-v, --verbose` | all commands | Enable progress logging and additional diagnostics. |
| `-k, --continue-on-error` | `ep`, `ef`, `eb` | Continue after a profile or playlist failure; this is the default. |
| `-x, --fail-fast` | `ep`, `ef`, `eb` | Stop scheduling new work after a batch failure. |
| `-h, --help` | root and all commands | Display help. |
| `--version` | root | Display package metadata version `0.1.0`. |
| `--install-completion`, `--show-completion` | root | Install or display Typer completion for the active shell. |

Exit codes:

| Code | Meaning |
|---:|---|
| `0` | Complete/successful operation. |
| `1` | Invalid input, profile/playlist failure, browser/network failure, or a batch containing failures. |
| `2` | A partial or inconsistent snapshot was preserved. For `dp`, this also covers a requested follower collection that did not reach verified completeness. |

---

### 👤 Profile export

Discover one profile and print complete JSON:

```bash
spe dp "https://open.spotify.com/user/USER_ID"
```

Print a concise summary:

```bash
spe dp "https://open.spotify.com/user/USER_ID" -s
```

Write `profile.json` atomically beneath the selected root:

```bash
spe dp "https://open.spotify.com/user/USER_ID" -o ./exports
```

Download only the selected profile image:

```bash
spe dp "https://open.spotify.com/user/USER_ID" \
  -P \
  -o ./exports
```

`spe dp PROFILE -P` without `-o` uses `./exports` for the image. Plain `spe dp PROFILE` creates no files or directories.

Follower identity enumeration is opt-in:

```bash
spe dp "https://open.spotify.com/user/USER_ID" \
  --include-followers \
  --max-followers 500 \
  -s
```

Print Markdown instead of raw JSON, and optionally write `profile-readable.md` beside `profile.json`:

```bash
spe dp "https://open.spotify.com/user/USER_ID" --readable
spe dp "https://open.spotify.com/user/USER_ID" --readable -o ./exports
```

Without `--include-followers`, displayed counts may still be exported, but the follower route is not opened and `collection_requested` remains `false`. A collection is complete only when an exact declared count exists, the validated route returns the same number of unique IDs, and no bound, error, duplicate, or stall condition occurs.

Following identities are separate from the following count. Spotify may display the count while denying anonymous access to the identity route.

---

### 🎵 Playlist export

Inspect one playlist:

```bash
spe i "https://open.spotify.com/playlist/PLAYLIST_ID"
```

Export JSON and optionally download the public cover:

```bash
spe e "https://open.spotify.com/playlist/PLAYLIST_ID" \
  -f json \
  -o ./exports \
  -c \
  --readable
```

`--readable` is independent of `--format`: JSON, CSV, or SQLite remains the requested machine output and `playlist-readable.md` is added beside it. `spe i PLAYLIST_URL --readable` prints the same human-oriented playlist report without writing files.

Other formats:

```console
spe e spotify:playlist:PLAYLIST_ID -f csv -o ./exports
spe e spotify:playlist:PLAYLIST_ID -f sqlite -o ./exports
```

Playlist order and duplicate occurrences are preserved. An unavailable occurrence is not automatically labeled “removed”; availability uses `playable`, `restricted`, `metadata_not_found`, or `unknown` according to the public response.

Only positive `duration_ms` values count toward complete duration coverage. Zero-duration restricted or unavailable occurrences count as missing duration data, so the known-duration sum may be valid while `playlist.duration.is_complete` is `false`.

#### Exact versus estimated playlist dates

- `playlist.creation_date` is always `null` because an exact creation timestamp is not publicly exposed.
- `estimated_creation_date` is the earliest valid public occurrence `added_at`, when one exists.
- `creation_date_method` is `earliest_available_item_added_at` for that estimate.
- The estimate can be later than actual creation if the playlist was initially empty, older items were removed, or timestamps are missing.
- `playlist.last_modified_at` remains `null`; the opaque revision ID is not treated as a date.

---

### 📚 Batch and input-file export

Batch commands export each normalized playlist ID once while retaining every provenance source. A repeated track inside a playlist is still preserved because occurrence deduplication and batch playlist-ID deduplication are different operations.

#### Mixed input-file syntax

The parser reads UTF-8, ignores blank lines and lines whose first non-space character is `#`, finds supported Spotify references anywhere in other lines, and records line-numbered warnings. Optional labels are provenance only; Spotify's extracted playlist name remains authoritative.

**Synthetic example — input file:**

```text
# Public profiles and playlists
profile: https://open.spotify.com/user/USER_ID
profil urlsi: https://open.spotify.com/user/USER_ID

Example Playlist: https://open.spotify.com/playlist/PLAYLIST_ID
Sample Playlist: spotify:playlist:PLAYLIST_ID
https://open.spotify.com/playlist/PLAYLIST_ID
```

Profile and playlist query strings/fragments are normalized away. Spotify playlist IDs and profile path segments are validated. Unrelated URLs are ignored with warnings; malformed Spotify references do not become successful inputs.

Run the file:

```bash
spe ef playlists.txt \
  --format all \
  --output ./exports \
  --download-profile-image \
  --download-cover
```

Run a direct positional batch:

```bash
spe eb \
  "https://open.spotify.com/user/USER_ID" \
  "spotify:playlist:PLAYLIST_ID" \
  "https://open.spotify.com/playlist/PLAYLIST_ID" \
  -f json \
  -o ./exports
```

Batch processing continues after individual failures by default. Successful exports remain intact, the manifest is written in a `finally` path, and the process returns non-zero for profile-discovery/playlist-extraction failures or partial results. Relationship and image statuses are preserved independently and do not masquerade as playlist extraction failures.

---

### 🚀 Full Profile Pipeline — One Command

The following single command runs every publicly accessible profile-related dataset currently supported by the tool. It processes public profile metadata, displayed follower/following counts, bounded public follower identities, profile-image metadata and file, ordered public-playlist discovery, playlist metadata and occurrences, playlist covers, ownership relationships, completeness diagnostics, warnings, and the batch manifest.

**Full pipeline — long options:**

```bash
spe ep "https://open.spotify.com/user/USER_ID" \
  --format json \
  --output ./exports \
  --download-profile-image \
  --download-cover \
  --include-followers \
  --max-followers 500 \
  --readable
```

**Equivalent alternative — short options where available:**

```bash
spe ep "https://open.spotify.com/user/USER_ID" \
  -f json \
  -o ./exports \
  -P \
  -c \
  --include-followers \
  --max-followers 500 \
  --readable
```

These are equivalent alternatives; run either command, not both.

**PowerShell — single-line equivalent:**

```powershell
spe ep "https://open.spotify.com/user/USER_ID" -f json -o .\exports -P -c --include-followers --max-followers 500 --readable
```

The command performs the complete supported public-profile workflow:

1. Normalizes and validates the public HTTPS profile URL.
2. Extracts public profile metadata into profile schema 1.1.
3. Reads exact follower and following counts when Spotify displays parseable values.
4. Attempts bounded follower-identity collection through the validated public route.
5. Selects and downloads the highest-resolution public profile-image source available in the matching profile entity.
6. Discovers the complete ordered public-playlist collection when Spotify's structured and rendered data validate successfully.
7. Exports every discovered playlist through the existing playlist extraction pipeline.
8. Downloads each available public playlist cover using an independent credential-free HTTPS request.
9. Writes profile JSON, per-playlist JSON exports, image files, and the atomic batch manifest beneath `./exports`.
10. Records unavailable, partial, inconsistent, and failed components separately instead of presenting them as complete.

| Option | Purpose |
|---|---|
| `ep` | Short alias for `export-profile`. |
| `-f json` | Export playlist data as JSON. |
| `-o ./exports` | Use `./exports` as the output root. |
| `-P` | Download the selected public profile image. |
| `-c` | Download public playlist cover images. |
| `--include-followers` | Attempt public follower-identity collection. |
| `--max-followers 500` | Bound follower enumeration to 500 unique identities. |
| `-r`, `--readable` | Add profile, playlist, and batch Markdown reports alongside JSON. |

This pipeline processes only public data. Spotify login is not required and Spotify OAuth is not used. Follower enumeration is bounded and may be partial; `--max-followers` can be increased or decreased to suit the run. A following count can be public while following identities remain inaccessible. CAPTCHA, login walls, HTTP 401/403/429 responses, and structural changes are reported rather than bypassed.

Private playlists, private account data, email, subscription information, account country, private listening history, data behind login walls, and inaccessible items are outside scope. Unsupported fields remain `null` and are not inferred; this includes biography and timestamp fields when Spotify does not expose them. Exact account and playlist creation dates are not inferred. Profiles with many playlists or followers can take longer to process.

**Recommended default pipeline:**

```bash
spe ep "https://open.spotify.com/user/USER_ID" \
  -f json \
  -o ./exports \
  -P \
  -c \
  --readable
```

This faster version omits `--include-followers`, so it does not navigate or enumerate the follower grid. Exact follower and following counts are still extracted when Spotify displays them in a parseable public profile header.

**Illustrative structure — full profile pipeline output:**

```text
exports/
├── batch-manifest.json
├── batch-readable.md
├── profiles/
│   └── USER_ID/
│       ├── profile.json
│       ├── profile-readable.md
│       └── profile-image.jpg
└── playlists/
    ├── PLAYLIST_NAME-PLAYLIST_ID/
    │   ├── playlist.json
    │   ├── playlist-readable.md
    │   └── cover.jpg
    └── ...
```

Actual image extensions may be JPEG, PNG, or WebP. Profile documents and batch manifests use schema 1.1; playlist JSON documents use schema 1.0. Profile-image paths are stored as portable output-root-relative paths. Existing playlist-cover path behavior remains unchanged for backward compatibility.

---

### 📁 Output structure

Batch output uses one profile directory per user and one playlist directory per normalized playlist ID.

**Illustrative structure — batch output:**

```text
exports/
├── batch-manifest.json
├── batch-readable.md
├── profiles/
│   └── USER_ID/
│       ├── profile.json
│       ├── profile-readable.md
│       └── profile-image.<jpg|png|webp>
└── playlists/
    └── PLAYLIST_NAME-PLAYLIST_ID/
        ├── playlist.json
        ├── playlist.csv
        ├── playlist.sqlite3
        ├── playlist-readable.md
        └── cover.<jpg|png|webp>
```

Only requested formats, images, and readable companions are present. `--format all` creates all three playlist formats in batch mode; `--readable` independently adds UTF-8 GitHub-flavored Markdown generated solely from the extracted models, without further Spotify requests.

- Profile-image `local_path` values are portable, output-root-relative paths with `/` separators, for example `profiles/USER_ID/profile-image.jpg`.
- Existing playlist-cover `local_path` behavior remains unchanged for schema 1.0 compatibility and may contain an absolute host path.
- Profile documents and batch manifests use schema 1.1.
- Playlist JSON uses schema 1.0.
- Filenames include stable playlist-ID suffixes and are sanitized for Windows invalid characters, reserved names, trailing dots/spaces, long names, Unicode, and case-insensitive collisions.

A single `spe e` export writes a safe `<playlist-name>-<playlist-id>.<format>` file directly in the selected output directory rather than using the batch directory tree. With `--readable`, `playlist-readable.md` is written in that same selected directory; existing machine paths remain unchanged.

---

<a id="output-formats"></a>

### 🧾 Output schemas

#### Profile document — schema 1.1

**Synthetic example:**

```json
{
  "schema_version": "1.1",
  "source": {
    "platform": "spotify",
    "retrieved_at": null,
    "user_login_used": false,
    "spotify_oauth_used": false,
    "anonymous_session_credentials_used": true,
    "extraction_method": null,
    "market": null
  },
  "profile": {
    "user_id": null,
    "uri": null,
    "url": null,
    "display_name": null,
    "metadata_status": null,
    "followers": {"exact_count": null, "formatted_count": null},
    "following": {"exact_count": null, "formatted_count": null},
    "public_playlist_count": null,
    "owned_public_playlist_count": null,
    "externally_owned_published_playlist_count": null,
    "description": null,
    "account_created_at": null,
    "image": {
      "sources": [],
      "selected_source_url": null,
      "download_requested": false,
      "downloaded": false,
      "local_path": null,
      "sha256": null,
      "warning": null
    }
  },
  "relationships": {
    "public_playlists": {"status": null, "is_complete": null, "items": []},
    "followers": {
      "status": null,
      "collection_requested": false,
      "declared_count": null,
      "retrieved_count": 0,
      "is_complete": null,
      "items": [],
      "warnings": []
    },
    "following": {"status": null, "collection_requested": false, "items": []}
  },
  "discovery": {
    "declared_playlist_count": null,
    "discovered_playlist_count": 0,
    "is_complete": false,
    "status": "partial",
    "warnings": []
  },
  "playlists": []
}
```

Key distinctions:

- `profile.metadata_status` describes core profile metadata parsing.
- `discovery.is_complete` describes public-playlist discovery, not playlist extraction.
- `relationships.followers.collection_requested` distinguishes “not requested” from “requested but empty.”
- `relationships.followers.is_complete` is `null` when collection was not requested and only becomes `true` after strict count/structure validation.
- `profile.image.downloaded` reports profile-image success independently from profile metadata and playlist discovery.
- Batch profile records expose the same distinction through `profile_metadata_status`, `playlist_discovery_status`, and `profile_image_downloaded`.

#### Playlist document — schema 1.0

**Synthetic example:**

```json
{
  "schema_version": "1.0",
  "source": {
    "platform": "spotify",
    "playlist_url": null,
    "retrieved_at": null,
    "user_login_used": false,
    "spotify_oauth_used": false,
    "anonymous_session_credentials_used": true,
    "extraction_method": "anonymous_browser_runtime_request_capture",
    "market": null
  },
  "playlist": {
    "id": null,
    "name": null,
    "creation_date": null,
    "estimated_creation_date": null,
    "creation_date_method": null,
    "last_modified_at": null,
    "duration": {
      "total_duration_ms": 0,
      "items_with_duration": 0,
      "items_missing_duration": 0,
      "is_complete": false
    },
    "cover": {
      "source_url": null,
      "download_requested": false,
      "downloaded": false,
      "local_path": null,
      "sha256": null,
      "warning": null
    }
  },
  "items": [],
  "completeness": {
    "expected_count": null,
    "retrieved_count": 0,
    "parsed_count": 0,
    "failed_count": 0,
    "missing_count": 0,
    "revision_consistent": null,
    "is_complete": false,
    "warnings": []
  }
}
```

`playlist.duration.is_complete` is independent from overall extraction completeness: every occurrence may be retrieved even when a restricted item has no valid positive duration.

#### Batch manifest — schema 1.1

The manifest records batch totals, input warnings, normalized comparison data when applicable, per-profile metadata/discovery/image states, per-playlist extraction status, output files, provenance sources, warnings, and errors. Profile metadata success, profile playlist-discovery completeness, follower collection, image download, and playlist extraction remain separate signals.

#### CSV and SQLite

| Format | Layout |
|---|---|
| **CSV** | One row per playlist occurrence in display order. Includes playlist context, position, occurrence UID, item metadata, `added_at`, availability, and extraction completeness. Cells beginning with `=`, `+`, `-`, or `@` are prefixed with `'` to reduce spreadsheet formula injection risk. |
| **SQLite** | `metadata` stores source/completeness JSON, `playlist` stores one playlist row, and `items` stores one position-keyed row per occurrence. Duplicate tracks remain separate rows. |

---

### ⚙️ How it works

**Illustrative structure — processing flow:**

```text
Profile URL / playlist URL / playlist URI / UTF-8 input file
                            │
                            ▼
                  Input validation + normalization
                            │
                            ▼
                 Fresh anonymous Playwright Chromium
                            │
              ┌─────────────┴─────────────┐
              ▼                           ▼
   Matching user entity +          Browser-captured public
     publicPlaylistsV2              fetchPlaylist request
              │                           │
              ▼                           ▼
 Profile metadata + ordered       Sequential pagination,
 playlist discovery               parsing, revision checks
              │                           │
              ├── optional validated      │
              │   follower route          │
              └─────────────┬─────────────┘
                            ▼
             JSON / CSV / SQLite + batch manifest
                            │
                            ▼
        Optional independent credential-free HTTPS images
```

Profile discovery treats `publicPlaylistsV2` as the authoritative section. If its structured prefix is shorter than `totalCount`, the browser opens the dedicated show-all playlist route. The rendered grid is accepted only when its ordered playlist-ID prefix matches the structured items. Broad collection of every `/playlist/` link is intentionally avoided.

Playlist extraction captures `fetchPlaylist` dynamically. Pagination checks offsets, declared totals, repeated page fingerprints, parse failures, missing occurrences, and revisions. If a playlist changes during pagination, the entire extraction is retried once in a fresh context; a second change is saved only as an explicitly inconsistent snapshot.

Batch orchestration is sequential and failure-isolated. It continues by default, writes each playlist independently, and atomically finalizes the manifest even when some operations fail.

---

### ⚠️ Public-data limitations

| Limitation | Effect |
|---|---|
| Spotify's public web structures are undocumented and can change | Embedded paths, rendered sections, or runtime requests may stop matching; the exporter fails or marks results partial rather than inventing data. |
| Header labels can be localized or changed | Exact follower/following counts may be unavailable even when visually present. |
| Profile biography fields may not be exposed | Profile text remains `null`; SEO or playlist text is not substituted. |
| Following identity access may return HTTP 401 | The count can be visible while the relationship list remains unavailable. |
| Follower collection is optional and bounded | Large collections can take longer and may stop as partial at a configured or structural bound. |
| CAPTCHA/login walls are possible | They are reported and never bypassed. |
| Exact playlist creation/modification dates are not public | Exact fields remain `null`; the earliest item timestamp is only an estimate. |
| Restricted, unavailable, local, or malformed items can lack duration | The known total remains a partial sum and `duration.is_complete` becomes `false`. |
| Availability is market-dependent | Anonymous-session market can change item metadata or restriction status. |
| Profile image URLs are public CDN observations | They are not guaranteed permanent identifiers. |
| Private profiles/playlists are outside scope | The application processes only data Spotify serves publicly without user authentication. |

The exporter is an independent project and is not affiliated with or endorsed by Spotify.

---

<a id="platform-support"></a>

### 🖥️ Platform support

| Platform | Status | Evidence |
|---|---|---|
| Kali Linux | **Locally verified** | Development and live anonymous Chromium checks were run on Kali with Python 3.13. |
| Debian/Ubuntu Linux | **Supported; CI configured** | POSIX Linux classifier, cross-platform path tests, and an `ubuntu-latest` Python 3.12/3.13 workflow matrix. |
| Windows 10/11 | **Supported; CI configured, not locally live-verified** | Windows classifiers, Windows-safe filename/path tests, package entry-point tests, and a `windows-latest` Python 3.12/3.13 workflow matrix. |
| Python 3.12 | **Supported** | Declared in package metadata and included in the CI matrix. |
| Python 3.13 | **Locally verified and supported** | Declared in package metadata, included in CI, and used in local verification. |
| Playwright Chromium | **Required** | Managed browser installed with `python -m playwright install chromium`; no hard-coded `/usr/bin/chromium` path. |

The workflow configuration is evidence of intended automated coverage, not a claim that a particular remote Windows CI run succeeded. The application avoids Bash-only parsing internally, POSIX-only browser paths, `/tmp` assumptions, shell wildcard requirements, and fork-based multiprocessing.

---

### 🏗️ Project layout

**Illustrative structure — project layout:**

```text
spotify-scrapper/
├── src/spotify_public_exporter/
│   ├── __main__.py             # python -m spotify_public_exporter
│   ├── cli.py                  # Typer commands, aliases, options, friendly errors
│   ├── extractor.py            # playlist capture, pagination, revision retry
│   ├── capture.py              # memory-only anonymous request template
│   ├── parser.py               # track/episode/local/unavailable occurrence parsing
│   ├── models.py               # playlist schema 1.0 models
│   ├── profile_discovery.py    # structured profile playlist discovery
│   ├── profile_metadata.py     # identity, counts, avatar, ownership summaries
│   ├── profile_followers.py    # bounded opt-in follower collector
│   ├── profile_image.py        # portable profile-image download metadata
│   ├── profile_models.py       # profile/manifest schema 1.1 models
│   ├── cover.py                # shared secure public-image transport
│   ├── batch.py                # failure-isolated profile/file/direct batches
│   ├── readable.py             # pure profile, playlist, and batch Markdown rendering
│   ├── input.py                # playlist normalization and validation
│   ├── profile_input.py        # safe HTTPS profile URL validation
│   ├── input_file.py           # UTF-8 mixed input and provenance
│   ├── filenames.py            # Linux/Windows-safe names and collisions
│   └── exporters/
│       ├── _atomic.py          # cross-platform atomic staging
│       ├── json_exporter.py
│       ├── csv_exporter.py
│       └── sqlite_exporter.py
├── tests/                      # unit, regression, packaging, and path tests
├── scripts/poc.py              # optional public live proof-of-concept helper
├── .github/workflows/tests.yml # Linux/Windows, Python 3.12/3.13 matrix
├── pyproject.toml              # package metadata, dependencies, entry points
└── README.md
```

---

### 🧪 Tests

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m build --wheel
```

Use `python -m pytest`, not an unrelated user-level `pytest` executable. The suite includes coverage for:

- CLI entry points, aliases, option forwarding, friendly errors, and module invocation
- profile URL normalization, structured discovery, playlist-prefix validation, and ownership
- profile identity/text/count parsing and schema 1.1 semantics
- default-no-followers behavior, opt-in bounds, duplicates, stalls, count mismatch, CAPTCHA/login, and 401/403/429 handling
- credential-free profile image and playlist cover security, MIME/size/timeout/redirect checks, atomic writes, and SHA-256
- playlist parsing, pagination, repeated pages, revision retry, duplicate occurrences, durations, and estimated dates
- JSON, CSV formula protection, SQLite, batch manifests, provenance, filename sanitization, packaging, and Linux/Windows-safe paths

The GitHub Actions workflow defines an Ubuntu/Windows and Python 3.12/3.13 unit matrix. Live Spotify extraction is a separate manual workflow job because Spotify's public behavior is external and can change.

---

### 🤝 Contributing

Contributions are welcome. Please keep changes within the project's public-only scope:

1. Open an issue before major architectural or schema changes.
2. Preserve the no-login, no-OAuth, public-metadata-only behavior.
3. Never hard-code Spotify tokens, cookies, persisted-query hashes, TOTP values, browser versions, or captured credentials.
4. Add sanitized regression fixtures for public DOM/response changes; never commit real session values or private profile data.
5. Keep profile metadata, relationship collection, image status, playlist discovery, extraction completeness, and duration completeness independent.
6. Do not break an existing output schema without an explicit version change and migration rationale.
7. Run `python -m pytest -q` and build the wheel before submitting.

---

### 📄 License

The project is distributed under the [MIT License](LICENSE); package metadata is declared in [`pyproject.toml`](pyproject.toml).

Spotify Scrapper is independent and is not affiliated with or endorsed by Spotify. Spotify names and trademarks belong to their respective owners. Users are responsible for complying with applicable terms, laws, and policies. The tool is intended for public metadata export and research.

Developed by [macallantheroot](https://github.com/macallantheroot/)

---

<a id="turkce"></a>

## 🇹🇷 Türkçe Dokümantasyon

### Spotify Scrapper Nedir?

Spotify Scrapper, Spotify'ın kimlik doğrulaması gerektirmeyen public web deneyiminde sunduğu metadata'yı dışa aktaran Python 3.12/3.13 uyumlu bir CLI uygulamasıdır. Tek playlist, tek public profil, karışık UTF-8 girdi dosyası veya doğrudan profil/playlist referanslarından oluşan toplu işlem desteklenir.

Depo adı: `spotify-scrapper`  
Python paketi: `spotify_public_exporter`  
CLI: `spe` / `spotify-public-exporter`

Uygulama, Playwright tarafından yönetilen temiz bir Chromium oturumu açar. Profil keşfi eşleşen public kullanıcı varlığını ve yapısal playlist bölümünü okur. Playlist çıkarımı ise Spotify'ın anonim tarayıcı tarafından ürettiği `fetchPlaylist` isteğini çalışma anında yakalar ve bellekteki bu şablonla kontrollü sayfalama yapar. Token, TOTP, persisted-query değeri, cookie veya web-player sürümü üretmez ve hard-code etmez.

Araç yalnızca metadata işler. Ses, preview, albüm/episode kapağı, sanatçı görseli veya private veri indirmez.

---

### ✨ Özellikler

| | Özellik | Ne yapar |
|---|---|---|
| 👤 | **Public profil keşfi** | HTTPS Spotify profil URL'sini normalize eder ve profilin yapısal public-playlist bölümündeki listeleri keşfeder. |
| 🧾 | **Profil şeması 1.1** | Kimlik, public sayaçlar, avatar kaynakları, ilişki durumları, keşif durumu ve yayınlanan playlist'leri sahte veri üretmeden dışa aktarır. |
| 🎵 | **Playlist şeması 1.0** | Playlist metadata'sını, sıralı occurrence kayıtlarını, parça ayrıntılarını, süre durumunu ve çıkarım bütünlüğünü saklar. |
| 📚 | **Sayfalama doğrulaması** | Offset, tekrar eden sayfa fingerprint'i, ilan edilen adet ve revision tutarlılığını denetler. |
| 🔁 | **Occurrence koruması** | Aynı track'i position ve occurrence UID ile ayrı kayıtlar olarak tutar; track ID deduplication anahtarı değildir. |
| 🕒 | **Mevcut exact `added_at` değerleri** | Public ISO 8601 zaman damgasını korur ve geçerliyse UTC gösterimini ekler. |
| 👥 | **İsteğe bağlı follower toplama** | `--include-followers` yalnızca kullanıcı istediğinde ayrılmış public follower rotasını açar. |
| 🛑 | **Follower sınırları** | İlan edilen adet, `--max-followers`, scroll/süre/no-growth sınırı veya erişim engelinde durur. |
| 🔗 | **Yayın ilişkileri** | Profile ait, başka kullanıcıya ait fakat profilde yayınlanan ve sahibi bilinmeyen playlist'leri ayırır. |
| 🖼️ | **İsteğe bağlı profil görseli** | `-P`, seçilen en yüksek çözünürlüklü public avatarı JPEG/PNG/WebP byte'larını değiştirmeden indirir. |
| 🎨 | **İsteğe bağlı playlist kapağı** | `-c` yalnızca playlist kapağını indirir; profil görseli seçeneğinden bağımsızdır. |
| 📄 | **JSON, CSV ve SQLite** | UTF-8 JSON, occurrence bazlı CSV veya SQLite çıktısı üretir; batch modunda `--format all` vardır. |
| 📖 | **Okunabilir Markdown raporları** | `-r` / `--readable`, seçilen machine formatını değiştirmeden profil, playlist ve batch raporları ekler. |
| 📦 | **Toplu işlem** | Profilleri ve doğrudan playlist referanslarını birleştirir, her playlist ID'sini bir kez işler ve provenance kaydeder. |
| 📝 | **Karışık UTF-8 girdi** | Profil URL'si, playlist URL/URI'si, label, boş satır ve comment satırlarını destekler. |
| 💾 | **Atomic çıktı** | Profil, manifest, JSON, CSV, SQLite ve görselleri final path'e taşımadan önce geçici dosyada tamamlar. |
| 🔐 | **Güvenli görsel taşıması** | Credential içermeyen HTTPS isteklerinde redirect/MIME/boyut/süre doğrulaması ve SHA-256 kullanır. |
| 🧹 | **Credential-redacted hata çıktısı** | Beklenen hatalar kısa gösterilir; hassas tarayıcı değerleri çıktı ve loglara eklenmez. |
| 🖥️ | **Cross-platform CLI** | Kali/Linux ve Windows uyumlu package entry point, `pathlib` ve güvenli dosya adları kullanır. |
| ⌨️ | **Uzun ve kısa komutlar** | `spotify-public-exporter`, `spe`, module invocation, altı uzun komut ve altı alias sunar. |
| 🧩 | **Shell completion** | Bash, Zsh ve PowerShell için Typer completion desteğini korur. |

---

### 🔍 Hangi veriler dışa aktarılabilir?

| Durum | Veri | Davranış |
|---|---|---|
| **Doğrudan** | User ID, Spotify URI, canonical profil URL'si, display name, entity type, varsa verified flag, anonim market | Eşleşen public kullanıcı varlığından veya session state'ten saklanır. |
| **Doğrudan** | Görüntüleniyorsa exact/formatted follower ve following adetleri | Sayaçlar, ilişki kimlik listelerinden ayrı tutulur. |
| **Doğrudan** | Public playlist adedi, profil görsel kaynakları ve public playlist'ler | Spotify display sırası korunur. |
| **Doğrudan** | Playlist ID/ad/açıklama/sahip/kapak URL/save adedi/item adedi/revision | Olmayan değerler `null` kalır. |
| **Doğrudan** | Position/occurrence UID, item URI/URL/type/ad, creator, albüm/show, release date, duration, explicit, `added_at`, added-by, local/restriction | Track, episode, local track, unavailable ve unknown türleri ayrı temsil edilir. |
| **Türetilmiş** | Profile ait ve dış sahipli yayınlanan playlist adetleri | Owner ID'leri güvenilir biçimde çözüldüğünde hesaplanır. |
| **Türetilmiş** | Item tür adetleri, okunabilir süre, toplam süre, canonical URL ve completeness | Doğrudan Spotify alanlarından ayrı modellenir. |
| **Tahmini** | `estimated_creation_date` | Mevcut en eski geçerli `added_at`; hiçbir zaman exact `creation_date` değildir. |
| **Koşullu** | Follower kimlikleri | Yalnızca `--include-followers` ile toplanır ve partial olabilir. |
| **Koşullu** | Profil görsel dosyası | Yalnızca `-P` / `--download-profile-image` ile indirilir. |
| **Koşullu** | Playlist kapak dosyası | Yalnızca `-c` / `--download-cover` ile indirilir. |
| **Kullanılamaz** | Exact profil/account creation, profil modification ve profil-image modification tarihleri | `null` kalır; tahmin edilmez. |
| **Açıkça sunulmadıkça kullanılamaz** | Biography, description, about/status ve external/social link | SEO/Open Graph metni, heading, alt text ve playlist metni profile bio yapılmaz. |
| **Açıkça sunulmadıkça kullanılamaz** | Display name'den farklı username ve explicit public-visibility flag | URL'den veya sayfanın açılmasından tahmin edilmez; `null` kalır. |
| **Spotify rotayı reddederse kullanılamaz** | Following kullanıcı kimlikleri | Görünen following adedi, identity listesinin anonim erişilebilir olduğu anlamına gelmez. |
| **Kullanılamaz** | Private playlist, e-posta, subscription type, account country ve private listening history | İstenmez veya başka veriden türetilmez. |
| **Kullanılamaz** | Exact playlist creation ve last-modification timestamp | `creation_date` ve `last_modified_at` `null` kalır. |
| **Public yanıtta yoksa kullanılamaz** | ISRC | Başka bir kimlikten tahmin edilmez. |

Kullanılamayan veri üretilmez. Duruma göre `null`, boş collection, açık status veya warning kullanılır.

---

### 🔐 Gizlilik ve güvenlik modeli

- Uygulama Spotify'ın public web deneyimi üzerinden çalışır ve yalnızca public metadata işler.
- Spotify login, OAuth consent, personal access token, kayıtlı browser profile, dışa aktarılmış cookie, kullanıcı adı veya parola gerekmez.
- Spotify, normal public web çalışması sırasında kısa ömürlü anonim authorization/client değerleri oluşturabilir. Bunlar temiz browser context ve bellek içi request template içinde kalır.
- Token, cookie, complete captured header ve browser-session değeri export, log, fixture, screenshot veya debug dump'a yazılmaz.
- Playlist istekleri, Spotify'ın kendi anonim browser isteğinden çalışma anında yakalanan allowlist header alt kümesini kullanır; değerler hard-code edilmez.
- Profil görselleri ve playlist kapakları bağımsız standard-library HTTPS istekleridir. Browser cookie, Bearer, client-token, captured header veya anonim session state CDN'e gönderilmez.
- Redirect sayısı sınırlıdır ve her hedef HTTPS kalmalıdır. HTTPS'ten HTTP'ye downgrade reddedilir.
- Görsel yanıtı JPEG, PNG veya WebP olmalı; boyut ve timeout sınırlarına uymalıdır. Orijinal byte'lar korunur, SHA-256 kaydedilir.
- Çıktılar geçici dosyada tamamlanıp atomik olarak final path'e taşınır.
- CAPTCHA, login wall, HTTP 401/403/429, route değişimi ve partial collection raporlanır; bypass edilmez.
- Telemetry yoktur; çıkarılan veri third-party servislere gönderilmez.

> Dokümantasyon örneklerinde sentetik kimlikler kullanılır; gerçek Spotify kullanıcı veya playlist verileri yer almaz.

---

### 📦 Kurulum

#### Gereksinimler

- Python `>=3.12,<3.14` — Python 3.12 veya 3.13
- Playwright tarafından yönetilen Chromium
- Playwright 1.61.0, Pydantic 2.13.4 ve Typer 0.26.8

Proje kaynağını güvenilir bir konumdan edindikten sonra dizine girip yerel kurulum yapın.

#### Kali / Debian / Ubuntu

```bash
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .
python -m playwright install chromium
spe --help
```

Eksik Linux kütüphaneleri için isteğe bağlı komut:

```bash
python -m playwright install --with-deps chromium
```

Bu komut package manager çalıştırabilir ve yetki isteyebilir; uygulama bunu otomatik yapmaz. Kali'de Ubuntu fallback Chromium uyarısı tek başına hata değildir.

Development kurulumu:

```bash
python -m pip install -e ".[dev]"
python -m playwright install chromium
python -m pytest -q
```

#### Windows PowerShell

```powershell
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install .
python -m playwright install chromium
spe --help
```

Python 3.13 de seçilebilir. Development:

```powershell
python -m pip install -e ".[dev]"
python -m playwright install chromium
python -m pytest -q
```

#### Windows Command Prompt

```bat
git clone https://github.com/MacallanTheRoot/spotify-scrapper.git
cd spotify-scrapper
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install .
python -m playwright install chromium
spe --help
```

Wheel üretimi desteklenir:

```bash
python -m pip install -e ".[dev]"
python -m build --wheel
```

Projenin PyPI'da yayınlandığı iddia edilmez; kurulum local repository veya local wheel üzerinden yapılır.

---

### 🚀 Hızlı başlangıç

```bash
spe i "https://open.spotify.com/playlist/PLAYLIST_ID"
spe dp "https://open.spotify.com/user/USER_ID"
spe e "https://open.spotify.com/playlist/PLAYLIST_ID" -o ./exports
```

Aynı Typer uygulamasını açan üç yöntem:

```console
spe --help
spotify-public-exporter --help
python -m spotify_public_exporter --help
```

---

### 🎮 CLI komutları

| Uzun komut | Alias | Girdi | Davranış |
|---|---:|---|---|
| `inspect` | `i` | Public playlist URL veya `spotify:playlist:` URI | Dosya yazmadan completeness özeti basar. |
| `export` | `e` | Public playlist URL veya playlist URI | Tek playlist'i JSON, CSV veya SQLite olarak dışa aktarır. |
| `discover-profile` | `dp` | Public HTTPS Spotify user-profile URL | Profil 1.1 JSON veya kısa özet basar; isteğe bağlı `profile.json` yazar. |
| `export-profile` | `ep` | Public HTTPS Spotify user-profile URL | Profili keşfeder ve görüntülenen her unique playlist'i mevcut extractor ile işler. |
| `export-file` | `ef` | Karışık UTF-8 referans dosyası | Profil keşfi ve doğrudan playlist'leri failure-isolated batch içinde birleştirir. |
| `export-batch` | `eb` | Bir veya daha fazla profil URL, playlist URL/URI | Positional referanslardan toplu işlem başlatır. |

| Seçenek | Komutlar | Anlamı |
|---|---|---|
| `-o, --output PATH` | `e`, `dp`, `ep`, `ef`, `eb` | Çıktı dizini; `dp`, `-P` yoksa implicit dizin oluşturmaz. |
| `-f, --format FORMAT` | `e`, `ep`, `ef`, `eb` | `json`, `csv`, `sqlite`; batch komutlarında ayrıca `all`. Default `json`. |
| `-c, --download-cover` | `e`, `ep`, `ef`, `eb` | Yalnızca playlist kapaklarını indirir. |
| `--max-cover-bytes`, `--cover-timeout` | `e`, `ep`, `ef`, `eb` | Playlist kapak boyut/süre sınırları; default 10 MiB/20 saniye. |
| `-P, --download-profile-image` | `dp`, `ep`, `ef`, `eb` | Yalnızca seçilen profil görselini indirir. |
| `--max-profile-image-bytes`, `--profile-image-timeout` | `dp`, `ep`, `ef`, `eb` | Profil görsel boyut/süre sınırları; default 10 MiB/20 saniye. |
| `--include-followers`, `--max-followers` | `dp`, `ep`, `ef`, `eb` | Follower identity toplamayı açar ve unique adet sınırını belirler; default 500. |
| `-s, --summary` | `dp` | Tam JSON yerine kısa profil özeti basar. |
| `-r, --readable` | Tümü | `i`/`dp` için okunabilir Markdown basar; export komutlarında normal çıktılara Markdown companion ekler. |
| `-H, --headed` | Tümü | Debug için Chromium'u görünür açar; default headless. |
| `-v, --verbose` | Tümü | Ek progress ve tanı bilgisi gösterir. |
| `-k, --continue-on-error` | `ep`, `ef`, `eb` | Hata sonrası devam eder; default davranış. |
| `-x, --fail-fast` | `ep`, `ef`, `eb` | Batch hatasından sonra yeni iş planlamayı durdurur. |
| `-h, --help` | Tümü | Yardım gösterir. |

Exit code: `0` başarı/complete, `1` hata veya failed batch, `2` saklanan partial/inconsistent sonuçtur. `dp` için istenen follower collection doğrulanmış complete duruma ulaşamazsa da `2` döner.

---

### 👤 Profil dışa aktarma

```bash
# Tam JSON
spe dp "https://open.spotify.com/user/USER_ID"

# Kısa özet
spe dp "https://open.spotify.com/user/USER_ID" -s

# Atomic profile.json + profil görseli
spe dp "https://open.spotify.com/user/USER_ID" -P -o ./exports
```

`spe dp PROFILE` dosya/dizin oluşturmaz. `spe dp PROFILE -P`, `-o` yoksa görsel için `./exports` kullanır. `-P` profil görseli, `-c` playlist kapağı içindir ve birbirinden bağımsızdır.

Follower identity toplama varsayılan olarak kapalıdır:

```bash
spe dp "https://open.spotify.com/user/USER_ID" \
  --include-followers \
  --max-followers 500 \
  -s
```

Raw JSON yerine Markdown basmak ve `-o` verildiğinde `profile-readable.md` yazmak için:

```bash
spe dp "https://open.spotify.com/user/USER_ID" --readable
spe dp "https://open.spotify.com/user/USER_ID" --readable -o ./exports
```

İstek yapılmadığında follower route açılmaz, item listesi boş kalır ve `collection_requested: false` olur. Complete olabilmesi için exact declared count ile unique ID sayısı eşleşmeli, route/grid doğrulanmalı ve hiçbir limit/hata/stall tetiklenmemelidir. Following adedi görünür olsa bile following identity rotası anonim erişime kapalı olabilir.

---

### 🎵 Playlist dışa aktarma

```bash
spe i "https://open.spotify.com/playlist/PLAYLIST_ID"

spe e "https://open.spotify.com/playlist/PLAYLIST_ID" \
  -f json \
  -o ./exports \
  -c \
  --readable
```

```console
spe e spotify:playlist:PLAYLIST_ID -f csv -o ./exports
spe e spotify:playlist:PLAYLIST_ID -f sqlite -o ./exports
```

Spotify sırası ve duplicate occurrence'lar korunur. Unavailable item otomatik olarak “removed” diye etiketlenmez; durum `playable`, `restricted`, `metadata_not_found` veya `unknown` olur.

`--readable`, `--format` seçeneğinden bağımsızdır: JSON/CSV/SQLite çıktısı aynen üretilir ve yanına `playlist-readable.md` eklenir. `spe i PLAYLIST_URL --readable` dosya yazmadan aynı okunabilir raporu terminale basar.

Yalnızca pozitif `duration_ms` geçerli duration sayılır. Restricted/unavailable zero-duration occurrence, toplamın bilinen kısmını değiştirmese de `items_missing_duration` değerini artırır ve `duration.is_complete` alanını `false` yapar.

Exact playlist creation date public değildir: `creation_date` her zaman `null` kalır. `estimated_creation_date`, yalnızca mevcut en eski geçerli `added_at` değeridir ve `creation_date_method` alanında `earliest_available_item_added_at` yazılır. Playlist last-modification timestamp de `null` kalır.

---

### 📚 Toplu ve dosyadan dışa aktarma

Batch seviyesinde her normalized playlist ID bir kez export edilir; tüm provenance kaynakları korunur. Bu davranış playlist içindeki duplicate track occurrence'larını silmez.

**Sentetik örnek (Synthetic example) — UTF-8 girdi dosyası:**

```text
# Profil ve playlist referansları
profile: https://open.spotify.com/user/USER_ID
profil urlsi: https://open.spotify.com/user/USER_ID
Example Playlist: https://open.spotify.com/playlist/PLAYLIST_ID
Sample Playlist: spotify:playlist:PLAYLIST_ID
```

Blank satırlar ve `#` ile başlayan comment satırları atlanır. URL satırın herhangi bir yerinde bulunabilir. Label yalnızca `input_label` provenance alanıdır; gerçek playlist adı Spotify'dan gelir. Tracking query/fragment atılır, malformed ve unrelated satırlar line-number warning üretir.

```bash
spe ef playlists.txt --format all --output ./exports -P -c

spe eb \
  "https://open.spotify.com/user/USER_ID" \
  "spotify:playlist:PLAYLIST_ID" \
  -f json \
  -o ./exports
```

Batch işlemleri default olarak hatadan sonra devam eder. Başarılı dosyalar korunur, manifest her durumda finalize edilir ve profil-keşfi/playlist-extraction failed veya partial ise non-zero exit code üretilir. Relationship ve image durumları manifestte bağımsız tutulur.

---

### 🚀 Tam Profil Pipeline’ı — Tek Komut

Aşağıdaki tek komut, erişilebilen ve araç tarafından desteklenen tüm public profil verileri için tam iş akışını çalıştırır. Public profil metadata'sı, görüntülenen follower/following adetleri, sınırlandırılmış public follower kimlikleri, profil görsel metadata'sı ve dosyası, sıralı public-playlist keşfi, playlist item metadata'sı, playlist kapakları, sahiplik ilişkileri, completeness bilgileri, warning'ler ve batch manifest aynı run içinde işlenir.

**Tam pipeline — kısa seçenekler:**

```bash
spe ep "https://open.spotify.com/user/USER_ID" \
  -f json \
  -o ./exports \
  -P \
  -c \
  --include-followers \
  --max-followers 500 \
  --readable
```

Uzun seçenekli `--format json --output ./exports --download-profile-image --download-cover` yazımı aynı davranışın alternatifidir; iki komutun birlikte çalıştırılması gerekmez.

**PowerShell — tek satır eşdeğeri:**

```powershell
spe ep "https://open.spotify.com/user/USER_ID" -f json -o .\exports -P -c --include-followers --max-followers 500 --readable
```

Komut, desteklenen public profil iş akışını şu sırayla gerçekleştirir:

1. Public HTTPS profil URL'sini doğrular ve normalize eder.
2. Public profil metadata'sını profil schema 1.1 ile çıkarır.
3. Spotify parse edilebilir biçimde gösteriyorsa exact follower ve following adetlerini alır.
4. Doğrulanmış public rota üzerinden follower kimliklerini sınırlandırılmış biçimde toplamayı dener.
5. Eşleşen profil varlığındaki en yüksek çözünürlüklü public profil görselini seçer ve indirir.
6. Structured ve rendered veriler doğrulandığında profilde yayımlanan public playlist'leri tam sırasıyla keşfeder.
7. Keşfedilen tüm playlist'leri mevcut playlist extractor üzerinden dışa aktarır.
8. Kullanılabilir public playlist kapaklarını bağımsız ve credential içermeyen HTTPS istekleriyle indirir.
9. Profil JSON'unu, playlist JSON çıktılarını, görselleri ve atomic batch manifesti `./exports` altında yazar.
10. Unavailable, partial, inconsistent ve failed bileşenleri birbirinden ayrı raporlar.

| Seçenek | Görevi |
|---|---|
| `ep` | `export-profile` komutunun kısa adıdır. |
| `-f json` | Playlist verilerini JSON olarak dışa aktarır. |
| `-o ./exports` | `./exports` dizinini çıktı kökü olarak kullanır. |
| `-P` | Seçilen public profil görselini indirir. |
| `-c` | Public playlist kapaklarını indirir. |
| `--include-followers` | Public follower kimliklerini toplamayı dener. |
| `--max-followers 500` | Follower toplamayı 500 unique kimlikle sınırlar. |
| `-r`, `--readable` | JSON'un yanında profil, playlist ve batch Markdown raporları ekler. |

Bu pipeline yalnızca public veri işler; Spotify login gerekmez ve Spotify OAuth kullanılmaz. Follower enumeration sınırlandırılmıştır ve partial kalabilir. `--max-followers` kullanıcı tarafından artırılabilir veya azaltılabilir. Following adedi public olduğu hâlde following kimlikleri erişilemez olabilir. CAPTCHA, login wall, HTTP 401/403/429 ve yapısal değişiklikler bypass edilmez; açıkça raporlanır.

Private playlist'ler, private account verisi, e-posta, subscription bilgisi, account country, private listening history, login arkasındaki veri ve erişilemeyen item'lar scope dışıdır. Desteklenmeyen alanlar `null` kalır ve tahmin edilmez; Spotify sunmadığında biography ve timestamp alanları da buna dahildir. Exact account veya playlist creation date tahmin edilmez. Çok sayıda playlist veya follower içeren profiller daha uzun sürebilir.

**Önerilen varsayılan pipeline (Recommended default pipeline):**

```bash
spe ep "https://open.spotify.com/user/USER_ID" \
  -f json \
  -o ./exports \
  -P \
  -c \
  --readable
```

Bu hızlı sürüm `--include-followers` kullanmaz; follower grid'e gitmez ve follower kimliklerini toplamaz. Spotify bunları parse edilebilir public profil header'ında gösteriyorsa exact follower ve following adetleri yine çıkarılır.

**Açıklayıcı yapı (Illustrative structure) — tam profil pipeline çıktısı:**

```text
exports/
├── batch-manifest.json
├── batch-readable.md
├── profiles/
│   └── USER_ID/
│       ├── profile.json
│       ├── profile-readable.md
│       └── profile-image.jpg
└── playlists/
    ├── PLAYLIST_NAME-PLAYLIST_ID/
    │   ├── playlist.json
    │   ├── playlist-readable.md
    │   └── cover.jpg
    └── ...
```

Gerçek görsel uzantısı JPEG, PNG veya WebP olabilir. Profil belgeleri ve batch manifestler schema 1.1; playlist JSON belgeleri schema 1.0 kullanır. Profil görsel path'leri portable ve output-root'a göre relative saklanır. Mevcut playlist-cover path davranışı backward compatibility için değiştirilmemiştir.

---

### 📁 Çıktı yapısı

**Açıklayıcı yapı (Illustrative structure) — batch çıktısı:**

```text
exports/
├── batch-manifest.json
├── batch-readable.md
├── profiles/
│   └── USER_ID/
│       ├── profile.json
│       ├── profile-readable.md
│       └── profile-image.<jpg|png|webp>
└── playlists/
    └── PLAYLIST_NAME-PLAYLIST_ID/
        ├── playlist.json
        ├── playlist.csv
        ├── playlist.sqlite3
        ├── playlist-readable.md
        └── cover.<jpg|png|webp>
```

Yalnızca istenen format, görsel ve okunabilir companion dosyaları bulunur. Batch `--format all`, üç playlist formatını birlikte üretir. `--readable`, ek Spotify isteği yapmadan mevcut structured modellerden UTF-8 GitHub-flavored Markdown üretir.

- Profil görsel `local_path` değeri output-root'a göre relative ve portable'dır: `profiles/USER_ID/profile-image.jpg`.
- Playlist cover `local_path` davranışı schema 1.0 compatibility için değiştirilmemiştir ve absolute host path içerebilir.
- Profil belgeleri ve batch manifest schema 1.1, playlist JSON schema 1.0 kullanır.
- Güvenli dosya adlarında playlist-ID suffix'i, Windows invalid/reserved adları, Unicode ve case-insensitive collision kontrolü vardır.
- Tekli `spe e`, dosyayı batch tree yerine seçilen dizine `<safe-name>-<playlist-id>.<format>` olarak yazar.
- Tekli `spe e --readable`, mevcut machine path'i değiştirmeden aynı seçilen dizine `playlist-readable.md` ekler.

---

### 🧾 Çıktı şemaları

#### Profil — schema 1.1

**Sentetik örnek (Synthetic example):**

```json
{
  "schema_version": "1.1",
  "source": {
    "user_login_used": false,
    "spotify_oauth_used": false,
    "anonymous_session_credentials_used": true,
    "market": null
  },
  "profile": {
    "user_id": null,
    "uri": null,
    "url": null,
    "display_name": null,
    "metadata_status": null,
    "description": null,
    "followers": {"exact_count": null, "formatted_count": null},
    "following": {"exact_count": null, "formatted_count": null},
    "image": {
      "sources": [],
      "downloaded": false,
      "local_path": null,
      "sha256": null
    }
  },
  "relationships": {
    "followers": {
      "collection_requested": false,
      "declared_count": null,
      "retrieved_count": 0,
      "is_complete": null,
      "items": []
    },
    "following": {"status": null, "items": []}
  },
  "discovery": {
    "discovered_playlist_count": 0,
    "is_complete": false,
    "status": "partial"
  },
  "playlists": []
}
```

`profile.metadata_status`, `discovery.is_complete`, follower `collection_requested/is_complete`, profile-image `downloaded` ve her playlist'in extraction completeness değeri birbirinden bağımsızdır. Batch profil kaydı aynı ayrımı `profile_metadata_status`, `playlist_discovery_status` ve `profile_image_downloaded` alanlarıyla korur.

#### Playlist — schema 1.0

**Sentetik örnek (Synthetic example):**

```json
{
  "schema_version": "1.0",
  "source": {"platform": "spotify", "market": null},
  "playlist": {
    "id": null,
    "creation_date": null,
    "estimated_creation_date": null,
    "duration": {
      "total_duration_ms": 0,
      "items_with_duration": 0,
      "items_missing_duration": 0,
      "is_complete": false
    }
  },
  "items": [],
  "completeness": {
    "expected_count": null,
    "retrieved_count": 0,
    "revision_consistent": null,
    "is_complete": false
  }
}
```

Playlist extraction complete olsa bile eksik duration yüzünden `playlist.duration.is_complete` false olabilir. Batch manifest schema 1.1; profil metadata, discovery, image, playlist status, output path, provenance ve warning/error alanlarını ayrı tutar.

CSV her playlist occurrence için bir satır üretir ve spreadsheet formula başlangıçlarını apostrofla korur. SQLite, `metadata`, `playlist` ve position-keyed `items` tablolarını kullanır.

---

### ⚙️ Nasıl çalışır?

**Açıklayıcı yapı (Illustrative structure) — işlem akışı:**

```text
Profil / playlist URL / playlist URI / UTF-8 dosya
                         │
                         ▼
               Doğrulama + normalizasyon
                         │
                         ▼
              Temiz anonim Playwright Chromium
                         │
            ┌────────────┴────────────┐
            ▼                         ▼
 Matching user entity +       Runtime fetchPlaylist
   publicPlaylistsV2           request capture
            │                         │
            ▼                         ▼
 Profil metadata +             Sıralı sayfalama,
 playlist keşfi                parse, revision kontrolü
            │                         │
            ├── optional follower    │
            │   route                │
            └────────────┬────────────┘
                         ▼
          JSON / CSV / SQLite + batch manifest
                         │
                         ▼
        Optional credential-free HTTPS görseller
```

Profil tarafında `publicPlaylistsV2` authoritative yapıdır. Structured item sayısı `totalCount` değerinden azsa `/playlists` show-all grid açılır; yalnızca ordered playlist-ID prefix eşleşirse kabul edilir. Sayfadaki tüm `/playlist/` linkleri toplanmaz.

Playlist tarafında `fetchPlaylist` request template çalışma anında yakalanır. Offset, total count, repeated page, parse failure, missing occurrence ve revision denetlenir. Playlist işlem sırasında değişirse bütün çıkarım temiz context içinde bir kez yeniden denenir; ikinci değişim explicit inconsistent snapshot olarak saklanır.

Batch sıralı ve failure-isolated çalışır; her playlist bağımsız yazılır ve manifest hata olsa bile atomik finalize edilir.

---

### ⚠️ Public veri sınırlamaları

| Sınırlama | Etki |
|---|---|
| Spotify public web yapısı undocumented ve değişkendir | Embedded path, rendered section veya runtime request değişebilir; araç veri uydurmak yerine hata/partial üretir. |
| Profil header label'ları localize olabilir | Görsel olarak bulunan follower/following adedi parse edilemeyebilir. |
| Profil biography public olmayabilir | Alan `null` kalır; SEO veya playlist metni kullanılmaz. |
| Following identity rotası HTTP 401 dönebilir | Sayaç görünür, kimlik listesi unavailable olabilir. |
| Follower toplama optional ve bounded'dır | Büyük profiller uzun sürebilir veya partial kalabilir. |
| CAPTCHA/login wall oluşabilir | Bypass edilmez; açık hata/warning verilir. |
| Exact playlist tarihleri public değildir | Exact alanlar `null`, en eski item tarihi yalnızca tahmindir. |
| Restricted/unavailable/local item duration içermeyebilir | Toplam bilinen değerlerin toplamıdır ve incomplete işaretlenir. |
| Availability market'e bağlıdır | Anonim market restriction ve metadata'yı değiştirebilir. |
| Profil image URL'si public CDN gözlemidir | Kalıcı identifier garantisi yoktur. |
| Private veri scope dışıdır | Yalnızca anonim ziyaretçiye sunulan metadata işlenir. |

Bu proje Spotify ile bağlantılı değildir ve Spotify tarafından onaylanmamıştır.

---

### 🖥️ Platform desteği

| Platform | Durum | Kanıt |
|---|---|---|
| Kali Linux | **Yerel olarak doğrulandı** | Python 3.13 ile development ve anonim Chromium kontrolleri çalıştırıldı. |
| Debian/Ubuntu Linux | **Destekleniyor; CI tanımlı** | Linux classifier, path testleri ve `ubuntu-latest` Python 3.12/3.13 matrix. |
| Windows 10/11 | **Destekleniyor; CI tanımlı, live yerel test yok** | Windows classifier, Windows-safe path/filename/entry-point testleri ve `windows-latest` matrix. |
| Python 3.12 | **Destekleniyor** | Package metadata ve CI matrix içinde. |
| Python 3.13 | **Yerel doğrulandı ve destekleniyor** | Package metadata, CI matrix ve yerel doğrulamada kullanıldı. |
| Playwright Chromium | **Gerekli** | Managed browser; `/usr/bin/chromium` hard-code edilmez. |

Workflow dosyasının bulunması belirli bir remote Windows CI run'ının başarılı olduğu iddiası değildir.

---

### 🏗️ Proje yapısı

**Açıklayıcı yapı (Illustrative structure) — proje yerleşimi:**

```text
spotify-scrapper/
├── src/spotify_public_exporter/
│   ├── cli.py                 # Typer komutları ve alias'lar
│   ├── extractor.py           # Playlist capture, pagination, revision retry
│   ├── models.py              # Playlist schema 1.0
│   ├── profile_discovery.py   # Structured public playlist keşfi
│   ├── profile_metadata.py    # Profil identity/count/image/ownership parse
│   ├── profile_followers.py   # Bounded opt-in follower collector
│   ├── profile_image.py       # Portable profil image metadata/download
│   ├── profile_models.py      # Profil/manifest schema 1.1
│   ├── cover.py               # Credential-free secure image transport
│   ├── batch.py               # Failure-isolated batch orchestration
│   ├── readable.py            # Pure profil, playlist ve batch Markdown renderer'ları
│   └── exporters/             # Atomic JSON, CSV, SQLite
├── tests/                     # Unit, regression, packaging, platform testleri
├── scripts/poc.py             # Optional live public POC
├── .github/workflows/tests.yml
├── pyproject.toml
└── README.md
```

---

### 🧪 Testler

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m build --wheel
```

Test kapsamı: CLI entry point/alias/options, profil parsing/discovery, follower limit ve hata koşulları, güvenli görsel indirme, pagination/revision, duration/date hesapları, batch manifest/provenance, atomic exporter, CSV formula koruması, SQLite, packaging ve Linux/Windows-safe path davranışı.

GitHub Actions, Ubuntu/Windows ve Python 3.12/3.13 unit matrix tanımlar. Spotify live extraction dış servise bağlı olduğu için ayrı manuel workflow job'ıdır.

---

### 🤝 Katkı

1. Büyük mimari veya şema değişikliğinden önce issue açın.
2. Public-only, login/OAuth gerektirmeyen davranışı koruyun.
3. Spotify token, cookie, persisted-query hash, TOTP, browser version veya captured credential hard-code etmeyin.
4. DOM/response değişiklikleri için sanitized regression fixture ekleyin; gerçek session/private profil verisi commit etmeyin.
5. Profil metadata, relationship collection, image, playlist discovery, extraction ve duration completeness durumlarını bağımsız tutun.
6. Version değiştirmeden mevcut şemayı bozmayın.
7. Göndermeden önce `python -m pytest -q` ve wheel build çalıştırın.

---

### 📄 Lisans

Proje [MIT Lisansı](LICENSE) ile dağıtılır; paket metadata'sı [`pyproject.toml`](pyproject.toml) içinde tanımlanır.

Spotify Scrapper bağımsız bir projedir; Spotify ile bağlantılı değildir ve Spotify tarafından onaylanmamıştır. Spotify adları ve markaları sahiplerine aittir. Kullanıcılar ilgili şart, yasa ve politikalara uymaktan sorumludur. Araç public metadata export ve araştırma amacıyla tasarlanmıştır.

[macallantheroot](https://github.com/macallantheroot/) tarafından geliştirildi.

---

<div align="center">

**Public data in. Structured local exports out. No Spotify account required.**

[Back to English](#english) · [Türkçe başlangıcına dön](#turkce)

</div>
