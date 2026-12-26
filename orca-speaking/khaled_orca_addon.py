# -*- coding: utf-8 -*-
"""إضافة خالد لأوركا 50.2. الإصدار 13.

الميزات:
1. Insert + سهم فوق: ترتيب العنصر الحالي من العدد الكلي، مثال "3 من 20".
2. نفس المفتاح مرتين بسرعة: تهجي اسم العنصر حرف حرف.
3. Insert + F10: قايمة النوافذ المفتوحة، بديل شريط المهام.
4. Insert + Shift + N: تشغيل وإيقاف تسجيل الإشعارات في ~/Downloads/notifications.
5. Insert + Shift + R: يقرا آخر إشعار متسجل.
6. Insert + F9: ينسخ آخر كلام منطوق، وبيشتغل جوه القوايم والحوارات.
7. بيب شريط التقدم زي NVDA.
8. كل ضغطة Insert+F9 بتتكتب في السجل بنتيجتها: نجحت ولا فشلت وليه.

الفرق عن الإصدار 10: أوركا 50.2 شالت Script.getKeyBindings و input_event.InputEventHandler،
وبقت الأوامر بتتسجل عن طريق command_manager.add_command مع keybindings.KeyBinding
بالتوقيع الجديد (keysymstring, modifiers, click_count). الإضافة دي بقت تستخدم الواجهة
الرسمية دي، ومابتعملش أي باتش على أوركا نفسه.

لو مفتاح من مفاتيح الإضافة مشغول عند أوركا أو عند إضافة تانية، الإضافة مابتسجلهوش،
وبتكتب السبب في السجل وفي ملف الحالة، وبتقولها مرة واحدة بالصوت بعد التشغيل.

ملف السجلات الوحيد هو مجلد الإشعارات اللي طلبه خالد بنفسه.
"""

VERSION = "14.3"
ORCA_TARGET = "50.2"

import json
import os
import shutil
import subprocess
import sys
import time

POSITION_NOT_AVAILABLE = "الترتيب مش متاح"
NO_NAME = "مفيش اسم للعنصر ده"
ERROR_TEXT = "حصل خطأ في الإضافة"
NO_NOTIFICATIONS = "مفيش إشعارات متسجلة"

_installed = False
_registration = None

HELPER_DIR = os.path.dirname(os.path.abspath(__file__))
WINDOWS_HELPER = os.path.join(HELPER_DIR, "khaled_windows.py")
NOTIF_HELPER = os.path.join(HELPER_DIR, "khaled_notif_watch.py")
NOTIF_PID_FILE = os.path.join(HELPER_DIR, "khaled_notif.pid")
NOTIF_OFF_FILE = os.path.join(HELPER_DIR, "khaled_notif_off")
STATE_FILE = os.path.join(HELPER_DIR, "khaled_addon_state.json")

# ---------------------------------------------------------------------------
# النغمات والسجل
# ---------------------------------------------------------------------------
TONE_DIR = os.path.join(
    os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "khaled-orca"
)

PLAYERS = (
    ("paplay", ["paplay"]),
    ("aplay", ["aplay", "-q"]),
    ("play", ["play", "-q"]),
    ("canberra-gtk-play", ["canberra-gtk-play", "-f"]),
    ("ffplay", ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]),
)


LOG_PATH = os.path.join(TONE_DIR, "addon.log")


def _log(message):
    """سطر في سجل الإضافة. مابيرفعش خطأ أبداً."""
    try:
        os.makedirs(TONE_DIR, exist_ok=True)
        try:
            if os.path.getsize(LOG_PATH) > 300000:
                with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as handle:
                    lines = handle.readlines()[-400:]
                with open(LOG_PATH, "w", encoding="utf-8") as handle:
                    handle.writelines(lines)
        except Exception:
            pass
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write("%s  %s\n" % (stamp, message))
    except Exception:
        pass


def _write_tone(path, freqs, ms=110, rate=22050):
    """بيكتب نغمة قصيرة في ملف wav من غير أي مكتبة صوت."""
    import math
    import struct
    import wave

    frames = bytearray()
    gap = int(rate * 0.03)
    for freq in freqs:
        count = int(rate * ms / 1000.0)
        for index in range(count):
            value = int(11000 * math.sin(2 * math.pi * freq * index / rate))
            frames += struct.pack("<h", value)
        frames += b"\x00\x00" * gap
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(frames))


def tone_file(ok=True):
    """بيكتب النغمة مرة واحدة على القرص وبيرجع مسارها."""
    try:
        os.makedirs(TONE_DIR, exist_ok=True)
        path = os.path.join(TONE_DIR, "ok.wav" if ok else "err.wav")
        if not os.path.exists(path):
            _write_tone(path, (880, 1320) if ok else (320, 220))
        return path
    except Exception:
        return None


def tone_player():
    """اسم أول أداة صوت متاحة."""
    for name, _args in PLAYERS:
        if shutil.which(name):
            return name
    return None


def tone_command(path):
    name = tone_player()
    if not name:
        return None
    for player, args in PLAYERS:
        if player == name:
            return args + [path]
    return None


def play_tone(ok=True, wait=False):
    """بيشغل النغمة. بيرجع True لو لقى أداة صوت."""
    path = tone_file(ok)
    if not path:
        return False
    command = tone_command(path)
    if command is None:
        if shutil.which("canberra-gtk-play"):
            command = ["canberra-gtk-play", "-i", "complete" if ok else "dialog-error"]
        else:
            return False
    try:
        if wait:
            subprocess.run(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10
            )
        else:
            subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        return True
    except Exception:
        return False


def beep():
    """نغمة النظام، آخر حل لو أدوات الصوت كلها فشلت."""
    try:
        from gi.repository import Gdk

        display = Gdk.Display.get_default()
        if display is not None:
            display.beep()
            return True
    except Exception:
        pass
    try:
        from gi.repository import Gtk

        Gtk.beep()
        return True
    except Exception:
        return False


def guaranteed_tone(ok=True):
    """بيرن نغمة بأي طريقة متاحة. بيرجع اسم الطريقة أو None."""
    if play_tone(ok):
        return "player"
    if beep():
        return "beep"
    _log("النغمة فشلت: مفيش أداة صوت والبيب مش متاح")
    return None


# ---------------------------------------------------------------------------
# إعدادات أوركا: بيب شريط التقدم
# ---------------------------------------------------------------------------
# أوركا 50.2 شالت وحدة orca.settings خالص (بقى فيه بديل بيرفض أي كتابة)،
# والإعدادات بقت في gsettings. بنكتب القيمة وقت التشغيل بس، يعني نفس سلوك
# الأول: بتشتغل مع أوركا ده ومابتتخزنش في إعدادات المستخدم.
def apply_sound_settings():
    """بيشغل بيب شريط التقدم. بيرجع True لو نجح."""
    try:
        from orca import gsettings_registry

        registry = gsettings_registry.get_registry()
        registry.set_runtime_value("sound", "beep-progress-bar-updates", True)
        registry.set_runtime_value("sound", "progress-bar-beep-interval", 0)
        _log("بيب شريط التقدم اتشغل عن طريق gsettings")
        return True
    except Exception as exc:
        _log("بيب شريط التقدم مش متاح: %r" % (exc,))
        return False


# ---------------------------------------------------------------------------
# تسجيل مفاتيح الإضافة كأوامر أوركا رسمية (command_manager)
# ---------------------------------------------------------------------------
# أوركا 50.2 ماعندهاش Script.getKeyBindings ولا input_event.InputEventHandler.
# الطريقة الرسمية: KeyboardCommand + KeyBinding + command_manager.add_command.
# ووقت التفعيل، أوركا بنفسه بينادي activate_commands اللي بيحط الـgrabs
# لكل الأوامر المسجلة، فالمفاتيح بتوصل من غير أي باتش.

GROUP_LABEL = "إضافة خالد"

# مفتاح بيتعارض مع أمر أوركا: بنشيل مفتاح الأمر ده لوحده، وبنسجل اللي اتغيّر
# ---------------------------------------------------------------------------
# أوركا 50.2 بيسجل table_navigator.set_dynamic_column_headers_row على
# Insert+Shift+R (تحديد صف عناوين الأعمدة). خالد عايز المفتاح يفضل للنسخ،
# فالإضافة بتشيل مفتاح الأمر ده لوحده من إعدادات أوركا، بنفس الطريقة اللي
# بتشتغل لما تشيل اختصار من تفضيلات أوركا، وبترجعه زي ما كان بالظبط وقت الشيل.
#
# ليه مش set_enabled(False): أوركا بينادي table_navigator.refresh_enabled_state()
# كل مرة سكربت بيتفعّل (يعني كل ما تنقل بين البرامج)، واللي بينادي
# set_group_enabled على المجموعة كلها ويرجّع الأمر شغال تاني. يعني التعطيل في
# الذاكرة مايعيشش. الطريقة الدائمة لأمر واحد هي override على مفتاحه في gsettings.
TAKEOVER_FILE = os.path.join(HELPER_DIR, "khaled_addon_takeover.json")

# الأوامر المسموح للإضافة تشيل مفتاحها، لكل اختصار. أي تعارض مع أمر تاني
# (أو مع إضافة تانية) الإضافة بتسيبه وبتقول كده، مابتلمسش حاجة.
TAKE_OVER_ALLOWED = {
    "khaled_notif_read": ("table_navigator.set_dynamic_column_headers_row",),
}

# أرقام الأزرار المكانية (pc105/evdev) للحروف اللي بنربطها.
# بتتستخدم بس لو التخطيط نفسه مفيهوش الحرف، زي تخطيط عربي من غير لاتيني.
POSITIONAL_KEYCODES = {"n": 57, "N": 57, "r": 27, "R": 27}

