# chand_bypass.py - standalone facebook/meta registration for 32-bit termux
# stdlib only. chrome-over-http, new meta react form, email otp, records.
import argparse
import base64
import email
import hashlib
import hmac
import imaplib
import json
import os
import platform
import random
import re
import shutil
import signal
import socket
import string
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
import zlib
from email import utils as email_utils
from email.header import decode_header
from xml.sax.saxutils import escape, unescape

# ------------------------------------------------------------------ embedded android engine
ANDROID_EMBEDDED = False
_ANDROID = None
try:
    import chand_android as _ANDROID
    ANDROID_EMBEDDED = True
except Exception:
    _ANDROID = None

# ------------------------------------------------------------------ paths
HOME = os.environ.get("HOME", os.path.expanduser("~"))
FOLDER_PATH = os.environ.get("CHAND_HOME") or "/sdcard/AUTO_CREATE_CHAND"
if not os.path.isdir("/sdcard") and not os.environ.get("CHAND_HOME"):
    FOLDER_PATH = os.path.join(HOME, "AUTO_CREATE_CHAND")
try:
    os.makedirs(FOLDER_PATH, exist_ok=True)
    _probe = os.path.join(FOLDER_PATH, ".write_test")
    with open(_probe, "w") as _fh:
        _fh.write("ok")
    os.remove(_probe)
except OSError:
    FOLDER_PATH = os.path.join(HOME, "AUTO_CREATE_CHAND")
    os.makedirs(FOLDER_PATH, exist_ok=True)

CHROME_HOME = os.path.join(HOME, ".chand_profile")
PROFILE_DIR = os.path.join(CHROME_HOME, "profile")
CACHE_DIR = os.path.join(CHROME_HOME, "cache")
os.makedirs(PROFILE_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)
CD_LOG = os.path.join(FOLDER_PATH, "cd.log")
GD_LOG = os.path.join(FOLDER_PATH, "gd.log")


def _which(*names):
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return ""


CHROMEDRIVER_PATH = (
    os.environ.get("CHROMEDRIVER_PATH")
    or _which("chromedriver", "chromium-driver")
    or "/data/data/com.termux/files/usr/bin/chromedriver"
)
CHROME_BIN = (
    os.environ.get("CHROME_BIN")
    or _which("chromium-browser", "chromium", "chrome")
    or "/data/data/com.termux/files/usr/bin/chromium-browser"
)
FIREFOX_BIN = (
    os.environ.get("FIREFOX_BIN")
    or _which("firefox")
    or "/data/data/com.termux/files/usr/bin/firefox"
)
GECKODRIVER_PATH = (
    os.environ.get("GECKODRIVER_PATH")
    or _which("geckodriver")
    or "/data/data/com.termux/files/usr/bin/geckodriver"
)


def binary_version(path):
    if not path or not os.access(path, os.X_OK):
        return ""
    try:
        result = subprocess.run(
            [path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=12, text=True,
        )
        lines = (result.stdout or "").strip().splitlines()
        return lines[0].strip() if lines else ""
    except Exception:
        return ""


def version_major(text):
    match = re.search(r"(\d+)\.\d+", text or "")
    return int(match.group(1)) if match else 0


CHROME_VERSION = binary_version(CHROME_BIN)
DRIVER_VERSION = binary_version(CHROMEDRIVER_PATH)
FIREFOX_VERSION = binary_version(FIREFOX_BIN)
GECKO_VERSION = binary_version(GECKODRIVER_PATH)
CHROME_MAJOR = version_major(CHROME_VERSION)
DRIVER_MAJOR = version_major(DRIVER_VERSION)
FIREFOX_MAJOR = version_major(FIREFOX_VERSION)
LOW_SPEC = platform.machine().lower() in ("armv7l", "armv8l", "i686", "i386")

# ------------------------------------------------------------------ config
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REG_URL = "https://www.facebook.com/reg/"
HEADLESS = os.environ.get("CHAND_HEADLESS", "auto").strip().lower()
JS_HEAP = os.environ.get("CHAND_JS_HEAP", "192")
CODE_RE = re.compile(r"(?<!\d)(\d{5,6})(?!\d)")
CODE_RE_8 = re.compile(r"(?<!\d)(\d{8})(?!\d)")
CODE_RE_8_ONLY = re.compile(r"(?<![\d-])(\d{8})(?![\d-])")
FEEDBACK_RE = re.compile(r"(confirm|verification).{0,30}code|code.{0,30}(email|sent)", re.I)

# ------------------------------------------------------------------ menu ui
BANNER = r"""
   _____ _   _          _   _ _____
  / ____| | | |   /\   | \ | |  __ \
 | |    | |_| |  /  \  |  \| | |  | |
 | |    |  _  | / /\ \ | . ` | |  | |
 | |____| | | |/ ____ \| |\  | |__| |
  \_____|_| |_/_/    \_\_| \_|_____/
"""


class Palette:
    CLAY = "\033[38;5;130m"
    MOSS = "\033[38;5;65m"
    SAND = "\033[38;5;180m"
    BONE = "\033[38;5;230m"
    MUTED = "\033[38;5;138m"
    RULE = "\033[38;5;137m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"


_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def paint(text, *styles):
    if not _COLOR or not styles:
        return str(text)
    return "".join(styles) + str(text) + Palette.RESET


def rule(width=58):
    return paint("-" * width, Palette.RULE)


def section(title, hint=""):
    line = f"  {paint(title, Palette.BOLD, Palette.BONE)}"
    if hint:
        line += f"  {paint(hint, Palette.DIM, Palette.MUTED)}"
    return line


def field(key, value, width=13):
    return f"  {paint(f'{key:<{width}}', Palette.MUTED)} {paint(value, Palette.BONE)}"


def ask(prompt, default=""):
    arrow = paint(">", Palette.CLAY)
    text = paint(prompt, Palette.SAND)
    try:
        value = input(f"  {arrow} {text}").strip()
    except EOFError:
        return default
    return value or default


def ask_int(prompt, default=1, low=1, high=100):
    value = ask(prompt, str(default))
    try:
        number = int(value)
    except ValueError:
        return default
    return max(low, min(high, number))


def press_enter():
    ask(paint("enter to continue", Palette.DIM))


CONFIG_PATH = os.path.join(FOLDER_PATH, "chand_config.json")
DEFAULT_CONFIG = {
    "mail": "auto",
    "confirm_mode": "landed",
    "otp_timeout": 240,
    "count": 1,
    "show": False,
    "headless": "auto",
    "engine": "auto",
    "reuse_attempts": 2,
    "instances": 1,
    "xlsx": True,
    "xlsx_path": "exports/accounts.xlsx",
    "xlsx_path_facebook": "exports/facebook_accounts.xlsx",
    "xlsx_path_instagram": "exports/instagram_accounts.xlsx",
    "profile_picture": False,
    "pfp_dir": "profiles/pfp",
    "twofa_enroll": False,
    "twofa_store": "state/2fa.json",
    "captcha": "auto",
    "captcha_provider": "2captcha",
    "captcha_key": "",
    "captcha_base": "",
}


def asset_path(value):
    value = str(value or "")
    if os.path.isabs(value):
        return value
    return os.path.join(FOLDER_PATH, value)


def xlsx_key(platform="facebook"):
    return "xlsx_path_instagram" if str(platform).lower() == "instagram" else "xlsx_path_facebook"


def platform_xlsx_path(cfg=None, platform="facebook"):
    cfg = cfg or {}
    key = xlsx_key(platform)
    return (str(cfg.get(key) or cfg.get("xlsx_path") or DEFAULT_CONFIG[key]))


def ensure_workbooks(cfg=None):
    """Import the old single workbook into the Facebook workbook once."""
    cfg = cfg or load_config()
    legacy = asset_path(cfg.get("xlsx_path") or DEFAULT_CONFIG["xlsx_path"])
    target = asset_path(platform_xlsx_path(cfg, "facebook"))
    if os.path.abspath(target) == os.path.abspath(legacy):
        return
    if os.path.exists(target) or not os.path.exists(legacy):
        return
    try:
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        shutil.copyfile(legacy, target)
        log(f"[*] imported legacy workbook -> {target}")
    except OSError:
        pass


def load_config():
    data = {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            merged = dict(DEFAULT_CONFIG)
            merged.update(data)
            if "xlsx_path" in data and "xlsx_path_facebook" not in data:
                merged["xlsx_path_facebook"] = data["xlsx_path"]
            mail_kind = str(merged.get("mail") or "auto").strip().lower()
            mail_names = {"auto", "imap", "mailtm", "guerrilla", "inboxes"}
            if not all(part.strip() in mail_names for part in mail_kind.split(",")):
                merged["mail"] = "auto"
            if merged.get("confirm_mode") not in ("landed", "email"):
                merged["confirm_mode"] = "landed"
            if merged.get("engine") not in ("auto", "chrome", "firefox"):
                merged["engine"] = "auto"
            return merged
    except (OSError, json.JSONDecodeError):
        pass
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as handle:
            json.dump(cfg, handle, indent=2)
            handle.write("\n")
    except OSError as exc:
        log(f"[!] could not save config: {exc}")


def apply_runtime(cfg):
    global HEADLESS
    HEADLESS = "0" if cfg.get("show") else str(cfg.get("headless") or "auto")


def headless_flag():
    mode = str(HEADLESS or "auto").lower()
    if mode in ("0", "off", "false", "no"):
        return ""
    if mode in ("1", "true", "yes", "auto", ""):
        mode = "old" if CHROME_MAJOR and CHROME_MAJOR < 132 else "new"
    return "--headless" if mode == "old" else "--headless=new"


def chrome_ready():
    return bool(CHROME_BIN and CHROMEDRIVER_PATH
                and os.access(CHROME_BIN, os.X_OK)
                and os.access(CHROMEDRIVER_PATH, os.X_OK))


def firefox_ready():
    return bool(FIREFOX_BIN and GECKODRIVER_PATH
                and os.access(FIREFOX_BIN, os.X_OK)
                and os.access(GECKODRIVER_PATH, os.X_OK))


def choose_engine(cfg=None):
    if ANDROID_EMBEDDED:
        return "firefox"
    wanted = str((cfg or {}).get("engine") or "auto").lower()
    if wanted == "firefox":
        return "firefox" if firefox_ready() else "chrome"
    if wanted == "chrome":
        return "chrome" if chrome_ready() else ("firefox" if firefox_ready() else "chrome")
    # auto: firefox on 32-bit (chromium renderer traps on facebook JS there)
    if LOW_SPEC and firefox_ready():
        return "firefox"
    if chrome_ready():
        return "chrome"
    if firefox_ready():
        return "firefox"
    return "chrome"


def firefox_headless_flag():
    mode = str(HEADLESS or "auto").lower()
    if mode in ("0", "off", "false", "no"):
        return ""
    return "-headless"


def session_dead(exc):
    text = str(exc).lower()
    return (
        "invalid session id" in text
        or "no such session" in text
        or "session deleted" in text
        or "chrome not reachable" in text
        or "disconnected" in text
        or "marionette" in text
        or "browser has closed" in text
        or "connection refused" in text
    )


# ------------------------------------------------------------------ xlsx
# Exactly four columns, always.
XLSX_HEADER = ("uid", "pass", "2fa", "cookies")
XLSX_ALIASES = {
    "uid": "uid", "id": "uid", "user id": "uid", "userid": "uid",
    "pass": "pass", "password": "pass",
    "2fa": "2fa", "2fa key": "2fa", "totp": "2fa", "secret": "2fa",
    "cookies": "cookies", "cookie": "cookies", "cookie header": "cookies",
}
XLSX_SHEET = "xl/worksheets/sheet1.xml"
_XLSX_LOCK = threading.RLock()


def _xcell(ref, value):
    return (
        f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">'
        f"{escape(str(value))}</t></is></c>"
    )


def _xrow(index, values):
    cells = "".join(
        _xcell(f"{chr(65 + position)}{index}", value)
        for position, value in enumerate(values)
    )
    return f'<row r="{index}">{cells}</row>'


def _xsheet(rows):
    body = "".join(_xrow(index + 1, row) for index, row in enumerate(rows))
    header = [str(value).strip().lower() for value in rows[0]] if rows else []
    widths = [20, 22, 34, 120]
    if header[:2] == ["uid", "cookies"]:
        widths = [20, 120]
    cols = "".join(
        f'<col min="{index + 1}" max="{index + 1}" width="{width}" customWidth="1"/>'
        for index, width in enumerate(widths[:max(len(header), 1)])
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<cols>{cols}</cols>'
        f"<sheetData>{body}</sheetData></worksheet>"
    )


def xlsx_write(path, rows):
    target = os.path.abspath(path)
    parent = os.path.dirname(target) or "."
    if os.path.isfile(parent):
        os.rename(parent, parent + f".file_{int(time.time())}")
    os.makedirs(parent, exist_ok=True)
    if os.path.isdir(target):
        os.rename(target, target + f".old_{int(time.time())}")
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="accounts" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        XLSX_SHEET: _xsheet(rows),
    }
    temporary = target + ".tmp"
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    os.replace(temporary, target)


def xlsx_read(path):
    if not os.path.exists(path):
        return []
    try:
        with zipfile.ZipFile(path) as archive:
            raw = archive.read(XLSX_SHEET).decode("utf-8", "ignore")
    except Exception:
        return []
    rows = []
    for match in re.finditer(r"<row\b[^>]*>(.*?)</row>", raw, re.S):
        values = []
        for cell in re.finditer(r"<c\b[^>]*>(.*?)</c>", match.group(1), re.S):
            text = re.search(r"<t\b[^>]*>(.*?)</t>", cell.group(1), re.S)
            values.append(unescape(text.group(1)) if text else "")
        if values:
            rows.append(values)
    return rows


def xlsx_strict(rows, header=XLSX_HEADER):
    """Keep only the canonical columns, whatever the old file looked like."""
    header = tuple(header)
    clean = [list(header)]
    for row in (rows or [])[1:]:
        values = [str(row[index]) if index < len(row) else "" for index in range(len(header))]
        if any(value.strip() for value in values):
            clean.append(values)
    return clean


def xlsx_reseat(rows, header):
    """Rename-match a workbook against a new header, so layout changes never shift data."""
    header = tuple(header)
    if not rows:
        return [list(header)]
    old = [XLSX_ALIASES.get(str(value).strip().lower(), str(value).strip().lower())
           for value in rows[0]]
    if old == list(header):
        return xlsx_strict(rows, header)
    clean = [list(header)]
    for row in rows[1:]:
        record = {old[index]: (str(row[index]) if index < len(row) else "")
                  for index in range(min(len(old), len(row)))}
        values = [record.get(column, "") for column in header]
        if any(value.strip() for value in values):
            clean.append(values)
    return clean


def xlsx_append(path, account, password, cookie_header, twofa_secret="",
                header=XLSX_HEADER):
    account = str(account or "").strip()
    if not account:
        return False
    header = tuple(header)
    with _XLSX_LOCK:
        rows = xlsx_read(path)
        if rows:
            rows = xlsx_reseat(rows, header)
        else:
            rows = [list(header)]
        if any(row and str(row[0]).strip() == account for row in rows[1:]):
            return False
        values = [account, str(password or ""), str(twofa_secret or ""),
                  str(cookie_header or "")]
        rows.append(values)
        xlsx_write(path, rows)
        return True


def xlsx_count(path):
    return max(0, len(xlsx_read(path)) - 1)


def xlsx_merge(target, sources, dedupe=True):
    merged = []
    seen = set()
    used = []
    out_header = None
    aliases = {
        "uid": ("uid", "id", "user id", "userid"),
        "username": ("username", "user", "login"),
        "pass": ("pass", "password"),
        "password": ("password", "pass"),
        "2fa": ("2fa", "2fa key", "totp", "secret"),
        "cookies": ("cookies", "cookie", "cookie header"),
    }
    for source in sources:
        rows = xlsx_read(source)
        if not rows:
            continue
        used.append(source)
        header = [str(value).strip().lower() for value in rows[0]]
        if out_header is None:
            out_header = XLSX_HEADER
        keys = []
        for canonical in out_header:
            found = next((header.index(alias) for alias in aliases.get(canonical, (canonical,))
                          if alias in header), -1)
            keys.append(found)
        for row in rows[1:]:
            record = {canonical: (str(row[index]) if 0 <= index < len(row) else "")
                      for canonical, index in zip(out_header, keys)}
            key = (record.get("uid") or "").strip()
            if not key:
                continue
            if dedupe and key in seen:
                continue
            seen.add(key)
            merged.append([record[column] for column in out_header])
    out_header = out_header or XLSX_HEADER
    xlsx_write(target, [list(out_header)] + merged)
    return {"target": target, "sources": used, "rows": len(merged)}


# ------------------------------------------------------------------ totp
B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def normalize_secret(secret):
    raw = "".join(ch for ch in (secret or "").upper() if ch in B32 or ch == "=")
    raw = raw.rstrip("=")
    return raw + "=" * ((-len(raw)) % 8)


def decode_secret(secret):
    return base64.b32decode(normalize_secret(secret), casefold=True)


def is_secret(value):
    try:
        decode_secret(value)
        return len(normalize_secret(value).rstrip("=")) >= 16
    except Exception:
        return False


def generate_secret(length=20):
    raw = base64.b32encode(os.urandom(max(10, int(length)))).decode("ascii")
    return raw.rstrip("=")


def hotp(secret, counter, digits=6, algorithm="SHA1"):
    key = decode_secret(secret)
    digest = hmac.new(key, struct.pack(">Q", int(counter)), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** int(digits))).zfill(int(digits))


