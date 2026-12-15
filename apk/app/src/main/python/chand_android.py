"""Glue between the embedded CPython runtime and the GeckoView engine."""

import importlib
import json
import os
import sys
import traceback

from java import jclass

Bridge = jclass("com.chand.bypass32.ChandBrowser")
App = jclass("com.chand.bypass32.AppBridge")

_TEE_INSTALLED = False


class _Tee:
    def __init__(self, stream):
        self.stream = stream

    def write(self, text):
        if not text:
            return 0
        try:
            if self.stream is not None:
                self.stream.write(text)
        except Exception:
            pass
        try:
            App.log(str(text))
        except Exception:
            pass
        return len(text)

    def flush(self):
        try:
            if self.stream is not None:
                self.stream.flush()
        except Exception:
            pass

    def isatty(self):
        return False


def _install_tee():
    global _TEE_INSTALLED
    if _TEE_INSTALLED:
        return
    sys.stdout = _Tee(sys.stdout)
    sys.stderr = _Tee(sys.stderr)
    _TEE_INSTALLED = True


def exec_js(lane, code, args_json="[]", timeout_ms=25000, async_=False):
    raw = Bridge.exec(str(lane or "fb0"), str(code), str(args_json),
                      int(timeout_ms), bool(async_))
    if raw is None:
        return None
    return json.loads(str(raw))


def cookies(lane="fb0"):
    raw = Bridge.cookies(str(lane or "fb0"))
    return json.loads(str(raw or "[]"))


def diag():
    return str(Bridge.diag())


def navigate(lane, url):
    Bridge.navigate(str(lane or "fb0"), str(url))


def url(lane="fb0"):
    return str(Bridge.url(str(lane or "fb0")) or "")


def clear_cookies(lane="fb0"):
    Bridge.clearCookies(str(lane or "fb0"))


def reset(lane="fb0"):
    Bridge.reset(str(lane or "fb0"))


def alive(lane="fb0"):
    return bool(Bridge.alive(str(lane or "fb0")))


def stopped():
    try:
        return bool(App.stopRequested())
    except Exception:
        return False


def record(data):
    try:
        App.record(json.dumps(data, ensure_ascii=False))
    except Exception:
        pass


def _load_core():
    if "chand_bypass" in sys.modules:
        return importlib.reload(sys.modules["chand_bypass"])
    return importlib.import_module("chand_bypass")


def run(count=1, password="", platform="facebook", create_page=False, instances=1):
    _install_tee()
    try:
        count = max(0, min(10000, int(count)))
        if count == 0:
            count = 1
        password = str(password or "")
        create_page = bool(create_page) and str(platform) != "instagram"
        instances = max(1, min(6, int(instances or 1)))
        App.state("Warming up the embedded engine")
        os.environ["CHAND_HOME"] = str(App.storageRoot())
        core = _load_core()
        if not Bridge.awaitReady(120000):
            App.finished(json.dumps({"error": "browser engine did not come up"}))
            return
        try:
            App.log("[*] bridge " + diag() + "\n")
        except Exception as exc:
            App.log("[!] bridge diag failed: %s\n" % exc)
        cfg = core.load_config()
        cfg.update({
            "mail": "mailtm",
            "engine": "firefox",
            "confirm_mode": "landed",
            "xlsx": True,
            "xlsx_path_facebook": str(App.facebookWorkbookPath()),
            "xlsx_path_instagram": str(App.instagramWorkbookPath()),
            "xlsx_path_facebook_cookies": str(App.facebookCookieWorkbookPath()),
            "create_page": create_page,
            "instances": instances,
            "twofa_enroll": True,
            "profile_picture": False,
            "reuse_attempts": 2,
            "show": False,
            "headless": "auto",
        })
        core.apply_runtime(cfg)
        core.ensure_workbooks(cfg)
        try:
            if not App.externalStorageGranted():
                App.log("[!] All files access not granted; writing to app-private storage\n")
        except Exception:
            pass
        mode_note = " + page" if create_page else ""
        lanes = min(instances, count)
        App.state("Creating %d %s account(s)%s on %d lane(s)"
                  % (count, platform, mode_note, lanes))
        if platform == "instagram":
            result = core.quick_create_multi(cfg, count, password, "instagram", lanes)
        else:
            result = core.quick_create_multi(cfg, count, password, "facebook", lanes)
        App.finished(json.dumps(result))
    except Exception:
        text = traceback.format_exc()
        App.log(text)
        App.finished(json.dumps({"error": text.strip().splitlines()[-1][:300]}))