# كل اختصار: الاسم اللي أوركا بيعرفه، المفتاح، الموديفاير، عدد الضغطات،
# والدالة اللي بتتنفذ، والوصف اللي بيظهر في تفضيلات أوركا.
SHORTCUTS = (
    {
        "name": "khaled_position",
        "keysym": "Up",
        "modifiers": "orca",
        "clicks": 1,
        "handler": "position_command",
        "label": "Insert+سهم فوق",
        "description": "ينطق اسم العنصر الحالي وترتيبه من العدد الكلي",
    },
    {
        "name": "khaled_spell",
        "keysym": "Up",
        "modifiers": "orca",
        "clicks": 2,
        "handler": "spell_command",
        "label": "Insert+سهم فوق مرتين",
        "description": "يهجي اسم العنصر الحالي حرف حرف",
    },
    {
        "name": "khaled_clipboard_read",
        "keysym": "c",
        "modifiers": "orca",
        "clicks": 1,
        "handler": "clipboard_read_command",
        "label": "Insert+C",
        "description": "يقرا نص الحافظة في عملية منفصلة",
    },
    {
        "name": "khaled_pin_clipboard",
        "keysym": "d",
        "modifiers": "orca_ctrl",
        "clicks": 1,
        "handler": "pin_clipboard_command",
        "label": "Insert+Ctrl+D",
        "description": "يثبت اللي في الحافظة على طول، من غير ليستة",
    },
    {
        "name": "khaled_history_open",
        "keysym": "v",
        "modifiers": "orca_ctrl",
        "clicks": 1,
        "handler": "history_open_command",
        "label": "Insert+Ctrl+V",
        "description": "يفتح ليستة المثبتين بس",
    },
    {
        "name": "khaled_history_down",
        "keysym": "Down",
        "modifiers": "orca",
        "clicks": 1,
        "handler": "history_down_command",
        "label": "Insert+سهم تحت",
        "description": "ينتقل للعنصر الأحدث في ليستة المثبتين",
    },
    {
        "name": "khaled_history_up",
        "keysym": "Up",
        "modifiers": "orca_ctrl",
        "clicks": 1,
        "handler": "history_up_command",
        "label": "Insert+Ctrl+Up",
        "description": "ينتقل للعنصر الأقدم في ليستة المثبتين",
    },
    {
        "name": "khaled_history_arrow_down",
        "keysym": "Down",
        "modifiers": "none",
        "clicks": 1,
        "enabled": False,
        "handler": "history_arrow_down_command",
        "label": "سهم تحت (وقت الليستة)",
        "description": "في وضع الليستة: العنصر الأحدث، بالأسهم العادية",
    },
    {
        "name": "khaled_history_arrow_up",
        "keysym": "Up",
        "modifiers": "none",
        "clicks": 1,
        "enabled": False,
        "handler": "history_arrow_up_command",
        "label": "سهم فوق (وقت الليستة)",
        "description": "في وضع الليستة: العنصر الأقدم، بالأسهم العادية",
    },
    {
        "name": "khaled_history_arrow_right",
        "keysym": "Right",
        "modifiers": "none",
        "clicks": 1,
        "enabled": False,
        "handler": "history_arrow_down_command",
        "label": "سهم يمين (وقت الليستة)",
        "description": "في وضع الليستة: العنصر اللي بعده، زي سهم تحت",
    },
    {
        "name": "khaled_history_arrow_left",
        "keysym": "Left",
        "modifiers": "none",
        "clicks": 1,
        "enabled": False,
        "handler": "history_arrow_up_command",
        "label": "سهم شمال (وقت الليستة)",
        "description": "في وضع الليستة: العنصر اللي قبله، زي سهم فوق",
    },
    {
        "name": "khaled_history_return",
        "keysym": "Return",
        "modifiers": "none",
        "clicks": 1,
        "enabled": False,
        "handler": "history_return_command",
        "label": "Enter (وقت الليستة)",
        "description": "في وضع الليستة: ينسخ العنصر ويقول Copied ويقفل",
    },
    {
        "name": "khaled_history_copy",
        "keysym": "Return",
        "modifiers": "orca_ctrl",
        "clicks": 1,
        "handler": "history_copy_command",
        "label": "Insert+Ctrl+Return",
        "description": "ينسخ عنصر الليستة ويقول Copied",
    },
    {
        "name": "khaled_history_exit",
        "keysym": "Escape",
        "modifiers": "orca",
        "clicks": 1,
        "handler": "history_exit_command",
        "label": "Insert+Escape",
        "description": "يقفل ليستة المثبتين",
    },
    {
        "name": "khaled_history_pin",
        "keysym": "p",
        "modifiers": "orca_shift",
        "clicks": 1,
        "handler": "history_pin_command",
        "label": "Insert+Shift+P",
        "description": "يفك تثبيت العنصر الواقف عليه في الليستة",
    },
    {
        "name": "khaled_windows",
        "keysym": "F10",
        "modifiers": "orca",
        "clicks": 1,
        "handler": "windows_command",
        "label": "Insert+F10",
        "description": "يفتح قايمة النوافذ المفتوحة",
    },
    {
        "name": "khaled_copy_last",
        "keysym": "F9",
        "modifiers": "orca",
        "clicks": 1,
        "handler": "copy_last_command",
        "label": "Insert+F9",
        "description": "ينسخ آخر كلام منطوق أوركا",
    },
    {
        "name": "khaled_notif_toggle",
        "keysym": "n",
        "modifiers": "orca_shift",
        "clicks": 1,
        "handler": "notif_toggle_command",
        "label": "Insert+Shift+N",
        "description": "يشغل أو يوقف تسجيل الإشعارات",
    },
    {
        "name": "khaled_notif_read",
        "keysym": "r",
        "modifiers": "orca_shift",
        "clicks": 1,
        "handler": "notif_read_command",
        "label": "Insert+Shift+R",
        "description": "يقرا آخر إشعار متسجل",
    },
)


def clicks_label(clicks):
    """عدد الضغطات بالعربي: ضغطة واحدة، ضغطتين، 3 ضغطات."""
    try:
        clicks = int(clicks)
    except Exception:
        return "ضغطة واحدة"
    if clicks <= 1:
        return "ضغطة واحدة"
    if clicks == 2:
        return "ضغطتين"
    return "%d ضغطات" % clicks


def modifier_mask(kind):
    """قناع الموديفاير من أوركا نفسه. بيرجع 0 لو الوحدة مش موجودة."""
    try:
        from orca import keybindings as orca_keybindings

        if kind == "orca_shift":
            return orca_keybindings.ORCA_SHIFT_MODIFIER_MASK
        if kind == "none":
            return 0
        if kind == "orca_ctrl":
            return orca_keybindings.ORCA_CTRL_MODIFIER_MASK
        return orca_keybindings.ORCA_MODIFIER_MASK
    except Exception:
        return 0


def resolve_keycode(keysym):
    """رقم الزر الفعلي للمفتاح. 0 معناها إن التخطيط مفيهوش الحرف."""
    code = 0
    try:
        from orca import keybindings as orca_keybindings

        _keyval, code = orca_keybindings.get_keycodes(keysym)
    except Exception:
        code = 0
    if code:
        return code
    return POSITIONAL_KEYCODES.get(keysym, 0)


def _keyval_of(keysym):
    """قيمة المفتاح من اسمه. مابتحتاجش شاشة مفتوحة."""
    try:
        from gi.repository import Gdk

        return int(Gdk.keyval_from_name(keysym) or 0)
    except Exception:
        return 0


def build_binding(keysym, kind, clicks):
    """بيبني keybindings.KeyBinding بالتوقيع الجديد، ويظبط رقم الزر.

    التوقيع في أوركا 50.2 هو: KeyBinding(keysymstring, modifiers, click_count=1).
    رقم الزر في أوركا بيتحسب وقت الحاجة (lazy)، فبنحطه إحنا كمان عشان
    التخطيط العربي من غير لاتيني ما يموّتش المفتاح في صمت.
    """
    from orca import keybindings as orca_keybindings

    binding = orca_keybindings.KeyBinding(keysym, modifier_mask(kind), clicks)
    keyval = _keyval_of(keysym)
    keycode = resolve_keycode(keysym)
    if keyval:
        binding.keyval = keyval
    if keycode:
        binding.keycode = keycode
    return binding


OUR_COMMANDS = frozenset(spec["name"] for spec in SHORTCUTS)


def _command_taken_by(manager, binding):
    """اسم الأمر اللي واخد نفس المفتاح، أو None لو المفتاح فاضي.

    أوامر الإضافة نفسها مش تعارض: لو الإضافة اتحملت مرتين في نفس العملية،
    أول حاجة بنلاقي أوامرنا هي، ولازم نعتبرها متسجلة مش مشغولة.
    """
    try:
        existing = manager.get_command_for_keybinding(
            binding.keysymstring, binding.modifiers, binding.click_count
        )
        if existing is not None and existing.get_name() not in OUR_COMMANDS:
            return existing.get_name()
    except Exception:
        pass
    try:
        commands = manager.get_all_keyboard_commands()
    except Exception:
        return None
    for command in commands:
        try:
            if command.get_name() in OUR_COMMANDS:
                continue
            other = command.get_keybinding()
        except Exception:
            continue
        if other is None:
            continue
        try:
            if other.click_count != binding.click_count:
                continue
            if other.matches(binding.keyval, binding.keycode, binding.modifiers):
                return command.get_name()
        except Exception:
            continue
    return None


def _keybindings_settings(profile=""):
    """إعدادات مفاتيح أوركا (gsettings) للملف الشخصي المطلوب."""
    from orca import gsettings_registry

    registry = gsettings_registry.get_registry()
    if not profile:
        profile = registry.get_active_profile()
    settings = registry.get_settings("keybindings", profile, "keybindings", "")
    return registry, profile, settings


def _read_overrides(settings):
    """الـ overrides اللي المستخدم عاملها لمفاتيح أوركا، زي ما هي."""
    from orca import gsettings_migrator

    return dict(gsettings_migrator.export_keybindings(settings) or {})


def _write_overrides(settings, overrides):
    """بيكتب الـ overrides. القايمة الفاضية معناها مفيش overrides خالص."""
    from orca import gsettings_migrator

    if not overrides:
        settings.reset("entries")
        return True
    return bool(gsettings_migrator.import_keybindings(settings, overrides))


def load_takeovers():
    """سجلات مفاتيح أوامر أوركا اللي الإضافة شالتها."""
    try:
        with open(TAKEOVER_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return []
    if isinstance(data, dict):
        return list(data.get("records") or [])
    if isinstance(data, list):
        return data
    return []


def _save_takeovers(records):
    try:
        os.makedirs(HELPER_DIR, exist_ok=True)
        path = TAKEOVER_FILE + ".tmp"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"records": records}, handle, ensure_ascii=False, indent=2)
        os.replace(path, TAKEOVER_FILE)
        return True
    except Exception as exc:
        _log("كتابة ملف المفاتيح المشيلة فشلت: %r" % (exc,))
        return False