def totp(secret, moment=None, period=30, digits=6):
    moment = time.time() if moment is None else moment
    return hotp(secret, int(moment // int(period)), digits)


def totp_info(secret, period=30, digits=6):
    moment = time.time()
    left = int(period) - (moment % int(period))
    return {
        "code": totp(secret, moment, period, digits),
        "period": int(period),
        "remaining": left,
        "progress": round(1 - left / float(period), 4),
    }


class SecretStore:
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def save(self, data):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, self.path)

    def put(self, key, record):
        key = str(key or "").strip()
        if not key:
            return None
        data = self.load()
        data[key] = dict(record)
        self.save(data)
        return data[key]

    def find(self, uid="", email=""):
        uid = str(uid or "").strip()
        email = (email or "").strip().lower()
        data = self.load()
        for key in (uid, email):
            if key and key in data:
                return data[key]
        for record in data.values():
            if not isinstance(record, dict):
                continue
            if uid and str(record.get("uid") or "") == uid:
                return record
            if email and str(record.get("account") or "").lower() == email:
                return record
        return None

    def count(self):
        return len(self.load())


# ------------------------------------------------------------------ avatar
AVATAR_PALETTES = [
    ((242, 235, 221), (163, 74, 42)),
    ((235, 227, 210), (78, 91, 63)),
    ((247, 232, 219), (176, 106, 74)),
    ((232, 229, 213), (101, 118, 86)),
    ((243, 222, 208), (140, 62, 51)),
    ((225, 232, 226), (58, 96, 82)),
    ((246, 238, 223), (183, 130, 66)),
    ((228, 220, 214), (94, 74, 62)),
]


def _png(path, width, height, rows):
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(kind, payload):
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def make_avatar(path, seed, size=256):
    digest = hashlib.sha256(str(seed).encode()).digest()
    background, accent = AVATAR_PALETTES[digest[0] % len(AVATAR_PALETTES)]
    second = AVATAR_PALETTES[digest[1] % len(AVATAR_PALETTES)][1]
    cx1 = size * (0.25 + digest[5] / 255 * 0.5)
    cy1 = size * (0.22 + digest[6] / 255 * 0.3)
    cx2 = size * (0.3 + digest[7] / 255 * 0.4)
    cy2 = size * (0.55 + digest[8] / 255 * 0.3)
    r1 = size * (0.20 + digest[2] / 255 * 0.18)
    r2 = size * (0.12 + digest[3] / 255 * 0.16)
    rows = []
    for y in range(size):
        row = bytearray()
        tint = y / max(1, size - 1)
        base = tuple(int(background[i] * (1 - tint * 0.25) + accent[i] * tint * 0.18) for i in range(3))
        for x in range(size):
            red, green, blue = base
            d1 = ((x - cx1) ** 2 + (y - cy1) ** 2) ** 0.5
            d2 = ((x - cx2) ** 2 + (y - cy2) ** 2) ** 0.5
            if d1 < r1:
                alpha = 0.55 * (1 - d1 / r1)
                red, green, blue = (
                    int(red + (accent[0] - red) * alpha),
                    int(green + (accent[1] - green) * alpha),
                    int(blue + (accent[2] - blue) * alpha),
                )
            if d2 < r2:
                alpha = 0.45 * (1 - d2 / r2)
                red, green, blue = (
                    int(red + (second[0] - red) * alpha),
                    int(green + (second[1] - green) * alpha),
                    int(blue + (second[2] - blue) * alpha),
                )
            row.extend((max(0, min(255, red)), max(0, min(255, green)), max(0, min(255, blue))))
        rows.append(bytes(row))
    return _png(path, size, size, rows)


def ensure_avatar(directory, identity, size=256):
    stem = re.sub(r"[^a-z0-9]+", "_", (identity or "").lower())[:60] or "account"
    path = os.path.join(directory, stem + ".png")
    if not os.path.exists(path):
        make_avatar(path, identity or stem, size)
    return path

FIRST_M = ["marcus", "diego", "tomas", "andre", "rafael", "mateo", "elias", "jonas",
           "luca", "nikolai", "omar", "santiago", "victor", "wesley", "xavier", "adrian",
           "bruno", "cesar", "darius", "emil", "felix", "gabriel", "hugo", "ivan",
           "julian", "karim", "leon", "milan", "noah", "oscar", "pablo", "quentin"]
FIRST_F = ["maya", "sofia", "elena", "aurelia", "camila", "isabela", "nadia", "lucia",
           "amara", "priya", "chiara", "marisol", "talia", "noemi", "esme", "daniela",
           "renata", "bianca", "adriana", "greta", "ines", "leila", "yasmin", "naomi",
           "vivian", "monica", "carmen", "dalia", "freya", "hazel", "iris", "june"]
LAST = ["navaro", "delgado", "moretti", "hayes", "okafor", "silva", "kowalski", "reyes",
        "haddad", "vance", "mendoza", "castellanos", "lindqvist", "abara", "petrov",
        "mcclain", "ferrante", "santoro", "blackwood", "voss", "kimura", "alcazar",
        "duarte", "serrano", "calloway", "ishikawa", "marchetti", "valdez", "rourke",
        "salazar", "tanaka", "vecchio"]

# ------------------------------------------------------------------ util
_LOG_STATE = threading.local()


def set_log_prefix(prefix):
    _LOG_STATE.prefix = str(prefix or "")


def log(message):
    prefix = getattr(_LOG_STATE, "prefix", "")
    print((prefix + str(message)) if prefix else message, flush=True)


def random_password(length=14):
    core = string.ascii_letters + string.digits
    body = "".join(random.choice(core) for _ in range(length - 3))
    tail = random.choice(string.ascii_uppercase) + random.choice(string.digits) + random.choice("!@#$%")
    chars = list(body + tail)
    random.shuffle(chars)
    return "".join(chars)


def pick_identity():
    sex = random.choice(["1", "2"])
    first = random.choice(FIRST_F if sex == "1" else FIRST_M)
    last = random.choice(LAST)
    return first.capitalize(), last.capitalize(), sex, {
        "month": random.randint(1, 12),
        "day": random.randint(1, 28),
        "year": random.randint(1988, 2004),
    }


def http_json(method, url, body=None, headers=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": DESKTOP_UA,
    }
    hdrs.update(headers or {})
    request = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "ignore")
            try:
                return response.status, json.loads(raw)
            except json.JSONDecodeError:
                return response.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw
    except (urllib.error.URLError, socket.timeout, OSError) as exc:
        return 0, {"error": str(exc)}


def _flatten(value):
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return (
            value.get("hydra:member")
            or value.get("items")
            or value.get("msgs")
            or value.get("messages")
            or value.get("emails")
            or value.get("list")
            or []
        )
    return []


def _html_text(raw):
    raw = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw or "", flags=re.S | re.I)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", raw)


def _code_from(text, sender="facebook"):
    text = _html_text(text or "")
    if sender and sender not in text.lower():
        return ""
    near = re.search(r"(?:code|pin|passcode)[^\d]{0,60}(\d{5,6})(?!\d)", text, re.I)
    match = near or CODE_RE.search(text) or CODE_RE_8.search(text)
    return match.group(1) if match else ""


def _decode_header(value):
    chunks = []
    for chunk, enc in decode_header(value or ""):
        chunks.append(chunk.decode(enc or "utf-8", "ignore") if isinstance(chunk, bytes) else chunk)
    return "".join(chunks)


def _imap_body(message):
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.get_content_type() == "text/plain":
            return (part.get_payload(decode=True) or b"").decode(
                part.get_content_charset() or "utf-8", "ignore")
    for part in parts:
        if part.get_content_type() == "text/html":
            raw = (part.get_payload(decode=True) or b"").decode(
                part.get_content_charset() or "utf-8", "ignore")
            return _html_text(raw)
    return ""

# ------------------------------------------------------------------ mail.tm
MAILTM_API = "https://api.mail.tm"
_seen_codes = set()


class MailTM:
    name = "mailtm"

    def __init__(self):
        self.email = ""
        self.password = ""
        self.token = ""

    def create(self):
        log("[*] creating mail.tm inbox ...")
        status, data = http_json("GET", f"{MAILTM_API}/domains")
        domains = [d for d in _flatten(data) if d.get("isActive", True) and not d.get("isPrivate")]
        if status != 200 or not domains:
            return False
        for domain in domains[:3]:
            login = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(12))
            self.email = f"{login}@{domain['domain']}"
            self.password = random_password(16)
            status, _ = http_json(
                "POST", f"{MAILTM_API}/accounts",
                {"address": self.email, "password": self.password},
            )
            if status in (200, 201):
                break
        else:
            return False
        status, data = http_json(
            "POST", f"{MAILTM_API}/token",
            {"address": self.email, "password": self.password},
        )
        if status != 200 or not isinstance(data, dict) or not data.get("token"):
            return False
        self.token = data["token"]
        return True

    def messages(self):
        status, data = http_json(
            "GET", f"{MAILTM_API}/messages",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        return _flatten(data) if status == 200 else []

    def full(self, mid):
        status, data = http_json(
            "GET", f"{MAILTM_API}/messages/{mid}",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        return data if status == 200 and isinstance(data, dict) else {}

    def poll(self, timeout):
        deadline = time.time() + timeout
        seen = set()
        while time.time() < deadline:
            for msg in self.messages():
                mid = msg.get("id")
                if not mid or mid in seen:
                    continue
                seen.add(mid)
                full = self.full(mid)
                blob = json.dumps(full).lower()
                if not any(name in blob for name in ("facebook", "meta", "instagram")):
                    continue
                subject = str(full.get("subject") or "")
                text = str(full.get("text") or "") or _html_text(full.get("html") or "")
                code = _code_from(subject + "\n" + text, sender="") or _code_from(blob, sender="")
                if code and code not in _seen_codes:
                    _seen_codes.add(code)
                    log(f"[*] mail {subject[:70]!r}")
                    return code
            time.sleep(0.5)
        return ""

# ------------------------------------------------------------------ inboxes.com
class Inboxes:
    name = "inboxes"
    base = "https://inboxes.com/api/v2"

    def __init__(self):
        self.email = ""
        self.password = "(none)"
        self.uid = ""

    def create(self):
        log("[*] creating inboxes.com inbox ...")
        status, data = http_json(
            "POST", f"{self.base}/inbox", {},
            headers={"Accept": "application/json, text/plain, */*"}, timeout=25)
        if status != 200 or not isinstance(data, dict):
            return False
        self.email = data.get("inbox") or data.get("email") or ""
        return bool(self.email)

    def _messages(self):
        from urllib.parse import quote
        status, data = http_json(
            "GET", f"{self.base}/inbox/{quote(self.email, safe='@')}",
            headers={"Accept": "application/json, text/plain, */*"}, timeout=25)
        return _flatten(data) if status == 200 else []

    def poll(self, timeout):
        from urllib.parse import quote
        deadline = time.time() + timeout
        seen = set()
        while time.time() < deadline:
            for msg in self._messages():
                mid = str(msg.get("id") or msg.get("uid") or msg.get("_id") or "")
                if not mid or mid in seen:
                    continue
                seen.add(mid)
                full = {}
                blob = json.dumps(msg).lower()
                if not msg.get("content") and not msg.get("body") and not msg.get("text"):
                    status, full = http_json(
                        "GET", f"{self.base}/message/{quote(mid, safe='')}",
                        headers={"Accept": "application/json, text/plain, */*"}, timeout=25)
                    full = full if isinstance(full, dict) else {}
                    blob += " " + json.dumps(full).lower()
                if "facebook" not in blob and "meta" not in blob:
                    continue
                subject = str(msg.get("subject") or full.get("subject") or "")
                body = str(msg.get("content") or msg.get("body") or msg.get("text")
                           or full.get("content") or full.get("body") or full.get("text") or "")
                text = _html_text(body) if "<" in body else body
                code = (_code_from(subject + "\n" + text, sender="")
                        or _code_from(subject, sender=""))
                if code and code not in _seen_codes:
                    _seen_codes.add(code)
                    return code
            time.sleep(0.5)
        return ""

# ------------------------------------------------------------------ guerrilla
class GuerrillaMail:
    name = "guerrilla"
    base = "https://api.guerrillamail.com/ajax.php"

    def __init__(self):
        self.email = ""
        self.password = ""
        self.sid = ""

    def create(self):
        log("[*] creating guerrillamail inbox ...")
        status, data = http_json(
            "GET", f"{self.base}?f=get_email_address&ip=127.0.0.1&agent=chand", timeout=20)
        if not isinstance(data, dict) or not data.get("email_addr") or not data.get("sid_token"):
            return False
        self.email = data["email_addr"]
        self.sid = data["sid_token"]
        self.password = "(none)"
        return True

    def poll(self, timeout):
        deadline = time.time() + timeout
        seen = set()
        while time.time() < deadline:
            status, data = http_json(
                "GET", f"{self.base}?f=check_email&seq=0&sid_token={self.sid}", timeout=20)
            for msg in _flatten(data) if isinstance(data, dict) else []:
                mid = str(msg.get("mail_id") or "")
                if not mid or mid in seen:
                    continue
                seen.add(mid)
                status, full = http_json(
                    "GET", f"{self.base}?f=fetch_email&email_id={mid}&sid_token={self.sid}", timeout=20)
                full = full if isinstance(full, dict) else {}
                blob = json.dumps(full).lower()
                if "facebook" not in blob and "meta" not in blob:
                    continue
                subject = str(full.get("mail_subject") or "")
                body = str(full.get("mail_body") or "")
                text = _html_text(body) if "<" in body else body
                code = (_code_from(subject + "\n" + text, sender="")
                        or _code_from(subject, sender=""))
                if code and code not in _seen_codes:
                    _seen_codes.add(code)
                    log(f"[*] mail {subject[:60]!r}")
                    return code
            time.sleep(2)
        return ""

# ------------------------------------------------------------------ imap
class IMAPMail:
    name = "imap"

    def __init__(self, user, password, host="imap.gmail.com"):
        self.email = user
        self.password = password
        self.host = host

    def create(self):
        if not (self.email and self.password):
            return False
        log(f"[*] using imap inbox {self.email}")
        return True

    def poll(self, timeout):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                box = imaplib.IMAP4_SSL(self.host, 993)
                box.login(self.email, self.password)
                box.select("INBOX")
                typ, data = box.search(None, "ALL")
                ids = data[0].split()[-20:] if typ == "OK" else []
                for mid in reversed(ids):
                    typ, hdr_data = box.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT TO)])")
                    if typ != "OK" or not hdr_data or not hdr_data[0]:
                        continue
                    hdr = email.message_from_bytes(hdr_data[0][1])
                    sender = (_decode_header(hdr.get("From", "")) + " " +
                              _decode_header(hdr.get("Subject", ""))).lower()
                    if not any(name in sender for name in ("facebook", "meta")):
                        continue
                    recipient = _decode_header(hdr.get("To", "")).lower()
                    if self.email.lower() not in recipient:
                        continue
                    typ, body_data = box.fetch(mid, "(BODY.PEEK[])")
                    if typ != "OK" or not body_data or not body_data[0]:
                        continue
                    body = email.message_from_bytes(body_data[0][1])
                    match = CODE_RE.search(_imap_body(body)) or CODE_RE_8.search(_imap_body(body))
                    if match:
                        code = match.group(1)
                        if code not in _seen_codes:
                            _seen_codes.add(code)
                            box.logout()
                            return code
                box.logout()
            except Exception:
                pass
            time.sleep(1)
        return ""

# ------------------------------------------------------------------ webdriver
class _WD:
    KEY = "element-6066-11e4-a52e-4f735466cecf"

    def __init__(self, base, engine="chrome"):
        self.base = base.rstrip("/")
        self.engine = engine
        self.session_id = None

    def _s(self, path):
        return f"/session/{self.session_id}{path}"

    def _req(self, method, path, body=None, timeout=90):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as exc:
            payload = exc.read().decode("utf-8", "ignore")
            error = RuntimeError(f"{method} {path} -> {exc.code}: {payload[:200]}")
            error.status = exc.code
            raise error
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return {"raw": payload}

    def alive(self):
        if not self.session_id:
            return False
        try:
            self._req("GET", self._s("/url"), timeout=5)
            return True
        except Exception:
            return False

    def new_session(self, profile=None, cache=None):
        profile = profile or PROFILE_DIR
        cache = cache or CACHE_DIR
        if self.engine == "firefox":
            args = ["-no-remote"]
            flag = firefox_headless_flag()
            if flag:
                args.extend([flag, "--width=1100", "--height=900"])
            capabilities = {
                "capabilities": {
                    "alwaysMatch": {
                        "browserName": "firefox",
                        "pageLoadStrategy": "eager",
                        "moz:firefoxOptions": {
                            "binary": FIREFOX_BIN,
                            "args": args,
                            "prefs": {
                                "permissions.default.image": 2,
                                "dom.ipc.processCount": 1 if LOW_SPEC else 4,
                                "browser.startup.page": 0,
                                "browser.startup.homepage": "about:blank",
                                "browser.shell.checkDefaultBrowser": False,
                                "browser.sessionstore.resume_from_crash": False,
                                "toolkit.telemetry.enabled": False,
                                "toolkit.telemetry.reportingpolicy.firstRun": False,
                                "datareporting.policy.dataSubmissionEnabled": False,
                                "media.peerconnection.enabled": False,
                                "dom.webnotifications.enabled": False,
                                "geo.enabled": False,
                                "network.prefetch-next": False,
                                "network.dns.disablePrefetch": True,
                                "network.dns.disableIPv6": True,
                                "intl.accept_languages": "en-US, en",
                            },
                        },
                    }
                }
            }
            response = self._req("POST", "/session", capabilities, timeout=120)
        else:
            args = [
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                f"--js-flags=--max-old-space-size={128 if LOW_SPEC else JS_HEAP} --max-semi-space-size=4",
                "--renderer-process-limit=1",
                "--disable-features=NetworkServiceInProcess2,TranslateUI,VizDisplayCompositor",
                "--disable-blink-features=AutomationControlled",
                f"--user-data-dir={profile}",
                f"--disk-cache-dir={cache}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",
                "--blink-settings=imagesEnabled=false",
                "--disable-remote-fonts",
                "--mute-audio",
                "--hidescrollbars",
                "--window-size=1100,900",
                f"--user-agent={DESKTOP_UA}",
                "--disable-breakpad",
                "--disable-crash-reporter",
                "--noerrdialogs",
            ]
            if LOW_SPEC:
                args.extend(["--single-process", "--no-zygote"])
            flag = headless_flag()
            if flag:
                args.append(flag)
            capabilities = {
                "capabilities": {
                    "alwaysMatch": {
                        "browserName": "chrome",
                        "pageLoadStrategy": "none",
                        "goog:chromeOptions": {"binary": CHROME_BIN, "args": args},
                    }
                }
            }
            response = self._req("POST", "/session", capabilities, timeout=90)
        self.session_id = (
            response.get("value", {}).get("sessionId") or response.get("sessionId")
        )
        if not self.session_id:
            raise RuntimeError("session create failed")
        try:
            self._req("POST", self._s("/timeouts"),
                      {"pageLoad": 60000, "script": 30000, "implicit": 0}, timeout=10)
        except Exception:
            pass
        return self.session_id

    def nav(self, url):
        return self._req("POST", self._s("/url"), {"url": url}, timeout=90)

    def find(self, selector, timeout=25, using="css selector"):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            try:
                value = self._req(
                    "POST", self._s("/element"),
                    {"using": using, "value": selector}, timeout=15,
                ).get("value", {})
                if self.KEY in value:
                    return value[self.KEY]
            except Exception as exc:
                if session_dead(exc):
                    raise RuntimeError(f"browser session died: {str(exc)[:140]}") from exc
                last = exc
            time.sleep(0.1)
        return None

    def _act(self, selector, action, using="css selector", tries=8, timeout=10):
        for _ in range(tries):
            element = self.find(selector, timeout=timeout, using=using)
            if not element:
                time.sleep(0.1)
                continue
            try:
                return action(element)
            except Exception as exc:
                if "stale" in str(exc).lower() or "detached" in str(exc).lower():
                    time.sleep(0.1)
                    continue
                raise
        return None

    def click(self, selector, using="css selector", timeout=10):
        return self._act(
            selector,
            lambda e: self._req("POST", self._s(f"/element/{e}/click"), {}, timeout=25),
            using=using, timeout=timeout,
        )

    def text(self, selector, using="css selector", timeout=10):
        return self._act(
            selector,
            lambda e: self._req("GET", self._s(f"/element/{e}/text"), timeout=15).get("value", ""),
            using=using, timeout=timeout,
        )

    def attr(self, selector, name, using="css selector", timeout=10):
        return self._act(
            selector,
            lambda e: self._req(
                "GET", self._s(f"/element/{e}/attribute/{name}"), timeout=15).get("value"),
            using=using, timeout=timeout,
        )

    def send(self, selector, value, using="css selector", timeout=10):
        return self._act(
            selector,
            lambda e: self._req(
                "POST", self._s(f"/element/{e}/value"), {"text": value}, timeout=15),
            using=using, timeout=timeout,
        )

    def send_visible(self, selector, value, using="css selector", timeout=15):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            for element in self.find_all(selector, using=using, timeout=5) or []:
                if not self.displayed(element, timeout=4):
                    continue
                try:
                    self._req(
                        "POST", self._s(f"/element/{element}/value"),
                        {"text": value}, timeout=15,
                    )
                    return True
                except Exception as exc:
                    last = exc
                    if "not interactable" not in str(exc).lower():
                        raise
            time.sleep(0.1)
        if last is not None:
            raise last
        return False

    def click_visible(self, selector, using="css selector", timeout=10):
        end = time.time() + timeout
        last = None
        while time.time() < end:
            for element in self.find_all(selector, using=using, timeout=5) or []:
                if not self.displayed(element, timeout=4):
                    continue
                try:
                    self._req("POST", self._s(f"/element/{element}/click"), {}, timeout=20)
                    return True
                except Exception as exc:
                    last = exc
                    message = str(exc).lower()
                    if "not interactable" in message or "stale" in message:
                        continue
                    raise
            time.sleep(0.1)
        if last is not None:
            raise last
        return False

    def displayed(self, element, timeout=8):
        try:
            return bool(self._req(
                "GET", self._s(f"/element/{element}/displayed"), timeout=timeout
            ).get("value"))
        except Exception:
            return False

    def find_visible(self, selectors, timeout=20):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for selector in selectors:
                element = self.find(selector, timeout=3)
                if element and self.displayed(element):
                    return selector, element
            time.sleep(0.3)
        return None, None

    def find_all(self, selector, using="css selector", timeout=10):
        try:
            values = self._req(
                "POST", self._s("/elements"),
                {"using": using, "value": selector}, timeout=timeout,
            ).get("value", []) or []
        except Exception:
            return []
        return [value[self.KEY] for value in values if isinstance(value, dict) and self.KEY in value]

    def value_of(self, element, timeout=8):
        try:
            return self._req(
                "GET", self._s(f"/element/{element}/attribute/value"), timeout=timeout
            ).get("value") or ""
        except Exception:
            return ""

    def press(self, keys):
        actions = []
        for key in keys:
            actions.append({"type": "keyDown", "value": key})
            actions.append({"type": "keyUp", "value": key})
        return self._req("POST", self._s("/actions"),
                         {"actions": [{"type": "key", "id": "kb", "actions": actions}]}, timeout=25)

    def body(self):
        text = self.text("body", timeout=5)
        return text or ""

    def url(self):
        try:
            return self._req("GET", self._s("/url"), timeout=8).get("value", "") or ""
        except Exception:
            return ""

    def execute(self, script, args=None):
        return self._req(
            "POST", self._s("/execute/sync"),
            {"script": script, "args": args or []}, timeout=20,
        ).get("value")

    def execute_async(self, script, args=None, timeout=40):
        return self._req(
            "POST", self._s("/execute/async"),
            {"script": script, "args": args or []}, timeout=timeout,
        ).get("value")

    def ready_state(self):
        try:
            return str(self.execute(
                "return (document.title || '-') + ' | loading=' + document.readyState + "
                "' | chars=' + (document.body ? String(document.body.innerText.length) : '-1') + "
                "' | ' + location.href;"
            ) or "")
        except Exception:
            return ""

    def cookies(self):
        try:
            return self._req("GET", self._s("/cookie"), timeout=15).get("value", []) or []
        except Exception:
            return []

    def cookie_dict(self):
        return {c.get("name"): c.get("value") for c in self.cookies() if c.get("name")}

    def screenshot(self, path):
        try:
            data = self._req("GET", self._s("/screenshot"), timeout=25).get("value", "")
            if data:
                with open(path, "wb") as handle:
                    handle.write(base64.b64decode(data))
                return True
        except Exception:
            pass
        return False

    def quit(self):
        try:
            self._req("DELETE", self._s(""), timeout=10)
        except Exception:
            pass