# ------------------------------------------------------------------ uid checker
_DEAD_MARKERS = (
    "content isn't available",
    "content isn’t available",
    "this page isn't available",
    "this page can't be displayed",
    "the link you followed may be broken",
    "page not found",
    "user not found",
    "we couldn't find",
)


def _cookie_map(header):
    jar = {}
    for part in str(header or "").split(";"):
        name, sep, value = part.strip().partition("=")
        if name and sep:
            jar[name.strip()] = value.strip()
    return jar


def _is_instagram(cookies):
    text = str(cookies or "")
    return "sessionid=" in text or "ds_user_id=" in text


def _check_facebook(uid):
    import json as _json
    import urllib.error
    import urllib.parse
    import urllib.request
    first = str(uid).split("|")[0].strip()
    if not first:
        return "dead"
    url = ("https://graph.facebook.com/%s/picture?redirect=false"
           % urllib.parse.quote(first))
    request = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"),
        "Accept": "application/json",
    })
    raw = ""
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(200000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        raw = exc.read(200000).decode("utf-8", "ignore")
    except Exception:
        return "unknown"
    try:
        data = _json.loads(raw)
    except Exception:
        return "unknown"
    payload = data.get("data") if isinstance(data, dict) else None
    if isinstance(payload, dict) and payload.get("height"):
        return "alive"
    if isinstance(data, dict) and data.get("error"):
        return "dead"
    return "dead"


def _check_instagram(uid, cookies):
    import json as _json
    import urllib.error
    import urllib.request
    jar = _cookie_map(cookies)
    if not jar.get("sessionid"):
        return "dead"
    url = "https://www.instagram.com/api/v1/accounts/current_user/?edit=true"
    headers = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.instagram.com/",
        "X-IG-App-ID": "936619743392459",
        "X-Requested-With": "XMLHttpRequest",
        "Cookie": str(cookies or ""),
    }
    if jar.get("csrftoken"):
        headers["X-CSRFToken"] = jar["csrftoken"]
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            final = str(response.geturl() or url).lower()
            raw = response.read(300000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403, 404):
            return "dead"
        return "unknown"
    except Exception:
        return "unknown"
    if any(marker in final for marker in
           ("/accounts/suspended", "/accounts/login", "/challenge")):
        return "dead"
    try:
        data = _json.loads(raw)
    except Exception:
        return "unknown"
    if not isinstance(data, dict):
        return "unknown"
    user = data.get("user")
    if data.get("status") == "ok" and isinstance(user, dict):
        pk = str(user.get("pk") or user.get("pk_id") or "")
        if pk and str(uid) and pk != str(uid):
            return "dead"
        return "alive"
    if data.get("status") == "fail" or data.get("message") == "checkpoint_required":
        return "dead"
    return "unknown"


def _check_row(item):
    uid, cookies = item
    if _is_instagram(cookies):
        return _check_instagram(uid, cookies)
    return _check_facebook(uid)


def _resolve_workbook(path):
    path = str(path or "").strip() or str(App.facebookWorkbookPath())
    candidates = [path]
    if path.startswith("/sdcard/"):
        candidates.append("/storage/emulated/0/" + path[len("/sdcard/"):])
    if path.startswith("/storage/emulated/0/"):
        candidates.append("/sdcard/" + path[len("/storage/emulated/0/"):])
    name = os.path.basename(path)
    if name:
        for base in (
            "/storage/emulated/0/AUTO_CREATE_CHAND/exports",
            "/sdcard/AUTO_CREATE_CHAND/exports",
            "/storage/emulated/0/Download",
            "/sdcard/Download",
            "/storage/emulated/0",
            "/sdcard",
        ):
            candidates.append(os.path.join(base, name))
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate
    return path


