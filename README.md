# chand bypass - 32-bit (Termux / armv7)

[![Android APK](https://github.com/Anonymousyasin/chand-bypass-32bit/actions/workflows/android.yml/badge.svg)](https://github.com/Anonymousyasin/chand-bypass-32bit/actions/workflows/android.yml)

Standalone Facebook / Meta account creator for 32-bit Termux devices. Stdlib-only Python tool with a full terminal menu, mail.tm inboxes and a single xlsx workbook output (`uid | pass | 2fa key | cookie`). Nothing else is stored.

Built for armv7l / armv8l / i686 (low-RAM phones), where Chromium's renderer traps on Meta's JavaScript. On those devices chand drives **Firefox + geckodriver** automatically; Chromium stays available as an engine option.

## Requirements

- Android phone with [Termux](https://github.com/termux/termux-app) (F-Droid build)
- Python 3.10+
- Firefox + geckodriver (32-bit engine)
- Chromium + chromedriver (optional, 64-bit / desktop engine)
- Internet connection, and a mail.tm inbox (created automatically)

## APK (recommended)

The APK is a one-screen bootstrapper: it carries this exact `chand_bypass.py` inside, installs Python + Firefox + geckodriver into Termux for you, and launches runs through Termux's `RUN_COMMAND` interface. No root, no manual copying.

Download: [latest release](https://github.com/Anonymousyasin/chand-bypass-32bit/releases/latest)

1. Install **Termux from F-Droid** (the Play Store build is dead) and open it once.
2. Allow commands from other apps:

```bash
echo 'allow-external-apps=true' >> ~/.termux/termux.properties
termux-reload-settings
```

3. Close Termux completely (swipe it out of recents), then install `chand-bypass-32bit-*.apk`.
4. Open **chand 32bit** and tap **Set up Termux**. The first setup downloads roughly 200 MB of packages into Termux; keep the Termux window open until it prints `setup complete`.
5. Set the account count and tap **Run**. Progress and the live card render in the Termux session.
6. Results are appended to `/sdcard/AUTO_CREATE_CHAND/exports/accounts.xlsx`. The app's Output links open that folder and the workbook directly.

The APK never stores account data itself. Everything still lives in Termux and the single xlsx workbook.

### Building the APK

GitHub Actions builds every push that touches the tool or `apk/`:

- workflow: `.github/workflows/android.yml`
- output: `chand-bypass-32bit-<version>.apk` artifact
- tags `v*` also publish a GitHub release with the APK attached

Manual local build (Java 17 + Android SDK 34):

```bash
gradle -p apk assembleRelease -PversionName=1.0.0 -PversionCode=1
```

The Gradle task copies the repository-root `chand_bypass.py` into the APK assets on every build, so the APK can never ship a stale payload.


## One line installation (Termux)

```bash
curl -fsSL https://raw.githubusercontent.com/Anonymousyasin/chand-bypass-32bit/main/install.sh | bash
```

Then run:

```bash
cd $HOME && python chand_bypass.py
```

## Manual setup

1. Update Termux packages:

```bash
pkg update && pkg upgrade -y
```

2. Install Python:

```bash
pkg install -y python
```

3. Install the 32-bit browser engine (recommended on armv7):

```bash
pkg install -y firefox geckodriver
```

4. Optional: install Chromium for the Chrome engine:

```bash
pkg install -y chromium chromedriver
```

5. Get the tool:

```bash
curl -fsSL https://raw.githubusercontent.com/Anonymousyasin/chand-bypass-32bit/main/chand_bypass.py -o $HOME/chand_bypass.py
chmod +x $HOME/chand_bypass.py
```

6. Run it:

```bash
cd $HOME && python chand_bypass.py
```

Storage folders are created automatically under `/sdcard/AUTO_CREATE_CHAND` (falls back to `$HOME/AUTO_CREATE_CHAND` if shared storage is unavailable).

## Configuration

Settings live in `chand_config.json` inside the output folder and are editable from the menu (`4` settings) or the CLI.

| key | default | meaning |
|---|---|---|
| `mail` | `mailtm` | inbox provider (mail.tm only for auto create) |
| `confirm_mode` | `landed` | `landed` = accept session as soon as it appears (fast), `email` = wait for the OTP |
| `otp_timeout` | `240` | seconds to wait for the confirmation mail |
| `count` | `1` | default accounts per run |
| `show` | `false` | show the browser window |
| `headless` | `auto` | `auto`, `old`, or `new` headless mode |
| `engine` | `auto` | `auto`, `chrome`, or `firefox`; auto picks Firefox on 32-bit when installed |
| `reuse_attempts` | `2` | attempts per account |
| `xlsx` | `true` | append each account to the workbook |
| `xlsx_path` | `exports/accounts.xlsx` | workbook path (relative to the output folder) |
| `twofa_enroll` | `false` | generate a 2FA secret per account |

### Menu

- `1` quick create - temp inbox, pick how many accounts
- `2` manual account - your own email, paste the code yourself
- `3` accounts - view workbook rows
- `4` settings - mail, OTP, browser, engine, xlsx, 2FA
- `5` test inbox - create one mailbox and watch it
- `6` tools - xlsx view/merge, 2FA code, SMS

### CLI

```bash
python chand_bypass.py -n 3 --confirm-mode landed
python chand_bypass.py -n 1 --engine firefox --xlsx --2fa
python chand_bypass.py --help
```

Useful flags: `-n/--count`, `--password`, `--mail`, `--show`, `--otp-timeout`, `--confirm-mode landed|email`, `--engine auto|chrome|firefox`, `--xlsx/--no-xlsx`, `--xlsx-path`, `--2fa`.

## Output

Everything lands in `/sdcard/AUTO_CREATE_CHAND`:

- `exports/accounts.xlsx` - the only stored account artifact. One row per account, exactly four columns: `uid | pass | 2fa key | cookie`
- `chand_config.json` - tool settings (no account data)

No accounts file, no cookie files, no avatar files, no 2FA store. If a workbook path is broken (a file where a folder belongs, or a folder where the workbook belongs) the tool renames the stray entry aside and rebuilds the workbook.

The on-screen card still shows status, uid, url, pass, 2FA code and cookie - it is display only and is not saved.

## 32-bit notes

- The tool detects armv7l / armv8l / i686 and defaults to the Firefox engine.
- Chromium on 32-bit traps on Facebook's JS with `SIGTRAP`; that is an environment limit, not a tool bug.
- Firefox prefs trim images, media and telemetry for low-RAM devices.
- Chromium flags in the tool include `--single-process --no-zygote`, a 128 MB JS heap and old headless for Chrome < 132.

## Troubleshooting

- **`firefox` or `geckodriver` missing**: `pkg install firefox geckodriver`
- **Renderer crash / session died**: switch to the Firefox engine (`--engine firefox` or settings `e`)
- **No form rendered**: clear the profile from settings (`p`) and retry
- **mail.tm errors**: the provider rate-limits; wait and retry
- **Storage errors**: `/sdcard` is unavailable - the tool falls back to `$HOME/AUTO_CREATE_CHAND`

## Legal

For use only on accounts and systems you are authorized to use. You are responsible for complying with Meta's terms of service and local law.