ANDROID_JS_HELPERS = r"""
function __chandQuery(u, s) {
  if (u === 'xpath') {
    const r = document.evaluate(s, document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null);
    const a = [];
    for (let i = 0; i < r.snapshotLength; i++) a.push(r.snapshotItem(i));
    return a;
  }
  return Array.prototype.slice.call(document.querySelectorAll(s));
}
function __chandAt(u, s, i) {
  const a = __chandQuery(u, s);
  const el = a[i];
  if (!el) throw new Error('stale element reference');
  return el;
}
function __chandVis(e) {
  return !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
}
function __chandSet(el, value) {
  try { el.focus(); } catch (e) {}
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const desc = Object.getOwnPropertyDescriptor(proto, 'value');
  const text = String(value);
  if (desc && desc.set) desc.set.call(el, text); else el.value = text;
  el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
  try { el.dispatchEvent(new FocusEvent('blur', { bubbles: true })); } catch (e) {}
}
"""

ANDROID_COUNT_JS = ANDROID_JS_HELPERS + r"""
return __chandQuery(arguments[0], arguments[1]).length;
"""

ANDROID_CLICK_JS = ANDROID_JS_HELPERS + r"""
const el = __chandAt(arguments[0], arguments[1], arguments[2]);
try { el.scrollIntoView({ block: 'center', inline: 'center' }); } catch (e) {}
if (el.disabled) throw new Error('element not interactable');
el.click();
return true;
"""

ANDROID_TEXT_JS = ANDROID_JS_HELPERS + r"""
const el = __chandAt(arguments[0], arguments[1], arguments[2]);
return (el.innerText || el.textContent || '').trim();
"""

ANDROID_ATTR_JS = ANDROID_JS_HELPERS + r"""
const el = __chandAt(arguments[0], arguments[1], arguments[2]);
const name = arguments[3];
if (name === 'value') return el.value == null ? '' : String(el.value);
const out = el.getAttribute(name);
return out == null ? null : String(out);
"""

ANDROID_SEND_JS = ANDROID_JS_HELPERS + r"""
const el = __chandAt(arguments[0], arguments[1], arguments[2]);
if (el.disabled || el.readOnly) throw new Error('element not interactable');
__chandSet(el, arguments[3]);
return true;
"""

ANDROID_SHOWN_JS = ANDROID_JS_HELPERS + r"""
const el = __chandAt(arguments[0], arguments[1], arguments[2]);
return __chandVis(el);
"""

ANDROID_PRESS_JS = ANDROID_JS_HELPERS + r"""
const keys = arguments[0] || [];
const el = document.activeElement;
for (const key of keys) {
  if (key === '\ue007') {
    if (el) {
      try { el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true })); } catch (e) {}
      try { el.dispatchEvent(new KeyboardEvent('keyup', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true })); } catch (e) {}
    }
    const form = (el && el.form) || document.querySelector('form');
    if (form && form.requestSubmit) { try { form.requestSubmit(); } catch (e) {} }
    const btn = Array.prototype.slice.call(document.querySelectorAll('button, [role=button]'))
      .find((b) => __chandVis(b) && /continue|confirm|next|submit/i.test(b.innerText || ''));
    if (btn) btn.click();
  } else if (/^[0-9]$/.test(key) && el && 'value' in el) {
    const next = String(el.value || '') + key;
    __chandSet(el, next);
    try { el.dispatchEvent(new KeyboardEvent('keydown', { key: key, bubbles: true, cancelable: true })); } catch (e) {}
    try { el.dispatchEvent(new KeyboardEvent('keyup', { key: key, bubbles: true, cancelable: true })); } catch (e) {}
  }
}
return true;
"""


class AndroidWD(_WD):
    """WebDriver-shaped facade over the embedded GeckoView engine."""

    KEY = "element-6066-11e4-a52e-4f735466cecf"

    def __init__(self, base=None, engine="firefox", lane="fb0"):
        super().__init__("android://embedded", engine)
        self.session_id = "android"
        self.engine = "firefox"
        self.lane = str(lane or "fb0")

    def _s(self, path):
        return path

    def _handle(self, using, selector, index):
        raw = json.dumps({"u": using, "s": selector, "i": index}, separators=(",", ":"))
        return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")

    def _decode(self, handle):
        pad = "=" * ((-len(handle)) % 4)
        try:
            data = json.loads(base64.urlsafe_b64decode(handle + pad).decode("utf-8"))
            return str(data["u"]), str(data["s"]), int(data["i"])
        except Exception as exc:
            raise RuntimeError("stale element reference") from exc

    def _js(self, script, args=None, timeout=25):
        return _ANDROID.exec_js(self.lane, script, json.dumps(args or []), int(timeout * 1000))

    def _js_async(self, script, args=None, timeout=40):
        return _ANDROID.exec_js(self.lane, script, json.dumps(args or []),
                                int(timeout * 1000), True)

    def _req(self, method, path, body=None, timeout=90):
        body = body or {}
        if not ANDROID_EMBEDDED or _ANDROID is None:
            raise RuntimeError("embedded engine unavailable")

        if path.endswith("/url"):
            if method == "POST":
                _ANDROID.navigate(self.lane, str(body.get("url") or ""))
                return {"value": None}
            return {"value": _ANDROID.url(self.lane)}

        if path.endswith("/cookie"):
            if method == "DELETE":
                _ANDROID.clear_cookies(self.lane)
                return {"value": None}
            return {"value": _ANDROID.cookies(self.lane)}

        if path.endswith("/execute/sync"):
            script = str(body.get("script") or "")
            args = body.get("args") or []
            return {"value": self._js(script, args, timeout=timeout)}

        if path.endswith("/execute/async"):
            script = str(body.get("script") or "")
            args = body.get("args") or []
            return {"value": self._js_async(script, args, timeout=timeout)}

        if path.endswith("/actions"):
            keys = []
            for group in (body.get("actions") or []):
                for action in (group.get("actions") or []):
                    if action.get("type") == "keyDown":
                        keys.append(str(action.get("value") or ""))
            return {"value": self._js(ANDROID_PRESS_JS, [keys], timeout=timeout)}

        if path.endswith("/element"):
            using = str(body.get("using") or "css selector")
            selector = str(body.get("value") or "")
            count = int(self._js(ANDROID_COUNT_JS, [using, selector], timeout=timeout) or 0)
            if count < 1:
                return {"value": {}}
            return {"value": {self.KEY: self._handle(using, selector, 0)}}

        if path.endswith("/elements"):
            using = str(body.get("using") or "css selector")
            selector = str(body.get("value") or "")
            count = int(self._js(ANDROID_COUNT_JS, [using, selector], timeout=timeout) or 0)
            return {"value": [{self.KEY: self._handle(using, selector, index)}
                              for index in range(min(count, 400))]}

        match = re.search(r"/element/([^/]+)/(.+)$", path)
        if match:
            using, selector, index = self._decode(urllib.parse.unquote(match.group(1)))
            action = match.group(2)
            if action == "click":
                return {"value": self._js(ANDROID_CLICK_JS, [using, selector, index], timeout=timeout)}
            if action == "text":
                return {"value": self._js(ANDROID_TEXT_JS, [using, selector, index], timeout=timeout)}
            if action.startswith("attribute/"):
                name = urllib.parse.unquote(action.split("/", 1)[1])
                return {"value": self._js(ANDROID_ATTR_JS, [using, selector, index, name], timeout=timeout)}
            if action == "displayed":
                return {"value": bool(self._js(ANDROID_SHOWN_JS, [using, selector, index], timeout=timeout))}
            if action == "value":
                text = str(body.get("text") or "")
                return {"value": self._js(ANDROID_SEND_JS, [using, selector, index, text], timeout=timeout)}
            raise RuntimeError(f"unsupported element action: {action}")

        if path.endswith("/screenshot"):
            return {"value": ""}

        if method == "DELETE":
            return {"value": None}

        raise RuntimeError(f"unsupported embedded command: {method} {path}")

    def new_session(self, profile=None, cache=None):
        _ANDROID.reset(self.lane)
        self.session_id = "android"
        return self.session_id

    def alive(self):
        try:
            return bool(_ANDROID.alive(self.lane))
        except Exception:
            return False

    def screenshot(self, path):
        return False

    def quit(self):
        pass


def WD(base=None, engine="chrome", lane="fb0"):
    if ANDROID_EMBEDDED:
        return AndroidWD(base, engine, lane)
    return _WD(base, engine)

# ------------------------------------------------------------------ driver
def clean_profile_locks():
    for name in ("SingletonLock", "SingletonSocket", "SingletonCookie", "lockfile"):
        path = os.path.join(PROFILE_DIR, name)
        try:
            if os.path.lexists(path):
                os.remove(path)
        except OSError:
            pass


def stop_process_group(proc):
    if not proc:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=4)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def start_chromedriver():
    clean_profile_locks()
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    port = holder.getsockname()[1]
    holder.close()
    handle = open(CD_LOG, "a")
    try:
        proc = subprocess.Popen(
            [CHROMEDRIVER_PATH, f"--port={port}", "--verbose"],
            stdout=handle, stderr=handle,
            start_new_session=True,
        )
    except Exception:
        handle.close()
        raise
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/status", timeout=1) as response:
                if response.status == 200:
                    return proc, base, handle
        except Exception:
            time.sleep(0.25)
    stop_process_group(proc)
    handle.close()
    raise RuntimeError("chromedriver never answered /status")


def start_geckodriver():
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    port = holder.getsockname()[1]
    holder.close()
    handle = open(GD_LOG, "a")
    try:
        proc = subprocess.Popen(
            [GECKODRIVER_PATH, "--port", str(port)],
            stdout=handle, stderr=handle,
            start_new_session=True,
        )
    except Exception:
        handle.close()
        raise
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/status", timeout=1) as response:
                if response.status == 200:
                    return proc, base, handle
        except Exception:
            time.sleep(0.25)
    stop_process_group(proc)
    handle.close()
    raise RuntimeError("geckodriver never answered /status")


def start_driver(engine):
    if ANDROID_EMBEDDED:
        return None, "android", None
    if engine == "firefox":
        return start_geckodriver()
    return start_chromedriver()

# ------------------------------------------------------------------ registration
UP = "\ue013"
DOWN = "\ue015"
HOME_KEY = "\ue011"
ENTER = "\ue007"

LOWER = "'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'"
SUBMIT_XPATH = (
    "//*[self::div or self::button][@role='button' or self::button]"
    f"[translate(normalize-space(.),{LOWER})='submit']"
)
CONTINUE_XPATH = (
    f"//*[self::button or @role='button'][translate(normalize-space(.),{LOWER})='continue']"
)
RESEND_MENU_XPATH = (
    "//*[self::button or @role='button']"
    f"[contains(translate(normalize-space(.),{LOWER}),'didn')]"
)
RESEND_ITEM_XPATH = (
    f"//*[translate(normalize-space(.),{LOWER})='resend confirmation code']"
)
CODE_FIELDS = (
    'input[placeholder*="confirmation code" i]',
    'input[aria-label*="confirmation code" i]',
    'input[placeholder*="code" i]',
    'input[autocomplete="one-time-code"]',
    'input[name="code"]',
    'input[type="tel"]',
    'input[type="number"]',
)
CODE_CONTINUE_XPATH = (
    "//*[self::button or @role='button' or self::div]"
    "[contains(translate(normalize-space(.)," + LOWER + "),'continue')"
    " or contains(translate(normalize-space(.)," + LOWER + "),'confirm')"
    " or contains(translate(normalize-space(.)," + LOWER + "),'next')]"
)


BULK_FILL_JS = r"""
const payload = arguments[0] || {};
const set = (sel, value) => {
  const el = document.querySelector(sel);
  if (!el) return false;
  try { el.focus(); } catch (e) {}
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const desc = Object.getOwnPropertyDescriptor(proto, 'value');
  if (desc && desc.set) desc.set.call(el, value); else el.value = value;
  el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
  try { el.dispatchEvent(new FocusEvent('blur', { bubbles: true })); } catch (e) {}
  return el.value === value;
};
const results = {};
for (const key of Object.keys(payload)) results[key] = set(payload[key][0], payload[key][1]);
const email = document.querySelector('input[autocomplete="email"]');
return { fields: results, email: email ? email.value : '' };
"""

COMBO_READ_JS = r"""
const labels = ["Select Day", "Select Month", "Select Year", "Gender"];
const out = labels.map((label) => {
  const want = label.toLowerCase();
  const el = [...document.querySelectorAll('[aria-label]')].find(
    (e) => (e.getAttribute('aria-label') || '').toLowerCase() === want);
  if (!el) return '?';
  const lines = (el.innerText || '').split('\n').map((s) => s.trim()).filter(Boolean);
  return lines.length ? lines[lines.length - 1] : '?';
});
if (out.slice(0, 3).every((value) => value === '?')) {
  const date = document.querySelector('input[type="date"][autocomplete="bday"], input[type="date"]');
  if (date && date.value) {
    const parts = date.value.split('-');
    out[0] = String(parseInt(parts[2], 10));
    out[1] = new Date(date.value + 'T00:00:00').toLocaleString('en', { month: 'long' });
    out[2] = parts[0];
  }
}
return out.join('/');
"""


PICK_OPTION_JS = r"""
const want = (arguments[0] || '').trim();
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const opts = [...document.querySelectorAll('[role=option]')].filter(vis);
const el = opts.find((o) => (o.innerText || '').trim() === want);
if (!el) return false;
el.click();
return true;
"""

COMBO_FILL_JS = r"""
const done = arguments[arguments.length - 1];
const payload = arguments[0] || {};
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const fire = (el) => {
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
    const C = type.startsWith('pointer') ? PointerEvent : MouseEvent;
    el.dispatchEvent(new C(type, { bubbles: true, cancelable: true, view: window, button: 0 }));
  }
};
const comboFor = (label) => {
  const want = String(label || '').toLowerCase();
  const all = [...document.querySelectorAll('[aria-label]')];
  return all.find((e) => e.getAttribute('aria-label') === label)
    || all.find((e) => (e.getAttribute('aria-label') || '').toLowerCase() === want);
};
const pick = (label, want) => new Promise((resolve) => {
  const t0 = Date.now();
  let openedAt = 0;
  let opens = 0;
  const attempt = () => {
    const combo = comboFor(label);
    if (!combo) {
      if (Date.now() - t0 > 3000) return resolve(false);
      return setTimeout(attempt, 100);
    }
    const nvis = [...document.querySelectorAll('[role=option]')].filter(vis).length;
    const expanded = combo.getAttribute('aria-expanded') === 'true';
    if (!openedAt || (!expanded && nvis === 0 && Date.now() - openedAt > 700 && opens < 3)) {
      openedAt = Date.now();
      opens += 1;
      fire(comboFor(label) || combo);
    }
    const all = [...document.querySelectorAll('[role=option]')];
    let el = all.filter(vis).find((o) => (o.innerText || '').trim() === String(want));
    if (el) { fire(el); return resolve(true); }
    if (Date.now() - t0 > 3500) {
      const leftover = comboFor(label);
      if (leftover) fire(leftover);
      return resolve(false);
    }
    setTimeout(attempt, 100);
  };
  setTimeout(attempt, 100);
});
(async () => {
  const results = {};
  results.day = await pick('Select Day', payload.day);
  results.month = await pick('Select Month', payload.month);
  results.year = await pick('Select Year', payload.year);
  results.gender = await pick('Gender', payload.gender);
  done(results);
})();
"""

SUBMIT_JS = r"""
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const btn = [...document.querySelectorAll('[role=button], button')].filter(vis)
  .find((e) => (e.innerText || '').trim().toLowerCase() === 'submit');
if (!btn) return false;
btn.click();
return true;
"""


SET_DATE_JS = r"""
const el = document.querySelector('input[type="date"][autocomplete="bday"]')
  || document.querySelector('input[type="date"]');
if (!el) return false;
const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
if (desc && desc.set) desc.set.call(el, arguments[0]); else el.value = arguments[0];
el.dispatchEvent(new Event('input', { bubbles: true }));
el.dispatchEvent(new Event('change', { bubbles: true }));
return el.value === arguments[0];
"""


COMBO_OPEN_JS = r"""
const want = String(arguments[0] || '').toLowerCase();
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const el = [...document.querySelectorAll('[aria-label]')].filter(vis).find(
  (e) => (e.getAttribute('aria-label') || '').toLowerCase() === want);
if (!el) return false;
for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
  const C = type.startsWith('pointer') ? PointerEvent : MouseEvent;
  el.dispatchEvent(new C(type, { bubbles: true, cancelable: true, view: window, button: 0 }));
}
return true;
"""


def select_combo(wd, label, value):
    if not wd.execute(COMBO_OPEN_JS, [label]):
        log(f"[!] combo {label!r} not found")
        return ""
    time.sleep(0.3)
    if not wd.execute(PICK_OPTION_JS, [str(value)]):
        log(f"[!] option {value!r} not found for {label}")
    time.sleep(0.2)
    return ""


def _combo_value(raw):
    lines = [line.strip() for line in (raw or "").splitlines() if line.strip()]
    return lines[-1] if lines else "?"


MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]


def fill_form(wd, first, last, address, password, sex, dob):
    filled = wd._req(
        "POST", wd._s("/execute/sync"),
        {"script": BULK_FILL_JS, "args": [{
            "first": ['input[autocomplete="given-name"]', first],
            "last": ['input[autocomplete="family-name"]', last],
            "email": ['input[autocomplete="email"]', address],
            "password": ['input[autocomplete="new-password"]', password],
        }]},
        timeout=25,
    ).get("value") or {}
    picked = wd.execute_async(COMBO_FILL_JS, [{
        "day": str(dob["day"]),
        "month": MONTHS[max(0, min(11, dob["month"] - 1))],
        "year": str(dob["year"]),
        "gender": "Female" if sex == "1" else "Male",
    }]) or {}
    date_ok = False
    if any(not picked.get(key, True) for key in ("day", "month", "year")):
        iso = "%04d-%02d-%02d" % (int(dob["year"]), int(dob["month"]), int(dob["day"]))
        date_ok = bool(wd.execute(SET_DATE_JS, [iso]))
        if date_ok:
            log(f"[*] birthday date input set to {iso}")
    for key, ok in picked.items():
        if not ok and not (date_ok and key in ("day", "month", "year")):
            log(f"[!] combo {key} did not pick, retrying one by one")
            select_combo(wd, "Select Day" if key == "day" else
                         "Select Month" if key == "month" else
                         "Select Year" if key == "year" else "Gender",
                         str(dob["day"]) if key == "day" else
                         MONTHS[max(0, min(11, dob["month"] - 1))] if key == "month" else
                         str(dob["year"]) if key == "year" else
                         ("Female" if sex == "1" else "Male"))
    combo_text = wd.execute(COMBO_READ_JS) or ""
    log(f"[*] dob {combo_text}")
    email_value = filled.get("email") or ""
    if address not in email_value:
        raise RuntimeError("email field did not take")
    return True


def on_confirm_page(wd):
    url = wd.url().lower()
    if "confirmemail" in url:
        return True
    body = wd.body().lower()
    return "confirmation code" in body or "confirm your account" in body