def _workbook_problem(path):
    if not os.path.exists(path):
        return ("file not found: %s\n(grant All files access, or put the workbook in "
                "AUTO_CREATE_CHAND/exports)" % path)
    if not os.access(path, os.R_OK):
        return "permission denied reading: %s" % path
    return ""


def check_uids(path=""):
    _install_tee()
    from concurrent.futures import ThreadPoolExecutor
    core = _load_core()
    core.ensure_workbooks(core.load_config())
    path = _resolve_workbook(path)
    problem = _workbook_problem(path)
    if problem:
        App.log("[!] check: " + problem + "\n")
        return problem
    rows = core.xlsx_read(path)
    if not rows:
        App.log("[!] check: no rows in %s\n" % path)
        return "no rows in " + path
    header = [str(value).strip().lower() for value in rows[0]]
    key_name = "uid"
    column = header.index(key_name) if key_name in header else 0
    cookie_column = header.index("cookies") if "cookies" in header else 3
    accounts = []
    seen = set()
    facebook_rows = 0
    instagram_rows = 0
    for row in rows[1:]:
        if column < len(row):
            account = str(row[column]).strip()
            cookies = str(row[cookie_column]).strip() if cookie_column < len(row) else ""
            if _is_instagram(cookies):
                instagram_rows += 1
            else:
                facebook_rows += 1
            if account and account not in seen:
                seen.add(account)
                accounts.append((account, cookies))
    if not accounts:
        App.log("[!] check: no %s column values in %s\n" % (key_name, path))
        return "no %s values in %s" % (key_name, path)
    if instagram_rows and facebook_rows:
        kind = "mixed"
    elif instagram_rows:
        kind = "instagram"
    else:
        kind = "facebook"
    App.log("[*] %s check: %d row(s) from %s\n" % (kind, len(accounts), path))
    counts = {"alive": 0, "dead": 0, "unknown": 0}
    states = {}
    lines = []
    checker = _check_row
    workers = 4 if instagram_rows else 32
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(checker, accounts)
        for (account, cookies), state in zip(accounts, results):
            counts[state] += 1
            states[account] = state
            tag = "ig" if _is_instagram(cookies) else "fb"
            line = "%-24s %-3s %s" % (account, tag, state)
            lines.append(line)
            App.log(line + "\n")
    removed = 0
    if counts["dead"]:
        kept = [rows[0]]
        for row in rows[1:]:
            account = str(row[column]).strip() if column < len(row) else ""
            if account and states.get(account) == "dead":
                removed += 1
                continue
            kept.append(row)
        try:
            core.xlsx_write(path, kept)
            App.log("[*] removed %d dead row(s) from %s\n" % (removed, path))
        except Exception as exc:
            removed = 0
            App.log("[!] could not update %s: %s\n" % (path, exc))
    summary = "alive %d · dead %d · unknown %d · total %d" % (
        counts["alive"], counts["dead"], counts["unknown"], len(accounts))
    if removed:
        summary += " · removed %d dead row(s)" % removed
    App.log("[*] %s check done: %s\n" % (kind, summary))
    return summary + "\n\n" + "\n".join(lines)


def workbook_stats(path=""):
    core = _load_core()
    core.ensure_workbooks(core.load_config())
    path = _resolve_workbook(path)
    problem = _workbook_problem(path)
    if problem:
        return problem
    rows = core.xlsx_read(path)
    if not rows:
        return "no rows · " + path
    header = [str(value).strip().lower() for value in rows[0]]
    key_name = "uid"
    column = header.index(key_name) if key_name in header else 0
    cookie_column = header.index("cookies") if "cookies" in header else 3
    keys = set()
    records = 0
    facebook_rows = 0
    instagram_rows = 0
    for row in rows[1:]:
        if any(str(value).strip() for value in row):
            records += 1
        if column < len(row):
            key = str(row[column]).strip()
            if key:
                keys.add(key)
        cookies = str(row[cookie_column]).strip() if cookie_column < len(row) else ""
        if _is_instagram(cookies):
            instagram_rows += 1
        else:
            facebook_rows += 1
    return "%d records · %d unique uids · %d fb · %d ig · %s" % (
        records, len(keys), facebook_rows, instagram_rows, path)
