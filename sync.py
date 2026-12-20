#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
shatnouf-sync — ينسخ رسائل الحجز من الريلاي (ntfy) إلى data.json

الفكرة:
  - الصفحة بتنشر كل حجز كرسالة جديدة (append-only) على توبيك واحد على اتنين سيرفرات ntfy.
  - السيرفرات دي بتحتفظ بالرسايل ١٢ ساعة بس.
  - الجوب ده بيشتغل كل ١٠ دقايق، بيقرا الرسايل، وبيضيف الجديد في data.json جوه الريبو.
  - data.json بيتقدم من GitHub Pages، فالصفحة بتقراه على طول وبيبقى دائم.

مفيش أي أسرار هنا: التوبيك عام والقراءة مسموحة للكل.
"""

import json
import os
import sys
import datetime
import urllib.request

TOPIC = os.environ.get("NTFY_TOPIC", "shatnouf-kora-9f2k7q4x1mz")
RELAYS = [
    "https://ntfy.envs.net",
    "https://ntfy.adminforge.de",
]
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data.json")
KEEP_DAYS = 35


def log(msg):
    print(msg, flush=True)


def fetch_relay(base):
    url = "%s/%s/json?poll=1&since=all" % (base, TOPIC)
    req = urllib.request.Request(url, headers={"User-Agent": "shatnouf-sync/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", "replace")


def clean_name(value):
    if value is None:
        return ""
    text = str(value)
    text = "".join(ch for ch in text if ch.isprintable() or ch == " ")
    text = " ".join(text.split())
    return text[:28].strip()


def parse_booking(raw):
    try:
        obj = json.loads(raw)
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    bid = str(obj.get("id") or "").strip()
    name = clean_name(obj.get("n"))
    week = str(obj.get("w") or "").strip()
    try:
        stamp = int(obj.get("t") or 0)
    except Exception:
        stamp = 0
    if not bid or not name or len(week) != 10 or week[4] != "-" or week[7] != "-":
        return None
    return {"id": bid, "n": name, "w": week, "t": stamp}


def load_data():
    try:
        with open(DATA, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        rows = obj.get("bookings") or []
        return [b for b in (parse_booking(json.dumps(r, ensure_ascii=False)) for r in rows) if b]
    except FileNotFoundError:
        return []
    except Exception as exc:
        log("data.json غير مقروء (%s) — هبدأ من جديد" % exc)
        return []


def main():
    known = {b["id"]: b for b in load_data()}
    before = len(known)
    errors = 0

    for base in RELAYS:
        try:
            payload = fetch_relay(base)
        except Exception as exc:
            errors += 1
            log("تعذر قراءة %s: %s" % (base, exc))
            continue
        added = 0
        for line in payload.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except Exception:
                continue
            if event.get("event") != "message":
                continue
            booking = parse_booking(event.get("message") or "")
            if not booking:
                continue
            if not booking["t"] and event.get("time"):
                booking["t"] = int(event["time"]) * 1000
            if booking["id"] not in known:
                known[booking["id"]] = booking
                added += 1
        log("%s: %d رسالة، %d جديد" % (base, len(payload.splitlines()), added))

    if errors == len(RELAYS):
        log("كل الريلايات واقعة — مفيش تغيير")
        return 1

    cutoff = (datetime.date.today() - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    rows = [b for b in known.values() if b["w"] >= cutoff]
    rows.sort(key=lambda b: (b["w"], b["t"], b["id"]))

    payload = {"bookings": rows}
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    try:
        with open(DATA, "r", encoding="utf-8") as fh:
            current = fh.read()
    except FileNotFoundError:
        current = ""
    if text == current:
        log("مفيش تغيير (%d حجز محفوظ)" % len(rows))
        return 0
    with open(DATA, "w", encoding="utf-8") as fh:
        fh.write(text)
    log("اتحدث: %d حجز محفوظ (كان %d)" % (len(rows), before))
    return 0


if __name__ == "__main__":
    sys.exit(main())
