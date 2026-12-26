#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تسجيل إشعارات لينكس في مجلد ~/Downloads/notifications.

الطريقة: بنسمع رسائل D-Bus اللي رايحة لخدمة الإشعارات
(org.freedesktop.Notifications) من غير ما نحل محل خدمة الإشعارات نفسها،
فالإشعارات بتظهر عادي زي ما هي.

ملف واحد لكل يوم: notifications-YYYY-MM-DD.txt

الاستخدام:
    python3 khaled_notif_watch.py                يبدأ التسجيل ويقعد شغال
    python3 khaled_notif_watch.py --print-last   يطبع آخر إشعار مسجل
"""

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime

OUT_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "notifications")
MATCH = (
    "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
)
STRING_RE = re.compile(r'^\s+string "(.*)"\s*$')
BYTE_RE = re.compile(r"\bbyte (\d+)\b")


def out_path(when=None):
    when = when or datetime.now()
    return os.path.join(OUT_DIR, "notifications-%s.txt" % when.strftime("%Y-%m-%d"))


def parse_block(lines):
    """بيحوّل بلوك من dbus-monitor لإشعار. بيرجع None لو مش إشعار."""

    if not lines or "member=Notify" not in lines[0]:
        return None

    strings = []
    urgency = None
    for index, line in enumerate(lines[1:], start=1):
        match = STRING_RE.match(line)
        if not match:
            continue
        value = match.group(1)
        strings.append(value)
        if value == "urgency":
            for follow in lines[index + 1:index + 3]:
                byte_match = BYTE_RE.search(follow)
                if byte_match:
                    urgency = int(byte_match.group(1))
                    break

    app = strings[0] if len(strings) > 0 else ""
    summary = strings[2] if len(strings) > 2 else ""
    body = strings[3] if len(strings) > 3 else ""

    if not (app or summary or body):
        return None

    return {
        "app": app,
        "summary": summary,
        "body": body,
        "urgency": urgency,
        "time": datetime.now(),
    }


def format_entry(entry):
    """سطر واحد لكل إشعار: التاريخ والوقت، البرنامج، النص."""

    stamp = entry["time"].strftime("%Y-%m-%d %H:%M:%S")
    app = (entry["app"] or "").replace("\n", " ").strip()
    summary = (entry["summary"] or "").replace("\n", " ").strip()
    body = (entry["body"] or "").replace("\n", " ").strip()
    text = summary
    if body:
        text = "%s: %s" % (summary, body) if summary else body
    return "%s | %s | %s" % (stamp, app, text)


def write_entry(entry):
    """الأحدث فوق: السطر الجديد بيتحط أول الملف."""

    os.makedirs(OUT_DIR, exist_ok=True)
    path = out_path(entry["time"])
    line = format_entry(entry)
    existing = ""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            existing = handle.read()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(line + "\n" + existing)
        handle.flush()
    return path


def print_last():
    """بيقرا أحدث إشعار، وهو أول سطر في أحدث ملف."""

    if not os.path.isdir(OUT_DIR):
        print("مفيش إشعارات متسجلة")
        return 0
    files = sorted(
        name for name in os.listdir(OUT_DIR) if name.startswith("notifications-")
    )
    if not files:
        print("مفيش إشعارات متسجلة")
        return 0
    path = os.path.join(OUT_DIR, files[-1])
    lines = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                lines.append(line)
    if not lines:
        print("مفيش إشعارات متسجلة")
        return 0
    # بنختار الأحدث بالوقت نفسه، مش بترتيب السطور، عشان ما نغلطش لو الترتيب اتغير
    def stamp(line):
        head = line.split(" | ", 1)[0].strip()
        try:
            return datetime.strptime(head, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    best = lines[0]
    best_time = stamp(lines[0])
    for line in lines[1:]:
        when = stamp(line)
        if when is not None and (best_time is None or when > best_time):
            best, best_time = line, when
    parts = [part.strip() for part in best.split(" | ", 2)]
    if len(parts) == 3:
        print("وقت %s. البرنامج %s. %s" % (parts[0], parts[1], parts[2]))
    else:
        print(best)
    return 0


def main(argv):
    if "--print-last" in argv:
        return print_last()

    parent_pid = None
    if "--parent-pid" in argv:
        try:
            parent_pid = int(argv[argv.index("--parent-pid") + 1])
        except Exception:
            parent_pid = None

    if not shutil.which("dbus-monitor"):
        sys.stderr.write("dbus-monitor مش موجود على الجهاز\n")
        return 3

    os.makedirs(OUT_DIR, exist_ok=True)

    command = ["dbus-monitor", "--session", MATCH]
    if shutil.which("stdbuf"):
        command = ["stdbuf", "-oL"] + command

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
            bufsize=1,
        )
    except Exception as error:
        sys.stderr.write("مش قادر أشغل dbus-monitor: %s\n" % error)
        return 3

    block = []
    last_check = time.time()
    idle_flush = 0.6
    lines = queue.Queue()

    def reader(stream):
        try:
            for raw in stream:
                lines.put(raw.rstrip("\n"))
        except Exception:
            pass
        lines.put(None)

    def flush():
        entry = parse_block(block)
        if entry:
            write_entry(entry)
        del block[:]

    threading.Thread(target=reader, args=(process.stdout,), daemon=True).start()

    try:
        while True:
            try:
                line = lines.get(timeout=idle_flush)
            except queue.Empty:
                if block:
                    # مفيش رسائل جديدة: نكتب اللي اتجمع، عشان آخر إشعار مايضيعش
                    flush()
                continue

            if line is None:
                break

            if line.startswith("method call") or line.startswith("signal ") \
                    or line.startswith("method return") or line.startswith("error "):
                if block:
                    flush()
                block.append(line)
            elif line.strip():
                block.append(line)

            now = time.time()
            if parent_pid and now - last_check > 5:
                last_check = now
                try:
                    os.kill(parent_pid, 0)
                except Exception:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        if block:
            try:
                flush()
            except Exception:
                pass
        try:
            process.terminate()
        except Exception:
            pass

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
