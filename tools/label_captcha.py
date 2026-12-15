#!/usr/bin/env python3
# tools/label_captcha.py - label harvested captchas through a solver key or by hand
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chand_bypass as chand

DEFAULT_DIR = "/storage/emulated/0/captcha"


def load_labels(path):
    labels = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as handle:
            for row in csv.reader(handle):
                if len(row) >= 2 and row[0] != "file":
                    labels[row[0]] = row[1]
    return labels


def save_label(path, name, text):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        if new:
            writer.writerow(["file", "text"])
        writer.writerow([name, text])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--dir", default=DEFAULT_DIR)
    parser.add_argument("-l", "--labels", default="captcha_labels.csv")
    parser.add_argument("--manual", action="store_true", help="type labels by hand")
    parser.add_argument("--min-len", type=int, default=4)
    args = parser.parse_args()

    cfg = chand.load_config()
    labels = load_labels(args.labels)
    files = sorted(
        name for name in os.listdir(args.dir)
        if name.lower().endswith((".jpg", ".jpeg", ".png")) and name not in labels
    )
    print(f"[*] {len(files)} unlabeled · {len(labels)} labeled", flush=True)
    done = 0
    for name in files:
        path = os.path.join(args.dir, name)
        if args.manual:
            print(f"\n{path}")
            text = input("text (empty = skip, q = quit): ").strip()
            if text.lower() == "q":
                break
            if not text:
                continue
        else:
            with open(path, "rb") as handle:
                image = "data:image/jpeg;base64," + chand.base64.b64encode(handle.read()).decode()
            text = chand.solve_captcha(image, cfg)
            if not text:
                print(f"[!] no answer for {name}, stopping (check captcha_key)", flush=True)
                break
        if len(text) < args.min_len:
            continue
        save_label(args.labels, name, text)
        labels[name] = text
        done += 1
        print(f"[{done}] {name} -> {text}", flush=True)
    print(f"[*] labeled {done} new captchas into {args.labels}")


if __name__ == "__main__":
    main()
