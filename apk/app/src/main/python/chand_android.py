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


def run(count=1, password="", instances=1):
    _install_tee()
    try:
        count = max(1, min(10000, int(count)))
        password = str(password or "")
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
            "xlsx_path": "exports/accounts.xlsx",
            "instances": instances,
            "twofa_enroll": True,
            "profile_picture": False,
            "reuse_attempts": 2,
            "show": False,
            "headless": "auto",
        })
        core.apply_runtime(cfg)
        try:
            if not App.externalStorageGranted():
                App.log("[!] All files access not granted; writing to app-private storage\n")
        except Exception:
            pass
        lanes = min(instances, count)
        App.state("Creating %d account(s) on %d lane(s)" % (count, lanes))
        result = core.quick_create_multi(cfg, count, password, lanes)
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


def _check_one(uid):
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


def _resolve_workbook(path):
    path = str(path or "").strip() or str(App.workbookPath())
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
    path = _resolve_workbook(path)
    problem = _workbook_problem(path)
    if problem:
        App.log("[!] uid check: " + problem + "\n")
        return problem
    rows = core.xlsx_read(path)
    if not rows:
        App.log("[!] uid check: no rows in %s\n" % path)
        return "no rows in " + path
    header = [str(value).strip().lower() for value in rows[0]]
    column = header.index("uid") if "uid" in header else 0
    uids = []
    seen = set()
    for row in rows[1:]:
        if column < len(row):
            uid = str(row[column]).strip()
            if uid and uid not in seen:
                seen.add(uid)
                uids.append(uid)
    if not uids:
        App.log("[!] uid check: no uid column values in %s\n" % path)
        return "no uids in " + path
    App.log("[*] uid check: %d uid(s) from %s\n" % (len(uids), path))
    counts = {"alive": 0, "dead": 0, "unknown": 0}
    states = {}
    lines = []
    with ThreadPoolExecutor(max_workers=32) as pool:
        results = pool.map(_check_one, uids)
        for uid, state in zip(uids, results):
            counts[state] += 1
            states[uid] = state
            line = "%-16s %s" % (uid, state)
            lines.append(line)
            App.log(line + "\n")
    removed = 0
    if counts["dead"]:
        kept = [rows[0]]
        for row in rows[1:]:
            uid = str(row[column]).strip() if column < len(row) else ""
            if uid and states.get(uid) == "dead":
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
        counts["alive"], counts["dead"], counts["unknown"], len(uids))
    if removed:
        summary += " · removed %d dead row(s)" % removed
    App.log("[*] uid check done: %s\n" % summary)
    return summary + "\n\n" + "\n".join(lines)


def workbook_stats(path=""):
    core = _load_core()
    path = _resolve_workbook(path)
    problem = _workbook_problem(path)
    if problem:
        return problem
    rows = core.xlsx_read(path)
    if not rows:
        return "no rows · " + path
    header = [str(value).strip().lower() for value in rows[0]]
    column = header.index("uid") if "uid" in header else 0
    uids = set()
    records = 0
    for row in rows[1:]:
        if any(str(value).strip() for value in row):
            records += 1
        if column < len(row):
            uid = str(row[column]).strip()
            if uid:
                uids.add(uid)
    return "%d records · %d unique uids · %s" % (records, len(uids), path)