def dump_confirm(wd, reason=""):
    try:
        lines = [f"reason: {reason}", f"url: {wd.url()}", "", "body:", wd.body()[:6000], "", "inputs:"]
        for element in wd.find_all("input", timeout=8):
            parts = []
            for name in ("type", "name", "id", "placeholder", "aria-label", "autocomplete", "value", "maxlength"):
                try:
                    value = wd._req("GET", wd._s(f"/element/{element}/attribute/{name}"), timeout=6).get("value") or ""
                except Exception:
                    value = ""
                if value:
                    parts.append(f"{name}={value!r}")
            shown = False
            try:
                shown = bool(wd._req("GET", wd._s(f"/element/{element}/displayed"), timeout=6).get("value"))
            except Exception:
                pass
            lines.append(f"  {'visible' if shown else 'hidden'} " + " ".join(parts))
        if ANDROID_EMBEDDED:
            log("[!] confirm debug: " + " | ".join(lines[:40]))
        else:
            path = os.path.join(FOLDER_PATH, "confirm_debug.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            log(f"[!] confirm debug -> {path}")
    except Exception as exc:
        log(f"[!] confirm debug failed: {exc}")


CONFIRM_FIELDS_JS = r"""
const vis = (el) => {
  if (!el) return false;
  const box = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return box.width > 0 && box.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
};
const attr = (el, name) => el.getAttribute(name) || '';
const inputs = Array.from(document.querySelectorAll('input, textarea')).filter(vis).map((el) => ({
  type: (attr(el, 'type') || 'text').toLowerCase(),
  name: attr(el, 'name'),
  id: el.id || '',
  placeholder: attr(el, 'placeholder'),
  aria: attr(el, 'aria-label'),
  autocomplete: attr(el, 'autocomplete'),
  inputmode: attr(el, 'inputmode'),
  maxlength: attr(el, 'maxlength'),
  value: el.value || '',
  disabled: !!el.disabled
}));
const buttons = Array.from(document.querySelectorAll('button, [role=button], input[type=submit]'))
  .filter(vis).map((el) => ({
    tag: el.tagName.toLowerCase(),
    type: attr(el, 'type'),
    text: (el.innerText || el.value || '').trim().slice(0, 80),
    aria: attr(el, 'aria-label'),
    disabled: !!el.disabled
  }));
return JSON.stringify({ inputs, buttons });
"""

CONFIRM_FILL_JS = r"""
const value = String(arguments[0] || '');
const vis = (el) => {
  if (!el) return false;
  const box = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return box.width > 0 && box.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
};
const attr = (el, name) => (el.getAttribute(name) || '');
const all = Array.from(document.querySelectorAll('input, textarea')).filter(vis)
  .filter((el) => !el.disabled && !el.readOnly && !/hidden|submit|button|checkbox|radio|file|search/i.test(attr(el, 'type') || 'text'));
const meta = (el) => [el.name, el.id, attr(el, 'placeholder'), attr(el, 'aria-label'), attr(el, 'autocomplete'), attr(el, 'inputmode')].join(' ').toLowerCase();
const bad = /email|password|passwd|phone|mobile|first|last|given|family|name|search|login|birth|year|month|day/;
const score = (el) => {
  const m = meta(el);
  let s = 0;
  if (/one-time-code|otp/.test(m)) s += 12;
  if (/code|pin|verification|security/.test(m)) s += 10;
  if (/numeric|tel|number/.test(m + ' ' + (attr(el, 'type') || ''))) s += 5;
  if (parseInt(attr(el, 'maxlength') || '0', 10) >= 4) s += 3;
  if (bad.test(m)) s -= 8;
  if (attr(el, 'type') === 'text' && s === 0) s += 1;
  return s;
};
const candidates = all.map((el) => ({ el, s: score(el) })).sort((a, b) => b.s - a.s);
if (!candidates.length) return JSON.stringify({ ok: false, reason: 'no-input' });
const field = candidates[0].el;
const setNative = (el, val) => {
  el.focus();
  const proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
  const desc = Object.getOwnPropertyDescriptor(proto, 'value');
  if (desc && desc.set) desc.set.call(el, val); else el.value = val;
  el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: val }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
  try { el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: val.slice(-1) })); } catch (e) {}
};
const singleDigit = candidates.filter((c) => attr(c.el, 'maxlength') === '1' && c.s > 0);
if (singleDigit.length >= 4 && singleDigit.length <= 8) {
  const boxes = singleDigit.map((c) => c.el);
  for (let i = 0; i < boxes.length && i < value.length; i++) setNative(boxes[i], value[i]);
  return JSON.stringify({ ok: true, mode: 'split', length: boxes.length,
    value: boxes.map((b) => b.value).join('') });
}
setNative(field, value);
return JSON.stringify({ ok: true, mode: 'single', field: { name: field.name, id: field.id,
  placeholder: attr(field, 'placeholder'), aria: attr(field, 'aria-label'), type: attr(field, 'type'),
  maxlength: attr(field, 'maxlength') }, value: field.value });
"""

CONFIRM_CLICK_JS = r"""
const vis = (el) => {
  if (!el) return false;
  const box = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return box.width > 0 && box.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
};
const controls = Array.from(document.querySelectorAll('button, [role=button], input[type=submit]'))
  .filter(vis).filter((el) => !el.disabled);
const label = (el) => ((el.innerText || el.value || el.getAttribute('aria-label') || '') + '').trim();
const order = ['confirm', 'continue', 'verify', 'next', 'submit', 'done', 'send'];
let hit = null;
for (const want of order) {
  hit = controls.find((el) => {
    const text = label(el).toLowerCase();
    if (!text || /back|change|cancel|remove|delete|logout|log out|create new|not now|resend/i.test(text)) return false;
    return text === want || text.split(/\s+/).includes(want);
  });
  if (hit) break;
}
if (!hit) {
  hit = controls.find((el) => {
    const text = label(el).toLowerCase();
    return /continue|confirm|verify|submit/.test(text) && !/back|change|cancel/i.test(text);
  });
}
if (!hit) return JSON.stringify({ ok: false, reason: 'no-button' });
hit.focus();
hit.click();
return JSON.stringify({ ok: true, button: label(hit).slice(0, 80) });
"""


def fill_code(wd, code):
    code = re.sub(r"\D", "", str(code or ""))
    deadline = time.time() + 20
    info = {}
    filled = {}
    while time.time() < deadline:
        try:
            raw = wd.execute(CONFIRM_FIELDS_JS)
            info = json.loads(raw) if raw else {}
        except Exception:
            info = {}
        if info.get("inputs"):
            break
        time.sleep(0.5)
    log(f"[*] confirm inputs: {str(info.get('inputs'))[:600]}")
    log(f"[*] confirm buttons: {str(info.get('buttons'))[:300]}")
    try:
        raw = wd.execute(CONFIRM_FILL_JS, [code])
        filled = json.loads(raw) if raw else {}
    except Exception as exc:
        log(f"[!] confirm fill js failed: {type(exc).__name__}: {str(exc)[:120]}")
    log(f"[*] confirm fill: {str(filled)[:240]}")
    typed = str(filled.get("value") or "")
    if not filled.get("ok") or len(re.sub(r"\D", "", typed)) < 4:
        selector, element = wd.find_visible(CODE_FIELDS, timeout=10)
        if selector:
            log(f"[*] code field {selector}")
            wd.click_visible(selector, timeout=10)
            time.sleep(0.4)
            wd.send_visible(selector, code)
            time.sleep(0.8)
            typed = wd.value_of(element) or ""
        if len(re.sub(r"\D", "", typed)) < 4:
            log("[!] field still empty, typing digits by key events")
            wd.press(list(code))
            time.sleep(0.8)
            typed = typed or code
    if not typed:
        dump_confirm(wd, "code field did not take")
        raise RuntimeError("code field did not take")
    clicked = {}
    try:
        raw = wd.execute(CONFIRM_CLICK_JS)
        clicked = json.loads(raw) if raw else {}
    except Exception as exc:
        log(f"[!] confirm click js failed: {type(exc).__name__}: {str(exc)[:120]}")
    log(f"[*] confirm click: {str(clicked)[:160]}")
    if not clicked.get("ok"):
        try:
            wd.click(CODE_CONTINUE_XPATH, using="xpath", timeout=8)
        except Exception:
            try:
                wd.press([ENTER])
            except Exception:
                pass
    time.sleep(1.5)
    if on_confirm_page(wd):
        # react may not have registered the synthetic fill; retype with real
        # key events and click the visible Continue once more
        selector, element = wd.find_visible(CODE_FIELDS, timeout=6)
        if selector:
            try:
                wd.execute(
                    "const el=document.querySelector(arguments[0]); if(!el) return false;"
                    " el.focus();"
                    " Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value')"
                    ".set.call(el,'');"
                    " el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'deleteContentBackward'}));"
                    " return true;", [selector])
                wd.send_visible(selector, code)
                time.sleep(0.8)
                wd.click_visible(
                    "//*[self::button or @role='button'][contains(translate(normalize-space(.),"
                    + LOWER + "),'continue')]", using="xpath", timeout=8)
            except Exception as exc:
                log(f"[!] confirm retype failed: {type(exc).__name__}: {str(exc)[:120]}")
        time.sleep(2)
    return True


def request_new_code(wd):
    try:
        wd.click(RESEND_MENU_XPATH, using="xpath")
        time.sleep(1.2)
        wd.click(RESEND_ITEM_XPATH, using="xpath")
        log("[*] resend requested")
        return True
    except Exception:
        return False


def manual_code(address, timeout=120):
    if not sys.stdin.isatty():
        return ""
    log(f"[?] paste the code sent to {address} (blank = skip)")
    try:
        code = input("code> ").strip()
    except (EOFError, KeyboardInterrupt):
        return ""
    return re.sub(r"\D", "", code)


def wait_code(mailbox, address, timeout=180):
    if mailbox is None or getattr(mailbox, "manual", False):
        return manual_code(address, timeout)
    log("[*] waiting for confirmation mail ...")
    deadline = time.time() + timeout
    step = max(10, int(timeout // 3))
    while time.time() < deadline:
        code = mailbox.poll(min(step, max(1, int(deadline - time.time()))))
        if code:
            log(f"[+] code from mail: {code}")
            return code
    return ""


def complete_confirmation(wd, mailbox, otp_timeout=240, interactive=True):
    log("[*] confirmation page reached, waiting for the email code")
    body = wd.body()
    if "confirmation code" not in body.lower() and "confirm your account" not in body.lower():
        log("[!] unexpected confirmation page")
    first_wait = min(45, otp_timeout)
    code = wait_code(mailbox, mailbox.email, timeout=first_wait)
    if not code:
        if request_new_code(wd):
            code = wait_code(mailbox, mailbox.email,
                             timeout=max(45, min(90, otp_timeout - first_wait)))
    if not code and interactive:
        code = manual_code(mailbox.email)
    if code:
        fill_code(wd, code)
        for _ in range(35):
            cookies = wd.cookie_dict()
            if cookies.get("c_user") and not on_confirm_page(wd):
                uid = cookies["c_user"]
                log(f"[+] uid {uid} confirmed")
                return uid, "confirmed"
            time.sleep(0.5)
        cookies = wd.cookie_dict()
        body = wd.body()
        if "incorrect" in body.lower() or "wrong" in body.lower():
            log("[!] code rejected")
        if cookies.get("c_user"):
            uid = cookies["c_user"]
            log(f"[!] still on confirmation page url={wd.url()[:90]} body={body[:220]!r} "
                f"saving uid {uid} as unconfirmed")
            return uid, "unconfirmed"
        raise RuntimeError(f"confirmation did not complete url={wd.url()[:80]} body={body[:160]!r}")
    cookies = wd.cookie_dict()
    if cookies.get("c_user"):
        uid = cookies["c_user"]
        log(f"[!] no code, saving uid {uid} as unconfirmed")
        rotate_mail_provider()
        return uid, "unconfirmed"
    rotate_mail_provider()
    raise RuntimeError("no confirmation code available")


# ------------------------------------------------------------------ captcha
CAPTCHA_PROVIDERS = ("2captcha", "tigercaptcha", "achicaptcha", "local")
_LOCAL_OCR = None


def _json_request(url, payload, timeout=40):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "ignore"))


def _captcha_poll(url, payload, pick, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(3)
        try:
            data = _json_request(url, payload, timeout=30)
        except Exception:
            continue
        answer = pick(data)
        if answer:
            return answer
        status = str(data.get("status") or "").lower()
        if status == "error":
            return ""
    return ""


def _captcha_image(image):
    text = str(image or "")
    return text.split(",", 1)[1] if text.startswith("data:") else text


def local_captcha_ocr(image):
    """Read a captcha offline: ddddocr when installed, else pure-python capsnap."""
    global _LOCAL_OCR
    data = base64.b64decode(_captcha_image(image).encode("ascii", "ignore"))
    try:
        import ddddocr
    except Exception:
        ddddocr = None
    if ddddocr is not None:
        try:
            if _LOCAL_OCR is None:
                _LOCAL_OCR = ddddocr.DdddOcr(show_ad=False)
            return str(_LOCAL_OCR.classification(data) or "").strip()
        except Exception as exc:
            log(f"[!] captcha: ddddocr {type(exc).__name__}: {str(exc)[:100]}")
    try:
        from capsnap import OCR
    except Exception:
        return ""
    try:
        result = OCR().read_bytes(data)
        return str(getattr(result, "text", "") or "").strip()
    except Exception as exc:
        log(f"[!] captcha: capsnap {type(exc).__name__}: {str(exc)[:100]}")
        return ""


def solve_captcha(image, cfg=None):
    """Solve one captcha image through the configured service or local ocr."""
    cfg = cfg or load_config()
    key = str(cfg.get("captcha_key") or "").strip()
    provider = str(cfg.get("captcha_provider") or "2captcha").strip().lower()
    if provider == "local":
        answer = local_captcha_ocr(image)
        if not answer:
            log("[!] captcha: local ocr unavailable or empty (pip install ddddocr)")
        return answer
    if not key:
        answer = local_captcha_ocr(image)
        if answer:
            log("[*] captcha: solved offline with ddddocr")
            return answer
        log("[!] captcha: no captcha_key configured")
        return ""
    body = _captcha_image(image)
    if not body:
        log("[!] captcha: empty image")
        return ""
    log(f"[*] captcha: sending to {provider}")
    if provider == "tigercaptcha":
        base = str(cfg.get("captcha_base") or "https://api.tigercaptcha.com").rstrip("/")
        task = _json_request(base + "/createTask", {
            "clientKey": key,
            "task": {"type": "FacebookCaptchaImage", "body": body},
        })
        task_id = task.get("taskId")
        if not task_id:
            log(f"[!] captcha: create failed {str(task)[:160]}")
            return ""
        return _captcha_poll(base + "/getTaskResult", {"clientKey": key, "taskId": task_id},
                             lambda d: ((d.get("solution") or {}).get("text") or "").strip())
    if provider == "achicaptcha":
        base = str(cfg.get("captcha_base") or "https://api.achicaptcha.com").rstrip("/")
        task = _json_request(base + "/createTask", {
            "clientKey": key,
            "task": {"type": "ImageToTextTask", "image": body, "subType": "facebook"},
        })
        task_id = task.get("taskId")
        if not task_id:
            log(f"[!] captcha: create failed {str(task)[:160]}")
            return ""
        return _captcha_poll(base + "/getTaskResult", {"clientKey": key, "taskId": task_id},
                             lambda d: (str(d.get("solution") or "").strip()))
    base = str(cfg.get("captcha_base") or "https://2captcha.com").rstrip("/")
    form = urllib.parse.urlencode({"method": "base64", "key": key, "body": body}).encode()
    try:
        request = urllib.request.Request(base + "/in.php", data=form)
        reply = urllib.request.urlopen(request, timeout=40).read().decode("utf-8", "ignore")
    except Exception as exc:
        log(f"[!] captcha: submit failed {type(exc).__name__}: {str(exc)[:120]}")
        return ""
    if not reply.startswith("OK|"):
        log(f"[!] captcha: submit rejected {reply[:120]}")
        return ""
    task_id = reply.split("|", 1)[1]
    deadline = time.time() + 120
    while time.time() < deadline:
        time.sleep(4)
        try:
            result = urllib.request.urlopen(
                f"{base}/res.php?key={urllib.parse.quote(key)}&action=get&id={task_id}",
                timeout=30).read().decode("utf-8", "ignore")
        except Exception:
            continue
        if result.startswith("OK|"):
            return result.split("|", 1)[1].strip()
        if result != "CAPCHA_NOT_READY":
            log(f"[!] captcha: solve failed {result[:120]}")
            return ""
    return ""


TWOFA_URLS = (
    "https://www.facebook.com/settings/?tab=security",
    "https://m.facebook.com/settings/security/",
)

TWOFA_VIS_JS = r"""
const vis = (el) => {
  if (!el) return false;
  const box = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return box.width > 0 && box.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
};
const attr = (el, n) => el.getAttribute(n) || '';
"""

TWOFA_PROBE_JS = TWOFA_VIS_JS + r"""
const text = document.body ? document.body.innerText : '';
const html = document.documentElement.innerHTML;
const m = html.match(/secret=([A-Z2-7]{16,})/i)
  || html.match(/otpauth:\/\/[^"'<>\\ ]+/i);
let secret = '';
if (m) {
  const raw = String(m[1] || m[0] || '');
  secret = ((raw.match(/secret=([A-Z2-7]+)/i) || [null, raw])[1] || '').toUpperCase();
}
if (!secret) {
  const shown = text.match(/\b([A-Z2-7]{4}(?:\s+[A-Z2-7]{4}){3,9})\b/);
  if (shown) secret = shown[1].replace(/\s+/g, '');
}
const inputs = Array.from(document.querySelectorAll('input, textarea')).filter(vis).map((el) => ({
  type: (attr(el, 'type') || 'text').toLowerCase(), name: attr(el, 'name'), id: el.id,
  aria: attr(el, 'aria-label'), placeholder: attr(el, 'placeholder'), value: el.value || ''
}));
const buttons = Array.from(document.querySelectorAll('button, [role=button], a[role=button]'))
  .filter(vis).map((el) => (el.innerText || '').trim()).filter(Boolean).slice(0, 30);
return JSON.stringify({
  url: location.href,
  text: text.slice(0, 1400),
  secret: secret.replace(/=+$/, ''),
  inputs,
  buttons,
  success: /two-factor authentication (is|was) (on|turned on)|turned on two-factor|2fa is on|authentication app is (now )?(on|enabled)|recovery codes/i.test(text)
});
"""

TWOFA_CLICK_JS = TWOFA_VIS_JS + r"""
const want = new RegExp(String(arguments[0] || ''), 'i');
const items = Array.from(document.querySelectorAll('button, [role=button], a, [role=link], div, span'))
  .filter(vis).filter((el) => (el.innerText || '').trim().length < 90);
const hit = items.find((el) => want.test((el.innerText || '').trim()));
if (!hit) return '';
hit.scrollIntoView({ block: 'center' });
hit.click();
return (hit.innerText || '').trim();
"""

TWOFA_FILL_JS = TWOFA_VIS_JS + r"""
const value = String(arguments[0] || '');
const inputs = Array.from(document.querySelectorAll('input')).filter(vis)
  .filter((el) => !el.disabled && !/hidden|checkbox|radio|submit|button/i.test(attr(el, 'type') || 'text'));
const field = inputs.find((el) => /code|otp|two|auth|digit|number|tel|pin/i.test(
  [attr(el, 'name'), el.id, attr(el, 'aria-label'), attr(el, 'placeholder'), attr(el, 'autocomplete'), attr(el, 'inputmode')].join(' ')))
  || inputs.find((el) => (attr(el, 'type') || 'text') === 'text') || inputs[0];
if (!field) return JSON.stringify({ ok: false, reason: 'no-input' });
field.focus();
const desc = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
if (desc && desc.set) desc.set.call(field, value); else field.value = value;
field.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }));
field.dispatchEvent(new Event('change', { bubbles: true }));
const buttons = Array.from(document.querySelectorAll('button, [role=button], input[type=submit]'))
  .filter(vis).filter((el) => !el.disabled);
const hit = buttons.find((el) => /^(next|continue|confirm|done|submit|enable|turn on|finish|save)$/i.test(
  (el.innerText || el.value || '').trim()))
  || buttons.find((el) => /next|continue|confirm|done|enable|finish/i.test((el.innerText || el.value || '')));
if (hit) { hit.click(); return JSON.stringify({ ok: true, button: (hit.innerText || '').trim(), field: field.name || field.id }); }
return JSON.stringify({ ok: true, button: '', field: field.name || field.id });
"""


CHECKPOINT_PROBE_JS = TWOFA_VIS_JS + r"""
return JSON.stringify({
  url: location.href,
  text: document.body ? document.body.innerText.slice(0, 500) : '',
  captcha: !!document.querySelector("img[src*='/captcha/'],img[src*='tfbimage']"),
  input: !!Array.from(document.querySelectorAll('input')).filter(vis)
    .find((el) => !/hidden|checkbox|radio/i.test(el.type || '')),
  go: !!Array.from(document.querySelectorAll('div[role=button],button')).filter(vis)
    .find((el) => /^continue$/i.test((el.innerText || '').trim())),
});
"""

CAPTCHA_GRAB_JS = r"""
const done = arguments[arguments.length - 1];
const img = document.querySelector("img[src*='/captcha/'],img[src*='tfbimage']");
if (!img) { done(''); }
else {
  fetch(img.src, { credentials: 'include' })
    .then((r) => r.blob())
    .then((blob) => {
      const reader = new FileReader();
      reader.onload = () => done(String(reader.result || ''));
      reader.readAsDataURL(blob);
    })
    .catch(() => done(''));
}
"""

CAPTCHA_FILL_JS = TWOFA_VIS_JS + r"""
const value = String(arguments[0] || '');
const field = Array.from(document.querySelectorAll('input')).filter(vis)
  .find((el) => !/hidden|checkbox|radio|submit|button/i.test(attr(el, 'type') || 'text'));
if (!field) return JSON.stringify({ ok: false, reason: 'no-input' });
field.focus();
const desc = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
if (desc && desc.set) desc.set.call(field, value); else field.value = value;
field.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }));
field.dispatchEvent(new Event('change', { bubbles: true }));
const button = Array.from(document.querySelectorAll('div[role=button],button')).filter(vis)
  .find((el) => /^(continue|submit|next)$/i.test((el.innerText || '').trim()));
if (button) button.click();
return JSON.stringify({ ok: true, button: button ? (button.innerText || '').trim() : '' });
"""

PAGE_TOKENS_JS = r"""
const html = document.documentElement.innerHTML;
const grab = (re) => { const m = html.match(re); return m ? m[1] : ''; };
return JSON.stringify({
  dtsg: grab(/"DTSGInitialData"[^}]*"token":"([^"]+)"/) || grab(/name="fb_dtsg" value="([^"]+)"/),
  lsd: grab(/"LSD"[^}]*"token":"([^"]+)"/) || grab(/name="lsd" value="([^"]+)"/),
  uid: (document.cookie.match(/c_user=(\d+)/) || [])[1] || '',
});
"""

TWOFA_GRAPHQL_JS = r"""
const done = arguments[arguments.length - 1];
const payload = arguments[0] || {};
const body = new URLSearchParams({
  av: payload.uid, __user: payload.uid, __a: '1',
  fb_dtsg: payload.dtsg, lsd: payload.lsd,
  fb_api_caller_class: 'RelayModern',
  fb_api_req_friendly_name: payload.name,
  variables: JSON.stringify(payload.variables),
  doc_id: payload.doc_id,
});
fetch('https://accountscenter.facebook.com/api/graphql/', {
  method: 'POST',
  headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  body: body.toString(),
  credentials: 'include',
}).then((r) => r.text().then((text) => done(JSON.stringify({
  status: r.status, date: r.headers.get('Date'), body: text,
})))).catch((e) => done(JSON.stringify({ error: String(e) })));
"""

TWOFA_GENERATE_DOC = "9837172312995248"
TWOFA_ENABLE_DOC = "29164158613231327"


def _graphql_reply(wd, tokens, name, doc_id, variables):
    payload = {
        "uid": tokens.get("uid"), "dtsg": tokens.get("dtsg"), "lsd": tokens.get("lsd"),
        "name": name, "doc_id": doc_id, "variables": variables,
    }
    try:
        raw = wd.execute_async(TWOFA_GRAPHQL_JS, [payload], timeout=40)
        data = json.loads(raw or "{}")
    except Exception as exc:
        log(f"[!] 2fa: graphql {name} failed {type(exc).__name__}: {str(exc)[:120]}")
        return None, None
    body = str(data.get("body") or "")
    if body.startswith("for (;;);"):
        body = body[len("for (;;);"):]
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        log(f"[!] 2fa: graphql {name} bad reply {body[:140]!r}")
        return None, None
    server_time = None
    if data.get("date"):
        try:
            server_time = email_utils.parsedate_to_datetime(data["date"]).timestamp()
        except Exception:
            server_time = None
    return parsed, server_time


def graphql_enroll_twofa(wd, password=""):
    """Enable the authenticator app through the accounts-center GraphQL mutations."""
    try:
        tokens = json.loads(wd.execute(PAGE_TOKENS_JS) or "{}")
    except Exception:
        tokens = {}
    if not (tokens.get("dtsg") and tokens.get("uid")):
        log("[!] 2fa: no fb_dtsg on the page")
        return ""
    client_id = str(uuid.uuid4())
    base = {"actor_id": tokens["uid"], "account_id": tokens["uid"],
            "account_type": "FACEBOOK", "device_id": "device_id_fetch_datr",
            "fdid": "device_id_fetch_datr"}
    generated, server_time = _graphql_reply(
        wd, tokens, "useFXSettingsTwoFactorGenerateTOTPKeyMutation", TWOFA_GENERATE_DOC,
        {"input": dict(base, client_mutation_id=client_id)})
    if not generated:
        return ""
    node = ((generated.get("data") or {}).get("xfb_two_factor_generate_totp_key") or {})
    if generated.get("errors"):
        errors = generated["errors"]
        log(f"[!] 2fa: generate error {str(errors[0].get('summary') or errors[0].get('message'))[:140]}")
        return ""
    if not node.get("success"):
        log(f"[!] 2fa: generate refused {(node.get('error_message') or 'unknown')[:120]}")
        return ""
    secret = str(((node.get("totp_key") or {}).get("key_text")) or "").replace(" ", "").upper()
    if not secret:
        log("[!] 2fa: no setup key in the reply")
        return ""
    log(f"[*] 2fa: setup key from facebook ({len(secret)} chars)")
    code = totp(secret, server_time)
    enabled, _ = _graphql_reply(
        wd, tokens, "useFXSettingsTwoFactorEnableTOTPMutation", TWOFA_ENABLE_DOC,
        {"input": dict(base, client_mutation_id=str(uuid.uuid4()), verification_code=code)})
    if not enabled:
        return ""
    node = ((enabled.get("data") or {}).get("xfb_two_factor_enable_totp") or {})
    if enabled.get("errors"):
        errors = enabled["errors"]
        log(f"[!] 2fa: enable error {str(errors[0].get('summary') or errors[0].get('message'))[:140]}")
        return ""
    if node.get("success"):
        log("[+] 2fa: authenticator app enabled")
        return secret
    log(f"[!] 2fa: enable refused {(node.get('error_message') or 'unknown')[:120]}")
    return ""


def pass_checkpoint(wd, cfg, deadline, password=""):
    """Clear facebook's human checkpoint (image captcha) when it blocks settings."""
    rounds = 0
    while time.time() < deadline:
        try:
            state = json.loads(wd.execute(CHECKPOINT_PROBE_JS) or "{}")
        except Exception:
            state = {}
        url = str(state.get("url") or "")
        if "checkpoint" not in url.lower():
            return True
        text = str(state.get("text") or "")
        log(f"[*] 2fa: checkpoint · {text[:100]!r}")
        if state.get("captcha") and state.get("input"):
            rounds += 1
            if rounds > 6:
                break
            image = ""
            try:
                image = wd.execute_async(CAPTCHA_GRAB_JS, timeout=25) or ""
            except Exception:
                image = ""
            answer = solve_captcha(image, cfg) if image else ""
            if not answer:
                log("[!] 2fa: captcha could not be solved")
                return False
            try:
                filled = wd.execute(CAPTCHA_FILL_JS, [answer])
            except Exception as exc:
                filled = f"{type(exc).__name__}: {exc}"
            log(f"[*] 2fa: captcha answer {answer!r} -> {str(filled)[:120]}")
            time.sleep(8)
            continue
        if state.get("go"):
            try:
                wd.execute("""const els = document.querySelectorAll('div[role=button],button');
                  for (const el of els) {
                    const box = el.getBoundingClientRect();
                    if (box.width > 0 && /^continue$/i.test((el.innerText || '').trim())) {
                      el.click(); return 1;
                    }
                  }
                  return 0;""")
            except Exception:
                pass
            time.sleep(4)
            continue
        time.sleep(4)
    try:
        return "checkpoint" not in (wd.url() or "").lower()
    except Exception:
        return False


def enroll_twofa(wd, password="", cfg=None):
    """Turn on the authenticator app for real; return the secret only once FB confirms it."""
    cfg = cfg or load_config()
    log("[*] 2fa: enrolling the authenticator app")
    try:
        wd.nav(TWOFA_URLS[0])
    except Exception as exc:
        log(f"[!] 2fa: nav failed {type(exc).__name__}: {str(exc)[:120]}")
    if not pass_checkpoint(wd, cfg, time.time() + 150, password):
        log("[!] 2fa: checkpoint would not clear")
        return ""
    secret = graphql_enroll_twofa(wd, password)
    if secret:
        return secret
    log("[*] 2fa: falling back to the settings dialog")
    clicked_setup = False
    secret = ""
    submitted_at = 0.0
    deadline = time.time() + 90

    while time.time() < deadline:
        try:
            raw = wd.execute(TWOFA_PROBE_JS)
            state = json.loads(raw) if raw else {}
        except Exception:
            state = {}
        url = str(state.get("url") or "")
        text = str(state.get("text") or "")
        if "checkpoint" in url.lower():
            log(f"[!] 2fa: checkpoint while opening settings ({url[:90]})")
            log("[!] 2fa: facebook restricts security settings on fresh accounts")
            return ""
        log(f"[*] 2fa: page {url[:90]} · {text[:120]!r} · "
            f"buttons {str(state.get('buttons'))[:160]}")
        if state.get("success") and secret:
            log("[+] 2fa: authenticator app enabled")
            return secret
        found = str(state.get("secret") or "")
        if found and len(found) >= 16:
            secret = found
            log(f"[*] 2fa: setup key found ({len(secret)} chars)")
        inputs = state.get("inputs") or []
        has_password = any(str(item.get("type")) == "password" for item in inputs)
        if has_password and password:
            try:
                wd.execute(TWOFA_FILL_JS, [password])
            except Exception:
                pass
            time.sleep(2)
            continue
        if secret and not inputs:
            for label in ("can't scan", "cannot scan", "setup key", "enter key", "manual"):
                try:
                    hit = wd.execute(TWOFA_CLICK_JS, [label])
                except Exception:
                    hit = ""
                if hit:
                    log(f"[*] 2fa: revealed key via {str(hit)[:60]!r}")
                    break
        if not secret:
            for label in ("authentication app", "set up", "add", "turn on", "two-factor"):
                try:
                    hit = wd.execute(TWOFA_CLICK_JS, [label])
                except Exception:
                    hit = ""
                if hit:
                    log(f"[*] 2fa: clicked {str(hit)[:60]!r}")
                    clicked_setup = True
                    break
            if clicked_setup:
                time.sleep(2)
                continue
        if secret and inputs and time.time() - submitted_at > 12:
            code = totp(secret)
            try:
                filled = json.loads(wd.execute(TWOFA_FILL_JS, [code]) or "{}")
            except Exception as exc:
                filled = {}
                log(f"[!] 2fa: fill failed {type(exc).__name__}: {str(exc)[:100]}")
            log(f"[*] 2fa: submitted code {code} -> {str(filled)[:120]}")
            submitted_at = time.time()
            time.sleep(3)
            continue
        time.sleep(1.5)
    log("[!] 2fa: enrollment did not complete")
    return ""


def retry_twofa(cfg=None):
    """Try to finish 2fa for saved facebook accounts that have no key yet."""
    cfg = cfg or load_config()
    target = asset_path(platform_xlsx_path(cfg, "facebook"))
    rows = xlsx_reseat(xlsx_read(target), XLSX_HEADER)
    if len(rows) <= 1:
        log("[!] 2fa retry: no accounts in the workbook")
        return 0
    enabled = 0
    engine = choose_engine(cfg)
    proc, base, handle = start_driver(engine)
    try:
        for row in rows[1:]:
            uid, password = str(row[0] or ""), str(row[1] or "")
            if not uid.isdigit() or str(row[2] or "").strip():
                continue
            jar = {}
            for part in str(row[3] or "").split(";"):
                name, sep, value = part.strip().partition("=")
                if name and sep:
                    jar[name.strip()] = value.strip()
            if not jar.get("c_user"):
                continue
            log("")
            log(f"[*] 2fa retry {uid}")
            wd = WD(base, engine)
            try:
                wd.new_session()
                wd.nav("https://www.facebook.com/")
                time.sleep(1.5)
                for name, value in jar.items():
                    wd._req("POST", wd._s("/cookie"), {
                        "cookie": {"name": name, "value": value,
                                   "domain": ".facebook.com", "path": "/"}}, timeout=10)
                wd.nav(TWOFA_URLS[0])
                if not pass_checkpoint(wd, cfg, time.time() + 120, password):
                    log("[!] 2fa retry: checkpoint still blocks this account")
                    continue
                secret = graphql_enroll_twofa(wd, password)
                if secret:
                    row[2] = secret
                    enabled += 1
                    xlsx_write(target, rows)
                    log(f"[+] 2fa retry: key saved for {uid}")
            except Exception as exc:
                log(f"[!] 2fa retry: {type(exc).__name__}: {str(exc)[:120]}")
            finally:
                try:
                    wd.quit()
                except Exception:
                    pass
    finally:
        stop_process_group(proc)
        try:
            handle.close()
        except Exception:
            pass
    log(f"[*] 2fa retry done: {enabled} enabled")
    return enabled


ERROR_SIGNS = (
    "couldn't create your account",
    "couldn’t create your account",
    "we couldn't create",
    "email address may be invalid",
    "email address is invalid",
    "something went wrong",
    "an error occurred during your registration",
    "please try again later",
    "we limit how often",
    "too many attempts",
)


def read_body(wd):
    try:
        return wd.body().lower()
    except Exception:
        return ""


def page_error(body):
    for sign in ERROR_SIGNS:
        if sign in body:
            return sign
    return ""


def register_account(mailbox, password, first, last, sex, dob, interactive=True, otp_timeout=240,
                     confirm_mode="landed", engine="auto", lane="fb0", twofa_enroll=False):
    proc = handle = wd = None
    uid = ""
    temp_profile = ""
    engine = choose_engine({"engine": engine})
    t0 = time.time()

    def phase(label):
        log(f"[*] {label} {time.time() - t0:.1f}s")

    def finish(uid_value, status_value, cookie_map):
        twofa_secret = ""
        if twofa_enroll and uid_value and status_value == "confirmed":
            try:
                twofa_secret = enroll_twofa(wd, password)
            except Exception as exc:
                log(f"[!] 2fa: {type(exc).__name__}: {str(exc)[:140]}")
        return uid_value, status_value, cookie_map, twofa_secret

    try:
        log(f"[*] engine {engine}")
        proc, base, handle = start_driver(engine)
        phase("driver up")
        wd = WD(base, engine, lane=lane)
        temp_profile = os.path.join(CHROME_HOME, f"reg_{int(time.time())}_{random.randint(1000, 9999)}")
        temp_cache = os.path.join(temp_profile, "cache")
        os.makedirs(temp_cache, exist_ok=True)
        form_ready = False

        def fresh_browser():
            nonlocal proc, handle, base, wd
            try:
                if wd is not None:
                    wd.quit()
            except Exception:
                pass
            if proc is None or proc.poll() is not None:
                if handle is not None:
                    try:
                        handle.close()
                    except Exception:
                        pass
                proc, base, handle = start_driver(engine)
            wd = WD(base, engine, lane=lane)
            wd.new_session(profile=temp_profile, cache=temp_cache)
            return wd

        fresh_browser()
        phase("session ready")
        log("[*] cleared old facebook cookies")
        for attempt in range(1, 4):
            if not wd.alive():
                log("[*] browser session dead, rebuilding")
                fresh_browser()
            log(f"[*] opening {REG_URL} (try {attempt}/3)")
            try:
                wd.nav(REG_URL)
            except Exception as exc:
                log(f"[!] nav error: {type(exc).__name__}: {str(exc)[:160]}")
                if session_dead(exc):
                    try:
                        fresh_browser()
                        wd.nav(REG_URL)
                    except Exception as exc2:
                        log(f"[!] nav retry failed: {type(exc2).__name__}: {str(exc2)[:160]}")
            try:
                if wd.find('input[autocomplete="given-name"]', timeout=50):
                    form_ready = True
                    phase("form ready")
                    break
            except Exception as exc:
                log(f"[!] wait error: {str(exc)[:160]}")
                try:
                    fresh_browser()
                    wd.nav(REG_URL)
                except Exception:
                    pass
            url = wd.url()
            body = read_body(wd)
            state = wd.ready_state()
            log(f"[!] form not rendered url={url[:90]} state={state[:100]} body={body[:120]!r}")
            if "chrome-error" in url or "chrome-error" in state:
                log("[!] chromium error page - page never loaded (flags/binary issue)")
            if "login" in url.lower() or "checkpoint" in url.lower():
                try:
                    wd._req("DELETE", wd._s("/cookie"), timeout=10)
                except Exception:
                    pass
            time.sleep(1.5)
        if not form_ready:
            raise RuntimeError("registration form never rendered")
        fill_form(wd, first, last, mailbox.email, password, sex, dob)
        phase("form filled")
        log("[*] submitting form")
        try:
            if not wd.execute(SUBMIT_JS):
                wd.click_visible(SUBMIT_XPATH, using="xpath", timeout=12)
        except Exception:
            pass
        phase("submitted")

        fast = (confirm_mode or "landed") == "landed"
        confirm_seen = False
        for submit_try in range(3):
            if submit_try:
                log(f"[*] submit did not advance, retrying ({submit_try}/2)")
                try:
                    wd.click_visible(SUBMIT_XPATH, using="xpath", timeout=10)
                except Exception:
                    try:
                        wd.execute(SUBMIT_JS)
                    except Exception:
                        pass
            settle = time.time() + (6 if submit_try else 4)
            advanced = False
            while time.time() < settle:
                if wd.cookie_dict().get("c_user") or on_confirm_page(wd):
                    advanced = True
                    break
                if page_error(read_body(wd)):
                    advanced = True
                    break
                time.sleep(0.5)
            if advanced:
                break
        deadline = time.time() + (40 if fast else 75)
        tick = 0
        while time.time() < deadline:
            tick += 1
            if tick % 20 == 0 and not wd.alive():
                raise RuntimeError("browser session died after submit")
            cookies = wd.cookie_dict()
            if cookies.get("c_user"):
                url = wd.url().lower()
                if ("/reg" not in url and "/r.php" not in url
                        and "confirmemail" not in url and not on_confirm_page(wd)):
                    uid = cookies["c_user"]
                    phase(f"uid {uid} landed")
                    return finish(uid, "created", cookies)
            if tick % 4 == 0:
                url = wd.url().lower()
                body = read_body(wd)
                if page_error(body):
                    raise RuntimeError(f"signup rejected: {page_error(body)}")
                if on_confirm_page(wd):
                    confirm_seen = True
                    # even if c_user is already set, the account is gated behind
                    # the email code until confirmed (page creation requires it)
                    break
            time.sleep(0.5)

        cookies = wd.cookie_dict()
        url = wd.url().lower()
        if (cookies.get("c_user") and "/reg" not in url and "/r.php" not in url
                and "confirmemail" not in url and not on_confirm_page(wd)):
            uid = cookies["c_user"]
            log(f"[+] uid {uid} landed")
            return finish(uid, "created", cookies)

        if not confirm_seen and not on_confirm_page(wd):
            raise RuntimeError(f"signup did not advance (url={url[:80]})")

        uid, status = complete_confirmation(wd, mailbox, otp_timeout, interactive)
        return finish(uid, status, wd.cookie_dict())
    except Exception as exc:
        log(f"[!] registration error: {type(exc).__name__}: {exc}")
        rotate_mail_provider()
        if wd and not ANDROID_EMBEDDED:
            wd.screenshot(os.path.join(FOLDER_PATH, f"fail_{int(time.time())}.png"))
        return finish(uid, "failed", {})
    finally:
        if wd:
            wd.quit()
        if proc:
            stop_process_group(proc)
        if handle:
            try:
                handle.close()
            except Exception:
                pass
        if temp_profile:
            shutil.rmtree(temp_profile, ignore_errors=True)

# ------------------------------------------------------------------ instagram
IG_REG_URL = "https://www.instagram.com/accounts/emailsignup/"
IG_CHECKPOINT_MARKERS = (
    "we suspect automated",
    "automated behavior",
    "confirm it's you",
    "confirm it’s you",
    "challenge_required",
    "checkpoint",
    "please wait a few minutes",
    "try again later",
    "help us confirm",
    "unusual activity",
    "we detected suspicious",
    "temporarily blocked",
    "sorry, something went wrong",
    "please try again",
)

IG_FILL_JS = r"""
const payload = arguments[0] || {};
const set = (el, value) => {
  if (!el) return false;
  try { el.focus(); } catch (e) {}
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const desc = Object.getOwnPropertyDescriptor(proto, 'value');
  if (desc && desc.set) desc.set.call(el, value); else el.value = value;
  el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
  try { el.dispatchEvent(new FocusEvent('blur', { bubbles: true })); } catch (e) {}
  return String(el.value) === String(value);
};
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const textInputs = [...document.querySelectorAll('input[type="text"], input:not([type])')]
  .filter(vis)
  .filter((el) => !(el.getAttribute('role') || '').includes('combobox'));
const byAria = (needle) => [...document.querySelectorAll('input')].filter(vis)
  .find((el) => (el.getAttribute('aria-label') || '').toLowerCase().includes(needle));
const fields = {
  email: byAria('email') || byAria('mobile') || textInputs[0] || null,
  fullname: byAria('full name') || textInputs[1] || null,
  username: byAria('username') || [...document.querySelectorAll('input[type="search"]')].filter(vis)[0] || null,
  password: [...document.querySelectorAll('input[type="password"]')].filter(vis)[0] || null
};
const results = {};
for (const key of Object.keys(fields)) {
  results[key] = fields[key] ? (payload[key] !== undefined ? set(fields[key], payload[key]) : true) : false;
}
const values = {};
for (const key of Object.keys(fields)) values[key] = fields[key] ? String(fields[key].value || '') : '';
return { fields: results, values: values };
"""

IG_SUBMIT_JS = r"""
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const labels = ['sign up', 'next', 'continue', 'create account', 'submit'];
const button = [...document.querySelectorAll('button[type="submit"], button, [role="button"]')]
  .filter(vis)
  .find((e) => {
    const text = (e.innerText || '').trim().toLowerCase();
    return e.matches('button[type="submit"]') || labels.includes(text);
  });
if (!button) return false;
button.click();
return true;
"""

IG_BIRTHDAY_JS = r"""
const done = arguments[arguments.length - 1];
const payload = arguments[0] || {};
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const fire = (el) => {
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
    const C = type.startsWith('pointer') ? PointerEvent : MouseEvent;
    el.dispatchEvent(new C(type, { bubbles: true, cancelable: true, view: window, button: 0 }));
  }
};
const comboFor = (label) => {
  const want = label.toLowerCase();
  return [...document.querySelectorAll('[aria-label]')].find(
    (e) => (e.getAttribute('aria-label') || '').toLowerCase() === want);
};
const pick = (label, want) => new Promise((resolve) => {
  const t0 = Date.now();
  let openedAt = 0;
  let opens = 0;
  const attempt = () => {
    const combo = comboFor(label);
    if (!combo) {
      if (Date.now() - t0 > 2500) return resolve(false);
      return setTimeout(attempt, 100);
    }
    const nvis = [...document.querySelectorAll('[role=option]')].filter(vis).length;
    const expanded = combo.getAttribute('aria-expanded') === 'true';
    if (!openedAt || (!expanded && nvis === 0 && Date.now() - openedAt > 700 && opens < 3)) {
      openedAt = Date.now();
      opens += 1;
      fire(combo);
    }
    const option = [...document.querySelectorAll('[role=option]')].filter(vis)
      .find((o) => (o.innerText || '').trim() === String(want));
    if (option) { fire(option); return resolve(true); }
    if (Date.now() - t0 > 3500) return resolve(false);
    setTimeout(attempt, 100);
  };
  setTimeout(attempt, 100);
});
(async () => {
  const results = {};
  results.month = await pick('Select Month', payload.month);
  results.day = await pick('Select Day', payload.day);
  results.year = await pick('Select Year', payload.year);
  done(results);
})();
"""

IG_CODE_JS = r"""
const value = String(arguments[0] || '').replace(/\D/g, '');
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const inputs = [...document.querySelectorAll('input')].filter(vis);
const matched = inputs.filter((el) => {
  const hay = ((el.getAttribute('aria-label') || '') + ' '
    + (el.getAttribute('placeholder') || '') + ' '
    + (el.getAttribute('name') || '')).toLowerCase();
  return hay.includes('code')
    || (el.getAttribute('autocomplete') || '') === 'one-time-code'
    || (el.getAttribute('inputmode') || '') === 'numeric'
    || (el.getAttribute('type') || '') === 'tel';
});
const typed = inputs.filter((el) =>
  ['text', 'search', 'tel', 'number'].includes(el.getAttribute('type') || 'text'));
const cand = matched.length ? matched : typed.slice(-1);
const set = (el, text) => {
  el.focus();
  const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  if (desc && desc.set) desc.set.call(el, text); else el.value = text;
  el.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: text.slice(-1) }));
  el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
  el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: text.slice(-1) }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
};
const single = cand.filter((el) => (el.getAttribute('maxlength') || '') === '1');
if (single.length > 1 && single.length >= value.length) {
  for (let i = 0; i < value.length; i += 1) {
    single[i].focus();
    set(single[i], value[i]);
  }
} else if (cand[0]) {
  cand[0].focus();
  set(cand[0], value);
}
const filled = single.length > 1
  ? single.map((el) => String(el.value || '')).join('')
  : (cand[0] ? String(cand[0].value || '') : '');
const labels = ['continue', 'next', 'confirm', 'submit', 'verify'];
const button = [...document.querySelectorAll('button, [role="button"]')].filter(vis)
  .find((e) => labels.includes((e.innerText || '').trim().toLowerCase()));
return { found: cand.length, filled: filled, button: button ? (button.innerText || '').trim() : '' };
"""

IG_CODE_SUBMIT_JS = r"""
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const labels = ['continue', 'next', 'confirm', 'submit', 'verify'];
const button = [...document.querySelectorAll('button, [role="button"]')].filter(vis)
  .find((e) => labels.includes((e.innerText || '').trim().toLowerCase()));
if (!button) return false;
button.click();
return true;
"""

IG_RESEND_JS = r"""
const vis = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const words = ['resend', 'new code', 'send again', 'try again'];
const link = [...document.querySelectorAll('button, [role="button"], a, span, div')]
  .filter(vis)
  .find((e) => {
    const text = (e.innerText || '').trim().toLowerCase();
    return text.length < 40 && words.some((word) => text.includes(word));
  });
if (!link) return false;
link.click();
return true;
"""


def instagram_username(first, last):
    base = re.sub(r"[^a-z0-9._]", "", f"{first}.{last}".lower())
    base = re.sub(r"\.{2,}", ".", base).strip("._")
    if len(base) < 3:
        base = "user" + base
    return (base + str(random.randint(10, 999)))[:30].strip("._")


def _ig_body(wd):
    try:
        return (wd.body() or "").lower()
    except Exception:
        return ""


def _ig_checkpoint(wd):
    body = _ig_body(wd)
    for marker in IG_CHECKPOINT_MARKERS:
        if marker in body:
            return marker
    return ""


def _ig_session(cookies):
    if cookies.get("ds_user_id") or (cookies.get("sessionid") and cookies.get("sessionid") != "0"):
        return cookies.get("ds_user_id") or ""
    return ""


def fill_instagram(wd, email, fullname, username, password):
    filled = wd._req(
        "POST", wd._s("/execute/sync"),
        {"script": IG_FILL_JS, "args": [{
            "email": email,
            "fullname": fullname,
            "username": username,
            "password": password,
        }]},
        timeout=25,
    ).get("value") or {}
    fields = filled.get("fields") or {}
    values = filled.get("values") or {}
    if fields.get("email") and email not in (values.get("email") or ""):
        raise RuntimeError("instagram email field did not take")
    if fields.get("username") and username not in (values.get("username") or ""):
        raise RuntimeError("instagram username field did not take")
    if fields.get("password") and password not in (values.get("password") or ""):
        raise RuntimeError("instagram password field did not take")
    return fields


def _ig_submit(wd):
    try:
        if wd.execute(IG_SUBMIT_JS):
            return True
    except Exception:
        pass
    try:
        wd.click_visible('button[type="submit"]', timeout=8)
        return True
    except Exception:
        return False


def _ig_birthday(wd, dob):
    try:
        picked = wd.execute_async(IG_BIRTHDAY_JS, [{
            "month": MONTHS[max(0, min(11, int(dob["month"]) - 1))],
            "day": str(dob["day"]),
            "year": str(dob["year"]),
        }]) or {}
    except Exception:
        return False
    if not picked:
        return False
    log(f"[*] instagram birthday {dob['day']}/{MONTHS[max(0, min(11, int(dob['month']) - 1))]}/{dob['year']}")
    time.sleep(0.4)
    _ig_submit(wd)
    return True


def _ig_enter_code(wd, code):
    try:
        result = wd.execute(IG_CODE_JS, [code]) or {}
    except Exception as exc:
        log(f"[!] code fill error: {type(exc).__name__}: {str(exc)[:120]}")
        return False
    filled = str(result.get("filled") or "")
    log(f"[*] code field {result.get('found', 0)} · value {filled!r} · "
        f"button {result.get('button', '')!r}")
    if not filled:
        return False
    time.sleep(0.6)
    try:
        clicked = wd.execute(IG_CODE_SUBMIT_JS)
    except Exception:
        clicked = False
    if not clicked:
        try:
            wd.press([ENTER])
        except Exception:
            pass
    time.sleep(1.2)
    return True


def register_instagram(mailbox, password, first, last, dob, otp_timeout=240, engine="auto", lane="fb0"):
    proc = handle = wd = None
    uid = ""
    username = instagram_username(first, last)
    temp_profile = ""
    engine = choose_engine({"engine": engine})
    t0 = time.time()

    def phase(label):
        log(f"[*] {label} {time.time() - t0:.1f}s")

    try:
        log(f"[*] engine {engine}")
        proc, base, handle = start_driver(engine)
        phase("driver up")
        wd = WD(base, engine, lane=lane)
        temp_profile = os.path.join(CHROME_HOME, f"ig_{int(time.time())}_{random.randint(1000, 9999)}")
        temp_cache = os.path.join(temp_profile, "cache")
        os.makedirs(temp_cache, exist_ok=True)

        def fresh_browser():
            nonlocal proc, handle, base, wd
            try:
                if wd is not None:
                    wd.quit()
            except Exception:
                pass
            if proc is None or proc.poll() is not None:
                if handle is not None:
                    try:
                        handle.close()
                    except Exception:
                        pass
                proc, base, handle = start_driver(engine)
            wd = WD(base, engine, lane=lane)
            wd.new_session(profile=temp_profile, cache=temp_cache)
            return wd

        fresh_browser()
        phase("session ready")
        form_ready = False
        for attempt in range(1, 4):
            if not wd.alive():
                fresh_browser()
            log(f"[*] opening {IG_REG_URL} (try {attempt}/3)")
            try:
                wd.nav(IG_REG_URL)
            except Exception as exc:
                log(f"[!] nav error: {type(exc).__name__}: {str(exc)[:160]}")
            try:
                ready = (wd.find('input[type="password"]', timeout=45)
                         or wd.find('input[type="search"]', timeout=5))
                if ready:
                    form_ready = True
                    phase("form ready")
                    break
            except Exception:
                pass
            url = wd.url()
            body = _ig_body(wd)
            log(f"[!] signup form not rendered url={url[:90]} body={body[:100]!r}")
            time.sleep(1.5)
        if not form_ready:
            raise RuntimeError("instagram signup form never rendered")

        fields = fill_instagram(wd, mailbox.email, f"{first} {last}", username, password)
        if not fields.get("username") or not fields.get("password"):
            log("[*] staged signup, sending email first")
            if not _ig_submit(wd):
                raise RuntimeError("instagram signup button not found")
            for _ in range(20):
                time.sleep(1)
                try:
                    if wd.find('input[name="username"]', timeout=1):
                        break
                except Exception:
                    pass
            fill_instagram(wd, mailbox.email, f"{first} {last}", username, password)
        phase("form filled")
        if not _ig_submit(wd):
            raise RuntimeError("instagram signup button not found")
        phase("submitted")

        deadline = time.time() + max(90, int(otp_timeout))
        birthday_done = False
        code_sent = 0
        code_at = 0.0
        while time.time() < deadline:
            if not wd.alive():
                raise RuntimeError("browser session died after signup")
            cookies = wd.cookie_dict()
            ig_uid = _ig_session(cookies)
            if ig_uid:
                phase(f"uid {ig_uid} landed")
                return ig_uid, "created", cookies, username
            checkpoint = _ig_checkpoint(wd)
            if checkpoint:
                raise RuntimeError(f"instagram checkpoint: {checkpoint}")
            if not birthday_done and _ig_birthday(wd, dob):
                birthday_done = True
                phase("birthday step")
                continue
            body = _ig_body(wd)
            wants_code = ("confirmation code" in body or "security code" in body
                          or "confirm your email" in body or "we sent a code" in body
                          or "check your email" in body)
            if wants_code:
                if code_sent == 0:
                    code_sent = 1
                    phase("waiting for email code")
                    code = wait_code(mailbox, mailbox.email, timeout=otp_timeout)
                    if code and _ig_enter_code(wd, code):
                        code_at = time.time()
                        phase("code entered")
                    continue
                rejected = any(word in body for word in
                               ("incorrect", "wrong", "expired", "didn't work", "did not work"))
                if rejected and code_at and time.time() - code_at > 20 and code_sent < 2:
                    if wd.execute(IG_RESEND_JS):
                        log("[*] requested a new instagram code")
                    time.sleep(2)
                    code_sent = 2
                    code = wait_code(mailbox, mailbox.email, timeout=otp_timeout)
                    if code and _ig_enter_code(wd, code):
                        code_at = time.time()
                        phase("second code entered")
                    continue
            time.sleep(1.5)

        cookies = wd.cookie_dict()
        ig_uid = _ig_session(cookies)
        if ig_uid:
            return ig_uid, "created", cookies, username
        if _ig_checkpoint(wd):
            raise RuntimeError(f"instagram checkpoint: {_ig_checkpoint(wd)}")
        raise RuntimeError(f"instagram signup did not complete (url={wd.url()[:80]})")
    except Exception as exc:
        log(f"[!] instagram error: {type(exc).__name__}: {exc}")
        if wd and not ANDROID_EMBEDDED:
            try:
                wd.screenshot(os.path.join(FOLDER_PATH, f"ig_fail_{int(time.time())}.png"))
            except Exception:
                pass
        return uid, "failed", {}, username
    finally:
        if wd:
            wd.quit()
        if proc:
            stop_process_group(proc)
        if handle:
            try:
                handle.close()
            except Exception:
                pass
        if temp_profile:
            shutil.rmtree(temp_profile, ignore_errors=True)


def quick_create_instagram(cfg, target, shared_password="", lane="fb0"):
    apply_runtime(cfg)
    lane = str(lane or "fb0")
    set_log_prefix("[%s] " % lane if lane != "fb0" else "[ig] ")
    target = max(0, int(target))
    if target <= 0:
        return {"platform": "instagram", "made": 0, "target": 0, "confirmed": 0,
                "created": 0, "attempts": 0, "seconds": 0, "per_minute": 0, "errors": []}
    retries = max(1, int(cfg.get("reuse_attempts", 2)))
    cap = max(target * retries + 2, target)
    made = confirmed = created = attempts = misses = 0
    errors = []
    started = time.time()

    def new_mailbox():
        return start_mailbox(
            cfg.get("mail", "auto"),
            os.environ.get("CHAND_IMAP_USER", ""),
            os.environ.get("CHAND_IMAP_PASS", ""),
            os.environ.get("CHAND_IMAP_HOST", "imap.gmail.com"),
        )

    mailbox = new_mailbox()
    while made < target and attempts < cap:
        if ANDROID_EMBEDDED and _ANDROID is not None and _ANDROID.stopped():
            break
        box = mailbox
        mailbox = None
        if box is None:
            box = new_mailbox()
        try:
            box = box.resolve()
        except Exception as exc:
            misses += 1
            errors.append(f"inbox: {type(exc).__name__}: {exc}")
            log(f"  {paint('inbox error', Palette.CLAY)} {exc}")
            time.sleep(min(15, 2 * misses))
            continue
        if box is None:
            misses += 1
            errors.append("inbox provider returned no mailbox")
            time.sleep(min(15, 2 * misses))
            continue
        first, last, sex, dob = pick_identity()
        password = shared_password or random_password()
        uid = ""
        status = "failed"
        cookies = {}
        username = ""
        for try_index in range(retries):
            if made >= target or attempts >= cap:
                break
            attempts += 1
            log("")
            log(rule())
            log(f"  {paint(f'[{made + 1}/{target}]', Palette.MUTED)} attempt {attempts}/{cap}")
            log(field("inbox", box.email))
            log(field("name", f"{first} {last}"))
            if try_index:
                log(f"  {paint('retry', Palette.SAND)} clean session, same inbox")
            try:
                uid, status, cookies, username = register_instagram(
                    box, password, first, last, dob,
                    otp_timeout=int(cfg.get("otp_timeout", 240)),
                    engine=cfg.get("engine", "auto"), lane=lane,
                )
            except KeyboardInterrupt:
                made = target
                break
            except Exception as exc:
                uid, status, cookies = "", "failed", {}
                errors.append(f"attempt {attempts}: {type(exc).__name__}: {exc}")
                log(f"  {paint('error', Palette.CLAY)} "
                    f"{paint(type(exc).__name__ + ': ' + str(exc), Palette.MUTED)}")
            if uid:
                break
        status = save_account(box, password, first, last, uid, status, cookies, cfg,
                              platform="instagram", username=username)
        if uid:
            made += 1
            if status == "confirmed":
                confirmed += 1
            if status == "created":
                created += 1
            misses = 0
            log(f"  {paint(f'[{made}/{target}]', Palette.MOSS)} landed "
                f"{paint(uid, Palette.BONE)} · @{username}")
        else:
            misses += 1
            errors.append(f"attempt {attempts}: instagram signup failed")
            log(f"  {paint('miss', Palette.CLAY)} no session, backing off")
            if made < target:
                wait = min(30, 2 * misses)
                time.sleep(wait)
        if made < target and attempts < cap:
            mailbox = new_mailbox()

    elapsed = max(1, round(time.time() - started))
    result = {
        "platform": "instagram",
        "lane": lane,
        "made": made,
        "confirmed": confirmed,
        "created": created,
        "target": target,
        "attempts": attempts,
        "seconds": elapsed,
        "per_minute": round(made / elapsed * 60, 1) if made else 0,
        "errors": errors,
    }
    log(f"  {paint('run done', Palette.MOSS)} {made}/{target} in {elapsed}s")
    return result


def instagram_create(cfg):
    print()
    print(section("instagram maker", "temp inbox · instagram signup · records on"))
    print(rule())
    target = ask_int("how many instagram accounts", int(cfg.get("count", 1)), 1, 10000)
    shared_password = ask("password for all (blank = random each)")
    lanes = max(1, min(6, int(cfg.get("instances", 1) or 1)))
    lanes = min(lanes, target)
    print(
        f"  {paint(str(target), Palette.BONE)} instagram · "
        f"{paint(str(lanes) + ' lane(s)', Palette.MOSS)} · "
        f"{paint(platform_xlsx_path(cfg, 'instagram'), Palette.MUTED)}"
    )
    result = quick_create_multi(cfg, target, shared_password, "instagram", lanes)
    print()
    print(rule())
    summary = "%s/%s accounts" % (result["made"], result["target"])
    print(
        f"  {paint('done', Palette.MOSS)}  {paint(summary, Palette.BONE)}"
        f"  {paint(str(result['attempts']) + ' attempts', Palette.MUTED)}"
        f"  {paint(str(result['seconds']) + 's', Palette.MUTED)}"
    )
    print(field("instagram", accounts_path("instagram")))


# ------------------------------------------------------------------ records
def show_account(record):
    if ANDROID_EMBEDDED and _ANDROID is not None:
        try:
            _ANDROID.record(record)
        except Exception:
            pass
    status = str(record.get("status") or "")
    log("")
    log(f"  {paint(f'{status:<12}', status_style(status))} "
        f"{paint(str(record.get('email') or record.get('username') or '?'), Palette.BONE)}")
    for key in ("uid", "username", "url", "fb pass", "ig pass", "2fa key", "2fa code",
                "cookie", "xlsx"):
        value = record.get(key)
        if value:
            log(field(key, str(value)))
    log("")


def save_account(mailbox, password, first, last, uid, status, cookies, cfg=None,
                 platform="facebook", username="", twofa_secret=""):
    cfg = cfg or {}
    if isinstance(cookies, dict):
        cookie_list = [
            {"name": name, "value": value}
            for name, value in cookies.items() if name
        ]
    else:
        cookie_list = [
            cookie for cookie in (cookies or [])
            if isinstance(cookie, dict) and cookie.get("name")
        ]
    items = [(cookie.get("name"), cookie.get("value") or "") for cookie in cookie_list]
    header = "; ".join(f"{name}={value}" for name, value in items)
    if isinstance(status, bool):
        status = "confirmed" if status else ("unconfirmed" if uid else "failed")
    if status not in ("confirmed", "created", "unconfirmed", "failed"):
        status = "unconfirmed" if uid else "failed"
    record = {
        "status": status,
        "platform": platform,
        "email": mailbox.email,
        "fb pass" if platform == "facebook" else "ig pass": password,
        "name": f"{first} {last}",
        "uid": str(uid or ""),
        "cookie": header,
    }
    if username:
        record["username"] = username
    if uid:
        if platform == "facebook" and cfg.get("twofa_enroll") and twofa_secret:
            record["2fa key"] = twofa_secret
            record["2fa code"] = totp(twofa_secret)
        elif platform == "facebook" and cfg.get("twofa_enroll"):
            log("[!] 2fa: not enabled on facebook, no key saved")
        if cfg.get("xlsx", True):
            target = asset_path(platform_xlsx_path(cfg, platform))
            try:
                written = xlsx_append(target, uid, password, header,
                                      record.get("2fa key", ""), XLSX_HEADER)
                record["xlsx"] = target if written else f"{target} (duplicate)"
            except Exception as exc:
                record["xlsx"] = f"failed: {type(exc).__name__}: {exc}"
                log(f"[!] xlsx append failed: {type(exc).__name__}: {exc}")
        if platform == "instagram":
            record["url"] = f"https://www.instagram.com/{username}/" if username else "https://www.instagram.com/"
        else:
            record["url"] = f"https://www.facebook.com/profile.php?id={uid}"
    show_account(record)
    return status

# ------------------------------------------------------------------ main
MAIL_POOL = ("guerrilla", "mailtm", "inboxes")
_mail_rotation = 0
_mail_lock = threading.Lock()


def rotate_mail_provider():
    global _mail_rotation
    with _mail_lock:
        _mail_rotation += 1


def mail_provider_pool(kind):
    kind = str(kind or "auto").strip().lower()
    if kind in ("", "auto", "fast", "all"):
        with _mail_lock:
            offset = _mail_rotation % len(MAIL_POOL)
        return list(MAIL_POOL[offset:] + MAIL_POOL[:offset])
    pool = []
    for name in (part.strip() for part in kind.split(",")):
        if name in MAIL_POOL and name not in pool:
            pool.append(name)
    return pool or list(MAIL_POOL)


def make_mailbox(kind, imap_user, imap_pass, imap_host):
    if imap_user and imap_pass and str(kind or "auto").strip().lower() in ("imap", "auto", ""):
        box = IMAPMail(imap_user, imap_pass, imap_host)
        if box.create():
            return box
    makers = {"mailtm": MailTM, "guerrilla": GuerrillaMail, "inboxes": Inboxes}
    for name in mail_provider_pool(kind):
        provider = makers[name]()
        try:
            if provider.create():
                log(f"[*] mail provider {name}: {provider.email}")
                return provider
        except Exception as exc:
            log(f"[!] {name} failed: {type(exc).__name__}: {str(exc)[:120]}")
    return None


def start_mailbox(kind, imap_user="", imap_pass="", imap_host="imap.gmail.com"):
    box = {}

    def work():
        try:
            box["mailbox"] = make_mailbox(kind, imap_user, imap_pass, imap_host)
        except Exception as exc:
            box["error"] = exc

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return PendingMailbox(thread, box)


class PendingMailbox:
    """Lazy mailbox: inbox creation runs in the background while the browser boots."""

    def __init__(self, thread, box):
        self._thread = thread
        self._box = box
        self._mailbox = None

    def resolve(self, timeout=120):
        if self._mailbox is not None:
            return self._mailbox
        self._thread.join(timeout)
        if self._box.get("error"):
            raise self._box["error"]
        self._mailbox = self._box.get("mailbox")
        return self._mailbox

    def __getattr__(self, name):
        mailbox = self.resolve()
        if mailbox is None:
            raise RuntimeError("no inbox provider answered")
        return getattr(mailbox, name)


def accounts_path(platform="facebook"):
    return asset_path(platform_xlsx_path(load_config(), platform))


def read_accounts(platform="facebook"):
    rows = xlsx_read(accounts_path(platform))
    if not rows:
        return []
    header = [str(value).strip().lower() for value in rows[0]]
    aliases = {"2fa key": "2fa", "cookie": "cookies", "cookie header": "cookies",
               "password": "pass"}
    header = [aliases.get(name, name) for name in header]
    records = []
    for row in rows[1:]:
        record = {}
        for index, value in enumerate(row):
            record[header[index] if index < len(header) else str(index)] = value
        if any(str(value).strip() for value in record.values()):
            records.append(record)
    return records


def account_stats():
    rows = read_accounts("facebook") + read_accounts("instagram")
    return len(rows), 0, len(rows), 0, 0


def status_style(status):
    return {
        "confirmed": Palette.MOSS,
        "created": Palette.MOSS,
        "unconfirmed": Palette.SAND,
        "failed": Palette.CLAY,
    }.get(status, Palette.BONE)


def view_accounts():
    print()
    print(section("accounts", "facebook and instagram workbooks"))
    print(rule())
    total = 0
    for platform in ("facebook", "instagram"):
        rows = read_accounts(platform)
        total += len(rows)
        print(field(platform, f"{len(rows)} rows · {accounts_path(platform)}"))
    if not total:
        print(f"  {paint('no records yet', Palette.MUTED)}")
        return
    for platform in ("facebook", "instagram"):
        rows = read_accounts(platform)
        if not rows:
            continue
        print()
        print(f"  {paint(platform, Palette.CLAY)} {paint('records', Palette.MUTED)}")
        for rec in rows[-8:]:
            uid = rec.get("uid", "")
            print()
            print(f"  {paint('recorded', Palette.MOSS)} {paint(uid or '?', Palette.BONE)}")
            if uid:
                print(field("uid", uid))
                cookie_text = rec.get("cookies", "")
                if "sessionid=" in cookie_text:
                    print(field("url", "https://www.instagram.com/"))
                elif "c_user=" in cookie_text:
                    print(field("url", f"https://www.facebook.com/profile.php?id={uid}"))
            print(field("pass", rec.get("pass", "-")))
            print(field("2fa", rec.get("2fa", "-")))
            print(field("cookies", rec.get("cookies", "-")))
        if len(rows) > 8:
            print(f"\n  {paint(f'... showing last 8 of {len(rows)}', Palette.DIM, Palette.MUTED)}")


def quick_create(cfg, target, shared_password="", lane="fb0"):
    """One GeckoView lane, one account at a time: prefetch, land, clear, repeat."""
    apply_runtime(cfg)
    lane = str(lane or "fb0")
    set_log_prefix("[%s] " % lane if lane != "fb0" else "[fb] ")
    target = max(0, int(target))
    if target <= 0:
        return {
            "made": 0, "target": 0, "confirmed": 0, "created": 0,
            "attempts": 0, "seconds": 0, "per_minute": 0, "errors": [],
        }
    retries = max(1, int(cfg.get("reuse_attempts", 2)))
    cap = max(target * retries + 2, target)
    attempts = made = confirmed = created = misses = 0
    errors = []

    def new_mailbox():
        return start_mailbox(
            cfg.get("mail", "auto"),
            os.environ.get("CHAND_IMAP_USER", ""),
            os.environ.get("CHAND_IMAP_PASS", ""),
            os.environ.get("CHAND_IMAP_HOST", "imap.gmail.com"),
        )

    def prefetch():
        try:
            return new_mailbox()
        except Exception:
            return None

    mailbox = prefetch()
    started = time.time()

    while made < target and attempts < cap:
        if ANDROID_EMBEDDED and _ANDROID is not None and _ANDROID.stopped():
            break
        box = mailbox
        mailbox = None
        if box is None:
            box = prefetch()
        if box is None:
            misses += 1
            errors.append("inbox provider unavailable")
            log(f"  {paint('inbox down', Palette.CLAY)} retrying")
            time.sleep(min(30, 2 * misses))
            continue
        try:
            box = box.resolve()
        except Exception as exc:
            misses += 1
            errors.append(f"inbox: {type(exc).__name__}: {exc}")
            log(f"  {paint('inbox error', Palette.CLAY)} {exc}")
            time.sleep(min(10, 2 * misses))
            continue
        if box is None:
            misses += 1
            errors.append("inbox provider returned no mailbox")
            log(f"  {paint('inbox empty', Palette.CLAY)} retrying")
            time.sleep(min(10, 2 * misses))
            continue
        first, last, sex, dob = pick_identity()
        password = shared_password or random_password()
        uid = ""
        status = "failed"
        cookies = {}
        twofa_secret = ""
        for try_index in range(retries):
            if made >= target or attempts >= cap:
                break
            attempts += 1
            log("")
            log(rule())
            log(f"  {paint(f'[{made + 1}/{target}]', Palette.MUTED)} attempt {attempts}/{cap}")
            log(field("inbox", box.email))
            log(field("name", f"{first} {last}"))
            log(field("password", password))
            if try_index:
                log(f"  {paint('retry', Palette.SAND)} clean session, same inbox")
            try:
                uid, status, cookies, twofa_secret = register_account(
                    box, password, first, last, sex, dob,
                    interactive=sys.stdin.isatty(),
                    otp_timeout=int(cfg.get("otp_timeout", 240)),
                    confirm_mode=cfg.get("confirm_mode", "landed"),
                    engine=cfg.get("engine", "auto"), lane=lane,
                    twofa_enroll=bool(cfg.get("twofa_enroll")),
                )
            except KeyboardInterrupt:
                log(f"\n  {paint('interrupted', Palette.MUTED)}")
                made = target
                break
            except Exception as exc:
                uid, status, cookies = "", "failed", {}
                errors.append(f"attempt {attempts}: {type(exc).__name__}: {exc}")
                log(f"  {paint('error', Palette.CLAY)} "
                    f"{paint(type(exc).__name__ + ': ' + str(exc), Palette.MUTED)}")
            if uid:
                break
        status = save_account(box, password, first, last, uid, status, cookies, cfg,
                              twofa_secret=twofa_secret)
        if uid:
            made += 1
            if status == "confirmed":
                confirmed += 1
            if status == "created":
                created += 1
            misses = 0
            log(f"  {paint(f'[{made}/{target}]', Palette.MOSS)} landed "
                f"{paint(uid, Palette.BONE)}")
        else:
            misses += 1
            errors.append(f"attempt {attempts}: registration failed")
            log(f"  {paint('miss', Palette.CLAY)} no uid, backing off")
            if made < target:
                wait = min(30, 2 * misses)
                log(f"  {paint('backoff', Palette.MUTED)} {wait}s")
                time.sleep(wait)
        if made < target and attempts < cap:
            mailbox = prefetch()

    elapsed = max(1, round(time.time() - started))
    result = {
        "platform": "facebook",
        "lane": lane,
        "made": made,
        "confirmed": confirmed,
        "created": created,
        "target": target,
        "attempts": attempts,
        "seconds": elapsed,
        "per_minute": round(made / elapsed * 60, 1) if made else 0,
        "errors": errors,
    }
    log(f"  {paint('run done', Palette.MOSS)} {made}/{target} in {elapsed}s")
    return result


def split_targets(total, workers):
    total = max(0, int(total))
    workers = max(1, int(workers))
    base, extra = divmod(total, workers)
    return [base + (1 if index < extra else 0) for index in range(workers)]


def quick_create_multi(cfg, target, shared_password="", platform="facebook", instances=1):
    """Run N isolated lanes in parallel and merge their counters."""
    target = max(0, int(target))
    instances = max(1, min(6, int(instances or 1)))
    active = min(instances, target) if target else 0
    if active <= 1:
        if platform == "instagram":
            result = quick_create_instagram(cfg, target, shared_password, lane="fb0")
        else:
            result = quick_create(cfg, target, shared_password, lane="fb0")
        result["instances"] = 1
        return result
    apply_runtime(cfg)
    chunks = split_targets(target, active)
    log(f"[*] {active} lanes · target split {(' + '.join(str(chunk) for chunk in chunks))}"
        f" · {target} accounts")
    started = time.time()
    results = []
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=active, thread_name_prefix="chand-lane") as pool:
        futures = []
        for index, chunk in enumerate(chunks):
            lane = "fb%d" % index
            if platform == "instagram":
                futures.append(pool.submit(
                    quick_create_instagram, cfg, chunk, shared_password, lane))
            else:
                futures.append(pool.submit(
                    quick_create, cfg, chunk, shared_password, lane))
        for future in futures:
            try:
                results.append(future.result())
            except Exception as exc:
                results.append({
                    "platform": platform, "made": 0, "confirmed": 0, "created": 0,
                    "target": 0, "attempts": 0, "seconds": 1,
                    "per_minute": 0,
                    "errors": ["lane crashed: %s: %s" % (type(exc).__name__, exc)],
                })
    elapsed = max(1, round(time.time() - started))
    made = sum(int(item.get("made") or 0) for item in results)
    aggregated = {
        "platform": platform,
        "instances": active,
        "made": made,
        "confirmed": sum(int(item.get("confirmed") or 0) for item in results),
        "created": sum(int(item.get("created") or 0) for item in results),
        "target": target,
        "attempts": sum(int(item.get("attempts") or 0) for item in results),
        "seconds": elapsed,
        "per_minute": round(made / elapsed * 60, 1) if made else 0,
        "errors": [str(error) for item in results for error in (item.get("errors") or [])],
        "lanes": [
            {"lane": item.get("lane", "fb%d" % index),
             "made": item.get("made", 0),
             "attempts": item.get("attempts", 0),
             "errors": item.get("errors", [])}
            for index, item in enumerate(results)
        ],
    }
    log(f"  {paint('all lanes done', Palette.MOSS)} {made}/{target} in {elapsed}s"
        f" · {aggregated['per_minute']}/min")
    return aggregated


def auto_create(cfg):
    print()
    print(section("quick create", "temp inbox · facebook · records on"))
    print(rule())
    target = ask_int("how many facebook accounts", int(cfg.get("count", 1)), 1, 10000)
    cfg["count"] = target
    save_config(cfg)
    shared_password = ask("password for all (blank = random each)")
    lanes = max(1, min(6, int(cfg.get("instances", 1) or 1)))
    lanes = min(lanes, target)
    print(
        f"  {paint(str(target), Palette.BONE)} facebook · "
        f"{paint(str(lanes) + ' lane(s)', Palette.MOSS)} · "
        f"{paint(platform_xlsx_path(cfg, 'facebook'), Palette.MUTED)}"
    )
    result = quick_create_multi(cfg, target, shared_password, "facebook", lanes)
    print()
    print(rule())
    made_line = f"{result['made']}/{result['target']} accounts"
    print(
        f"  {paint('done', Palette.MOSS)}  {paint(made_line, Palette.BONE)}"
        f"  {paint(str(result['confirmed']) + ' verified', Palette.MUTED)}"
        f"  {paint(str(result['created']) + ' landed', Palette.MUTED)}"
        f"  {paint(str(result['attempts']) + ' attempts', Palette.MUTED)}"
        f"  {paint(str(result['seconds']) + 's', Palette.MUTED)}"
        f"  {paint(str(result['per_minute']) + '/min', Palette.MUTED)}"
    )
    print(field("facebook", accounts_path("facebook")))


def test_inbox(cfg):
    print()
    print(section("test inbox", "create one mailbox and watch it"))
    print(rule())
    try:
        mailbox = make_mailbox(
            cfg.get("mail", "auto"),
            os.environ.get("CHAND_IMAP_USER", ""),
            os.environ.get("CHAND_IMAP_PASS", ""),
            os.environ.get("CHAND_IMAP_HOST", "imap.gmail.com"),
        )
    except Exception as exc:
        print(f"  {paint('provider error', Palette.CLAY)} {paint(type(exc).__name__ + ': ' + str(exc), Palette.MUTED)}")
        return
    if mailbox is None:
        print(f"  {paint('no inbox provider answered', Palette.CLAY)}")
        return
    print(field("provider", getattr(mailbox, "name", "?")))
    print(field("address", mailbox.email))
    print(field("password", mailbox.password))
    print(f"  {paint('watching 20s for any mail ...', Palette.MUTED)}")
    code = mailbox.poll(20)
    print(field("code", code or "none yet"))
    if not code:
        print(f"  {paint('send a test mail and check it manually', Palette.DIM, Palette.MUTED)}")


def _cookie_header(cookies):
    if isinstance(cookies, dict):
        cookies = [{"name": name, "value": value} for name, value in cookies.items()]
    items = []
    for cookie in cookies or []:
        if isinstance(cookie, dict) and cookie.get("name"):
            items.append(f"{cookie['name']}={cookie.get('value') or ''}")
    return "; ".join(items)


def rebuild_xlsx(cfg):
    print()
    print(section("xlsx contents", "everything the tool stores"))
    print(rule())
    for platform in ("facebook", "instagram"):
        target = asset_path(platform_xlsx_path(cfg, platform))
        rows = xlsx_read(target)
        print(field(platform, f"{max(0, len(rows) - 1)} rows · {target}"))
        for row in rows[-5:]:
            print(field("row", " | ".join(str(value) for value in row)[:150]))
        if platform == "facebook":
            print()


def merge_xlsx(cfg):
    print()
    print(section("merge xlsx", "many workbooks into one"))
    print(rule())
    defaults = ", ".join(asset_path(platform_xlsx_path(cfg, platform))
                         for platform in ("facebook", "instagram"))
    raw = ask("xlsx files (comma separated)", defaults)
    sources = [part.strip() for part in raw.split(",") if part.strip()]
    sources = [path if os.path.isabs(path) else asset_path(path) for path in sources]
    if not sources:
        print(f"  {paint('no files given', Palette.CLAY)}")
        return
    missing = [path for path in sources if not os.path.exists(path)]
    if missing:
        print(f"  {paint('missing', Palette.CLAY)} {', '.join(missing)}")
        return
    target = ask("output file", asset_path("exports/merged.xlsx"))
    if not os.path.isabs(target):
        target = asset_path(target)
    dedupe = ask("drop duplicate uids [y]", "y").lower() not in ("n", "no")
    result = xlsx_merge(target, sources, dedupe=dedupe)
    print(field("merged", f"{result['rows']} rows from {len(result['sources'])} file(s)"))
    print(field("saved", result["target"]))


def totp_tool(cfg):
    print()
    print(section("2fa codes", "from a raw base32 secret"))
    print(rule())
    secret = ask("base32 secret")
    if not secret:
        return
    if not is_secret(secret):
        print(f"  {paint('not a valid base32 secret', Palette.CLAY)}")
        return
    info = totp_info(secret)
    print(field("code", info["code"]))
    print(field("remaining", f"{info['remaining']}s / {info['period']}s"))
    print(field("secret", secret))


PHONE_BASE = "https://receive-sms-free.cc"
PHONE_LIST = "/Free-USA-Phone-Number/"


def phone_numbers(limit=40):
    request = urllib.request.Request(
        PHONE_BASE + PHONE_LIST,
        headers={"User-Agent": DESKTOP_UA, "Accept": "text/html"},
    )
    with urllib.request.urlopen(request, timeout=20) as resp:
        raw = resp.read().decode("utf-8", "ignore")
    found = re.findall(r'href="' + re.escape(PHONE_LIST) + r'(\d{7,15})/?"', raw)
    numbers = []
    for digits in dict.fromkeys(found):
        numbers.append({
            "number": "+" + digits,
            "digits": digits,
            "url": f"{PHONE_BASE}{PHONE_LIST}{digits}/",
        })
        if len(numbers) >= limit:
            break
    return numbers


def phone_inbox(cfg):
    print()
    print(section("phone inbox", "public sms numbers · experimental"))
    print(rule())
    try:
        numbers = phone_numbers()
    except Exception as exc:
        print(f"  {paint('fetch failed', Palette.CLAY)} {paint(type(exc).__name__ + ': ' + str(exc), Palette.MUTED)}")
        return
    if not numbers:
        print(f"  {paint('no numbers available', Palette.CLAY)}")
        return
    box = random.choice(numbers)
    print(field("number", box["number"]))
    print(field("source", box["url"]))
    print(f"  {paint('watching 60s for a facebook sms ...', Palette.MUTED)}")
    deadline = time.time() + 60
    seen = set()
    while time.time() < deadline:
        try:
            request = urllib.request.Request(
                box["url"], headers={"User-Agent": DESKTOP_UA, "Accept": "text/html"}
            )
            with urllib.request.urlopen(request, timeout=15) as resp:
                raw = resp.read().decode("utf-8", "ignore")
            plain = re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", raw, flags=re.S))
            for match in CODE_RE.finditer(plain):
                code = match.group(1)
                if code in seen:
                    continue
                seen.add(code)
                print(field("code", code))
                return
        except Exception:
            pass
        time.sleep(3)
    print(field("code", "none yet"))


def tools(cfg):
    while True:
        print()
        print(section("tools", "xlsx · 2fa · sms"))
        print(rule())
        print(field("xlsx", f"{'on' if cfg.get('xlsx', True) else 'off'}"))
        for platform in ("facebook", "instagram"):
            target = asset_path(platform_xlsx_path(cfg, platform))
            print(field(f"{platform} rows", f"{xlsx_count(target)} · {target}"))
        print(rule())
        print(f"  {paint('1', Palette.CLAY)}  view xlsx contents")
        print(f"  {paint('2', Palette.CLAY)}  merge xlsx files")
        print(f"  {paint('3', Palette.CLAY)}  generate a 2fa code")
        print(f"  {paint('4', Palette.CLAY)}  public sms number")
        print(f"  {paint('0', Palette.CLAY)}  back")
        pick = ask("choose")
        if pick == "1":
            rebuild_xlsx(cfg)
            press_enter()
        elif pick == "2":
            merge_xlsx(cfg)
            press_enter()
        elif pick == "3":
            totp_tool(cfg)
            press_enter()
        elif pick == "4":
            phone_inbox(cfg)
            press_enter()
        elif pick in ("0", "q", ""):
            return
    return


def clear_profile():
    print()
    print(section("clear chrome profile", "removes cookies, cache and locks"))
    print(rule())
    confirm = ask("type yes to wipe the profile", "no").lower()
    if confirm not in ("y", "yes"):
        print(f"  {paint('kept', Palette.MUTED)}")
        return
    for target in (PROFILE_DIR, CACHE_DIR):
        try:
            shutil.rmtree(target, ignore_errors=True)
            os.makedirs(target, exist_ok=True)
        except OSError:
            pass
    print(f"  {paint('profile cleared', Palette.MOSS)}")


def settings(cfg):
    while True:
        print()
        print(section("settings"))
        print(rule())
        print(field("mail provider", str(cfg.get("mail", "auto"))))
        print(field("confirm mode", "landed (fast)" if cfg.get("confirm_mode", "landed") == "landed" else "email otp"))
        print(field("otp timeout", f"{cfg.get('otp_timeout', 240)}s"))
        print(field("default count", str(cfg.get("count", 1))))
        print(field("instances", "%s lane(s)" % max(1, min(6, int(cfg.get("instances", 1) or 1)))))
        print(field("browser", "visible" if cfg.get("show") else "headless"))
        print(field("engine", str(cfg.get("engine") or "auto") + f" (using {choose_engine(cfg)})"))
        print(field("attempts per account", str(cfg.get("reuse_attempts", 2))))
        print(field("xlsx export", "on" if cfg.get("xlsx", True) else "off"))
        print(field("facebook xlsx", asset_path(platform_xlsx_path(cfg, "facebook"))))
        print(field("instagram xlsx", asset_path(platform_xlsx_path(cfg, "instagram"))))
        print(field("2fa secret gen", "on" if cfg.get("twofa_enroll") else "off"))
        print(field("output", FOLDER_PATH))
        print(field("chrome", CHROME_BIN))
        print(field("driver", CHROMEDRIVER_PATH))
        print(field("firefox", FIREFOX_BIN))
        print(field("geckodriver", GECKODRIVER_PATH))
        print(field("config", CONFIG_PATH))
        print(rule())
        print(f"  {paint('1', Palette.CLAY)}  change mail provider")
        print(f"  {paint('2', Palette.CLAY)}  change otp timeout")
        print(f"  {paint('3', Palette.CLAY)}  change default count")
        print(f"  {paint('i', Palette.CLAY)}  change parallel instances (1-6 lanes)")
        print(f"  {paint('4', Palette.CLAY)}  toggle visible browser")
        print(f"  {paint('5', Palette.CLAY)}  change attempts per account")
        print(f"  {paint('6', Palette.CLAY)}  toggle xlsx export")
        print(f"  {paint('7', Palette.CLAY)}  change facebook xlsx path")
        print(f"  {paint('8', Palette.CLAY)}  change instagram xlsx path")
        print(f"  {paint('9', Palette.CLAY)}  toggle 2fa enrollment")
        print(f"  {paint('c', Palette.CLAY)}  toggle confirm mode (landed / email otp)")
        print(f"  {paint('e', Palette.CLAY)}  cycle engine (auto / chrome / firefox)")
        print(f"  {paint('p', Palette.CLAY)}  clear chrome profile")
        print(f"  {paint('0', Palette.CLAY)}  back")
        pick = ask("choose")
        if pick == "1":
            order = ("auto", "guerrilla", "mailtm", "inboxes")
            current = str(cfg.get("mail") or "auto")
            nxt = order[(order.index(current) + 1) % len(order)] if current in order else "auto"
            cfg["mail"] = nxt
            print(f"  mail provider -> {paint(nxt, Palette.BONE)}  {paint('(auto = fastest working pool)', Palette.MUTED)}")
        elif pick == "2":
            cfg["otp_timeout"] = ask_int("otp timeout seconds", int(cfg.get("otp_timeout", 240)), 30, 900)
        elif pick == "3":
            cfg["count"] = ask_int("default count", int(cfg.get("count", 1)), 1, 10000)
        elif pick in ("i", "I"):
            cfg["instances"] = ask_int(
                "parallel lanes (1 = sequential, 6 = max)",
                int(cfg.get("instances", 1) or 1), 1, 6)
            print(f"  instances -> {paint(str(cfg['instances']) + ' lane(s)', Palette.BONE)}")
        elif pick == "4":
            if cfg.get("show"):
                cfg["show"] = False
                cfg["headless"] = "auto"
                label = "headless auto"
            elif str(cfg.get("headless") or "auto") != "old":
                cfg["headless"] = "old"
                label = "headless old (armv7 fallback)"
            else:
                cfg["show"] = True
                label = "visible"
            print(f"  browser -> {paint(label, Palette.BONE)}")
        elif pick == "5":
            cfg["reuse_attempts"] = ask_int("attempts per account", int(cfg.get("reuse_attempts", 2)), 1, 6)
        elif pick == "6":
            cfg["xlsx"] = not bool(cfg.get("xlsx", True))
            print(f"  xlsx -> {paint('on' if cfg['xlsx'] else 'off', Palette.BONE)}")
        elif pick == "7":
            cfg["xlsx_path_facebook"] = ask(
                "facebook xlsx path",
                platform_xlsx_path(cfg, "facebook"))
        elif pick == "8":
            cfg["xlsx_path_instagram"] = ask(
                "instagram xlsx path",
                platform_xlsx_path(cfg, "instagram"))
        elif pick == "9":
            cfg["twofa_enroll"] = not bool(cfg.get("twofa_enroll"))
            print(f"  2fa enroll -> {paint('on' if cfg['twofa_enroll'] else 'off', Palette.BONE)}")
        elif pick in ("c", "C"):
            cfg["confirm_mode"] = "email" if cfg.get("confirm_mode", "landed") == "landed" else "landed"
            label = "landed (fast)" if cfg["confirm_mode"] == "landed" else "email otp"
            print(f"  confirm mode -> {paint(label, Palette.BONE)}")
        elif pick in ("e", "E"):
            order = ["auto", "chrome", "firefox"]
            current = str(cfg.get("engine") or "auto").lower()
            cfg["engine"] = order[(order.index(current) + 1) % len(order)] if current in order else "auto"
            print(f"  engine -> {paint(cfg['engine'] + f' (using {choose_engine(cfg)})', Palette.BONE)}")
        elif pick in ("p", "P"):
            clear_profile()
            press_enter()
            continue
        elif pick in ("0", "q", ""):
            return
        else:
            continue
        save_config(cfg)
        print(f"  {paint('saved', Palette.MUTED)}")


def driver_status(cfg=None):
    if choose_engine(cfg) == "firefox":
        return os.access(FIREFOX_BIN, os.X_OK), os.access(GECKODRIVER_PATH, os.X_OK)
    return os.access(CHROME_BIN, os.X_OK), os.access(CHROMEDRIVER_PATH, os.X_OK)


def menu():
    cfg = load_config()
    ensure_workbooks(cfg)
    while True:
        os.system("clear" if os.name != "nt" else "cls")
        total, confirmed, created, unconfirmed, failed = account_stats()
        chrome_ok, driver_ok = driver_status(cfg)
        engine = choose_engine(cfg)
        print(paint(BANNER, Palette.MOSS))
        print(f"  {paint('chand bypass', Palette.CLAY)}  {paint('·', Palette.RULE)}  {paint('termux ready', Palette.MUTED)}")
        print(rule())
        print(field("accounts", f"{total} total · {confirmed} verified · {created} landed · {unconfirmed} pending · {failed} failed"))
        print(field("facebook xlsx", f"{xlsx_count(asset_path(platform_xlsx_path(cfg, 'facebook')))} rows · {asset_path(platform_xlsx_path(cfg, 'facebook'))}"))
        print(field("instagram xlsx", f"{xlsx_count(asset_path(platform_xlsx_path(cfg, 'instagram')))} rows · {asset_path(platform_xlsx_path(cfg, 'instagram'))}"))
        print(field("mail", str(cfg.get("mail", "auto"))))
        print(field("instances", "%s lane(s)" % max(1, min(6, int(cfg.get("instances", 1) or 1)))))
        print(field("confirm", "landed (fast)" if cfg.get("confirm_mode", "landed") == "landed" else "email otp"))
        print(field("browser", "visible" if cfg.get("show") else f"headless {cfg.get('headless') or 'auto'}"))
        engine_state = paint("ok", Palette.MOSS) if (chrome_ok and driver_ok) else paint("missing", Palette.CLAY)
        if engine == "firefox":
            engine_note = (f"firefox {FIREFOX_MAJOR} · " if FIREFOX_MAJOR else "") + (FIREFOX_BIN or "firefox?")
        else:
            engine_note = (f"chrome {CHROME_MAJOR} · " if CHROME_MAJOR else "") + (CHROME_BIN or "chrome?")
            if chrome_ok and driver_ok and CHROME_MAJOR and DRIVER_MAJOR and CHROME_MAJOR != DRIVER_MAJOR:
                engine_state = paint("warn", Palette.SAND)
                engine_note = f"chrome {CHROME_MAJOR} vs driver {DRIVER_MAJOR} - versions must match"
        print(field("engine", f"{engine_state} · {engine} · {engine_note}"))
        print(field("headless", (firefox_headless_flag() or "off") if engine == "firefox" else (headless_flag() or "off")))
        print(field("output", FOLDER_PATH))
        print(rule())
        print(f"  {paint('1', Palette.CLAY)}  facebook maker     {paint('temp inbox · enter how many', Palette.MUTED)}")
        print(f"  {paint('2', Palette.CLAY)}  instagram maker    {paint('temp inbox · enter how many', Palette.MUTED)}")
        print(f"  {paint('3', Palette.CLAY)}  accounts           {paint('view records and cookies', Palette.MUTED)}")
        print(f"  {paint('4', Palette.CLAY)}  settings           {paint('mail, otp, browser, xlsx', Palette.MUTED)}")
        print(f"  {paint('5', Palette.CLAY)}  test inbox         {paint('check the mail provider', Palette.MUTED)}")
        print(f"  {paint('6', Palette.CLAY)}  tools              {paint('xlsx · 2fa · sms', Palette.MUTED)}")
        print(f"  {paint('0', Palette.CLAY)}  exit")
        choice = ask("\nselect")
        try:
            if choice == "1":
                auto_create(cfg)
            elif choice == "2":
                instagram_create(cfg)
            elif choice == "3":
                view_accounts()
            elif choice == "4":
                settings(cfg)
                cfg = load_config()
                continue
            elif choice == "5":
                test_inbox(cfg)
            elif choice == "6":
                tools(cfg)
                cfg = load_config()
                continue
            elif choice in ("0", "q", "quit", "exit"):
                print(f"  {paint('bye.', Palette.MUTED)}")
                return
            else:
                continue
        except KeyboardInterrupt:
            print(f"\n  {paint('interrupted.', Palette.MUTED)}")
            return
        except Exception as exc:
            print(f"\n  {paint('error', Palette.CLAY)} {paint(type(exc).__name__ + ': ' + str(exc), Palette.MUTED)}")
        if choice in ("1", "2", "3", "5"):
            press_enter()


def cli_main(argv=None):
    parser = argparse.ArgumentParser(description="chand registration tool")
    parser.add_argument("-n", "--count", type=int, default=1, help="how many accounts")
    parser.add_argument("--password", default="", help="shared password, blank = random each")
    parser.add_argument("--mail", default="",
                        choices=["", "auto", "mailtm", "guerrilla", "inboxes", "imap"],
                        help="inbox provider (mail.tm for auto create; blank = config)")
    parser.add_argument("--imap-user", default=os.environ.get("CHAND_IMAP_USER", ""))
    parser.add_argument("--imap-pass", default=os.environ.get("CHAND_IMAP_PASS", ""))
    parser.add_argument("--imap-host", default=os.environ.get("CHAND_IMAP_HOST", "imap.gmail.com"))
    parser.add_argument("--show", action="store_true", help="show the browser window")
    parser.add_argument("--otp-timeout", type=int, default=240, help="seconds to wait for email code")
    parser.add_argument("--confirm-mode", choices=["landed", "email"], default="",
                        help="landed = accept the session as soon as it appears (fast); email = wait for otp")
    parser.add_argument("--engine", choices=["auto", "chrome", "firefox"], default="",
                        help="browser engine (auto = firefox on 32-bit when available)")
    parser.add_argument("--platform", choices=["facebook", "instagram"], default="facebook",
                        help="which signup to run")
    parser.add_argument("--xlsx", dest="xlsx", action="store_true", default=None, help="append accounts to xlsx")
    parser.add_argument("--no-xlsx", dest="xlsx", action="store_false", help="skip xlsx append")
    parser.add_argument("--xlsx-path", default="", help="workbook path for the selected platform")
    parser.add_argument("--2fa", dest="twofa", action="store_true", help="generate a 2fa secret per account")
    parser.add_argument("--2fa-retry", dest="twofa_retry", action="store_true",
                        help="finish 2fa for saved facebook accounts that have no key yet")
    parser.add_argument("--captcha-key", default="", help="api key for the captcha solver")
    parser.add_argument("--captcha-provider", default="",
                        choices=["", "2captcha", "tigercaptcha", "achicaptcha", "local"],
                        help="captcha solver service")
    parser.add_argument("--instances", type=int, default=0,
                        help="parallel lanes, 1-6 (0 = use config)")
    args = parser.parse_args(argv)
    cfg = load_config()
    ensure_workbooks(cfg)
    if args.xlsx is not None:
        cfg["xlsx"] = args.xlsx
    if args.xlsx_path:
        cfg[xlsx_key(args.platform)] = args.xlsx_path
    if args.twofa:
        cfg["twofa_enroll"] = True
    if args.captcha_key:
        cfg["captcha_key"] = args.captcha_key
    if args.captcha_provider:
        cfg["captcha_provider"] = args.captcha_provider
    if args.twofa_retry:
        apply_runtime(cfg)
        retry_twofa(cfg)
        return
    if args.confirm_mode:
        cfg["confirm_mode"] = args.confirm_mode
    if args.engine:
        cfg["engine"] = args.engine
    if args.mail:
        cfg["mail"] = args.mail
    if args.instances:
        cfg["instances"] = max(1, min(6, int(args.instances)))
    lanes = max(1, min(6, int(cfg.get("instances", 1) or 1)))
    count = max(1, args.count)
    global HEADLESS
    if args.show:
        HEADLESS = "0"
    if args.platform == "instagram":
        apply_runtime(cfg)
        result = quick_create_multi(cfg, count, args.password, "instagram", lanes)
        log("")
        log(f"[*] instagram done {result['made']}/{result['target']} in {result['seconds']}s"
            f" · {result.get('instances', lanes)} lane(s)")
        return

    os.system("clear" if os.name != "nt" else "cls")
    log("CHAND REGISTRATION TOOL")
    log("--------------------------------------------")
    log(f"[*] output folder: {FOLDER_PATH}")
    engine = choose_engine(cfg)
    log(f"[*] engine: {engine}")
    if engine == "firefox":
        log(f"[*] firefox: {FIREFOX_BIN}")
        log(f"[*] geckodriver: {GECKODRIVER_PATH}")
        check = (("firefox", FIREFOX_BIN), ("geckodriver", GECKODRIVER_PATH))
        hint = "pkg install firefox geckodriver"
    else:
        log(f"[*] chrome: {CHROME_BIN}")
        log(f"[*] driver: {CHROMEDRIVER_PATH}")
        check = (("chrome", CHROME_BIN), ("driver", CHROMEDRIVER_PATH))
        hint = "pkg install chromium chromedriver"
    log(f"[*] mail: {cfg.get('mail', 'auto')}" + (f" ({args.imap_user})" if args.imap_user else ""))
    log(f"[*] target: {count} account(s), {lanes} lane(s)")
    for label, binary in check:
        if not os.access(binary, os.X_OK):
            log(f"[!] {label} missing/not executable: {binary}")
            log(f"    {hint}   (or set CHROME_BIN / CHROMEDRIVER_PATH / FIREFOX_BIN / GECKODRIVER_PATH)")

    if lanes > 1:
        result = quick_create_multi(cfg, count, args.password, "facebook", lanes)
        log(f"\n[*] done, {result['made']}/{count} accounts"
            f" · {result['per_minute']}/min")
        log(f"[*] records in {FOLDER_PATH}")
        return

    made = 0
    for index in range(1, count + 1):
        log(f"\n[{index}/{count}] account")
        try:
            mailbox = make_mailbox(args.mail, args.imap_user, args.imap_pass, args.imap_host)
            if mailbox is None:
                log("[!] no inbox provider available")
                continue
            log(f"[+] inbox: {mailbox.email}")
            first, last, sex, dob = pick_identity()
            password = args.password or random_password()
            log(f"[*] name {first} {last}  password {password}")
            uid, status, cookies, twofa_secret = register_account(
                mailbox, password, first, last, sex, dob,
                interactive=sys.stdin.isatty(), otp_timeout=args.otp_timeout,
                confirm_mode=cfg.get("confirm_mode", "landed"),
                engine=cfg.get("engine", "auto"),
                twofa_enroll=bool(cfg.get("twofa_enroll")),
            )
            status = save_account(mailbox, password, first, last, uid, status, cookies, cfg,
                                  twofa_secret=twofa_secret)
            if uid:
                made += 1
            else:
                log("[-] failed, record logged")
        except Exception as exc:
            log(f"[!] account error: {type(exc).__name__}: {exc}")
        if index < count:
            time.sleep(random.uniform(4, 9))
    log(f"\n[*] done, {made}/{count} accounts")
    log(f"[*] records in {FOLDER_PATH}")


def main():
    if len(sys.argv) > 1:
        cli_main()
        return
    if not sys.stdin.isatty():
        cli_main([])
        return
    try:
        menu()
    except KeyboardInterrupt:
        print(f"\n  {paint('bye.', Palette.MUTED)}")


if __name__ == "__main__":
    main()
