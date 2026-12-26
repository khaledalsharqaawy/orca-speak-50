"""Orca last spoken, version 8. Works with Orca 45 to 50 (51+ uses the extension).

Remembers the last 100 things Orca spoke, lets Shift+F11 / Shift+F12 walk through
them, Ctrl+Shift+F11 opens a list of them (or saves it to a text file), and keeps the newest one in ~/.local/share/orca-last-spoken/last.txt so
F12 (orca-copy-last) can copy it. It never changes what Orca says.
"""
# ---- CORE BEGIN (shared with the Orca 51 extension) ----
import os
import re
import tempfile
import time
import configparser
import json

STATE_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"),
    "orca-last-spoken",
)
LAST_FILE = os.path.join(STATE_DIR, "last.txt")
CMD_DIR = os.path.join(STATE_DIR, "cmds")
ALIVE_FILE = os.path.join(STATE_DIR, "alive")
SNAP_FILE = os.path.join(STATE_DIR, "list.json")
MAX_ITEMS = 100
MSG_OLDEST = "أقدم جملة"
MSG_EMPTY = "مفيش جمل متسجلة"
MSG_SAVED = "اتحفظت القائمة في التحميلات"
MSG_SAVE_FAIL = "مقدرتش أحفظ القائمة"
WALK_IDLE = 20.0   # seconds without a Shift+F11/F12 press before the walk starts over from the newest
OWN_ECHO = 6.0     # seconds during which Orca re-reporting our own spoken text is ignored

# Orca may speak the name of a key we use. Never remember that.
# Key names (also modifiers alone and the Arabic names) are never remembered.
# F11/F12 (the walk keys) and W (the virtual window key) are ignored, alone or with modifiers.
_KEYS = r"(shift|ctrl|control|alt|شيفت|كنترول|كونترول|الت|ألت|إلت)"
_FKEY = r"((f|ف|إف|اف|أف)\s*1[12]|(w|و|دبليو))"
_IGNORE = re.compile(
    r"^\s*(" + _KEYS + r"\s*[+\- ]?\s*)*(" + _FKEY + r")?\s*[.،,]?\s*$", re.IGNORECASE)


# Orca echoes every typed character when key echo is on, and in a terminal that is
# a stream of one-letter utterances. A single letter or digit is key echo, not
# something worth remembering, so it is skipped. keep_single_characters = 1 in
# config.ini keeps them.
_ONE_CHAR = re.compile(r"^\s*\w\s*$", re.UNICODE)


def _keep_single():
    cp = configparser.ConfigParser()
    try:
        cp.read(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                             "orca-last-spoken", "config.ini"), encoding="utf-8")
        return cp.get("main", "keep_single_characters", fallback="0").strip() == "1"
    except Exception:
        return False


KEEP_SINGLE = _keep_single()


def should_ignore(text):
    if (not isinstance(text, str)) or (not text.strip()):
        return True
    t = text.strip()
    if _IGNORE.match(t):
        return True
    if not KEEP_SINGLE and _ONE_CHAR.match(t):
        return True
    return False


def save_last(text, path=None):
    """Atomically store text as last.txt (what F12 copies). True if stored."""
    if not isinstance(text, str) or not text.strip():
        return False
    path = path or LAST_FILE
    d = os.path.dirname(path)
    try:
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".last-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text.strip())
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False
    except OSError:
        return False
    return True


class History:
    """The last MAX_ITEMS sentences and a walking position.

    A walk works on a snapshot taken at the first press, so speech that Orca
    produces while the user is walking (our own sentence being re-reported, key
    echo, focus events) can never send the walk back to the newest. The walk
    starts over only after WALK_IDLE seconds without a press.
    """

    def __init__(self, max_items=MAX_ITEMS, clock=time.time, idle=WALK_IDLE):
        self.max_items = max_items
        self.clock = clock
        self.idle = idle
        self.items = []
        self.snap = None     # frozen copy of items while walking
        self.pos = None      # None = not walking; 0 = newest in snap; 1 = one older ...
        self.last_press = 0.0

    def add(self, text):
        if should_ignore(text):
            return False
        self.items.append(text.strip())
        if len(self.items) > self.max_items:
            del self.items[: len(self.items) - self.max_items]
        return True

    def walking(self):
        return self.pos is not None and self.clock() - self.last_press < self.idle

    def _begin(self):
        """Start a new walk if none is active. Returns True if it just started."""
        if self.pos is None or not self.walking():
            self.snap = list(self.items)
            self.pos = None
            return True
        return False

    def _at(self, pos):
        return self.snap[len(self.snap) - 1 - pos]

    def prev(self):
        """Returns (kind, text). kind: text, edge_old, empty."""
        if not self.items:
            return ("empty", MSG_EMPTY)
        fresh = self._begin()
        self.last_press = self.clock()
        if self.pos is None:
            self.pos = 0  # first press = the newest sentence
        elif self.pos + 1 < len(self.snap):
            self.pos += 1
        else:
            return ("edge_old", MSG_OLDEST)
        return ("text", self._at(self.pos))

    def next(self):
        """One step toward the newest. At the newest (or not walking), the newest again."""
        if not self.items:
            return ("empty", MSG_EMPTY)
        self._begin()
        self.last_press = self.clock()
        if self.pos is None or self.pos == 0:
            self.pos = 0
        else:
            self.pos -= 1
        return ("text", self._at(self.pos))


