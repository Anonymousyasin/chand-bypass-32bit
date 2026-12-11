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


def exec_js(code, args_json="[]", timeout_ms=25000, async_=False):
    raw = Bridge.exec(str(code), str(args_json), int(timeout_ms), bool(async_))
    if raw is None:
        return None
    return json.loads(str(raw))


def cookies():
    raw = Bridge.cookies()
    return json.loads(str(raw or "[]"))


def diag():
    return str(Bridge.diag())


def navigate(url):
    Bridge.navigate(str(url))


def url():
    return str(Bridge.url() or "")


def clear_cookies():
    Bridge.clearCookies()


def reset():
    Bridge.reset()


def alive():
    return bool(Bridge.alive())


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


def run(count=1, password=""):
    _install_tee()
    try:
        count = max(1, min(10000, int(count)))
        password = str(password or "")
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
        App.state("Creating %d account%s" % (count, "" if count == 1 else "s"))
        result = core.quick_create(cfg, count, password)
        App.finished(json.dumps(result))
    except Exception:
        text = traceback.format_exc()
        App.log(text)
        App.finished(json.dumps({"error": text.strip().splitlines()[-1][:300]}))
