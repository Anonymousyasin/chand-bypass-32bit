# chand bypass - 32-bit (Termux / armv7)

Standalone Facebook / Meta account creator for 32-bit Termux devices. Stdlib-only Python tool with a full terminal menu, mail.tm inboxes, cookie export, xlsx workbook, 2FA secrets and avatar generation.

Built for armv7l / armv8l / i686 (low-RAM phones), where Chromium's renderer traps on Meta's JavaScript. On those devices chand drives **Firefox + geckodriver** automatically; Chromium stays available as an engine option.

## Requirements

- Android phone with [Termux](https://github.com/termux/termux-app) (F-Droid build)
- Python 3.10+
- Firefox + geckodriver (32-bit engine)
- Chromium + chromedriver (optional, 64-bit / desktop engine)
- Internet connection, and a mail.tm inbox (created automatically)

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
| `profile_picture` | `false` | generate a profile-picture PNG per account |
| `pfp_dir` | `profiles/pfp` | avatar output folder |
| `twofa_enroll` | `false` | generate a 2FA secret per account |
| `twofa_store` | `state/2fa.json` | 2FA secret store |

### Menu

- `1` quick create - temp inbox, pick how many accounts
- `2` manual account - your own email, paste the code yourself
- `3` accounts - view records and cookies
- `4` settings - mail, OTP, browser, engine, xlsx, 2FA, avatars
- `5` test inbox - create one mailbox and watch it
- `6` tools - xlsx export/merge, 2FA, avatars

### CLI

```bash
python chand_bypass.py -n 3 --confirm-mode landed
python chand_bypass.py -n 1 --engine firefox --xlsx --2fa --avatar
python chand_bypass.py --help
```

Useful flags: `-n/--count`, `--password`, `--mail`, `--show`, `--otp-timeout`, `--confirm-mode landed|email`, `--engine auto|chrome|firefox`, `--xlsx/--no-xlsx`, `--xlsx-path`, `--2fa`, `--avatar`.

## Output

Everything lands in `/sdcard/AUTO_CREATE_CHAND`:

- `ACCOUNTS.txt` - one line per account (email, mail pass, fb pass, name, uid, timestamp, status)
- `<email>.cookies.json` / `<email>.cookie.txt` - full cookie export
- `exports/accounts.xlsx` - workbook with `uid | pass | 2fa secret | code | cookies`
- `profiles/pfp/<email>.png` - generated avatars
- `state/2fa.json` - 2FA secrets
- `chand_config.json` - saved settings

Statuses: `confirmed`, `created` (session landed), `unconfirmed`, `failed`.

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
