#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص إضافة خالد لأوركا 50.2: بيقول بالظبط إيه اللي مش شغال وليه.

بيتنادى من: bash install.sh doctor
وممكن يتشغل لوحده: python3 ~/.local/share/orca/khaled_doctor.py

الفحص ده بيتأكد من حاجتين مختلفين:
- إن الملفات والبلوكات والأدوات موجودة وصح.
- إن مفاتيح الإضافة بتتسجل فعلًا في أوركا 50.2، عن طريق نفس الواجهة اللي
  أوركا بيستخدمها (command_manager.add_command)، وإن المفتاح اللي مشغول
  الإضافة مابتاخدهوش.
"""

import importlib.util
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import traceback

DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
ORCADIR = os.path.join(DATA, "orca")
CUST = os.path.join(ORCADIR, "orca-customizations.py")
BEGIN = "# >>> khaled-orca-addon >>>"
END = "# <<< khaled-orca-addon <<<"

ADDON = os.path.join(ORCADIR, "khaled_orca_addon.py")
HELPERS = ["khaled_windows.py", "khaled_notif_watch.py"]
STATE_DIR = os.path.join(DATA, "orca-last-spoken")
RECORDER = os.path.join(STATE_DIR, "recorder.py")
COPY_LAST = os.path.join(os.path.expanduser("~/.local/bin"), "orca-copy-last")
ADDON_STATE = os.path.join(ORCADIR, "khaled_addon_state.json")
TAKEOVER_FILE = os.path.join(ORCADIR, "khaled_addon_takeover.json")
TAKEN_KEY = "Insert+Shift+R"
TAKEN_COMMAND = "table_navigator.set_dynamic_column_headers_row"

TARGET_ORCA = "50.2"

problems = []


def ok(message):
    print("تمام: %s" % message)


def bad(message, fix=""):
    print("مشكلة: %s" % message)
    if fix:
        print("  الحل: %s" % fix)
    problems.append(message)


def note(message):
    print("ملاحظة: %s" % message)


def run(cmd):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return result.returncode, (result.stdout or "") + (result.stderr or "")
    except Exception as error:
        return 1, str(error)


def check_orca():
    code, out = run(["orca", "--version"])
    if code != 0 or not out.strip():
        bad("أوركا مش موجود أو مش بيرد على أمر النسخة",
            "اتأكد إن أوركا متثبت: orca --version")
        return None
    version = out.strip().splitlines()[0].strip()
    ok("أوركا موجود: %s" % version)
    numbers = re.findall(r"\d+", version)
    if numbers and numbers[0] != TARGET_ORCA.split(".")[0]:
        bad("النسخة دي مش 50. الإضافة دي مبنية على %s بالظبط" % TARGET_ORCA,
            "ابعتلي سطر النسخة ده، ولو أوركا 51 أو أحدث فيه طريقة تحميل مختلفة.")
    return version


def check_custom_file():
    if not os.path.isdir(ORCADIR):
        bad("مجلد أوركا مش موجود: %s" % ORCADIR, "شغّل: bash install.sh")
        return False
    if not os.path.isfile(CUST):
        bad("ملف التخصيص مش موجود: %s" % CUST, "شغّل: bash install.sh")
        return False
    try:
        with open(CUST, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except Exception as error:
        bad("مش قادر أقرا ملف التخصيص: %s" % error)
        return False
    if BEGIN not in text or END not in text:
        bad("بلوك إضافة خالد مش مكتوب في ملف التخصيص",
            "شغّل: bash install.sh (وبعدها orca --replace)")
        return False
    ok("بلوك إضافة خالد مكتوب في ملف التخصيص")
    if text.count(BEGIN) > 1:
        note("البلوك مكتوب أكتر من مرة. ده مش مشكلة بس أحسن تشيل التكرار: bash install.sh")
    code, out = run([sys.executable, "-m", "py_compile", CUST])
    if code != 0:
        bad("ملف التخصيص فيه خطأ في الصيغة، وأوركا بيسيب تحميله في صمت", out.strip()[-400:])
        return False
    ok("ملف التخصيص سليم من غير أخطاء صيغة")
    try:
        owner = os.stat(CUST).st_uid
        if owner != os.getuid():
            bad("ملف التخصيص مش ملكك (اتعمل من مستخدم تاني زي root)",
                "شغّل التثبيت من غير sudo: bash install.sh")
    except Exception:
        pass
    others = [
        os.path.join(os.path.expanduser("~/.config/orca"), "orca-customizations.py"),
        os.path.join(os.path.expanduser("~/.local/share/orca"), "orca-customizations.py"),
    ]
    for path in others:
        if os.path.abspath(path) == os.path.abspath(CUST):
            continue
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            note("فيه ملف تخصيص تاني على المسار %s بحجم %d بايت. أوركا بيقرا واحد بس: %s"
                 % (path, os.path.getsize(path), CUST))
    return True


MODULES = [
    "orca.command_manager",
    "orca.keybindings",
    "orca.input_event",
    "orca.input_event_manager",
    "orca.speech",
    "orca.acss",
    "orca.focus_manager",
    "orca.ax_object",
    "orca.ax_text",
    "orca.ax_utilities_object",
    "orca.ax_utilities_relation",
    "orca.ax_utilities_state",
    "orca.gsettings_registry",
    "orca.presentation_manager",
]


def check_orca_modules():
    missing = []
    for name in MODULES:
        try:
            __import__(name)
        except Exception as error:
            missing.append("%s (%s)" % (name, error))
    if missing:
        bad("وحدات أوركا دي مش بتتحمل من بره أوركا: %s" % ", ".join(missing),
            "ده معناه إن نسخة أوركا مختلفة عن المتوقع. ابعتلي السطر ده.")
        return False
    ok("وحدات أوركا كلها بتتحمل (%d وحدة)" % len(MODULES))

    try:
        from orca import keybindings

        signature = inspect.signature(keybindings.KeyBinding.__init__)
        parameters = list(signature.parameters)
        expected = ["self", "keysymstring", "modifiers", "click_count"]
        if parameters == expected:
            ok("توقيع KeyBinding هو بالظبط: %s" % ", ".join(expected[1:]))
        else:
            bad("توقيع KeyBinding مختلف عن المتوقع: %s" % ", ".join(parameters),
                "الإضافة بتفترض (keysymstring, modifiers, click_count). ابعتلي السطر ده.")
        if not hasattr(keybindings, "get_keycodes"):
            bad("مفيش keybindings.get_keycodes في النسخة دي")
        if not hasattr(keybindings, "ORCA_MODIFIER_MASK") or not hasattr(
            keybindings, "ORCA_SHIFT_MODIFIER_MASK"
        ):
            bad("أقنعة الموديفاير مش موجودة في keybindings")
    except Exception as error:
        bad("فحص توقيع KeyBinding وقع: %s" % error)

    try:
        from orca import command_manager

        for name in ("Command", "KeyboardCommand", "CommandManager"):
            if not hasattr(command_manager, name):
                bad("command_manager مفيهوش %s" % name)
        if not hasattr(command_manager.CommandManager, "add_command"):
            bad("CommandManager مفيهوش add_command")
        else:
            ok("واجهة الأوامر موجودة: Command و KeyboardCommand و add_command")
        if hasattr(command_manager.CommandManager, "get_command_for_event"):
            ok("توزيع المفاتيح موجود: get_command_for_event")
        else:
            bad("CommandManager مفيهوش get_command_for_event")
    except Exception as error:
        bad("فحص واجهة الأوامر وقع: %s" % error)

    # الحاجات القديمة اللي الإضافة كانت بتعتمد عليها، لازم تكون اختفت
    try:
        from orca import script as orca_script

        if hasattr(orca_script.Script, "getKeyBindings"):
            note("النسخة دي لسه فيها Script.getKeyBindings. الإضافة مابتستخدمهوش "
                 "ومابتلمسوش، فمفيش تعارض.")
        else:
            ok("Script.getKeyBindings مش موجود، زي المتوقع في %s" % TARGET_ORCA)
    except Exception:
        pass
    try:
        from orca import input_event

        if hasattr(input_event, "InputEventHandler"):
            note("النسخة دي لسه فيها InputEventHandler. الإضافة مابتستخدمهوش.")
        else:
            ok("InputEventHandler مش موجود، زي المتوقع في %s" % TARGET_ORCA)
    except Exception:
        pass
    try:
        from orca import speech

        for name in ("speak", "_speak", "say_all"):
            if not hasattr(speech, name):
                bad("orca.speech مفيهوش %s (مسجل آخر كلام محتاجه)" % name)
        if hasattr(speech, "speak") and hasattr(speech, "_speak"):
            ok("نطق أوركا موجود: speak و _speak و say_all")
    except Exception as error:
        bad("فحص النطق وقع: %s" % error)

    try:
        import gi

        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi  # noqa: F401

        ok("AT-SPI شغال")
    except Exception as error:
        bad("AT-SPI مش متاح: %s" % error,
            "sudo apt install -y python3-gi gir1.2-atspi-2.0")
    return True


def neutralize_takeover():
    """بيمنع الفحص من الكتابة في إعدادات أوركا وهو بيجرب التسجيل.

    الفحص بيقرا الحالة بس. لو خلى الإضافة تشيل مفتاح أمر أوركا، يبقى الفحص
    نفسه غيّر إعدادات المستخدم، وده مش شغله.
    """
    try:
        if ORCADIR not in sys.path:
            sys.path.insert(0, ORCADIR)
        import khaled_orca_addon

        if getattr(khaled_orca_addon, "_doctor_neutralized", False):
            return khaled_orca_addon

        def fake_take_over(command_name, label):
            import time as _time

            return {
                "command": command_name,
                "label": label,
                "profile": "فحص",
                "previous": None,
                "time": _time.strftime("%Y-%m-%d %H:%M:%S"),
                "simulated": True,
            }

        khaled_orca_addon.take_over_command = fake_take_over
        khaled_orca_addon._doctor_neutralized = True
        return khaled_orca_addon
    except Exception:
        return None


def check_load():
    """بيحمّل ملف التخصيص بنفس طريقة أوركا بالظبط."""
    if not os.path.isfile(ADDON):
        bad("ملف الإضافة نفسه مش موجود: %s" % ADDON, "شغّل: bash install.sh")
        return None
    neutralize_takeover()
    try:
        spec = importlib.util.spec_from_file_location("orca-customizations", CUST)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ok("ملف التخصيص اتحمل بنفس طريقة أوركا")
    except Exception:
        bad("تحميل ملف التخصيص فشل. ده الخطأ بالظبط:")
        print(traceback.format_exc())
        return None
    try:
        import khaled_orca_addon

        ok("ملف الإضافة اتحمل: %s (نسخة %s)"
           % (khaled_orca_addon.__file__, getattr(khaled_orca_addon, "VERSION", "؟")))
    except Exception:
        bad("استيراد الإضافة فشل. ده الخطأ بالظبط:")
        print(traceback.format_exc())
        return None
    return khaled_orca_addon


def _register_orca_own_commands():
    """بيسجل أوامر أوركا الحقيقية اللي بتاخد نفس مفاتيحنا (قايمة الجداول).

    ده اللي بيخلي فحص التعارض حقيقي مش نظري: في أوركا 50.2 الأمر
    table_navigator.set_dynamic_column_headers_row واخد Insert+Shift+R.
    """
    loaded = []
    try:
        from orca import table_navigator

        table_navigator.get_navigator().set_up_commands()
        loaded.append("table_navigator")
    except Exception as error:
        note("مش قادر أحمّل أوامر أوركا الحقيقية هنا (%s). يعني الفحص ده "
             "مش هيقدر يقول إن كان المفتاح مشغول جوه أوركا الحقيقي؛ "
             "اللي فوق في ملف الحالة هو الحقيقة." % error)
    try:
        from orca import command_manager

        command_manager.get_manager().set_up_commands()
        loaded.append("command_manager")
    except Exception:
        pass
    return loaded


def _fake_event(keyval, keycode, modifiers, clicks=1):
    class FakeEvent(object):
        def __init__(self):
            self.id = keyval
            self.hw_code = keycode
            self.modifiers = modifiers

        def get_click_count(self):
            return clicks

        def is_keypad_key_with_numlock_on(self):
            return False

        def as_single_line_string(self):
            return "fake"

    return FakeEvent()


def check_registration(addon):
    """بيسجل المفاتيح عن طريق الواجهة الرسمية، ويتأكد إنها اتسجلت فعلًا."""
    if addon is None:
        return
    real = _register_orca_own_commands()
    if real:
        ok("أوامر أوركا الحقيقية اتحملت للفحص: %s" % ", ".join(real))

    try:
        result = addon.register_commands(force=True)
    except Exception:
        bad("تسجيل المفاتيح وقع. ده الخطأ بالظبط:")
        print(traceback.format_exc())
        return

    if result.get("api") != "command_manager":
        bad("الإضافة ماقدرتش توصل لواجهة الأوامر: %s" % result.get("api"))
        return

    registered = result.get("registered") or []
    skipped = result.get("skipped") or []
    failed = result.get("failed") or []

    def clicks_label(clicks):
        try:
            clicks = int(clicks)
        except Exception:
            return "ضغطة واحدة"
        if clicks <= 1:
            return "ضغطة واحدة"
        if clicks == 2:
            return "ضغطتين"
        return "%d ضغطات" % clicks

    for entry in registered:
        ok("اتسجل: %s (%s، %s، رقم الزر %s)"
           % (entry.get("label"), entry.get("keysym"),
              clicks_label(entry.get("clicks")), entry.get("keycode")))
    for entry in skipped:
        ok("اتساب زي المتوقع: %s مشغول عند أوركا (%s)"
           % (entry.get("label"), entry.get("taken_by")))
    for entry in failed:
        bad("فشل تسجيل %s: %s" % (entry.get("label"), entry.get("reason")),
            "ابعتلي السطر ده")

    if not registered:
        bad("ولا مفتاح من مفاتيح الإضافة اتسجل", "ابعتلي الفحص ده كله")

    # تأكيد مستقل: الأوامر موجودة في مدير أوامر أوركا بالمفاتيح الصح
    try:
        from orca import command_manager

        manager = command_manager.get_manager()
        for entry in registered:
            command = manager.get_keyboard_command(entry["name"])
            if command is None:
                bad("الأمر %s مش موجود في مدير الأوامر بعد التسجيل" % entry["name"])
                continue
            binding = command.get_keybinding()
            if binding is None:
                bad("الأمر %s اتسجل من غير مفتاح" % entry["name"])
                continue
            ok("الأمر %s متسجل على %s (%s)"
               % (entry["name"], binding.keysymstring,
                  clicks_label(binding.click_count)))
    except Exception:
        bad("تأكيد التسجيل من مدير الأوامر وقع:")
        print(traceback.format_exc())


def check_dispatch(addon):
    """بيجرب التوزيع: ضغطة مصطنعة لازم توصل لدالة الإضافة الصح.

    ده نفس اللي أوركا بيعمله في input_event.KeyboardEvent.process:
    command_manager.get_manager().get_command_for_event(event) وبعدها execute.
    """
    if addon is None:
        return
    try:
        from orca import command_manager
        from orca import keybindings

        manager = command_manager.get_manager()
    except Exception as error:
        note("مش قادر أفحص التوزيع: %s" % error)
        return

    orca_mask = keybindings.ORCA_MODIFIER_MASK
    orca_shift = keybindings.ORCA_SHIFT_MODIFIER_MASK

    trials = []
    for spec in addon.SHORTCUTS:
        binding = addon.build_binding(spec["keysym"], spec["modifiers"], spec["clicks"])
        mask = orca_shift if spec["modifiers"] == "orca_shift" else orca_mask
        trials.append((spec, binding, mask))

    hits = 0
    for spec, binding, mask in trials:
        event = _fake_event(binding.keyval, binding.keycode, mask, spec["clicks"])
        try:
            command = manager.get_command_for_event(event)
        except Exception as error:
            note("تجربة %s ماقدرتش تشتغل: %s" % (spec["label"], error))
            continue
        if command is None:
            note("ضغطة %s مالقيتش أمر. ممكن تكون مشغولة عند أوركا (زي Insert+Shift+R)."
                 % spec["label"])
            continue
        name = command.get_name()
        if name == spec["name"]:
            ok("ضغطة %s بتوصل لدالة الإضافة (%s)" % (spec["label"], name))
            hits += 1
        else:
            note("ضغطة %s بتوصل لأمر تاني: %s" % (spec["label"], name))

    # ضغطة واحدة وتاني ضغطة بسرعة على Insert+سهم فوق
    up_spec = addon.SHORTCUTS[0]
    up_binding = addon.build_binding(up_spec["keysym"], up_spec["modifiers"], 1)
    try:
        first = manager.get_command_for_event(
            _fake_event(up_binding.keyval, up_binding.keycode, orca_mask, 1))
        second = manager.get_command_for_event(
            _fake_event(up_binding.keyval, up_binding.keycode, orca_mask, 2))
        first_name = first.get_name() if first is not None else "مفيش"
        second_name = second.get_name() if second is not None else "مفيش"
        if first_name == "khaled_position" and second_name == "khaled_spell":
            ok("Insert+سهم فوق مرة = الترتيب، مرتين = التهجي")
        elif "khaled_position" in (first_name, second_name):
            note("سهم فوق: مرة = %s، مرتين = %s" % (first_name, second_name))
    except Exception as error:
        note("تجربة الضغطتين ماقدرتش تشتغل: %s" % error)

    if hits:
        ok("التوزيع شغال لـ %d من %d مفاتيح" % (hits, len(trials)))


def check_letter_keys(addon):
    """بيتأكد إن مفاتيح الحروف ليها أرقام أزرار حقيقية على التخطيط الحالي."""
    code, out = run(["setxkbmap", "-query"])
    if code == 0 and out.strip():
        for line in out.splitlines():
            if "layout" in line or "variant" in line:
                ok("تخطيط الكيبورد: %s" % line.strip())
    if addon is None:
        return
    try:
        from orca import keybindings
    except Exception:
        return
    lines = []
    fallback_used = False
    for letter in ("n", "r"):
        try:
            _keyval, raw = keybindings.get_keycodes(letter)
        except Exception:
            raw = 0
        final = addon.resolve_keycode(letter)
        if raw == 0 and final:
            fallback_used = True
        lines.append("%s=%d" % (letter, final))
    ok("أرقام أزرار الحروف: %s" % " ".join(lines))
    if fallback_used:
        note("تخطيط الكيبورد مفيهوش الحروف اللاتينية (عربي بس)، فالإضافة هتستخدم "
             "أرقام الأزرار المكانية. ده مظبوط ومتوقع، بس جرّب المفتاح بنفسك.")
    # مطابقة حقيقية: مفتاح لاتيني ومفتاح عربي على نفس الزر
    try:
        binding = addon.build_binding("n", "orca_shift", 1)
        latin = binding.matches(ord("n"), binding.keycode, keybindings.ORCA_SHIFT_MODIFIER_MASK)
        arabic = binding.matches(0x0628, binding.keycode, keybindings.ORCA_SHIFT_MODIFIER_MASK)
        if latin or arabic:
            ok("مطابقة Insert+Shift+N شغالة (لاتيني: %s، عربي: %s)"
               % ("أيوه" if latin else "لأ", "أيوه" if arabic else "لأ"))
        else:
            bad("مطابقة Insert+Shift+N مش شغالة لا باللاتيني ولا بالعربي",
                "ابعتلي الفحص ده كله")
    except Exception as error:
        note("مطابقة الحروف ماقدرتش تشتغل هنا: %s" % error)


RESTART_PATTERNS = (
    r"\borca\s+(--replace|--debug|--setup|--speak)\b",
    r"\bpkill\s+(-[a-z]+\s+)?orca\b",
    r"\bkillall\s+orca\b",
    r"\bsystemctl\s+--user\s+(restart|start|stop)\s+orca\b",
    r"\bgsettings\s+set\s+org\.gnome\.desktop\.a11y\.applications",
)

# أوامر بنستخدمها إحنا للقراءة بس، ومابتشغلش أوركا
READ_ONLY_ORCA = re.compile(r"\borca\s+(--version|-v)\b")
SAFE_CALLS = ("pgrep", "pkill", "ps", "grep", "which", "command", "type")


def _strip_shell_noise(text):
    """بيشيل التعليقات والنصوص بين علامات الاقتباس من سكربت شيل.

    عشان الرسايل اللي بتقول للمستخدم "اعمل orca --replace" ماتتحسبش أمر بينفذ.
    """
    out = []
    index = 0
    length = len(text)
    quote = None
    while index < length:
        char = text[index]
        if quote:
            if char == "\\" and quote == '"':
                index += 2
                continue
            if char == quote:
                quote = None
            index += 1
            continue
        if char in "'\"":
            quote = char
            index += 1
            continue
        if char == "#" and (index == 0 or text[index - 1] in " \t\n"):
            while index < length and text[index] != "\n":
                index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _python_risks(path, text):
    """بيلاقي أي نداء بايثون بيشغل أوركا، عن طريق شجرة الكود مش بالبحث في النص."""
    import ast

    risks = []
    try:
        tree = ast.parse(text)
    except Exception:
        return risks
    dangerous = {
        "system", "popen", "Popen", "run", "call", "check_call", "check_output",
        "spawnl", "spawnv", "spawnlp", "execv", "execvp", "execl", "execlp",
    }

    def constants(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            for item in node.elts:
                yield from constants(item)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = ""
        if isinstance(node.func, ast.Attribute):
            name = node.func.attr
        elif isinstance(node.func, ast.Name):
            name = node.func.id
        if name not in dangerous:
            continue
        words = []
        for argument in node.args:
            words.extend(constants(argument))
        if not words:
            continue
        program = os.path.basename(words[0].split()[0]) if words[0].strip() else ""
        if program != "orca":
            continue
        rest = " ".join(words[1:])
        if "--version" in rest or "-v" in rest.split():
            continue
        risks.append("%s: %s" % (os.path.basename(path), " ".join(words)[:90]))
    return risks


def scan_restart_risks(paths):
    """بيرجع لستة أوامر خطيرة بتشغل أوركا أو تقفله أو تعيد تشغيله."""
    risks = []
    for path in paths:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except Exception:
            continue
        if path.endswith(".py"):
            risks.extend(_python_risks(path, text))
            continue
        stripped = _strip_shell_noise(text)
        for pattern in RESTART_PATTERNS:
            for match in re.finditer(pattern, stripped):
                line_start = stripped.rfind("\n", 0, match.start()) + 1
                line_end = stripped.find("\n", match.end())
                line = stripped[line_start:line_end if line_end != -1 else len(stripped)]
                risks.append("%s: %s" % (os.path.basename(path), line.strip()[:90]))
    return risks


def check_no_restart():
    """بيتأكد إن الإضافة مابتدورش أوركا ولا بتقفله، عشان مايحصلش حلقة إعادة تشغيل."""
    files = [ADDON, os.path.join(ORCADIR, "install.sh")]
    files.extend(os.path.join(ORCADIR, name) for name in HELPERS)
    files.append(os.path.join(ORCADIR, "khaled_doctor.py"))
    files.extend([os.path.join(ORCADIR, "recorder.py"), COPY_LAST])
    found = scan_restart_risks(files)
    if found:
        bad("لقيت أوامر ممكن تعيد تشغيل أوركا أو تقفله: %s" % "؛ ".join(found[:3]),
            "شيلها، الإضافة مالهاش دعوة تشغل أوركا")
    else:
        ok("الإضافة و install.sh مابيشغلوش أوركا ومابيقفلوهوش خالص")
    if os.path.isfile(ADDON):
        try:
            with open(ADDON, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            starts = re.findall(r"(Popen|run|check_output)\(\s*\[?[^\n]*orca", text)
        except Exception:
            starts = []
        if starts:
            bad("فيه نداءات تشغيل جوه الإضافة نفسها: %s" % ", ".join(starts[:3]))


def check_state_file():
    """بيقرا آخر نتيجة تسجيل حقيقية من جوه أوركا."""
    if not os.path.isfile(ADDON_STATE):
        note("مفيش ملف حالة لسه (%s). ده معناه إن الإضافة ماشتغلتش جوه أوركا "
             "من بعد التثبيت." % ADDON_STATE)
        return
    try:
        with open(ADDON_STATE, encoding="utf-8") as handle:
            state = json.load(handle)
    except Exception as error:
        note("مش قادر أقرا ملف الحالة: %s" % error)
        return
    ok("آخر تسجيل جوه أوركا: %s، نسخة أوركا %s"
       % (state.get("time", "؟"), state.get("orca_version") or "؟"))
    for entry in state.get("registered") or []:
        ok("  شغال: %s" % entry.get("label"))
    for entry in state.get("skipped") or []:
        ok("  مشغول عند أوركا ومش هناخده: %s (%s)"
           % (entry.get("label"), entry.get("taken_by")))
    for entry in state.get("failed") or []:
        bad("  فشل: %s (%s)" % (entry.get("label"), entry.get("reason")))
    for line in state.get("duplicates") or []:
        note("  تعارض بعد التشغيل: %s" % line)


def check_takeover(addon):
    """بيقول بالظبط: مين كان واخد Insert+Shift+R، وإزاي ترجّعه."""
    records = []
    try:
        if addon is not None:
            records = addon.load_takeovers()
    except Exception:
        records = []
    if not records:
        if os.path.isfile(TAKEOVER_FILE):
            note("فيه ملف %s بس مش قادر أقراه." % TAKEOVER_FILE)
        else:
            note("الإضافة مش واخدة مفتاح أي أمر من أوامر أوركا. "
                 "لو %s شغال عندك، يبقى أوركا مش مسجل أمر على المفتاح ده." % TAKEN_KEY)
        return

    for record in records:
        command = record.get("command") or ""
        label = record.get("label") or ""
        previous = record.get("previous")
        ok("%s للنسخ: الإضافة شالت مفتاح أمر أوركا اللي كان واخده (%s) وقت التركيب"
           % (label, command))
        print("      الملف الشخصي: %s، وقت التغيير: %s"
              % (record.get("profile") or "default", record.get("time") or "؟"))
        if previous is None:
            print("      الأمر ده مكنش ليه اختصار مخصص عندك قبل كده.")
        else:
            print("      كان عندك اختصار مخصص للأمر ده، ومحفوظ زي ما هو: %s" % (previous,))
        print("      عشان ترجّعه زي ما كان بالظبط: bash install.sh remove")
        print("      أو من غير شيل: python3 %s --restore-keybinding" % ADDON)

        if addon is None or command != TAKEN_COMMAND:
            continue
        try:
            from orca import command_manager

            other = command_manager.get_manager().get_keyboard_command(command)
        except Exception:
            other = None
        if other is None:
            note("مش قادر أشوف الأمر %s من بره أوركا، فمش هقدر أتأكد إنه مالوش مفتاح."
                 % command)
            continue
        binding = other.get_keybinding()
        if binding is None:
            ok("أمر أوركا ده مالوش مفتاح دلوقتي، فـ %s فاضي ليك" % TAKEN_KEY)
        else:
            bad("أمر أوركا %s رجع خد %s تاني (%s)"
                % (command, TAKEN_KEY, binding.keysymstring),
                "شغّل: python3 %s --restore-keybinding وبعدها bash install.sh"
                % ADDON)


def check_files():
    for path in [ADDON] + [os.path.join(ORCADIR, name) for name in HELPERS]:
        if os.path.isfile(path):
            ok("موجود: %s (%d بايت)" % (os.path.basename(path), os.path.getsize(path)))
        else:
            bad("ناقص: %s" % path, "شغّل: bash install.sh")
    if os.path.isfile(RECORDER):
        ok("موجود: recorder.py")
    else:
        bad("ناقص: recorder.py (جزء آخر كلام منطوق)", "شغّل: bash install.sh")
    if os.path.isfile(COPY_LAST) and os.access(COPY_LAST, os.X_OK):
        ok("موجود: orca-copy-last")
    else:
        bad("ناقص أو مش قابل للتشغيل: orca-copy-last", "شغّل: bash install.sh")
    installer = os.path.join(ORCADIR, "install.sh")
    if os.path.isfile(installer):
        ok("موجود: install.sh")
    else:
        note("install.sh مش متثبت جانب الإضافة، وده مش مشكلة، شغّله من مجلد الزيب.")


def check_running():
    code, out = run(["pgrep", "-a", "orca"])
    running = [line for line in out.splitlines() if "orca" in line and "pgrep" not in line]
    if not running:
        bad("أوركا مش شغال دلوقتي",
            "شغّل أوركا الأول: orca --replace، وبعدها جرّب المفاتيح")
        return
    ok("أوركا شغال")
    try:
        pid = int(running[0].split()[0])
        started = os.path.getmtime("/proc/%d" % pid)
        custom = os.path.getmtime(CUST)
        if started < custom - 5:
            bad("أوركا اتشغل قبل ما ملف التخصيص يتعدل، فمش هيحمّل التعديل",
                "اقفل أوركا وافتحه تاني: orca --replace")
        else:
            ok("أوركا اتشغل بعد آخر تعديل في ملف التخصيص")
    except Exception:
        pass
    code, out = run(["pgrep", "-af", "khaled_notif_watch"])
    if "khaled_notif_watch" in out:
        ok("مسجل الإشعارات شغال، وده معناه إن الإضافة اتحملت جوه أوركا")
    else:
        note("مسجل الإشعارات مش شغال. لو التسجيل مش مقفول بإيدك، "
             "فده معناه إن الإضافة ما اتحملتش جوه أوركا")


SOUND_PACKAGES = "sudo apt install -y pulseaudio-utils alsa-utils"


def check_sound():
    """بيدور على أداة صوت ويشغل نغمة حقيقية."""
    player = None
    for name in ("paplay", "aplay", "play", "canberra-gtk-play", "ffplay"):
        if shutil.which(name):
            player = name
            break
    if player is None:
        bad("مفيش أداة صوت على الجهاز، فالنغمات مش هتشتغل خالص",
            "سطب: %s" % SOUND_PACKAGES)
        return
    ok("أداة الصوت: %s" % player)
    code, out = run([sys.executable, ADDON, "--tone-test"])
    text = out.strip()
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("أداة الصوت"):
            continue
        print("  " + line)
    if code == 0:
        ok("النغمة اشتغلت فعلاً من مسار الإضافة نفسه")
    else:
        bad("النغمة ماشتغلتش من مسار الإضافة", "ابعتلي السطور اللي فوق دي")


def check_speech():
    """بيختبر النطق من بره أوركا. ده اختبار للأداة، مش لأوركا نفسه."""
    tool = None
    for name in ("spd-say", "espeak-ng", "espeak"):
        if shutil.which(name):
            tool = name
            break
    if tool is None:
        note("مفيش أداة نطق من بره أوركا (spd-say)، فمش قادر أختبر النطق لوحدي. "
             "لو أوركا بينطق عادي يبقى مفيش مشكلة. للتثبيت: sudo apt install -y speech-dispatcher")
        return
    command = [tool, "-w", "اختبار النطق من الفحص"] if tool == "spd-say" else [tool, "اختبار النطق من الفحص"]
    code, out = run(command)
    if code == 0:
        ok("النطق اشتغل عبر %s: لازم تكون سمعت جملة اختبار النطق من الفحص" % tool)
        note("ده اختبار لأداة النطق نفسها. نطق أوركا بيتجرب بمفتاح Insert+Shift+N.")
    else:
        bad("أداة النطق %s موجودة بس فشلت: %s" % (tool, out.strip()[:200]),
            "لو أوركا بينطق عادي، يبقى المشكلة في الاختبار بس. ابعتلي السطر ده")


def check_clipboard():
    for tool in ("wl-copy", "xclip", "xsel"):
        code, _ = run(["which", tool])
        if code == 0:
            ok("أداة كليبورد موجودة: %s" % tool)
            return
    note("مفيش أداة كليبورد (wl-copy أو xclip أو xsel). النسخ للكليبورد مش هيشتغل، "
         "لكن الحفظ في ملف شغال. للتثبيت: sudo apt install -y wl-clipboard")


def check_window_backend():
    """بيجرب قايمة النوافذ نفسها ويقول المصدر اللي اشتغل."""
    helper = os.path.join(ORCADIR, "khaled_windows.py")
    if not os.path.isfile(helper):
        return
    code, out = run([sys.executable, helper, "--dump"])
    lines = [line for line in out.splitlines() if line.strip()]
    backend = ""
    rows = 0
    for line in lines:
        if line.startswith("backend:"):
            backend = line.split(":", 1)[1].strip()
        elif line[:1].isdigit():
            rows += 1
    if backend in ("wnck", "x11", "wmctrl"):
        ok("قايمة النوافذ شغالة بالمصدر: %s (%d نافذة دلوقتي)" % (backend, rows))
    elif backend == "atspi":
        note("قايمة النوافذ بتشتغل بمصدر AT-SPI: القراءة تمام، بس النقل أضعف. "
             "لو النقل بيلخبط ابعتلي السطر ده.")
    elif "Traceback" in out:
        last = [line for line in lines if line][-1] if lines else ""
        note("قايمة النوافذ وقعت بخطأ: %s" % last[:150])
    else:
        note("قايمة النوافذ مالقتش مصدر: %s" % (out.strip()[:150] or "مفيش خرج"))
    if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
        note("إنت على Wayland: البرامج اللي شغالة Wayland مش بتظهر في قايمة "
             "النوافذ زي X11. لو القايمة ناقصة، ده السبب.")


def main():
    print("فحص إضافة خالد لأوركا %s" % TARGET_ORCA)
    print("المستخدم: %s" % os.path.expanduser("~"))
    print("مجلد بيانات أوركا: %s" % ORCADIR)
    print("بايثون: %s" % sys.version.split()[0])
    print("")
    check_orca()
    addon = None
    if check_custom_file():
        if check_orca_modules():
            addon = check_load()
            check_registration(addon)
            check_dispatch(addon)
            check_letter_keys(addon)
    check_files()
    check_state_file()
    check_takeover(addon)
    check_no_restart()
    check_running()
    check_clipboard()
    check_sound()
    check_speech()
    check_window_backend()
    print("")
    if problems:
        print("النتيجة: فيه %d مشكلة. أهمها: %s" % (len(problems), problems[0]))
        return 1
    print("النتيجة: كل الفحوصات عدت. لو المفاتيح لسه مش شغالة، ابعتلي الملف ده كله.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
