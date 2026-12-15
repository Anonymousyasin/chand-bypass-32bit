#!/usr/bin/env python3
# tools/harvest_captcha.py - collect facebook checkpoint captchas into a folder
import argparse
import base64
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chand_bypass as chand

DEFAULT_DIR = "/storage/emulated/0/captcha"

CLICK_CONTINUE_JS = """
const els = document.querySelectorAll('div[role=button],button');
for (const el of els) {
  const box = el.getBoundingClientRect();
  const label = (el.getAttribute('aria-label') || el.innerText || '').trim();
  if (box.width > 0 && /^continue$/i.test(label)) { el.click(); return 'continue'; }
}
return '';
"""

CAPTCHA_STATE_JS = """
const img = document.querySelector("img[src*='/captcha/'],img[src*='tfbimage']");
const field = [...document.querySelectorAll('input')].find(
  (e) => e.offsetWidth > 0 && !/hidden|checkbox|radio/i.test(e.type || 'text'));
return { src: img ? img.src : '', input: !!field };
"""

SUBMIT_WRONG_JS = """
const field = [...document.querySelectorAll('input')].find(
  (e) => e.offsetWidth > 0 && !/hidden|checkbox|radio/i.test(e.type || 'text'));
if (!field) return 'no-input';
const desc = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
if (desc && desc.set) desc.set.call(field, 'zzzz'); else field.value = 'zzzz';
field.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: 'zzzz' }));
field.dispatchEvent(new Event('change', { bubbles: true }));
const els = document.querySelectorAll('div[role=button],button');
for (const el of els) {
  const box = el.getBoundingClientRect();
  const label = (el.getAttribute('aria-label') || el.innerText || '').trim();
  if (box.width > 0 && /^continue$/i.test(label)) { el.click(); return 'submitted'; }
}
return 'no-button';
"""


def challenge_id(src):
    marker = "captcha_challenge_code="
    if marker in src:
        return src.split(marker, 1)[1].split("&", 1)[0]
    return str(int(time.time() * 1000))


def load_cookies(path, row_index=-1):
    rows = chand.xlsx_read(path)
    if not rows:
        raise SystemExit(f"no rows in {path}")
    row = rows[row_index]
    jar = {}
    for part in str(row[3] or "").split(";"):
        name, sep, value = part.strip().partition("=")
        if name and sep:
            jar[name.strip()] = value.strip()
    return row[0], jar


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-o", "--out", default=DEFAULT_DIR)
    parser.add_argument("-n", "--count", type=int, default=100)
    parser.add_argument("--xlsx", default=os.path.join(
        os.environ.get("CHAND_HOME", os.path.expanduser("~")),
        "exports/facebook_accounts.xlsx"))
    parser.add_argument("--row", type=int, default=-1, help="workbook row (0 = header)")
    parser.add_argument("--delay", type=float, default=0.6)
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    uid, jar = load_cookies(args.xlsx, args.row)
    print(f"[*] account {uid} · saving to {args.out}", flush=True)

    proc, base, handle = chand.start_driver("chrome")
    wd = chand.WD(base, "chrome")
    saved = 0
    try:
        wd.new_session()
        wd.nav("https://www.facebook.com/")
        time.sleep(1.5)
        for name, value in jar.items():
            wd._req("POST", wd._s("/cookie"), {"cookie": {
                "name": name, "value": value, "domain": ".facebook.com", "path": "/"}}, timeout=10)
        wd.nav("https://www.facebook.com/settings?tab=security")
        time.sleep(8)
        clicked = wd.execute(CLICK_CONTINUE_JS)
        print(f"[*] checkpoint intro: {clicked or 'already past'}", flush=True)
        misses = 0
        while saved < args.count:
            state = wd.execute(CAPTCHA_STATE_JS) or {}
            if not state.get("src") or not state.get("input"):
                misses += 1
                if misses > 20:
                    print("[!] captcha never appeared", flush=True)
                    break
                if clicked:
                    wd.execute(CLICK_CONTINUE_JS)
                    clicked = ""
                time.sleep(1.5)
                continue
            misses = 0
            image = wd.execute_async(chand.CAPTCHA_GRAB_JS, timeout=25) or ""
            if not image:
                time.sleep(1)
                continue
            name = challenge_id(state.get("src") or "")
            target = os.path.join(args.out, f"{name}.jpg")
            if not os.path.exists(target):
                with open(target, "wb") as handle_out:
                    handle_out.write(base64.b64decode(image.split(",", 1)[1]))
                saved += 1
                print(f"[{saved}/{args.count}] {target}", flush=True)
            wd.execute(SUBMIT_WRONG_JS)
            time.sleep(args.delay + 1.2)
    finally:
        try:
            wd.quit()
        except Exception:
            pass
        chand.stop_process_group(proc)
        try:
            handle.close()
        except Exception:
            pass
    print(f"[*] done, {saved} captchas in {args.out}", flush=True)


if __name__ == "__main__":
    main()
