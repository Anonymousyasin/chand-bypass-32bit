# chand - standalone Facebook account creator

[![Android APK](https://github.com/Anonymousyasin/chand-bypass-32bit/actions/workflows/android.yml/badge.svg)](https://github.com/Anonymousyasin/chand-bypass-32bit/actions/workflows/android.yml)

A Facebook / Meta account creator for 32-bit Android phones. Python, Firefox and the driver are packed into one APK: no Termux, no `pkg install`, no shell, no external browser. The original Termux workflow is still in the same repository and still works.

Both modes use the same `chand_bypass.py`, mail.tm inboxes and one output artifact:

```
/sdcard/AUTO_CREATE_CHAND/exports/accounts.xlsx
uid | pass | 2fa key | full cookie
```

Nothing else is written to `AUTO_CREATE_CHAND`. The on-screen card (uid, profile URL, password, 2FA key, current 2FA code, cookie) is display-only.

## Standalone APK (recommended)

Download the latest APK from [Releases](https://github.com/Anonymousyasin/chand-bypass-32bit/releases/latest), or build it yourself with GitHub Actions.

What is inside:

- **Chaquopy 17.2** - CPython 3.11 for `arm64-v8a` and `armeabi-v7a`, with the standard library and CA certificates.
- **GeckoView 162** - Mozilla's Firefox engine embedded in the app. No geckodriver process, no localhost WebDriver server, no Termux.
- A bundled WebExtension (`nativeMessaging`) bridges Java and page JavaScript. It also blocks images, fonts and media to speed up the registration form.
- Desktop user-agent and viewport mode, because Meta's React form and its selectors only exist in the desktop layout.

### Install and run

1. Download `chand-standalone-*.apk` and install it (allow install from unknown sources).
2. Open **chand standalone**.
3. Tap **Grant storage access** and allow **All files access**. This lets the app write `/sdcard/AUTO_CREATE_CHAND/exports/accounts.xlsx`. If you skip this, the app still runs and writes to its private folder; the exact path is shown in the app.
4. Set the account count and an optional shared password (blank = random password per account).
5. Tap **Create accounts**.

The first engine start takes a few seconds. The APK creates one mail.tm inbox per attempt and saves each account immediately. `2FA key` is generated for every account and stored in the workbook; the current code is shown on the card.

The APK is signed with the CI debug key so it can be sideloaded. If Android refuses to update an older build, uninstall the previous version first.

### Standalone behaviour

| item | value |
|---|---|
| mail provider | mail.tm only |
| confirmation | `landed` (session accepted as soon as `c_user` appears off `/reg`) |
| workbook | `exports/accounts.xlsx`, four columns |
| 2FA | TOTP secret generated per account and saved in column 3 |
| browser | embedded GeckoView, desktop UA |
| crash recovery | content-process crashes recreate the GeckoSession automatically |
| output folder | `/sdcard/AUTO_CREATE_CHAND` when All files access is granted, otherwise the app's private `files/AUTO_CREATE_CHAND` |

### Build the APK

GitHub Actions builds every push that touches `chand_bypass.py`, `apk/` or the workflow:

- workflow: `.github/workflows/android.yml`
- Java 17, Python 3.11, Android SDK 36, Gradle 8.11.1
- output artifact: `chand-standalone-<version>.apk`
- tags `v*` publish a GitHub release with the APK attached

Local build (Linux/macOS, Android SDK 36, Python 3.11 on `PATH`):

```bash
gradle -p apk assembleRelease -PversionName=2.0.0 -PversionCode=1
```

The `stagePayload` Gradle task copies the repository-root `chand_bypass.py` into `apk/app/src/main/python` on every build, so the APK cannot ship a stale tool. The Java glue lives in `apk/app/src/main/java/com/chand/bypass32/` and the WebExtension in `apk/app/src/main/assets/ext/`.

## Termux (same tool, no embedded engine)

The original 32-bit workflow is unchanged and uses Firefox + geckodriver from Termux.

### One-line installation

```bash
curl -fsSL https://raw.githubusercontent.com/Anonymousyasin/chand-bypass-32bit/main/install.sh | bash
```

Then:

```bash
cd $HOME && python chand_bypass.py
```

The installer needs Termux from F-Droid (the Play Store build is dead), Python and the 32-bit Firefox engine. If you prefer to do it by hand, use the manual steps below.

### Manual setup

```bash
pkg update && pkg upgrade -y
pkg install -y python firefox geckodriver
curl -fsSL https://raw.githubusercontent.com/Anonymousyasin/chand-bypass-32bit/main/chand_bypass.py -o $HOME/chand_bypass.py
cd $HOME && python chand_bypass.py
```

Optional Chromium engine (64-bit devices only; Chromium traps on Meta's JS on many 32-bit phones):

```bash
pkg install -y chromium chromedriver
```

Storage folders are created automatically under `/sdcard/AUTO_CREATE_CHAND`, falling back to `$HOME/AUTO_CREATE_CHAND` when shared storage is unavailable.

## Configuration

### Termux / CLI

Settings live in `chand_config.json` in the output folder and can be edited from the menu (`4`) or the command line.

| key | default | meaning |
|---|---|---|
| `mail` | `mailtm` | inbox provider (`mailtm` for auto create) |
| `confirm_mode` | `landed` | `landed` = accept the session as soon as it appears; `email` = wait for the OTP |
| `otp_timeout` | `240` | seconds to wait for the confirmation mail |
| `count` | `1` | default accounts per run |
| `show` | `false` | show the browser window |
| `headless` | `auto` | `auto`, `old` or `new` headless mode |
| `engine` | `auto` | `auto`, `chrome` or `firefox`; auto picks Firefox on 32-bit |
| `reuse_attempts` | `2` | attempts per account |
| `xlsx` | `true` | append each account to the workbook |
| `xlsx_path` | `exports/accounts.xlsx` | workbook path relative to the output folder |
| `twofa_enroll` | `false` | generate a TOTP secret per account |

Menu: `1` quick create, `2` manual account, `3` accounts, `4` settings, `5` test inbox, `6` tools (xlsx view/merge, 2FA code, SMS).

CLI examples:

```bash
python chand_bypass.py -n 3 --confirm-mode landed
python chand_bypass.py -n 1 --engine firefox --xlsx --2fa
python chand_bypass.py --help
```

Flags: `-n/--count`, `--password`, `--mail`, `--show`, `--otp-timeout`, `--confirm-mode landed|email`, `--engine auto|chrome|firefox`, `--xlsx/--no-xlsx`, `--xlsx-path`, `--2fa`.

### Standalone

The APK forces the fast path: `mailtm`, `landed`, workbook on, 2FA on, desktop GeckoView. It reads `chand_config.json` from the output folder only for `otp_timeout` and `reuse_attempts`; it never writes a config file. The only output is `exports/accounts.xlsx`.

## Output

- `exports/accounts.xlsx` - the only stored account artifact. Header plus one row per account: `uid | pass | 2fa key | cookie`.
- The cookie column is the full `name=value; ...` header, including HttpOnly `xs` and `c_user`.
- No accounts file, cookie files, avatars, 2FA store or screenshots are kept. In the embedded app, confirmation debug dumps and failure screenshots are disabled.

If the workbook path is broken (a file where a folder belongs, or a folder where the workbook belongs), the tool renames the stray entry aside and rebuilds the workbook. Duplicate uids are not appended twice.

## Troubleshooting

- **All files access denied**: the app shows its private output path; grant access from Settings > Apps > chand standalone > Permissions, then reopen the app.
- **Engine did not come up**: force-stop and reopen the app. The log shows the extension bridge diagnostic (`tabs`/`ids`) at the start of each run.
- **No form rendered**: the page may be rate-limited or offline. Retry; the tool rebuilds the browser session automatically.
- **mail.tm errors**: the provider rate-limits; wait and retry.
- **Termux: `firefox` or `geckodriver` missing**: `pkg install firefox geckodriver`.
- **Termux: renderer crash / session died**: use the Firefox engine (`--engine firefox`).
- **Termux: storage errors**: `/sdcard` unavailable, so the tool fell back to `$HOME/AUTO_CREATE_CHAND`.

## Legal

For use only on accounts and systems you are authorized to use. You are responsible for complying with Meta's terms of service and local law.
