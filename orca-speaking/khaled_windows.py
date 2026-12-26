#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""قائمة النوافذ المفتوحة على لينكس، بديل شريط التاسك.

بتشتغل لوحدها كبرنامج صغير، مش جوه أوركا، عشان لو حصل فيها خطأ مايوقعش أوركا.

القاعدة: النوافذ الحقيقية بس. الشريط (panel) وسطح المكتب والأيقونات وأي حاجة
شبههم مابيظهروش في القايمة. والقايمة بتنطق عنوان النافذة بس، و Enter بينقل
للنافذة، ومابيعملش أي حاجة تانية زي الإغلاق.

المصادر بالترتيب: wnck (أنضف مصدر)، وبعده X11 مباشرة من غير أي أداة خارجية
(_NET_CLIENT_LIST والتفعيل برسالة _NET_ACTIVE_WINDOW)، وبعده wmctrl،
وبعده شجرة الوصول (AT-SPI).
"""

import ctypes
import os
import shutil
import subprocess
import sys
import time
from ctypes.util import find_library

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

# أسماء بتدل على الشريط أو سطح المكتب، مش على نافذة
SKIP_HINTS = (
    "panel", "mate-panel", "gnome-panel", "xfce4-panel", "lxpanel", "lxqt-panel",
    "plank", "docky", "tint2", "polybar", "waybar", "conky", "wingpanel",
    "budgie-panel", "desktop", "xdesktop", "caja-desktop", "nautilus-desktop",
    "nemo-desktop", "pcmanfm-desktop", "i3bar", "slstatus", "stalonetray",
)

SKIP_TITLES = ("desktop", "top panel", "bottom panel", "panel", "سطح المكتب", "الشريط")


def looks_like_chrome(text):
    """هل الاسم ده شريط أو سطح مكتب؟"""
    low = (text or "").strip().lower()
    if not low:
        return False
    if low in SKIP_TITLES:
        return True
    return any(hint in low for hint in SKIP_HINTS)


# ---------------------------------------------------------------------------
# X11 مباشرة: قراءة قايمة النوافذ والتفعيل، من غير wmctrl ولا xdotool
# ---------------------------------------------------------------------------
_X11 = None
_X11_ERROR_SEEN = False


def _x11_error_handler(display, event):
    """بيبتلع أخطاء X بدل ما المعالج الافتراضي يقفل البرنامج."""
    global _X11_ERROR_SEEN
    _X11_ERROR_SEEN = True
    return 0


_ERROR_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(
    _x11_error_handler
)


def _x11_lib():
    global _X11
    if _X11 is None:
        name = find_library("X11") or "libX11.so.6"
        lib = ctypes.CDLL(name)
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        lib.XDefaultRootWindow.restype = ctypes.c_ulong
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XInternAtom.restype = ctypes.c_ulong
        lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        lib.XGetWindowProperty.restype = ctypes.c_int
        lib.XGetWindowProperty.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
        ]
        lib.XFree.argtypes = [ctypes.c_void_p]
        lib.XSetErrorHandler.argtypes = [ctypes.c_void_p]
        lib.XSetErrorHandler.restype = ctypes.c_void_p
        lib.XSendEvent.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p
        ]
        lib.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.XFlush.argtypes = [ctypes.c_void_p]
        # مهم: معالج أخطاء بيبتلع، عشان نافذة اتقفلت في نص الشغل ما توقعناش
        lib.XSetErrorHandler(ctypes.cast(_ERROR_HANDLER, ctypes.c_void_p))
        _X11 = lib
    return _X11


def _x11_atom(lib, dpy, name):
    return lib.XInternAtom(dpy, name.encode("ascii"), False)


def _x11_prop_raw(lib, dpy, xid, name):
    """بيرجع (format, nitems, pointer) أو None. المتصل هو اللي يعمل XFree."""
    atom = _x11_atom(lib, dpy, name)
    actual_type = ctypes.c_ulong(0)
    actual_format = ctypes.c_int(0)
    nitems = ctypes.c_ulong(0)
    bytes_after = ctypes.c_ulong(0)
    prop = ctypes.POINTER(ctypes.c_ubyte)()
    status = lib.XGetWindowProperty(
        dpy, xid, atom, 0, 4096, False, 0,
        ctypes.byref(actual_type), ctypes.byref(actual_format),
        ctypes.byref(nitems), ctypes.byref(bytes_after), ctypes.byref(prop),
    )
    if status != 0 or not prop or nitems.value == 0:
        if prop:
            lib.XFree(ctypes.cast(prop, ctypes.c_void_p))
        return None
    return actual_format.value, nitems.value, prop


def _x11_prop_ulongs(lib, dpy, xid, name):
    """قايمة أرقام من خاصية (atoms أو أرقام نوافذ)."""
    raw = _x11_prop_raw(lib, dpy, xid, name)
    if raw is None:
        return []
    fmt, count, prop = raw
    try:
        if fmt == 32:
            # على لينكس 64 بت، عنصر الـ 32 بيتخزن في long (8 بايت)
            arr = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ulong))
            return [int(arr[i]) for i in range(count)]
        if fmt == 16:
            arr = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ushort))
            return [int(arr[i]) for i in range(count)]
        if fmt == 8:
            arr = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ubyte))
            return [int(arr[i]) for i in range(count)]
        return []
    finally:
        lib.XFree(ctypes.cast(prop, ctypes.c_void_p))


def _x11_prop_text(lib, dpy, xid, names):
    """أول خاصية نصية موجودة من القايمة."""
    for name in names:
        raw = _x11_prop_raw(lib, dpy, xid, name)
        if raw is None:
            continue
        _fmt, count, prop = raw
        try:
            data = ctypes.string_at(prop, count)
        finally:
            lib.XFree(ctypes.cast(prop, ctypes.c_void_p))
        for encoding in ("utf-8", "latin-1"):
            try:
                text = data.decode(encoding).strip("\x00").strip()
                if text:
                    return text
            except Exception:
                continue
    return ""


def _x11_window_info(lib, dpy, xid):
    """بيرجع تفاصيل النافذة، أو None لو مش نافذة عادية."""
    keep = {
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_NORMAL"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_DIALOG"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_UTILITY"),
    }
    skip_types = {
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_DESKTOP"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_DOCK"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_TOOLBAR"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_MENU"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_SPLASH"),
        _x11_atom(lib, dpy, "_NET_WM_WINDOW_TYPE_NOTIFICATION"),
    }
    types = _x11_prop_ulongs(lib, dpy, xid, "_NET_WM_WINDOW_TYPE")
    if any(t in skip_types for t in types):
        return None
    if types and not any(t in keep for t in types):
        return None
    skip_taskbar = _x11_atom(lib, dpy, "_NET_WM_STATE_SKIP_TASKBAR")
    states = _x11_prop_ulongs(lib, dpy, xid, "_NET_WM_STATE")
    if skip_taskbar in states:
        return None
    pids = _x11_prop_ulongs(lib, dpy, xid, "_NET_WM_PID")
    pid = pids[0] if pids else 0
    title = _x11_prop_text(lib, dpy, xid, ["_NET_WM_NAME", "WM_NAME"])
    wm_class = _x11_prop_text(lib, dpy, xid, ["WM_CLASS"])
    app = ""
    if wm_class:
        parts = [p for p in wm_class.replace("\x00", " ").split() if p]
        if parts:
            app = parts[-1]
    if pid and not app:
        app = _process_name(pid, "")
    return {"pid": pid, "title": title, "app": app}


def x11_windows():
    """بيرجع النوافذ من X11 مباشرة. بيرجع None لو X11 مش متاح."""

    try:
        lib = _x11_lib()
    except Exception:
        return None
    dpy = lib.XOpenDisplay(None)
    if not dpy:
        return None
    try:
        root = lib.XDefaultRootWindow(dpy)
        ids = _x11_prop_ulongs(lib, dpy, root, "_NET_CLIENT_LIST")
        if not ids:
            return None
        own_pid = os.getpid()
        windows = []
        for xid in ids:
            try:
                info = _x11_window_info(lib, dpy, xid)
            except Exception:
                continue
            if info is None:
                continue
            if info["pid"] and info["pid"] == own_pid:
                continue
            if not info["title"].strip() and not info["app"].strip():
                continue
            if looks_like_chrome(info["app"]) or looks_like_chrome(info["title"]):
                continue
            windows.append({
                "app": info["app"],
                "title": info["title"],
                "id": "0x%08x" % xid,
                "xid": xid,
            })
        return sorted(windows, key=_id_key)
    except Exception:
        return None
    finally:
        lib.XCloseDisplay(dpy)


class _XClientMessageData(ctypes.Union):
    _fields_ = [
        ("b", ctypes.c_char * 20),
        ("s", ctypes.c_short * 10),
        ("l", ctypes.c_long * 5),
    ]


class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", _XClientMessageData),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [
        ("type", ctypes.c_int),
        ("xclient", _XClientMessageEvent),
        ("pad", ctypes.c_long * 24),
    ]


def activate_x11(window):
    """تفعيل برسالة _NET_ACTIVE_WINDOW، زي wmctrl بالظبط بس من غيره."""
    global _X11_ERROR_SEEN
    xid = window.get("xid")
    if xid is None:
        return False
    try:
        lib = _x11_lib()
    except Exception:
        return False
    dpy = lib.XOpenDisplay(None)
    if not dpy:
        return False
    try:
        _X11_ERROR_SEEN = False
        # الأول نتأكد إن النافذة لسه موجودة، عشان نافذة اتقفلت ما ترجعش نجاح كاذب
        probe = _x11_prop_raw(lib, dpy, xid, "WM_NAME")
        if probe is not None:
            lib.XFree(ctypes.cast(probe[2], ctypes.c_void_p))
        lib.XSync(dpy, False)
        if _X11_ERROR_SEEN:
            return False
        net_active = _x11_atom(lib, dpy, "_NET_ACTIVE_WINDOW")
        root = lib.XDefaultRootWindow(dpy)
        event = _XEvent()
        event.xclient.type = 33  # ClientMessage
        event.xclient.serial = 0
        event.xclient.send_event = 1
        event.xclient.display = dpy
        event.xclient.window = xid
        event.xclient.message_type = net_active
        event.xclient.format = 32
        event.xclient.data.l[0] = 2  # المصدر: قايمة مهام
        event.xclient.data.l[1] = int(time.time()) & 0xFFFFFFFF
        event.xclient.data.l[2] = 0
        mask = (1 << 20) | (1 << 19)  # SubstructureRedirect | SubstructureNotify
        lib.XSendEvent(dpy, root, False, mask, ctypes.byref(event))
        lib.XSync(dpy, False)
        if _X11_ERROR_SEEN:
            return False
        return True
    except Exception:
        return False
    finally:
        lib.XCloseDisplay(dpy)


# ---------------------------------------------------------------------------
# AT-SPI: آخر مصدر، والتفعيل بطلب التركيز من البرنامج نفسه
# ---------------------------------------------------------------------------
def atspi_windows():
    """بيرجع النوافذ من شجرة الوصول. بيرجع None لو AT-SPI مش متاح."""

    try:
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except Exception:
        return None

    windows = []
    try:
        desktop = Atspi.get_desktop(0)
    except Exception:
        return None

    frame_roles = set()
    for role_name in ("FRAME", "DIALOG"):
        role = getattr(Atspi.Role, role_name, None)
        if role is not None:
            frame_roles.add(role)

    try:
        app_count = Atspi.Accessible.get_child_count(desktop)
    except Exception:
        return None

    for i in range(app_count):
        try:
            app = Atspi.Accessible.get_child_at_index(desktop, i)
        except Exception:
            continue
        if app is None:
            continue
        try:
            app_name = Atspi.Accessible.get_name(app) or ""
        except Exception:
            app_name = ""
        if looks_like_chrome(app_name):
            continue
        try:
            frame_count = Atspi.Accessible.get_child_count(app)
        except Exception:
            continue
        for j in range(frame_count):
            try:
                frame = Atspi.Accessible.get_child_at_index(app, j)
            except Exception:
                continue
            if frame is None:
                continue
            try:
                if Atspi.Accessible.get_role(frame) not in frame_roles:
                    continue
                title = Atspi.Accessible.get_name(frame) or ""
            except Exception:
                continue
            if looks_like_chrome(title):
                continue
            if not title.strip() and not app_name.strip():
                continue
            windows.append({"app": app_name, "title": title, "accessible": frame})

    return windows


def activate_atspi(window):
    """طلب تركيز من البرنامج نفسه. أضعف طريقة، بس أحسن من السكوت."""
    acc = window.get("accessible")
    if acc is None:
        return False
    try:
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi

        component = Atspi.Accessible.get_component_iface(acc)
        if component is None:
            return False
        return bool(Atspi.Component.grab_focus(component))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# المصادر المشتركة
# ---------------------------------------------------------------------------
def _process_name(pid, fallback):
    """اسم البرنامج من /proc، وأسماء زي modal مش مفيدة."""

    try:
        with open("/proc/%s/comm" % int(pid), "r", encoding="utf-8") as handle:
            name = handle.read().strip()
        if name:
            return name
    except Exception:
        pass
    return fallback


def _id_key(window):
    """ترتيب ثابت بالمعرّف، عشان القايمة ما تتغيرش لما نفعّل نافذة."""
    raw = window.get("id") or ""
    try:
        return int(str(raw), 16)
    except Exception:
        return 1 << 62


def _decimal_id(window):
    raw = window.get("id") or ""
    try:
        return int(str(raw), 16)
    except Exception:
        return None


def wmctrl_windows():
    """بيرجع النوافذ من wmctrl. بيرجع None لو الأمر مش موجود."""

    if not shutil.which("wmctrl"):
        return None
    try:
        result = subprocess.run(
            ["wmctrl", "-lp"], capture_output=True, text=True, timeout=5
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None

    windows = []
    for line in result.stdout.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        win_id, _desktop, pid, wm_class, title = parts
        app = _process_name(pid, wm_class)
        if looks_like_chrome(app) or looks_like_chrome(wm_class) or looks_like_chrome(title):
            continue
        windows.append({"app": app, "title": title, "id": win_id})
    return sorted(windows, key=_id_key)


def activate_xdotool(window):
    """تفعيل بمعرّف النافذة نفسه. مافيش مطابقة بالاسم خالص."""
    number = _decimal_id(window)
    if number is None:
        return False
    if not shutil.which("xdotool"):
        return False
    try:
        result = subprocess.run(
            ["xdotool", "windowactivate", "--sync", str(number)],
            capture_output=True, timeout=8
        )
        return result.returncode == 0
    except Exception:
        return False


def activate_wmctrl(window):
    win_id = window.get("id")
    if not win_id:
        return False
    try:
        return subprocess.run(["wmctrl", "-i", "-a", win_id],
                              capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False


def wnck_windows():
    """بيرجع النوافذ من wnck. بيرجع None لو wnck مش متاح."""

    try:
        gi.require_version("Wnck", "3.0")
        from gi.repository import Wnck
    except Exception:
        return None

    try:
        screen = Wnck.Screen.get_default()
        if screen is None:
            return None
        screen.force_update()
        wanted = set()
        for name in ("NORMAL", "DIALOG"):
            value = getattr(Wnck.WindowType, name, None)
            if value is not None:
                wanted.add(value)
        windows = []
        for w in screen.get_windows():
            try:
                if w.is_skip_tasklist():
                    continue
                if wanted and w.get_window_type() not in wanted:
                    continue
                app = w.get_application_name() or w.get_class_instance_name() or ""
                title = w.get_name() or ""
                if looks_like_chrome(app) or looks_like_chrome(title):
                    continue
                windows.append({"app": app, "title": title, "wnck": w,
                                "id": "0x%08x" % int(w.get_xid())})
            except Exception:
                continue
        return sorted(windows, key=_id_key)
    except Exception:
        return None


def activate_wnck(window):
    w = window.get("wnck")
    if w is None:
        return False
    try:
        w.activate(Gtk.get_current_event_time())
        return True
    except Exception:
        return False


def collect():
    """بيرجع (نوافذ، اسم المصدر). الترتيب: wnck، X11، wmctrl، AT-SPI."""

    for getter in (wnck_windows, x11_windows, wmctrl_windows, atspi_windows):
        try:
            windows = getter()
        except Exception:
            windows = None
        if windows:
            return windows, getter.__name__.replace("_windows", "")
    return [], ""


def activate(window, backend):
    """بينقل التركيز للنافذة بس، بمعرّفها. مابيقفلش ومابيعملش أي حاجة تانية."""

    try:
        if window.get("xid") is not None and activate_x11(window):
            return True
        if _decimal_id(window) is not None:
            if activate_xdotool(window):
                return True
            if activate_wmctrl(window):
                return True
        if activate_wnck(window):
            return True
        return activate_atspi(window)
    except Exception:
        return False


def label_for(index, window):
    """عنوان النافذة بس، من غير اسم البرنامج."""
    title = (window.get("title") or "").strip()
    if not title:
        title = (window.get("app") or "").strip()
    return "%d. %s" % (index, title)


class WindowList(Gtk.Window):
    def __init__(self, windows, backend):
        Gtk.Window.__init__(self, title="النوافذ المفتوحة")
        self.windows = windows
        self.backend = backend
        self.set_default_size(700, 480)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_border_width(8)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add(box)

        if windows:
            heading = "النوافذ المفتوحة: %d. اختار بالسهم فوق وتحت، و Enter ينقلك." % len(windows)
        elif not backend:
            heading = ("مش قادر أقرا قايمة النوافذ على النظام ده. "
                       "جرب تثبت wmctrl أو wnck وبعدين افتح القايمة تاني.")
        else:
            heading = "مفيش نوافذ مفتوحة."
        self.header = Gtk.Label(label=heading, xalign=0)
        self.header.set_line_wrap(True)
        box.pack_start(self.header, False, False, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(False)
        self.listbox.connect("row-activated", self.on_row_activated)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.listbox)
        box.pack_start(scroller, True, True, 0)

        windows = sorted(windows, key=_id_key)
        self.windows = windows
        for index, window in enumerate(windows, start=1):
            row = Gtk.ListBoxRow()
            label = Gtk.Label(label=label_for(index, window), xalign=0)
            label.set_line_wrap(True)
            label.set_margin_top(6)
            label.set_margin_bottom(6)
            label.set_margin_start(6)
            label.set_margin_end(6)
            row.add(label)
            row.window_data = window
            self.listbox.add(row)

        close_button = Gtk.Button(label="إغلاق")
        close_button.connect("clicked", lambda *_: self.destroy())
        box.pack_start(close_button, False, False, 0)

        self.connect("key-press-event", self.on_key_press)
        self.connect("destroy", Gtk.main_quit)
        self.show_all()

        rows = self.listbox.get_children()
        if rows:
            rows[0].grab_focus()
            self.listbox.select_row(rows[0])
        else:
            close_button.grab_focus()

    def on_row_activated(self, _listbox, row):
        window = getattr(row, "window_data", None)
        if window is None:
            return
        if activate(window, self.backend):
            self.destroy()
            return
        # التفعيل فشل: منقفلش القايمة، وبنقول بدل ما نسكت
        self.header.set_text(
            "ماقدرتش أنقل للنافذة اللي اخترتها. "
            "جرب صف تاني، أو اقفل وشغل الفحص: bash install.sh doctor"
        )

    def on_key_press(self, _widget, event):
        if event.keyval == 65307:  # Escape
            self.destroy()
            return True
        return False


def main():
    windows, backend = collect()

    if "--dump" in sys.argv:
        print("backend: %s" % (backend or "none"))
        if not windows:
            print("no windows")
        for index, window in enumerate(windows, start=1):
            print(label_for(index, window))
        return 0

    win = WindowList(windows, backend)
    win.present()
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