def _norm(t):
    return " ".join(t.split()) if isinstance(t, str) else ""


def downloads_dir():
    """The user's Downloads folder, read from user-dirs.dirs (no subprocess)."""
    home = os.path.expanduser("~")
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "user-dirs.dirs")
    try:
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                m = re.match(r'\s*XDG_DOWNLOAD_DIR\s*=\s*"(.*)"', line)
                if m:
                    d = m.group(1).replace("$HOME", home)
                    if d and d != home:
                        return d
    except OSError:
        pass
    return os.path.join(home, "Downloads")


def output_dir():
    """Same folder the F12 copies go to (config.ini output_dir, else ~/Downloads/orca-copy)."""
    cp = configparser.ConfigParser()
    try:
        cp.read(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                             "orca-last-spoken", "config.ini"), encoding="utf-8")
        p = cp.get("main", "output_dir", fallback="").strip()
        if p:
            return os.path.expanduser(p)
    except Exception:
        pass
    return os.path.join(downloads_dir(), "orca-copy")


def write_snapshot(items, path=None):
    """Newest-first JSON copy of the history for the list window (a separate process)."""
    path = path or SNAP_FILE
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".list-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"time": time.time(), "items": [_norm(t) for t in reversed(items)]}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return path


def save_list(items, folder=None, now=None):
    """Write items newest first, numbered, one per line, to a new orca-list-*.txt. Returns the path."""
    folder = folder or output_dir()
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M%S", time.localtime(now))
    base = os.path.join(folder, "orca-list-%s" % stamp)
    path = base + ".txt"
    n = 2
    while os.path.exists(path):
        path = "%s-%d.txt" % (base, n)
        n += 1
    lines = ["%d. %s" % (i + 1, _norm(t)) for i, t in enumerate(reversed(items))]
    with open(path, "x", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


class Engine:
    """Records speech, serves walking commands. speaker(text) must speak inside Orca."""

    def __init__(self, speaker=None, saver=save_last, history=None, lister=save_list, clock=time.time, snapshotter=write_snapshot):
        self.clock = clock
        self.history = history or History(clock=clock)
        self.saver = saver
        self.lister = lister
        self.snapshotter = snapshotter
        self.own = []        # (normalized text, time) of what we spoke ourselves
        self.speaker = speaker
        self.muted = 0       # >0 while we speak our own text
        self.chunks = []
        self.depth = 0

    # -- recording --
    def record(self, text):
        if self.muted or should_ignore(text):
            return
        n = _norm(text)
        now = self.clock()
        self.own = [(o, t) for (o, t) in self.own if now - t < OWN_ECHO]
        for o, _ in self.own:
            if o and (n in o or o in n):
                return  # Orca re-reporting what we just said
        walking = self.history.walking()
        if self.history.add(text) and not walking:
            self.saver(text)  # while walking, last.txt keeps the sentence F12 should copy

    # -- commands --
    def handle(self, cmd):
        if cmd == "prev":
            kind, text = self.history.prev()
        elif cmd == "next":
            kind, text = self.history.next()
        elif cmd == "save":
            return self._save_list()
        elif cmd == "snapshot":
            try:
                self.snapshotter(list(self.history.items))
            except Exception:
                pass
            return True
        elif cmd in ("refresh", "last"):
            # يعيد كتابة last.txt من آخر جملة في الذاكرة.
            # بيتنادى من F12 لما last.txt يبقى فاضي أو قديم.
            return self.refresh_last()
        else:
            return False
        if kind == "text":
            self.saver(text)  # F12 now copies the sentence we walked to
        self._say(text)
        return True

    def newest(self):
        """آخر جملة اتسجلت في الذاكرة، أو نص فاضي لو مفيش."""
        for text in reversed(self.history.items):
            if isinstance(text, str) and text.strip():
                return text.strip()
        return ""

    def refresh_last(self):
        """بيضمن إن last.txt فيه آخر جملة. بيرجع True لو اتكتب."""
        text = self.newest()
        if not text:
            return False
        return bool(self.saver(text))

    def _save_list(self):
        if not self.history.items:
            self._say(MSG_EMPTY)
            return True
        try:
            self.lister(list(self.history.items))
            msg = MSG_SAVED
        except Exception:
            msg = MSG_SAVE_FAIL
        self._say(msg)
        return True

    def _say(self, text):
        if self.speaker is None:
            return
        self.own.append((_norm(text), self.clock()))
        self.muted += 1
        try:
            self.speaker(text)
        except Exception:
            pass
        finally:
            self.muted -= 1

    def poll(self, now=None, cmd_dir=None, alive_file=None, max_age=5.0):
        """Run pending command files. Returns how many ran."""
        cmd_dir = cmd_dir or CMD_DIR
        ran = 0
        try:
            names = sorted(os.listdir(cmd_dir))
        except OSError:
            names = []
        now = time.time() if now is None else now
        for n in names:
            p = os.path.join(cmd_dir, n)
            try:
                age = now - os.path.getmtime(p)
                with open(p, encoding="utf-8") as f:
                    cmd = f.read().strip()
                os.unlink(p)
            except OSError:
                continue
            if age > max_age:
                continue  # stale command from when Orca was not listening
            if self.handle(cmd):
                ran += 1
        if alive_file is not False:
            self._beat(alive_file or ALIVE_FILE, now)
        return ran

    _last_beat = 0.0

    def _beat(self, path, now):
        if now - self._last_beat < 4.0:
            return
        self._last_beat = now
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(str(int(now)))
        except OSError:
            pass
# ---- CORE END ----

_installed = None


def install(speech=None, saver=save_last, start_polling=True):
    """Wrap speech.speak, speech._speak, say_all and start the command poller."""
    global _installed
    if _installed is not None:
        return _installed
    if speech is None:
        from orca import speech  # noqa

    orig_speak = getattr(speech, "speak", None)
    orig_inner = getattr(speech, "_speak", None)

    def speaker(text):
        # Orca 45 to 50: speech.stop existed. Orca 50.2 has no speech.stop, so the
        # walk would queue behind whatever Orca is saying. Interrupt through the
        # presentation manager instead (that is what Orca itself calls).
        stopped = False
        for name in ("stop", "cancel"):
            fn = getattr(speech, name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
                stopped = True
                break
        if not stopped:
            try:
                from orca import presentation_manager

                presentation_manager.get_manager().interrupt_presentation()
            except Exception:
                pass
        speech.speak(text)

    eng = Engine(speaker=speaker, saver=saver)

    if orig_inner is not None:
        def _speak(text, *a, **k):
            try:
                if eng.depth > 0:
                    if not eng.muted and isinstance(text, str):
                        eng.chunks.append(text)
                else:
                    eng.record(text)
            except Exception:
                pass
            return orig_inner(text, *a, **k)
        speech._speak = _speak

    if orig_speak is not None:
        def speak(*a, **k):
            eng.depth += 1
            try:
                return orig_speak(*a, **k)
            finally:
                try:
                    eng.depth = max(0, eng.depth - 1)
                    if eng.depth == 0 and eng.chunks:
                        text = " ".join(c for c in eng.chunks if c and c.strip())
                        eng.chunks = []
                        eng.record(text)
                except Exception:
                    pass
        speech.speak = speak

    for name in ("say_all", "sayAll"):
        orig_say = getattr(speech, name, None)
        if orig_say is None:
            continue

        def make(orig):
            def wrapped(iterator, *a, **k):
                def gen():
                    for item in iterator:
                        try:
                            u = getattr(item[0], "utterance", None)
                            if isinstance(u, (list, tuple)):
                                u = " ".join(str(x) for x in u)
                            eng.record(u)
                        except Exception:
                            pass
                        yield item
                return orig(gen(), *a, **k)
            return wrapped
        setattr(speech, name, make(orig_say))

    if start_polling:
        try:
            from gi.repository import GLib

            def tick():
                try:
                    eng.poll()
                except Exception:
                    pass
                return True
            GLib.timeout_add(150, tick)
        except Exception as e:
            print("orca-last-spoken: no command polling:", e)

    _installed = eng
    return eng