def take_over_command(command_name, label):
    """بيشيل مفتاح أمر أوركا اللي واخد مفتاح من مفاتيح الإضافة.

    بيرجع سجل التغيير، أو None لو ماقدرش. لو رجع None الإضافة مابتسجلش مفتاحها.
    """
    try:
        registry, profile, settings = _keybindings_settings()
    except Exception as exc:
        _log("مش قادر أوصل لإعدادات مفاتيح أوركا: %r" % (exc,))
        return None
    if settings is None:
        _log("مفيش schema لمفاتيح أوركا، فمش هلمس مفتاح أي أمر")
        return None
    try:
        overrides = _read_overrides(settings)
        previous = overrides.get(command_name)
        if previous == []:
            # مفتاحه متشالش قبل كده، يا من تشغيل سابق للإضافة يا من المستخدم نفسه.
            for record in load_takeovers():
                if record.get("command") == command_name:
                    return record
        new_overrides = dict(overrides)
        new_overrides[command_name] = []
        if not _write_overrides(settings, new_overrides):
            _log("كتابة مفتاح الأمر %s فشلت" % command_name)
            return None
        try:
            registry.set_runtime_value("keybindings", "entries", new_overrides)
        except Exception:
            pass
        record = {
            "command": command_name,
            "label": label,
            "profile": profile,
            "previous": previous,
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        records = [r for r in load_takeovers() if r.get("command") != command_name]
        records.append(record)
        _save_takeovers(records)
        _log("اتشال مفتاح الأمر %s (ملف %s) عشان يفضل مع %s"
             % (command_name, profile, label))
        return record
    except Exception as exc:
        _log("شيل مفتاح الأمر %s فشل: %r" % (command_name, exc))
        return None


def restore_takeovers(verbose=True):
    """بيرجع مفاتيح أوامر أوركا زي ما كانت. بيرجع (العدد، الرسائل)."""
    records = load_takeovers()
    messages = []
    if not records:
        return 0, messages
    done = []
    for record in records:
        command = record.get("command") or ""
        label = record.get("label") or ""
        profile = record.get("profile") or ""
        try:
            registry, _active, settings = _keybindings_settings(profile)
        except Exception as exc:
            messages.append("مش قادر أوصل لإعدادات أوركا: %r" % (exc,))
            continue
        if settings is None:
            messages.append("مفيش إعدادات مفاتيح أوركا، فمش قادر أرجّع %s" % command)
            continue
        try:
            overrides = _read_overrides(settings)
            if overrides.get(command) != []:
                messages.append("مفتاح %s اتغيّر بعد التركيب، فسيبته زي ما هو" % command)
                done.append(record)
                continue
            if record.get("previous") is None:
                overrides.pop(command, None)
            else:
                overrides[command] = record.get("previous")
            if not _write_overrides(settings, overrides):
                messages.append("مش قادر أرجّع مفتاح %s" % command)
                continue
            try:
                registry.set_runtime_value("keybindings", "entries", overrides)
            except Exception:
                pass
            messages.append("مفتاح أوركا رجع زي ما كان: %s (%s)" % (command, label))
            done.append(record)
        except Exception as exc:
            messages.append("رجوع مفتاح %s فشل: %r" % (command, exc))
    remaining = [record for record in records if record not in done]
    if remaining:
        _save_takeovers(remaining)
    else:
        try:
            os.remove(TAKEOVER_FILE)
        except Exception:
            pass
    return len(done), messages


def register_commands(force=False):
    """بيسجل مفاتيح الإضافة عند أوركا. بيرجع dict فيه نتيجة كل مفتاح."""
    global _registration
    if _registration is not None and not force:
        return _registration

    result = {
        "version": VERSION,
        "orca_target": ORCA_TARGET,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "api": "",
        "registered": [],
        "skipped": [],
        "failed": [],
        "took_over": [],
        "takeover_failed": [],
    }

    try:
        from orca import command_manager
    except Exception as exc:
        result["api"] = "مفيش command_manager: %r" % (exc,)
        _log(result["api"])
        _registration = result
        _write_state(result)
        return result

    if not hasattr(command_manager, "KeyboardCommand") or not hasattr(
        command_manager, "get_manager"
    ):
        result["api"] = "نسخة أوركا دي ماعندهاش command_manager.KeyboardCommand"
        _log(result["api"])
        _registration = result
        _write_state(result)
        return result

    result["api"] = "command_manager"
    manager = command_manager.get_manager()

    for spec in SHORTCUTS:
        entry = {
            "name": spec["name"],
            "label": spec["label"],
            "keysym": spec["keysym"],
            "clicks": spec["clicks"],
        }
        handler = globals().get(spec["handler"])
        if handler is None:
            entry["reason"] = "الدالة مش موجودة"
            result["failed"].append(entry)
            _log("المفتاح %s فشل: الدالة مش موجودة" % spec["label"])
            continue
        try:
            binding = build_binding(spec["keysym"], spec["modifiers"], spec["clicks"])
        except Exception as exc:
            entry["reason"] = repr(exc)
            result["failed"].append(entry)
            _log("المفتاح %s فشل في بناء الربط: %r" % (spec["label"], exc))
            continue

        entry["keycode"] = getattr(binding, "keycode", 0)
        entry["keyval"] = getattr(binding, "keyval", 0)

        # لو الأمر بتاعنا متسجل قبل كده في نفس العملية، مش هنعيد تسجيله
        try:
            already = manager.get_keyboard_command(spec["name"])
        except Exception:
            already = None
        if already is not None:
            entry["note"] = "متسجل قبل كده"
            result["registered"].append(entry)
            _log("المفتاح %s متسجل قبل كده، مفيش داعي نعيده" % spec["label"])
            continue

        taken = _command_taken_by(manager, binding)
        allowed = TAKE_OVER_ALLOWED.get(spec["name"], ())

        # تعارض مع أمر مش من المسموح بيهم: المفتاح بيتساب لصاحبه
        if taken and taken not in allowed:
            entry["taken_by"] = taken
            result["skipped"].append(entry)
            _log("المفتاح %s مشغول عند أوركا (%s)، مش هناخده" % (spec["label"], taken))
            continue

        # أوامر أوركا نفسها بتتسجل بعد التخصيصات (وقت إنشاء السكربت)، يعني
        # التعارض الحقيقي مش باين هنا. عشان كده بنشيل مفتاح الأمر المعروف
        # مقدمًا، ووقت تفعيل السكربت أوركا بيطبّق الـoverride ويسيب المفتاح لنا.
        record = None
        for command_name in allowed:
            record = take_over_command(command_name, spec["label"]) or record
        if record is not None:
            entry["took_over"] = record.get("command") or ", ".join(allowed)
            result["took_over"].append(entry)
            _log("المفتاح %s: شيلنا مفتاح الأمر %s عشان يفضل مع الإضافة"
                 % (spec["label"], entry["took_over"]))
        elif allowed:
            entry["takeover_failed"] = True
            result["takeover_failed"].append(entry)
            _log("المفتاح %s: ماقدرتش أشيل مفتاح أمر أوركا (%s)، فممكن أوركا ياخد "
                 "المفتاح. شوف install.sh doctor" % (spec["label"], ", ".join(allowed)))

        try:
            command = command_manager.KeyboardCommand(
                spec["name"],
                handler,
                GROUP_LABEL,
                spec["description"],
                desktop_keybinding=binding,
                laptop_keybinding=binding,
                enabled=spec.get("enabled", True),
            )
            manager.add_command(command)
        except Exception as exc:
            entry["reason"] = repr(exc)
            result["failed"].append(entry)
            _log("المفتاح %s فشل في التسجيل: %r" % (spec["label"], exc))
            continue

        result["registered"].append(entry)
        _log(
            "اتسجل %s: %s، رقم الزر %s، %s"
            % (spec["label"], spec["keysym"], entry["keycode"],
               clicks_label(spec["clicks"]))
        )

    _registration = result
    _write_state(result)
    return result


def _write_state(result):
    """بيكتب نتيجة التسجيل في ملف، عشان doctor و install.sh status يقراوه."""
    try:
        payload = dict(result)
        payload["pid"] = os.getpid()
        payload["orca_version"] = orca_version()
        os.makedirs(HELPER_DIR, exist_ok=True)
        path = STATE_FILE + ".tmp"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(path, STATE_FILE)
    except Exception as exc:
        _log("كتابة ملف الحالة فشلت: %r" % (exc,))


def read_state():
    """بيقرا ملف الحالة اللي الإضافة كتبته جوه أوركا."""
    try:
        with open(STATE_FILE, encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def orca_version():
    """نسخة أوركا من غير ما نشغّل أوركا نفسه."""
    try:
        from orca import __version__ as version

        if version:
            return str(version)
    except Exception:
        pass
    try:
        import importlib.metadata as metadata

        return metadata.version("orca")
    except Exception:
        return ""


def _announce_skipped():
    """بيقول مرة واحدة بالصوت إن فيه مفتاح مشغول، عشان مايفضلش ساكت."""
    try:
        result = _registration or {}
        skipped = result.get("skipped") or []
        failed = result.get("failed") or []
        took_over = result.get("took_over") or []
        takeover_failed = result.get("takeover_failed") or []
        if not skipped and not failed and not took_over and not takeover_failed:
            return False
        parts = []
        for entry in result.get("took_over") or []:
            parts.append("%s شغال، وشيلت مفتاح أمر أوركا اللي كان واخده"
                         % entry.get("label", ""))
        for entry in result.get("takeover_failed") or []:
            parts.append("%s ممكن أوركا ياخده، ماقدرتش أشيل مفتاح أمره"
                         % entry.get("label", ""))
        for entry in skipped:
            parts.append("%s مشغول عند أوركا" % entry.get("label", ""))
        for entry in failed:
            parts.append("%s مش اتسجل" % entry.get("label", ""))
        _log("تحذير من إضافة خالد: " + "، و".join(parts))
    except Exception:
        pass
    return False


def _audit_after_start():
    """بعد ما أوركا يقوم، بيتأكد إن كل مفتاح اتسجل فعلاً وواخد الجراب.

    لو إضافة تانية سجلت نفس المفتاح بعدنا، أوركا هيلاقي أمرين على نفس المفتاح
    وواحد بس هيتنفذ. بنكتب ده في السجل ونقوله، ومابنلمسش أوامر حد تاني.
    """
    try:
        from orca import command_manager

        manager = command_manager.get_manager()
    except Exception:
        return False
    result = _registration or {}
    duplicates = []
    for entry in result.get("registered") or []:
        try:
            command = manager.get_keyboard_command(entry["name"])
        except Exception:
            command = None
        if command is None:
            duplicates.append("%s اختفى" % entry.get("label", ""))
            continue
        binding = command.get_keybinding()
        if binding is None:
            duplicates.append("%s بقى من غير مفتاح" % entry.get("label", ""))
            continue
        others = []
        try:
            for other in manager.get_all_keyboard_commands():
                if other is command:
                    continue
                other_binding = other.get_keybinding()
                if other_binding is None:
                    continue
                if other_binding.click_count != binding.click_count:
                    continue
                try:
                    if other_binding.matches(
                        binding.keyval, binding.keycode, binding.modifiers
                    ):
                        others.append(other.get_name())
                except Exception:
                    continue
        except Exception:
            pass
        if others:
            duplicates.append("%s كمان عند %s" % (entry.get("label", ""), ", ".join(others)))
    for record in load_takeovers():
        command_name = record.get("command") or ""
        try:
            other = manager.get_keyboard_command(command_name)
        except Exception:
            other = None
        if other is None:
            continue
        binding = other.get_keybinding()
        if binding is not None:
            duplicates.append("%s رجع خد المفتاح تاني (%s)"
                              % (command_name, record.get("label", "")))
    if duplicates:
        _log("تحذير: تعارض في المفاتيح بعد التشغيل: " + "؛ ".join(duplicates))
        result["duplicates"] = duplicates
        _write_state(result)
        # مفيش نطق من غير ضغطة: التحذير في اللوج وفي ملف الحالة بس.
        _log("تحذير من إضافة خالد (تعارض بعد التشغيل): " + "، و".join(duplicates))
    else:
        _log("المراجعة بعد التشغيل: مفاتيح الإضافة كلها سليمة")
    return False


def _speak(text):
    """بينطق جوه أوركا. ولو أوركا رفض، بيجرب أداة النطق الخارجية عشان مايسكتش."""
    try:
        from orca import speech

        speech.speak(text)
        return True
    except Exception:
        pass
    for tool in ("spd-say", "espeak-ng", "espeak"):
        if shutil.which(tool):
            try:
                args = [tool]
                if tool == "spd-say":
                    args.append("-w")
                subprocess.Popen(
                    args + [text],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                return True
            except Exception:
                continue
    return False


def install():
    """بتتنادى من orca-customizations.py وقت تشغيل أوركا."""

    global _installed
    if _installed:
        return _registration
    _installed = True

    _log("الإضافة بتحمل: الإصدار %s، أوركا %s، الملف %s"
         % (VERSION, orca_version() or "مش معروف", os.path.abspath(__file__)))

    apply_sound_settings()

    try:
        _ensure_recorder()
    except Exception as exc:
        _log("تركيب المسجل وقت التحميل فشل: %r" % (exc,))

    result = register_commands()

    try:
        from gi.repository import GLib

        GLib.timeout_add(5000, _autostart_notifications)
        GLib.timeout_add(9000, _announce_skipped)
        GLib.timeout_add(12000, _audit_after_start)
    except Exception:
        try:
            _autostart_notifications()
        except Exception:
            pass

    return result


# ---------------------------------------------------------------------------
# نسخ آخر كلام منطوق من جوه أوركا (Insert + F9)
# ---------------------------------------------------------------------------
# اختصار F12 بتاع النظام مابيوصلش للسكربت وقت ما قائمة أو نافذة منبثقة ماسكة
# الكيبورد (keyboard grab)، عشان كده النسخ جوه القوايم كان مابيحصلش خالص.
# الحل: أمر جوه أوركا نفسه بينفذ النسخ من جوه عملية أوركا، فالـgrab مابيمنعوش.


def _recorder_module():
    for name in ("orca_last_spoken_recorder", "recorder"):
        module = sys.modules.get(name)
        if module is not None and hasattr(module, "Engine"):
            return module
    return None


def _recorder_engine():
    module = _recorder_module()
    if module is None:
        return None
    return getattr(module, "_installed", None)


RECORDER_PATHS = (
    os.path.join(os.path.expanduser("~"), ".local", "share", "orca-last-spoken", "recorder.py"),
    os.path.join(HELPER_DIR, "recorder.py"),
)


def _ensure_recorder():
    """بيتأكد إن مسجل الكلام شغال جوه أوركا، ولو مش شغال بيركبه من هنا."""
    engine = _recorder_engine()
    if engine is not None:
        return engine
    for path in RECORDER_PATHS:
        if not os.path.exists(path):
            continue
        try:
            import importlib.util

            spec = importlib.util.spec_from_file_location("orca_last_spoken_recorder", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules["orca_last_spoken_recorder"] = module
            spec.loader.exec_module(module)
            engine = module.install()
            _log("المسجل اتركب من جوه الإضافة: %s" % path)
            return engine
        except Exception as exc:
            _log("تحميل المسجل من %s فشل: %r" % (path, exc))
    _log("مفيش مسجل شغال: مش لاقي recorder.py ولا اتركب")
    return None


def last_spoken_text():
    """أحدث جملة سجلها المسجل. الأولوية للذاكرة، وبعدها ملف last.txt."""
    engine = _recorder_engine()
    if engine is not None:
        try:
            text = engine.newest()
            if text:
                return text
        except Exception:
            pass
    module = _recorder_module()
    path = getattr(module, "LAST_FILE", "") if module else ""
    if path:
        try:
            with open(path, encoding="utf-8") as handle:
                return handle.read().strip()
        except OSError:
            return ""
    return ""


def copy_dir():
    """نفس مجلد F12: من config.ini أو ~/Downloads/orca-copy."""
    module = _recorder_module()
    try:
        if module is not None:
            return module.output_dir()
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Downloads", "orca-copy")


def save_copy(text):
    folder = copy_dir()
    os.makedirs(folder, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    path = os.path.join(folder, "orca-clipboard-%s.txt" % stamp)
    counter = 2
    while os.path.exists(path):
        path = os.path.join(folder, "orca-clipboard-%s-%d.txt" % (stamp, counter))
        counter += 1
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(text.rstrip("\n") + "\n")
    return path


def _gtk_clipboard(text):
    """بيكتب النص في الحافظة عن طريق Gtk، ويتأكد بالقراءة. بيرجع True/False."""
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, Gtk
    except Exception as exc:
        _log("مفيش Gtk للكليبورد: %r" % (exc,))
        return False
    try:
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(text, -1)
        try:
            clipboard.store()
        except Exception:
            pass
        got = clipboard.wait_for_text()
    except Exception as exc:
        _log("Gtk clipboard رفض: %r" % (exc,))
        return False
    if got is not None and got.strip() == text.strip():
        return True
    _log("Gtk كتب النص بس القراءة رجعت %r" % (None if got is None else got[:40],))
    return False


def _tool_clipboard(command, text, read_command):
    """أداة خارجية للكليبورد، مع تأكيد بالقراءة."""
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        process.communicate(text.encode("utf-8"), timeout=5)
        if process.returncode not in (0, None):
            _log("%s رجع بكود %s" % (command[0], process.returncode))
            return False
    except Exception as exc:
        _log("%s فشل: %r" % (command[0], exc))
        return False
    try:
        got = subprocess.run(read_command, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=5).stdout
        if got.decode("utf-8", "replace").strip() == text.strip():
            return True
        _log("%s كتب بس القراءة مختلفة" % command[0])
        return False
    except Exception as exc:
        _log("%s قراءة فشلت: %r" % (command[0], exc))
        return False


def set_clipboard(text):
    """بيحط النص في الحافظة من جوه أوركا، ويتأكد إنه اتقرا فعلًا.

    بيرجع اسم الطريقة اللي نجحت، أو None.
    """
    if _gtk_clipboard(text):
        return "gtk"
    attempts = []
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        attempts.append((["wl-copy"], ["wl-paste", "--no-newline"]))
    if shutil.which("xclip"):
        attempts.append((["xclip", "-selection", "clipboard"],
                         ["xclip", "-selection", "clipboard", "-o"]))
    if shutil.which("xsel"):
        attempts.append((["xsel", "--clipboard", "--input"],
                         ["xsel", "--clipboard", "--output"]))
    if not os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy") and not attempts:
        attempts.append((["wl-copy"], ["wl-paste", "--no-newline"]))
    for command, read_command in attempts:
        if _tool_clipboard(command, text, read_command):
            return command[0]
    return None


def _clipboard_readback():
    """بيقرا اللي في الحافظة دلوقتي (للتشخيص)."""
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, Gtk

        return Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() or ""
    except Exception:
        return ""


def copy_last_command(script=None, inputEvent=None):
    """Insert+F9: ينسخ آخر كلام منطوق، وبيشتغل جوه القوايم والحوارات.

    مابينطقش حاجة عشان مايلوّثش سجل الكلام، بيرن نغمة بس: نغمة تأكيد
    لما النص يتنسخ ويتقرا من الحافظة، ونغمة خطأ لما مفيش نص أو الكليبورد رفض.
    """
    _history_leave("copy_last_command")
    _log("Insert+F9 اتضغط")
    try:
        engine = _ensure_recorder()
        try:
            count = len(getattr(getattr(engine, "history", None), "items", []) or [])
            module = _recorder_module()
            last_file = getattr(module, "LAST_FILE", "") if module else ""
            _log("المسجل: %s، عدد الجمل %d، ملف آخر نص %s"
                 % ("شغال" if engine is not None else "مش شغال", count,
                    ("موجود" if last_file and os.path.exists(last_file) else "مش موجود")))
        except Exception as exc:
            _log("تشخيص المسجل فشل: %r" % (exc,))
        text = ""
        source = ""
        if engine is not None:
            try:
                text = engine.newest() or ""
                if text:
                    source = "ذاكرة المسجل"
            except Exception as exc:
                _log("قراءة الذاكرة فشلت: %r" % (exc,))
        if not text:
            text = last_spoken_text()
            if text:
                source = "ملف آخر نص"
        if not text:
            _log("نتيجة: فشلت، مفيش نص لا في الذاكرة ولا في الملف")
            guaranteed_tone(False)
            return True
        if engine is not None:
            try:
                engine.refresh_last()
            except Exception:
                pass
        saved = ""
        try:
            saved = save_copy(text)
        except Exception as exc:
            _log("حفظ الملف فشل: %r" % (exc,))
        how = set_clipboard(text)
        if how:
            _log("نتيجة: نجحت، %d حرف من %s، الكليبورد %s، الملف %s"
                 % (len(text), source, how, saved or "مش محفوظ"))
            guaranteed_tone(True)
        else:
            _log("نتيجة: فشلت، الكليبورد رفض النص (%d حرف من %s)، الملف %s"
                 % (len(text), source, saved or "مش محفوظ"))
            guaranteed_tone(False)
    except Exception as exc:
        _log("نتيجة: فشلت بخطأ: %r" % (exc,))
        guaranteed_tone(False)
    return True


# ---------------------------------------------------------------------------
# ترتيب العنصر والتهجي
# ---------------------------------------------------------------------------


CLIPBOARD_MAX_CHARS = 500
CLIPBOARD_NOT_FOUND_TEXT = "مش لاقي حاجة في الحافظة"
CLIPBOARD_IMAGE_TEXT = "صورة"
CLIPBOARD_LONG_SUFFIX = "، والنص أطول من كده"
CLIPBOARD_TIMEOUT_MS = 400
CLIP_READ_HELPER = os.path.join(HELPER_DIR, "orca-clip-read")
CLIP_READ_TIMEOUT = 1.0
IMAGE_SUFFIXES = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".bmp",
    ".webp",
    ".tif",
    ".tiff",
    ".svg",
    ".heic",
    ".avif",
)

# حالة طلب قراءة الحافظة: طلب واحد في المرة، وكل الطلبات غير متزامنة.
# مفيش أي انتظار: كل دالة request_* بترجع فورًا والنتيجة بتيجي في الكول باك،
# ومؤقت واحد بيقفل الموضوع بعد 400 مللي لو مفيش رد.
_clipboard_request = {
    "token": 0,
    "timer": 0,
    "done": True,
    "notes": [],
    "step": "",
}


def _gtk_clipboard_object():
    """حافظة Gtk بتاعة الجلسة. بنستخدم الطلبات غير المتزامنة بس."""
    from gi.repository import Gdk, Gtk

    return Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)


def _clipboard_note(note):
    try:
        _clipboard_request["notes"].append(note)
    except Exception:
        pass


def _clipboard_cancel_timer():
    timer = _clipboard_request.get("timer") or 0
    _clipboard_request["timer"] = 0
    if not timer:
        return
    try:
        from gi.repository import GLib

        GLib.source_remove(timer)
    except Exception:
        pass


def _clipboard_finish(text="", path="", is_image=False):
    """بينهي الطلب: بيلغي المؤقت، بيكتب اللوج، وبينطق."""
    if _clipboard_request.get("done"):
        return False
    _clipboard_request["done"] = True
    _clipboard_cancel_timer()
    notes = _clipboard_request.get("notes") or []
    try:
        if is_image:
            notes.append("%s: فيه صورة" % (path or "gtk-image"))
            _log("Insert+C: %s" % "؛ ".join(notes))
            _speak(CLIPBOARD_IMAGE_TEXT)
            return False
        clean = " ".join((text or "").split())
        if not clean:
            notes.append("مفيش قراءة")
            _log("Insert+C: %s" % "؛ ".join(notes))
            _speak(CLIPBOARD_NOT_FOUND_TEXT)
            return False
        notes.append("%s: قرا %d حرف" % (path or "؟", len(clean)))
        _log("Insert+C: %s" % "؛ ".join(notes))
        described = _describe_file_uri(clean)
        if described:
            _speak(described)
            return False
        if len(clean) > CLIPBOARD_MAX_CHARS:
            clean = clean[:CLIPBOARD_MAX_CHARS].rstrip() + CLIPBOARD_LONG_SUFFIX
        _speak(clean)
    except Exception as exc:
        _log("Insert+C: إنهاء الطلب فشل: %r" % (exc,))
    return False


def _orca_clipboard_text():
    """احتياطي: مدير الحافظة بتاع أوركا (orca.clipboard). نداء واحد سريع."""
    from orca import clipboard as orca_clipboard

    presenter = orca_clipboard.get_presenter()
    if getattr(presenter, "_manager", None) is None:
        try:
            presenter.activate()
        except Exception:
            pass
    getter = getattr(presenter, "_get_contents", None)
    if getter is None:
        return ""
    return getter() or ""


def _clipboard_try_orca(token):
    """آخر خطوة: مدير أوركا، وبعدها رسالة «مش لاقي حاجة»."""
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return False
    text = ""
    try:
        text = _orca_clipboard_text()
    except Exception as exc:
        _clipboard_note("orca: خطأ %r" % (exc,))
    if (text or "").strip():
        return _clipboard_finish(text, "orca")
    _clipboard_note("orca: فاضي")
    return _clipboard_finish()


def _clipboard_on_jpeg(clipboard, data, token):
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return
    if data is not None:
        _clipboard_finish(path="gtk-image", is_image=True)
        return
    _clipboard_note("gtk-image/jpeg: فاضي")
    _clipboard_try_orca(token)


def _clipboard_on_png(clipboard, data, token):
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return
    if data is not None:
        _clipboard_finish(path="gtk-image", is_image=True)
        return
    _clipboard_note("gtk-image/png: فاضي")
    try:
        from gi.repository import Gdk

        target = Gdk.Atom.intern("image/jpeg", False)
        clipboard.request_contents(target, _clipboard_on_jpeg, token)
    except Exception as exc:
        _clipboard_note("gtk-image/jpeg: خطأ %r" % (exc,))
        _clipboard_try_orca(token)


def _clipboard_on_uris(clipboard, uris, token):
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return
    uris = [uri for uri in (uris or []) if uri]
    if uris:
        _clipboard_finish(" ".join(uris), "gtk-uris")
        return
    _clipboard_note("gtk-uris: فاضي")
    try:
        from gi.repository import Gdk

        target = Gdk.Atom.intern("image/png", False)
        clipboard.request_contents(target, _clipboard_on_png, token)
    except Exception as exc:
        _clipboard_note("gtk-image/png: خطأ %r" % (exc,))
        _clipboard_try_orca(token)


def _clipboard_on_text(clipboard, text, token):
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return
    if (text or "").strip():
        _clipboard_finish(text, "gtk-text")
        return
    _clipboard_note("gtk-text: فاضي")
    try:
        clipboard.request_uris(_clipboard_on_uris, token)
    except Exception as exc:
        _clipboard_note("gtk-uris: خطأ %r" % (exc,))
        _clipboard_try_orca(token)


def _clipboard_on_timeout(token):
    """مفيش رد في 400 مللي: بنقفل الموضوع بدل ما نستنى."""
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return False
    _clipboard_request["timer"] = 0
    _clipboard_note("مهلة %d مللي خلصت" % CLIPBOARD_TIMEOUT_MS)
    _clipboard_finish()
    return False


def _clipboard_helper_worker(token, path):
    """بيشتغل في thread منفصل: بيشغل القارئ الخارجي وبيبعت النتيجة للثريد الرئيسي.

    subprocess.run بمهلة ثانية واحدة هنا مسموح لأنه في thread منفصل، مش على
    ثريد أوركا الرئيسي. النتيجة بترجع بـGLib.idle_add.
    """
    payload = {}
    try:
        done = subprocess.run(
            [sys.executable, path],
            capture_output=True,
            text=True,
            timeout=CLIP_READ_TIMEOUT,
            env=dict(os.environ),
        )
        output = (done.stdout or "").strip()
        if output:
            import json as _json

            payload = _json.loads(output)
    except Exception as exc:
        payload = {"ok": False, "kind": "timeout", "error": repr(exc)}
    try:
        from gi.repository import GLib

        GLib.idle_add(_clipboard_on_helper_result, token, payload)
    except Exception as exc:
        _log("Insert+C: تسليم نتيجة القارئ فشل: %r" % (exc,))


def _clipboard_on_helper_result(token, payload):
    """في الثريد الرئيسي: بنقرر ننطق، ولا نروح لـGtk كاحتياطي أخير."""
    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return False
    payload = payload or {}
    kind = payload.get("kind") or ""
    tool = payload.get("tool") or "helper"
    if payload.get("ok") and kind == "image":
        _clipboard_note("helper: صورة (%s)" % tool)
        return _clipboard_finish(path="helper-image", is_image=True)
    if payload.get("ok") and (payload.get("text") or "").strip():
        _clipboard_note("helper: قرا %d حرف (%s)" % (len(payload["text"]), tool))
        return _clipboard_finish(payload["text"], "helper")
    if kind == "timeout":
        _clipboard_note("helper: ماردّش في %.0f مللي" % (CLIP_READ_TIMEOUT * 1000))
    elif kind == "none":
        _clipboard_note("helper: مفيش أداة حافظة (%s)" % (payload.get("error") or ""))
    else:
        _clipboard_note("helper: فاضي (%s)" % tool)
    return _clipboard_try_gtk(token)


def _clipboard_try_gtk(token):
    """احتياطي أخير: طلبات Gtk غير المتزامنة، وبعدها مدير أوركا."""
    from gi.repository import GLib

    if token != _clipboard_request.get("token") or _clipboard_request.get("done"):
        return False
    try:
        clipboard = _gtk_clipboard_object()
    except Exception as exc:
        _clipboard_note("gtk: خطأ %r" % (exc,))
        return _clipboard_try_orca(token)
    _clipboard_request["timer"] = GLib.timeout_add(
        CLIPBOARD_TIMEOUT_MS, _clipboard_on_timeout, token
    )
    try:
        clipboard.request_text(_clipboard_on_text, token)
    except Exception as exc:
        _clipboard_note("gtk-text: خطأ %r" % (exc,))
        _clipboard_cancel_timer()
        return _clipboard_try_orca(token)
    return True


def _read_clipboard():
    """بيبدأ القراءة: القارئ الخارجي في thread منفصل، وبعده Gtk. بترجع فورًا."""
    _clipboard_cancel_timer()
    _clipboard_request["token"] = int(_clipboard_request.get("token", 0)) + 1
    token = _clipboard_request["token"]
    _clipboard_request["notes"] = []
    _clipboard_request["done"] = False
    _clipboard_request["timer"] = 0

    path = CLIP_READ_HELPER
    if os.path.exists(path):
        try:
            import threading

            worker = threading.Thread(
                target=_clipboard_helper_worker,
                args=(token, path),
                daemon=True,
                name="orca-clip-read",
            )
            worker.start()
            return True
        except Exception as exc:
            _clipboard_note("helper: تشغيل الـthread فشل %r" % (exc,))
    else:
        _clipboard_note("helper: الملف مش موجود: %s" % path)

    return _clipboard_try_gtk(token)


def _describe_file_uri(text):
    """لو النص رابط ملف، بيرجع وصف قصير باسم الملف. وإلا نص فاضي."""
    for piece in (text or "").split():
        if not piece.lower().startswith("file://"):
            continue
        path = piece[7:].rstrip("/")
        name = os.path.basename(path) or path
        try:
            from urllib.parse import unquote

            name = unquote(name)
        except Exception:
            pass
        if name.lower().endswith(IMAGE_SUFFIXES):
            return "صورة: %s" % name
        return "ملف: %s" % name
    return ""


def clipboard_read_command(script=None, inputEvent=None):
    """Insert+C: يقرا الحافظة وينطقها بصوت أوركا نفسه.

    كل حاجة غير متزامنة: طلبات Gtk بترجع فورًا، ومؤقت 400 مللي بيقفل الموضوع
    لو مفيش رد. مفيش أي انتظار ومفيش حلقة أحداث متداخلة ومفيش عملية خارجية.
    """
    _history_leave("clipboard_read_command")
    try:
        _read_clipboard()
    except Exception as exc:
        _log("Insert+C فشل: %r" % (exc,))
        _speak(ERROR_TEXT)
    return True


# ---------------------------------------------------------------------------
# ليستة المثبتين: أوامر أوركا بس، من غير أي grab ومن غير أي نافذة
# ---------------------------------------------------------------------------
HISTORY_FILE = os.path.join(TONE_DIR, "clip-history.json")
PINNED_LIMIT = 30
HISTORY_MAX_DISPLAY = 300

HISTORY_IDLE_SECONDS = 60
ARROW_GRAB_DELAY_MS = 200

_history = {"active": False, "index": 0, "items": []}
_history_arrows = {"on": False, "timer": 0, "pending": 0, "tried": False}
_history_write = {"token": 0}
_history_read = {"token": 0}
_pin_clip = {"token": 0}


def _history_entries():
    """عناصر الملف: [{"text": ..., "pinned": bool}]. بيقبل الشكل القديم كمان."""
    try:
        with open(HISTORY_FILE, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return []
    entries = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                text = str(item.get("text") or "")
                pinned = bool(item.get("pinned"))
            else:
                text = str(item)
                pinned = False
            if text.strip():
                entries.append({"text": text, "pinned": pinned})
    return entries


def _history_save_entries(entries):
    """كتابة الملف (tmp ثم replace) عشان مايبوظش لو حصل قطع في النص."""
    try:
        os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
        temp = HISTORY_FILE + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(entries, handle, ensure_ascii=False)
        os.replace(temp, HISTORY_FILE)
        return True
    except Exception as exc:
        _log("ليستة المثبتين: كتابة الملف فشلت: %r" % (exc,))
        return False


def _history_pinned_count(entries=None):
    if entries is None:
        entries = _history_entries()
    return len([entry for entry in entries if entry.get("pinned")])


def _history_pinned_texts():
    entries = _history_entries()
    return [entry["text"] for entry in entries if entry.get("pinned")][:PINNED_LIMIT]


def _history_pin_text(text):
    """بيثبت نص. بيرجع pinned / already / full / empty / missing."""
    text = text or ""
    if not text.strip():
        return "empty"
    entries = _history_entries()
    for entry in entries:
        if entry.get("text") != text:
            continue
        if entry.get("pinned"):
            return "already"
        if _history_pinned_count(entries) >= PINNED_LIMIT:
            return "full"
        entry["pinned"] = True
        return "pinned" if _history_save_entries(entries) else "missing"
    if _history_pinned_count(entries) >= PINNED_LIMIT:
        return "full"
    entries.insert(0, {"text": text, "pinned": True})
    return "pinned" if _history_save_entries(entries) else "missing"


def _history_display(text):
    """النص زي ما هو للنطق، بس بيتقصّر لو طويل أوي."""
    clean = " ".join((text or "").split())
    if len(clean) > HISTORY_MAX_DISPLAY:
        clean = clean[:HISTORY_MAX_DISPLAY].rstrip() + "، والنص أطول من كده"
    return clean


def _history_arrow_commands():
    """أوامر المفاتيح العادية بتاعة الليستة (تحت، فوق، شمال، يمين، Return)."""
    try:
        from orca import command_manager

        manager = command_manager.get_manager()
        return (
            manager.get_keyboard_command("khaled_history_arrow_down"),
            manager.get_keyboard_command("khaled_history_arrow_up"),
            manager.get_keyboard_command("khaled_history_arrow_left"),
            manager.get_keyboard_command("khaled_history_arrow_right"),
            manager.get_keyboard_command("khaled_history_return"),
        )
    except Exception as exc:
        _log("ليستة المثبتين: أوامر الأسهم مش موجودة: %r" % (exc,))
        return (None, None)


def _history_orca_modifiers():
    try:
        from orca import orca_modifier_manager

        return orca_modifier_manager.get_manager().get_orca_modifier_keys()
    except Exception:
        return []


def _history_arrows_off_now():
    """شيل الـgrab. ده اللي فيه نداء D-Bus، وبيتنفذ من الـidle مش من مسار المفتاح."""
    _history_arrows["pending"] = 0
    for command in _history_arrow_commands():
        if command is None:
            continue
        try:
            binding = command.get_keybinding()
            if binding is not None and binding.has_grabs():
                binding.remove_grabs()
        except Exception as exc:
            _log("ليستة المثبتين: شيل grab السهم فشل: %r" % (exc,))
        try:
            command.set_enabled(False)
        except Exception as exc:
            _log("ليستة المثبتين: تعطيل أمر السهم فشل: %r" % (exc,))
    _history_arrows["on"] = False
    _history_arrows["tried"] = False
    return False


def _history_arrows_off():
    """بيلغي الـgrab بشكل مؤجل: مفيش أي نداء D-Bus جوه معالج مفتاح."""
    if _history_arrows.get("pending"):
        return
    _history_arrows["on"] = False
    try:
        from gi.repository import GLib

        _history_arrows["pending"] = 1
        GLib.idle_add(_history_arrows_off_now)
    except Exception as exc:
        _log("ليستة المثبتين: تأجيل شيل الـgrab فشل: %r" % (exc,))
        _history_arrows_off_now()


def _history_arrows_on():
    """بياخد الأسهم العادية. بيرجع True بس لو الـgrab اتأكد فعلًا."""
    if _history_arrows.get("on"):
        return True
    commands = [c for c in _history_arrow_commands() if c is not None]
    if len(commands) != 5:
        _log("ليستة المثبتين: أوامر الأسهم أو Enter مش موجودة، مفيش grab")
        return False
    modifiers = _history_orca_modifiers()
    ok = True
    for command in commands:
        try:
            command.set_enabled(True)
            binding = command.get_keybinding()
            if binding is None:
                ok = False
                continue
            if not binding.has_grabs():
                binding.add_grabs(modifiers)
            if not binding.has_grabs():
                _log("ليستة المثبتين: grab السهم رجع فاضي")
                ok = False
        except Exception as exc:
            _log("ليستة المثبتين: grab السهم فشل: %r" % (exc,))
            ok = False
    if not ok:
        _history_arrows_off_now()
        return False
    _history_arrows["on"] = True
    _log("ليستة المثبتين: الأسهم العادية اتاخدت")
    return True


def _history_arrows_try():
    """بعد ما الليستة تفتح وتنطق الأول: بنحاول ناخد الأسهم مرة واحدة بس."""
    if _history_arrows.get("tried"):
        return False
    _history_arrows["tried"] = True
    if not _history_active():
        return False
    if _history_arrows_on():
        return False
    _speak("الأسهم مش متاحة، وEnter مش متاح، استخدم Insert مع السهم وInsert+Ctrl+Enter")
    return False


def _history_arrows_schedule():
    """بيأجل محاولة الـgrab لـidle_add بعد النطق، عشان مفيش D-Bus جوه الضغطة."""
    try:
        from gi.repository import GLib

        GLib.timeout_add(ARROW_GRAB_DELAY_MS, _history_arrows_try)
    except Exception as exc:
        _log("ليستة المثبتين: تأجيل الـgrab فشل: %r" % (exc,))
        _history_arrows_try()


def _history_timer_cancel():
    timer = _history_arrows.get("timer") or 0
    _history_arrows["timer"] = 0
    if not timer:
        return
    try:
        from gi.repository import GLib

        GLib.source_remove(timer)
    except Exception as exc:
        _log("ليستة المثبتين: إلغاء المؤقت فشل: %r" % (exc,))


def _history_timer_start():
    _history_timer_cancel()
    try:
        from gi.repository import GLib

        _history_arrows["timer"] = GLib.timeout_add_seconds(
            HISTORY_IDLE_SECONDS, _history_timer_fired
        )
    except Exception as exc:
        _log("ليستة المثبتين: مؤقت الأمان فشل: %r" % (exc,))


def _history_timer_fired():
    """مهلة الأمان: بتقفل وترجّع الأسهم من غير أي نطق خالص."""
    _history_arrows["timer"] = 0
    if not _history_active():
        return False
    _log("ليستة المثبتين: المهلة خلصت، بنقفل بدون نطق")
    _history_close("timeout")
    return False


def _history_touch():
    if _history_arrows.get("timer"):
        _history_timer_start()


def history_return_command(script=None, inputEvent=None):
    """Enter العادي في وضع الليستة: ينسخ ويقول Copied ويقفل."""
    if not _history_active():
        return False
    history_copy_command()
    return True


def history_arrow_down_command(script=None, inputEvent=None):
    """سهم تحت العادي في وضع الليستة."""
    if not _history_active():
        return False
    history_down_command()
    return True


def history_arrow_up_command(script=None, inputEvent=None):
    """سهم فوق العادي في وضع الليستة."""
    if not _history_active():
        return False
    history_up_command()
    return True


def _history_active():
    return bool(_history.get("active"))


def _history_leave(reason=""):
    """أي أمر تاني من أوامرنا بيقفل الليستة الأول. مفيش أي صوت هنا."""
    if _history_active():
        _history_close(reason or "أمر تاني")


def _history_speak_item():
    items = _history.get("items") or []
    index = _history.get("index") or 0
    if not items or index < 0 or index >= len(items):
        return False
    _speak("العنصر %d من %d. %s" % (index + 1, len(items), _history_display(items[index])))
    return True


def _history_close(reason=""):
    """المكان الوحيد اللي بيقفل الليستة: يرجّع الأسهم ويلغي المؤقت ويفضّي الحالة."""
    _history_timer_cancel()
    _history_arrows_off()
    _history["active"] = False
    _history["items"] = []
    _history["index"] = 0
    _log("ليستة المثبتين: قفل (%s)" % (reason or "من غير سبب",))


def _history_move(delta):
    items = _history.get("items") or []
    if not items:
        return False
    index = (_history.get("index") or 0) + delta
    if index < 0:
        index = 0
    if index >= len(items):
        index = len(items) - 1
    if index == _history.get("index"):
        return False
    _history["index"] = index
    _history_speak_item()
    _history_touch()
    return True


def _history_open_worker(token):
    """في thread منفصل: قراءة واحدة للملف، وبعدها النطق على الثريد الرئيسي."""
    items = []
    try:
        items = _history_pinned_texts()
    except Exception as exc:
        _log("ليستة المثبتين: قراءة الملف فشلت: %r" % (exc,))
    try:
        from gi.repository import GLib

        GLib.idle_add(_history_on_open, token, items)
    except Exception as exc:
        _log("ليستة المثبتين: تسليم نتيجة الفتح فشل: %r" % (exc,))


def _history_on_open(token, items):
    """بيفتح الليستة من الذاكرة. مفيش أي شغل ملفات هنا."""
    if token != _history_read.get("token"):
        return False
    try:
        if not items:
            _history_close("empty")
            _log("ليستة المثبتين: فاضية")
            _speak("مفيش حاجة مثبتة")
            return False
        _history["active"] = True
        _history["items"] = items
        _history["index"] = 0
        _log("ليستة المثبتين: %d عنصر" % len(items))
        _speak("المثبتين: %d عنصر، العنصر 1 من %d" % (len(items), len(items)))
        _history_speak_item()
        _history_arrows_schedule()
        _history_timer_start()
    except Exception as exc:
        _log("Insert+Ctrl+V فشل: %r" % (exc,))
        _speak(ERROR_TEXT)
        _history_close("open failed")
    return False


def history_open_command(script=None, inputEvent=None):
    """Insert+Ctrl+V: يفتح ليستة المثبتين بس (قراءة واحدة في thread)."""
    try:
        _history_read["token"] = int(_history_read.get("token", 0)) + 1
        token = _history_read["token"]
        import threading

        threading.Thread(
            target=_history_open_worker,
            args=(token,),
            daemon=True,
            name="orca-history-open",
        ).start()
    except Exception as exc:
        _log("Insert+Ctrl+V فشل: %r" % (exc,))
        _speak(ERROR_TEXT)
    return True


def history_down_command(script=None, inputEvent=None):
    """Insert+سهم تحت: العنصر الأحدث."""
    try:
        if not _history_active():
            _speak("الليستة مقفولة. Insert+Ctrl+V يفتحها")
            return True
        _history_move(-1)
    except Exception as exc:
        _log("Insert+سهم تحت فشل: %r" % (exc,))
        _history_close("move failed")
        _speak(ERROR_TEXT)
    return True


def history_up_command(script=None, inputEvent=None):
    """Insert+Ctrl+Up: العنصر الأقدم."""
    try:
        if not _history_active():
            _speak("الليستة مقفولة. Insert+Ctrl+V يفتحها")
            return True
        _history_move(1)
    except Exception as exc:
        _log("Insert+Ctrl+Up فشل: %r" % (exc,))
        _history_close("move failed")
        _speak(ERROR_TEXT)
    return True


def _tool_pairs():
    """أزواج (كتابة, قراءة) بنفس ترتيب القارئ بالظبط: wl-copy، بعده xclip، بعده xsel.

    القارئ (orca-clip-read) مابيشترطش WAYLAND_DISPLAY، والإضافة كانت بتشترطه،
    وده اللي كان بيخلي الكتابة تروح لـxclip على Wayland والقراءة العكسية
    تختلف، فمايقولش Copied. دلوقتي الاتنين بنفس الترتيب.
    """
    pairs = []
    if shutil.which("wl-copy"):
        pairs.append((["wl-copy"], ["wl-paste", "--no-newline"]))
    if shutil.which("xclip"):
        pairs.append(
            (["xclip", "-selection", "clipboard"], ["xclip", "-selection", "clipboard", "-o"])
        )
    if shutil.which("xsel"):
        pairs.append((["xsel", "--clipboard", "--input"], ["xsel", "--clipboard", "--output"]))
    return pairs


def _history_on_copied(token, ok):
    if token != _history_write.get("token"):
        return False
    if ok:
        _log("ليستة المثبتين: اتنسخ")
        _speak("Copied")
    else:
        _log("ليستة المثبتين: النسخ فشل")
        _speak("مش قادر أنسخ العنصر")
    return False


def _history_write_worker(token, text):
    """في thread منفصل: بيكتب النص في الحافظة ويتأكد، وبعدها يبلّغ الثريد الرئيسي."""
    ok = False
    for command, read_command in _tool_pairs():
        if _tool_clipboard(command, text, read_command):
            ok = True
            break
    try:
        from gi.repository import GLib

        GLib.idle_add(_history_on_copied, token, ok)
    except Exception as exc:
        _log("ليستة المثبتين: تسليم نتيجة النسخ فشل: %r" % (exc,))


def history_copy_command(script=None, inputEvent=None):
    """Insert+Ctrl+Return: ينسخ العنصر الحالي ويقول Copied."""
    try:
        items = _history.get("items") or []
        index = _history.get("index") or 0
        if not _history_active() or not items or index >= len(items):
            _speak("الليستة مقفولة. Insert+Ctrl+V يفتحها")
            return True
        text = items[index]
        _history_close("copy")
        _history_write["token"] = int(_history_write.get("token", 0)) + 1
        token = _history_write["token"]
        import threading

        threading.Thread(
            target=_history_write_worker,
            args=(token, text),
            daemon=True,
            name="orca-history-copy",
        ).start()
    except Exception as exc:
        _log("Insert+Ctrl+Return فشل: %r" % (exc,))
        _speak(ERROR_TEXT)
    return True


def history_exit_command(script=None, inputEvent=None):
    """Insert+Escape: يقفل الليستة من غير نسخ."""
    try:
        if not _history_active():
            _speak("الليستة مقفولة")
            return True
        _history_close("escape")
        _speak("خرجت من الليستة")
    except Exception as exc:
        _log("Insert+Escape فشل: %r" % (exc,))
    return True


def _history_unpin_worker(token, text):
    """في thread منفصل: قراءة واحدة للملف، تعديل، كتابة واحدة."""
    result = "error"
    try:
        entries = _history_entries()
        found = False
        for entry in entries:
            if entry.get("text") != text:
                continue
            found = True
            if not entry.get("pinned"):
                result = "notpinned"
                break
            entry["pinned"] = False
            result = "unpinned" if _history_save_entries(entries) else "error"
            break
        if not found:
            result = "notpinned"
    except Exception as exc:
        _log("ليستة المثبتين: الفك فشل: %r" % (exc,))
        result = "error"
    try:
        from gi.repository import GLib

        GLib.idle_add(_history_on_unpinned, token, result)
    except Exception as exc:
        _log("ليستة المثبتين: تسليم نتيجة الفك فشل: %r" % (exc,))


def _history_on_unpinned(token, result):
    """بينطق نتيجة الفك ويحدّث الليستة في الذاكرة. مفيش شغل ملفات هنا."""
    if token != _history_write.get("unpin"):
        return False
    if result == "notpinned":
        _speak("العنصر مش مثبت")
        return False
    if result != "unpinned":
        _history_close("pin failed")
        _speak(ERROR_TEXT)
        return False
    _log("ليستة المثبتين: اتفك")
    _speak("اتفك")
    items = _history.get("items") or []
    if items:
        index = _history.get("index") or 0
        if index < len(items):
            items = items[:index] + items[index + 1 :]
        _history["items"] = items
    if not _history.get("items"):
        _history_close("pinned empty")
        return False
    if (_history.get("index") or 0) >= len(_history["items"]):
        _history["index"] = len(_history["items"]) - 1
    _history_speak_item()
    return False


def history_pin_command(script=None, inputEvent=None):
    """Insert+Shift+P: يفك تثبيت العنصر الواقف عليه."""
    try:
        items = _history.get("items") or []
        index = _history.get("index") or 0
        if not _history_active() or not items or index >= len(items):
            _speak("الليستة مقفولة. Insert+Ctrl+V يفتحها")
            return True
        text = items[index]
        _history_write["unpin"] = int(_history_write.get("unpin", 0)) + 1
        token = _history_write["unpin"]
        import threading

        threading.Thread(
            target=_history_unpin_worker,
            args=(token, text),
            daemon=True,
            name="orca-history-unpin",
        ).start()
    except Exception as exc:
        _log("Insert+Shift+P فشل: %r" % (exc,))
        _speak(ERROR_TEXT)
    return True


def _pin_clipboard_worker(token):
    """في thread منفصل: بيقرا الحافظة بالقارئ الخارجي وبيبعت النتيجة للثريد الرئيسي."""
    payload = {}
    path = CLIP_READ_HELPER
    try:
        done = subprocess.run(
            [sys.executable, path],
            capture_output=True,
            text=True,
            timeout=CLIP_READ_TIMEOUT,
            env=dict(os.environ),
        )
        output = (done.stdout or "").strip()
        if output:
            payload = json.loads(output)
    except Exception as exc:
        payload = {"ok": False, "kind": "timeout", "error": repr(exc)}
    # كل شغل الملف بيحصل هنا في الثريد، مش على ثريد أوركا.
    result = ""
    size = 0
    try:
        if payload.get("ok") and payload.get("kind") == "text":
            text = payload.get("text") or ""
            size = len(text)
            result = _history_pin_text(text)
        else:
            kind = payload.get("kind")
            _log("تثبيت الحافظة: مفيش نص (%s)" % (kind,))
            result = "empty" if kind in ("empty", "image", "none") else "error"
    except Exception as exc:
        _log("تثبيت الحافظة: التثبيت فشل: %r" % (exc,))
        result = "error"
    try:
        from gi.repository import GLib

        GLib.idle_add(_pin_on_clipboard, token, result, size)
    except Exception as exc:
        _log("تثبيت الحافظة: تسليم النتيجة فشل: %r" % (exc,))


def _pin_on_clipboard(token, result, size=0):
    """بينطق نتيجة التثبيت. مفيش أي شغل ملفات هنا."""
    if token != _pin_clip.get("token"):
        return False
    _log("تثبيت الحافظة: النتيجة %s (%d حرف)" % (result, size))
    if result == "pinned":
        _speak("اتثبت")
    elif result == "already":
        _speak("مثبت بالفعل")
    elif result == "full":
        _speak("المثبتين وصلوا %d، افك واحد الأول" % PINNED_LIMIT)
    elif result == "empty":
        _speak("الحافظة فاضية")
    else:
        _speak(ERROR_TEXT)
    return False


def pin_clipboard_command(script=None, inputEvent=None):
    """Insert+Ctrl+D: يثبت اللي في الحافظة على طول، من غير أي ليستة."""
    _history_leave("pin_clipboard_command")
    try:
        if not os.path.exists(CLIP_READ_HELPER):
            _log("تثبيت الحافظة: القارئ مش موجود: %s" % CLIP_READ_HELPER)
            _speak(ERROR_TEXT)
            return True
        _pin_clip["token"] = int(_pin_clip.get("token", 0)) + 1
        token = _pin_clip["token"]
        import threading

        threading.Thread(
            target=_pin_clipboard_worker,
            args=(token,),
            daemon=True,
            name="orca-pin-clipboard",
        ).start()
    except Exception as exc:
        _log("تثبيت الحافظة فشل: %r" % (exc,))
        _speak(ERROR_TEXT)
    return True


def _current_object():
    from orca import focus_manager

    return focus_manager.get_manager().get_locus_of_focus()


def position_command(script, inputEvent=None):
    _history_leave("position_command")
    try:
        text = position_text(_current_object())
    except Exception:
        text = ERROR_TEXT
    _speak(text)
    return True


def position_text(obj):
    """اسم العنصر وترتيبه: «زر إرسال، 3 من 20».

    القاعدة: الاسم مايضيعش أبدًا لو معروف. لو الترتيب مش معروف، بنقول الاسم
    بس. ولو الاسم هو اللي مش موجود، بنقول كده بوضوح مع الترتيب لو متاح.
    """
    if obj is None:
        return POSITION_NOT_AVAILABLE

    from orca.ax_object import AXObject
    from orca.ax_utilities_state import AXUtilitiesState

    name = object_name(obj)
    if len(name) > 80:
        name = name[:80]

    rank = 0
    total = 0
    try:
        parent = AXObject.get_parent(obj)
    except Exception:
        parent = None
    if parent is not None:
        index = -1
        try:
            index = AXObject.get_index_in_parent(obj)
        except Exception:
            index = -1
        children = []
        try:
            children = list(AXObject.iter_children(parent))
        except Exception:
            children = []
        if index is None or index < 0:
            # بعض البرامج مابتقولش رقم العنصر جوه أبوه: بنحسبه بنفسنا.
            for position, child in enumerate(children):
                if child == obj:
                    index = position
                    break
        count = 0
        try:
            count = AXObject.get_child_count(parent) or 0
        except Exception:
            count = 0
        if count < 1:
            count = len(children)
        if index is not None and index >= 0 and count > 1:
            role = ""
            try:
                role = AXObject.get_role_name(obj) or ""
            except Exception:
                role = ""
            try:
                rank, total = _count_siblings(
                    parent, index, role, True, AXObject, AXUtilitiesState
                )
            except Exception:
                rank, total = 0, 0
            if total < 2:
                try:
                    rank, total = _count_siblings(
                        parent, index, role, False, AXObject, AXUtilitiesState
                    )
                except Exception:
                    rank, total = 0, 0

    if total < 2:
        rank = 0
        total = 0

    if name and total >= 2:
        return "%s، %d من %d" % (name, rank, total)
    if name:
        return name
    if total >= 2:
        return "العنصر ده من غير اسم، %d من %d" % (rank, total)
    return NO_NAME


def object_name(obj):
    """اسم العنصر من أول مصدر فيه نص. في برامج كتير الاسم فاضي
    والكلام الحقيقي في النص أو في العنصر اللي جوه أو في العلاقة labelled-by."""

    if obj is None:
        return ""

    try:
        from orca.ax_object import AXObject
    except Exception:
        return ""

    def clean(value):
        text = (value or "").strip()
        if not text:
            return ""
        return " ".join(text.split())

    # 1) الاسم
    try:
        text = clean(AXObject.get_name(obj))
        if text:
            return text
    except Exception:
        pass

    # 2) العلاقة labelled-by (زي الأزرار اللي اسمها في ليبل جانبها).
    # في أوركا 50.2 دي بقت في AXUtilitiesRelation.get_is_labelled_by.
    try:
        from orca.ax_utilities_relation import AXUtilitiesRelation

        for target in AXUtilitiesRelation.get_is_labelled_by(obj):
            text = clean(AXObject.get_name(target))
            if text:
                return text
    except Exception:
        pass

    # 3) النص بتاع العنصر نفسه (قوائم الملفات والجداول)
    try:
        from orca.ax_text import AXText

        text = clean(AXText.get_all_text(obj))
        if text:
            return text
    except Exception:
        pass

    # 4) الوصف، بس لو مش نفس الاسم ومش نص طويل
    try:
        text = clean(AXObject.get_description(obj))
        if text and len(text) <= 80:
            return text
    except Exception:
        pass

    # 5) أول عنصر جوه فيه نص (الأيقونات في مدير الملفات)
    try:
        for child in AXObject.iter_children(obj):
            text = clean(AXObject.get_name(child))
            if not text:
                try:
                    from orca.ax_text import AXText

                    text = clean(AXText.get_all_text(child))
                except Exception:
                    text = ""
            if text and len(text) <= 120:
                return text
    except Exception:
        pass

    # 6) نص الابن الأعمق. في 50.2 بقت في AXUtilitiesObject.
    try:
        from orca.ax_utilities_object import AXUtilitiesObject

        deepest = AXUtilitiesObject.find_deepest_descendant(obj)
        if deepest is not None:
            text = clean(AXObject.get_name(deepest))
            if text and len(text) <= 120:
                return text
    except Exception:
        pass

    return ""


def _count_siblings(parent, index, role, same_role_only, AXObject, AXUtilitiesState):
    try:
        count = AXObject.get_child_count(parent)
    except Exception:
        return 0, 0

    rank = 0
    total = 0
    for i in range(count):
        try:
            child = AXObject.get_child(parent, i)
        except Exception:
            child = None
        if child is None:
            continue
        if same_role_only:
            try:
                if AXObject.get_role_name(child) != role:
                    continue
            except Exception:
                continue
        try:
            if not AXUtilitiesState.is_showing(child):
                continue
        except Exception:
            continue
        total += 1
        if i <= index:
            rank += 1
    return rank, total


# التهجي: صوت أبطأ من صوت أوركا العادي، ووقفة بين كل حرف والتاني
SPELL_RATE = 30
SPELL_LETTER_PAUSE_MS = 480
SPELL_WORD_PAUSE_MS = 900

_spell_token = 0


def spell_command(script, inputEvent=None):
    """Insert+سهم فوق مرتين بسرعة: تهجي اسم العنصر حرف حرف، بوقفة بين الحروف.

    كل حرف بيتنطق في نداء speak منفصل، بمعدل أبطأ (22). أوركا بتبعته لـ
    speech-dispatcher كأمر char لكل حرف، وده بيحط وقفة طبيعية بين الحروف.
    كله جوه المعالج: مفيش مؤقت ومفيش حاجة بره المعالج.
    """
    _history_leave("spell_command")
    try:
        obj = _current_object()
        name = spell_name(obj)
    except Exception:
        obj = None
        name = ""
    if not name:
        _speak(NO_NAME)
        return True

    slow = None
    speech = None
    try:
        from orca import speech as _speech
        from orca.acss import ACSS

        speech = _speech
        slow = ACSS({ACSS.RATE: 22})
    except Exception:
        speech = None
        slow = None

    # الطريقة الأولى: نداء منفصل لكل حرف (أوركا بيعملها أمر char).
    if speech is not None:
        spoken = 0
        try:
            for word in name.split():
                for character in word:
                    speech.speak(character, slow)
                    spoken += 1
            if spoken:
                return True
        except Exception:
            pass

    # الاحتياطي: نطق واحد، والحروف مفصولة بعلامات ترقيم عشان الوقفة.
    punctuated = ". ".join(
        character for word in name.split() for character in word
    )
    try:
        if speech is not None and slow is not None:
            speech.speak(punctuated, slow)
            return True
    except Exception:
        pass
    _speak(spell_text(obj) or punctuated or " ".join(name))
    return True


def _user_pressed_since(start):
    """هل المستخدم داس أي مفتاح بعد ما التهجي بدأ؟

    أوركا 50.2 ماعندهاش speech.stop، فبدل ما نلف دالة أوركا (باتش)، بنسأل
    مدير أحداث الكيبورد بتاع أوركا نفسه عن آخر حدث. أول ما تدوس أي مفتاح
    (ومنهم Ctrl) التهجي بيقف.
    """
    try:
        from orca import input_event_manager

        manager = input_event_manager.get_manager()
    except Exception:
        return False
    try:
        if manager.last_event_was_command():
            return True
    except Exception:
        pass
    try:
        last = getattr(manager, "_last_input_event", None)
        stamp = float(getattr(last, "timestamp", 0.0) or 0.0)
        if stamp > start + 0.05:
            return True
    except Exception:
        pass
    return False


def _spell_slowly(name):
    """بينطق كل حرف لوحده بوقفة، عشان التهجي ما يبقاش سريع."""
    global _spell_token
    from gi.repository import GLib
    from orca import speech

    acss = None
    try:
        from orca.acss import ACSS

        acss = ACSS({ACSS.RATE: SPELL_RATE})
    except Exception:
        acss = None

    steps = []
    for word in name.split():
        for character in word:
            steps.append((character, SPELL_LETTER_PAUSE_MS))
        steps.append(("", SPELL_WORD_PAUSE_MS))

    _spell_token += 1
    token = _spell_token
    start = time.time()

    def speak_letter(character):
        try:
            if acss is not None:
                speech.speak(character, acss)
            else:
                speech.speak(character)
        except Exception:
            try:
                speech.speak(character)
            except Exception:
                pass

    def step():
        if token != _spell_token:
            steps.clear()
            return False
        if _user_pressed_since(start):
            steps.clear()
            _log("التهجي وقف: المستخدم داس مفتاح")
            return False
        if not steps:
            return False
        character, pause = steps.pop(0)
        if character:
            speak_letter(character)
        GLib.timeout_add(pause, step)
        return False

    step()


def spell_name(obj):
    """اسم العنصر اللي هنتهجاه، أو نص فاضي لو مفيش اسم."""
    name = object_name(obj)
    if len(name) > 60:
        name = name[:60]
    return name


def spell_text(obj):
    name = spell_name(obj)
    if not name:
        return NO_NAME
    words = [" ".join(word) for word in name.split()]
    return "، ".join(words)


# ---------------------------------------------------------------------------
# قايمة النوافذ
# ---------------------------------------------------------------------------


def _spawn(args):
    return subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def windows_command(script, inputEvent=None):
    _history_leave("windows_command")
    try:
        if not os.path.exists(WINDOWS_HELPER):
            _speak("ملف قايمة النوافذ مش موجود")
            return True
        _spawn([sys.executable, WINDOWS_HELPER])
        _speak("النوافذ المفتوحة")
    except Exception:
        _speak(ERROR_TEXT)
    return True


# ---------------------------------------------------------------------------
# تسجيل الإشعارات
# ---------------------------------------------------------------------------


def _pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def _pid_is_helper(pid):
    """الـ pid ده بتاع مسجل الإشعارات بجد؟ عشان ما نقتلش برنامج تاني لو الرقم اتعاد."""
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 1 or pid == os.getpid():
        return False
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as handle:
            cmdline = handle.read().decode("utf-8", "replace")
    except Exception:
        return False
    return os.path.basename(NOTIF_HELPER) in cmdline


def _read_pid():
    try:
        with open(NOTIF_PID_FILE, "r", encoding="utf-8") as handle:
            return int(handle.read().strip())
    except Exception:
        return None


def _write_pid(pid):
    try:
        with open(NOTIF_PID_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(pid))
    except Exception:
        pass


def _clear_pid():
    try:
        os.remove(NOTIF_PID_FILE)
    except Exception:
        pass


def recording_running():
    pid = _read_pid()
    if pid and _pid_alive(pid) and _pid_is_helper(pid):
        return True
    if pid and not _pid_is_helper(pid):
        _clear_pid()
    return False


def start_recording(silent=False):
    if recording_running():
        if not silent:
            play_tone(True)
            _speak("تسجيل الإشعارات شغال")
        return True
    try:
        if os.path.exists(NOTIF_OFF_FILE):
            os.remove(NOTIF_OFF_FILE)
    except Exception:
        pass
    try:
        process = _spawn(
            [sys.executable, NOTIF_HELPER, "--parent-pid", str(os.getpid())]
        )
        _write_pid(process.pid)
        if not silent:
            play_tone(True)
            _speak("تسجيل الإشعارات شغال")
        return True
    except Exception:
        if not silent:
            play_tone(False)
            _speak("مش قادر أشغل تسجيل الإشعارات")
        return False


def stop_recording(silent=False):
    pid = _read_pid()
    # بنقفل مسجل الإشعارات بس، وبنتأكد من سطر الأوامر قبل أي إشارة
    if pid and _pid_alive(pid) and _pid_is_helper(pid):
        try:
            os.kill(pid, 15)
        except Exception:
            pass
    _clear_pid()
    try:
        with open(NOTIF_OFF_FILE, "w", encoding="utf-8") as handle:
            handle.write("off")
    except Exception:
        pass
    if not silent:
        play_tone(True)
        _speak("تسجيل الإشعارات متوقف")
    return True


def _autostart_notifications():
    try:
        if not os.path.exists(NOTIF_OFF_FILE) and not recording_running():
            start_recording(silent=True)
    except Exception:
        pass
    return False


def notif_toggle_command(script, inputEvent=None):
    _history_leave("notif_toggle_command")
    try:
        if recording_running():
            stop_recording()
        else:
            start_recording()
    except Exception:
        _speak(ERROR_TEXT)
    return True


def notif_read_command(script, inputEvent=None):
    _history_leave("notif_read_command")
    text = NO_NOTIFICATIONS
    try:
        result = subprocess.run(
            [sys.executable, NOTIF_HELPER, "--print-last"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if result.returncode == 0 and result.stdout.strip():
            text = result.stdout.strip()
        elif result.stderr.strip():
            text = ERROR_TEXT
    except Exception:
        text = ERROR_TEXT
    _speak(text)
    return True


class _FakeEngine(object):
    """بديل المسجل في اختبار النسخ: نص معروف من غير أوركا."""

    def __init__(self, text):
        self.text = text

    def newest(self):
        return self.text

    def refresh_last(self):
        return True


def copy_selftest_cli():
    """بيمشي مسار Insert+F9 نفسه بالظبط، وبعدين يقرا الحافظة ويتأكد.

    التشغيل: python3 khaled_orca_addon.py --copy-selftest
    """
    import tempfile

    text = "اختبار النسخ من أوركا 12345"
    folder = tempfile.mkdtemp(prefix="copy-selftest-")
    global _recorder_engine
    _recorder_engine = lambda: _FakeEngine(text)
    global copy_dir
    copy_dir = lambda: folder
    print("بشغل نفس دالة الاختصار...")
    copy_last_command()
    back = _clipboard_readback()
    ok = back.strip() == text.strip()
    print("اللي في الحافظة: %r" % (back[:60],))
    files = os.listdir(folder) if os.path.isdir(folder) else []
    print("ملف النسخة: %s" % (files[0] if files else "مفيش"))
    print("النتيجة: %s" % ("نجح" if ok else "فشل"))
    if not ok:
        print("شوف السجل: %s" % LOG_PATH)
    return 0 if ok else 1


def tone_test_cli():
    """اختبار النغمة من الترمنال: python3 khaled_orca_addon.py --tone-test"""
    player = tone_player()
    print("أداة الصوت: %s" % (player or "مفيش"))
    if player is None:
        print("مفيش أداة صوت على الجهاز، فالنغمات مش هتشتغل.")
        print("سطب: sudo apt install -y pulseaudio-utils alsa-utils")
        return 1
    print("نغمة تأكيد...")
    if not play_tone(True, wait=True):
        print("النغمة ماشتغلتش.")
        return 1
    print("نغمة خطأ...")
    if not play_tone(False, wait=True):
        print("نغمة الخطأ ماشتغلتش.")
        return 1
    print("النغمتين اشتغلوا عبر %s. لازم تكون سمعتهم." % player)
    return 0


def restore_cli():
    """بيرجع مفتاح أمر أوركا اللي الإضافة شالته.

    التشغيل: python3 khaled_orca_addon.py --restore-keybinding
    install.sh remove بينادي الأمر ده قبل ما يشيل الملفات.
    """
    count, messages = restore_takeovers()
    for message in messages:
        print(message)
    if not count and not messages:
        print("مفيش مفتاح أمر أوركا متغيّر، مفيش حاجة ترجع.")
    return 0


def register_selftest_cli():
    """بيسجل المفاتيح من غير أوركا شغال، ويقول نتيجة كل مفتاح.

    التشغيل: python3 khaled_orca_addon.py --register-selftest
    ده نفس مسار التسجيل اللي بيشتغل جوه أوركا، بس من بره العملية.
    """
    result = register_commands(force=True)
    print("الواجهة: %s" % (result.get("api") or "؟"))
    for entry in result.get("registered") or []:
        print("اتسجل: %s (%s، %s، رقم الزر %s)"
              % (entry.get("label"), entry.get("keysym"),
                 clicks_label(entry.get("clicks")), entry.get("keycode")))
    for entry in result.get("took_over") or []:
        print("اتسجل وشيلنا مفتاح أمر أوركا اللي كان واخده: %s (%s)"
              % (entry.get("label"), entry.get("took_over")))
    for entry in result.get("skipped") or []:
        print("مشغول ومش هناخده: %s (%s)" % (entry.get("label"), entry.get("taken_by")))
    for entry in result.get("failed") or []:
        print("فشل: %s (%s)" % (entry.get("label"), entry.get("reason")))
    return 0 if result.get("registered") else 1


if __name__ == "__main__":
    if "--copy-selftest" in sys.argv:
        sys.exit(copy_selftest_cli())
    if "--tone-test" in sys.argv:
        sys.exit(tone_test_cli())
    if "--register-selftest" in sys.argv:
        sys.exit(register_selftest_cli())
    if "--restore-keybinding" in sys.argv:
        sys.exit(restore_cli())
    print("الإضافة بتتحمل جوه أوركا، مفيش حاجة تتعمل هنا. للفحص: bash install.sh doctor")
