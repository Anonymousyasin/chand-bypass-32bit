# chand - standalone Facebook and Instagram account creator

[![Android APK](https://github.com/Anonymousyasin/chand-bypass-32bit/actions/workflows/android.yml/badge.svg)](https://github.com/Anonymousyasin/chand-bypass-32bit/actions/workflows/android.yml)

A Facebook and Instagram account creator for 32-bit Android phones. Python, Firefox and the bridge are packed into one APK: no Termux, no `pkg install`, no shell, no external browser. One GeckoView session runs a tight sequential loop: the next inbox is fetched while the current account finishes, cookies are wiped between accounts, and each row is saved the moment it lands. Pick Facebook or Instagram on the create screen. The original Termux workflow is still in the same repository and still works.

Both makers use the same `chand_bypass.py` and disposable inboxes. Each platform writes its own workbook:

```
/sdcard/AUTO_CREATE_CHAND/exports/facebook_accounts.xlsx
/sdcard/AUTO_CREATE_CHAND/exports/instagram_accounts.xlsx
uid | pass | 2fa | cookies
```

Both workbooks have those four columns only; old wider files are trimmed and migrated when the next row is appended. If an old `accounts.xlsx` exists, it is imported into `facebook_accounts.xlsx` once. The on-screen card (account, profile URL, password, 2FA key, current 2FA code, cookie) is display-only.

## Standalone APK (recommended)

Download the latest APK from [Releases](https://github.com/Anonymousyasin/chand-bypass-32bit/releases/latest), or build it yourself with GitHub Actions.

What is inside:

- **Chaquopy 17.2** - CPython 3.11 for `arm64-v8a` and `armeabi-v7a`, with the standard library and CA certificates.
- **GeckoView 153** - Mozilla's Firefox engine embedded in the app. No geckodriver process, no localhost WebDriver server, no Termux.
- A bundled WebExtension (`nativeMessaging`) bridges Java and page JavaScript. The page opens a native port bound to its GeckoSession so cookies can be read and cleared for the exact jar the form is using. Images, fonts and media are blocked to speed up the form.
- Desktop user-agent and viewport mode with rotating real Firefox user agents, because Meta's React signup form only exists in that layout.

### Install and run

1. Download `chand-standalone-*.apk` and install it (allow install from unknown sources).
2. Open **chand standalone**.
3. Tap **Grant storage access** and allow **All files access**. This lets the app write the workbook under `/sdcard/AUTO_CREATE_CHAND/exports/`. If you skip this, the app still runs and writes to its private folder; the exact path is shown in the app.
4. Pick **Facebook** or **Instagram**, set the account count, the number of parallel **Instances** (1-6 lanes), and an optional shared password (blank = random password per account).
5. Tap **Create accounts**.

The first engine start takes a few seconds. Each lane gets its own GeckoView session, cookie jar, user agent and inbox; the requested account count is split across the lanes you selected. Every attempt gets a fresh inbox, the signup form is filled, and the account is written to the workbook the moment it lands. `2FA` is generated for every Facebook account and stored in column 3; Instagram rows leave that column blank because Instagram does not enroll an authenticator during signup. A failed attempt retries once in a clean session instead of losing the batch.

Releases are signed with a stable project key stored in GitHub Actions secrets (`ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`), and CI refuses to publish an APK whose certificate does not match that key. Builds before `v2.2.2` used a per-run debug key, so installing `v2.2.2` over one of those requires a single uninstall. Every later build updates in place.

### Standalone behaviour

| item | value |
|---|---|
| mail provider | `auto` pool: guerrillamail, mail.tm, inboxes.com |
| confirmation | Facebook accepts `c_user` off `/reg`; Instagram accepts `ds_user_id` and saves `sessionid` cookies |
| workbook | `exports/facebook_accounts.xlsx` and `exports/instagram_accounts.xlsx` |
| 2FA | TOTP secret generated per account and saved in column 3 |
| concurrency | 1-6 isolated GeckoView lanes, one account in flight per lane, count split across lanes |
| browser | embedded GeckoView, desktop UA rotation |
| crash recovery | content-process crashes recreate that lane's GeckoSession automatically |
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

A local release build without `-PstoreFile/-PstorePassword/-PkeyAlias/-PkeyPassword` is signed with the debug key and is only meant for testing. CI always passes the stable keystore and verifies the APK certificate before uploading it.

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
| `mail` | `auto` | inbox provider: `auto`, `mailtm`, `guerrilla`, `inboxes`, `imap` or a comma list |
| `confirm_mode` | `landed` | `landed` = accept the session as soon as it appears; `email` = wait for the OTP |
| `otp_timeout` | `240` | seconds to wait for the confirmation mail |
| `count` | `1` | default accounts per run |
| `show` | `false` | show the browser window |
| `headless` | `auto` | `auto`, `old` or `new` headless mode |
| `engine` | `auto` | `auto`, `chrome` or `firefox`; auto picks Firefox on 32-bit |
| `reuse_attempts` | `2` | attempts per account |
| `instances` | `1` | parallel lanes, 1-6; the APK sets this from the create screen |
| `xlsx` | `true` | append each account to its platform workbook |
| `xlsx_path_facebook` | `exports/facebook_accounts.xlsx` | Facebook workbook path relative to the output folder |
| `xlsx_path_instagram` | `exports/instagram_accounts.xlsx` | Instagram workbook path relative to the output folder |
| `twofa_enroll` | `false` | enroll the authenticator app per account and save the key only after Facebook confirms it |
| `captcha` | `auto` | `auto` = solve the checkpoint captcha when `captcha_key` is set |
| `captcha_provider` | `2captcha` | solver service: `2captcha`, `tigercaptcha`, `achicaptcha` or `local` (ddddocr) |
| `captcha_key` | empty | api key for the captcha solver; without it the tool tries local `ddddocr` |
| `captcha_base` | empty | override the solver base url |

Menu: `1` facebook maker, `2` instagram maker, `3` accounts, `4` settings (includes instances), `5` test inbox, `6` tools (xlsx view/merge, 2FA code, SMS).

CLI examples:

```bash
python chand_bypass.py -n 3 --confirm-mode landed
python chand_bypass.py -n 1 --engine firefox --xlsx --2fa
python chand_bypass.py -n 1 --2fa --captcha-key YOURKEY --captcha-provider 2captcha
python chand_bypass.py --2fa-retry
python chand_bypass.py -n 20 --instances 4
python chand_bypass.py --help
```

Flags: `-n/--count`, `--password`, `--mail`, `--show`, `--otp-timeout`, `--confirm-mode landed|email`, `--engine auto|chrome|firefox`, `--platform facebook|instagram`, `--xlsx/--no-xlsx`, `--xlsx-path` (workbook for the selected platform), `--2fa`, `--2fa-retry`, `--captcha-key`, `--captcha-provider`, `--instances 1-6`.

### 2FA and the checkpoint

Facebook gates security settings on fresh accounts behind a checkpoint with an image captcha. The tool detects that page, grabs the captcha image from the live session, sends it to the configured solver (`2captcha`, `tigercaptcha`, `achicaptcha` or local `ddddocr`), types the answer back into the same session, and then enables the authenticator app through the accounts-center GraphQL mutations (`generate TOTP key` then `enable TOTP` with a code computed against the server clock). The key is written to the workbook only when Facebook accepts the code and reports the app enabled. Accounts that never got a key can be retried later with `--2fa-retry` (for example after the checkpoint clears or after adding a `captcha_key`).

Local OCR uses [ddddocr](https://github.com/sml2h3/ddddocr) (`pip install ddddocr`, MIT, ONNX model) or the pure-python [capsnap](https://github.com/anbuinfosec/capsnap) fallback. It reads text captchas offline with no api key; the paid services are more reliable on Facebook's distorted images. On 32-bit Android, `onnxruntime` is not available, so capsnap or an api solver is the local option there.

### Standalone

The APK forces the fast path: `auto` mail pool, `landed`, workbooks on, 2FA on, desktop GeckoView. The lane count comes from the **Instances** field on the create screen. It reads `chand_config.json` from the output folder only for `otp_timeout` and `reuse_attempts`; it never writes a config file. The outputs are `facebook_accounts.xlsx` and `instagram_accounts.xlsx`.

## Output

- `exports/facebook_accounts.xlsx` - Facebook rows: `uid | pass | 2fa | cookies`.
- `exports/instagram_accounts.xlsx` - Instagram rows: `uid | pass | 2fa | cookies` (2FA stays blank; Instagram does not enroll an authenticator during signup).
- The cookie column is the full `name=value; ...` header, including HttpOnly cookies (`xs`/`c_user` for Facebook, `sessionid`/`ds_user_id` for Instagram).
- No accounts file, cookie files, avatars, 2FA store or screenshots are kept. In the embedded app, confirmation debug dumps and failure screenshots are disabled.

If a workbook path is broken (a file where a folder belongs, or a folder where the workbook belongs), the tool renames the stray entry aside and rebuilds the workbook. Duplicate uids are not appended twice. The standalone checker accepts either workbook: Facebook rows are checked against the uid, Instagram rows are checked with the saved session cookie, and dead or suspended rows are removed from the file.

## Captcha dataset

`tools/` has the pipeline for training your own facebook-captcha reader:

- `tools/harvest_captcha.py` - loops the checkpoint and saves each fresh captcha image (default `/storage/emulated/0/captcha/`). About 15-20 per minute on one lane: `python tools/harvest_captcha.py -n 5000`
- `tools/label_captcha.py` - labels the set with the configured solver key (`--manual` to type them yourself) into `captcha_labels.csv`
- `labeler/` - tiny Android app for labeling by hand on the phone: shows each image from `/storage/emulated/0/captcha/`, you type the text, it appends to `captcha_labels.csv` (save / skip / undo). Built by the `Labeler APK` workflow.
- `tools/train_captcha.py` - trains a small CNN + BiLSTM + CTC model on the labels and saves `captcha_model.keras`

The model is only as good as the labels, and facebook rotates the captcha style, so retrain from fresh harvests. On 32-bit Android inference needs `capsnap`-style pure python or an api solver; `ddddocr`/ONNX works on 64-bit hosts.

## Troubleshooting

- **All files access denied**: the app shows its private output path; grant access from Settings > Apps > chand standalone > Permissions, then reopen the app.
- **Engine did not come up**: force-stop and reopen the app. The log shows the extension bridge diagnostic (`tabs`/`ids`) at the start of each run.
- **No form rendered**: the page may be rate-limited or offline. Retry; the tool rebuilds the browser session automatically.
- **mail errors**: a provider can rate-limit or silently drop mail; `auto` rotates to the next provider on a failed attempt, or pin one with `--mail`.
- **Termux: `firefox` or `geckodriver` missing**: `pkg install firefox geckodriver`.
- **Termux: renderer crash / session died**: use the Firefox engine (`--engine firefox`).
- **Termux: storage errors**: `/sdcard` unavailable, so the tool fell back to `$HOME/AUTO_CREATE_CHAND`.

## Legal

For use only on accounts and systems you are authorized to use. You are responsible for complying with Meta's terms of service and local law.
