#!/usr/bin/env bash
# تركيب إضافة خالد لأوركا 50.2 - الإصدار 13
# بتركب حاجتين مع بعض بأمر واحد:
#   1. إضافة خالد: ترتيب العنصر، التهجي، قايمة النوافذ، تسجيل الإشعارات، بيب التقدم
#   2. إضافة آخر كلام منطوق: F12 و Shift+F11 و Shift+F12 و Ctrl+Shift+F11 و Alt+Ctrl+W
#
# الاستخدام:
#   bash install.sh            تركيب
#   bash install.sh remove     شيل
#   bash install.sh status     الحالة
#   bash install.sh notif-off  وقف تسجيل الإشعارات
#   bash install.sh notif-on   شغل تسجيل الإشعارات
#   bash install.sh doctor     فحص بيقول بالظبط إيه اللي مش شغال وليه
#   bash install.sh debug      تشخيص مشكلة Insert+F9: النسخة، الربط، السجل
#
# السكربت ده مابيشغلش أوركا ومابيقفلوش ومابيعملش له إعادة تشغيل في أي حالة.
# بيسيب الملفات والبلوكات جاهزة، وبس بيقول لك أمر إعادة التشغيل.

set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
ORCADIR="$DATA/orca"
STATE="$DATA/orca-last-spoken"
CUST="$ORCADIR/orca-customizations.py"
PID_FILE="$ORCADIR/khaled_notif.pid"
OFF_FILE="$ORCADIR/khaled_notif_off"
ADDON_STATE="$ORCADIR/khaled_addon_state.json"
TAKEOVER_FILE="$ORCADIR/khaled_addon_takeover.json"
KBEGIN="# >>> khaled-orca-addon >>>"
KEND="# <<< khaled-orca-addon <<<"
LBEGIN="# BEGIN orca-last-spoken"
LEND="# END orca-last-spoken"
ACTION="${1:-install}"

say() { printf '%s\n' "$1"; }

strip_block() {
    # يشيل بلوك بين علامتين من ملف التخصيص
    [ -f "$CUST" ] || return 0
    awk -v b="$1" -v e="$2" '
        $0 == b {skip = 1; next}
        $0 == e {skip = 0; next}
        skip != 1 {print}
    ' "$CUST" > "$CUST.tmp" && mv "$CUST.tmp" "$CUST"
}

backup_custom() {
    [ -f "$CUST" ] || return 0
    # كل تركيب بيعمل نسخة، ولو اتعملوا في نفس الثانية بنزود رقم عشان مايتغطاش
    STAMP="$(date +%Y%m%d-%H%M%S)"
    BACKUP="$CUST.bak.$STAMP"
    N=2
    while [ -e "$BACKUP" ]; do
        BACKUP="$CUST.bak.$STAMP-$N"
        N=$((N + 1))
    done
    cp "$CUST" "$BACKUP" && say "نسخة احتياطية من ملف التخصيص القديم: $BACKUP"
}

ensure_custom_file() {
    mkdir -p "$ORCADIR" || return 1
    if [ ! -f "$CUST" ]; then
        : > "$CUST" && say "ملف التخصيص كان مش موجود، واتعمل: $CUST"
    fi
}

stop_watcher() {
    if [ -f "$PID_FILE" ]; then
        PID=$(cat "$PID_FILE" 2>/dev/null)
        [ -n "${PID:-}" ] && kill "$PID" 2>/dev/null
        rm -f "$PID_FILE"
    fi
}

mate_set() {  # id name command key
    local S="org.mate.control-center.keybinding:/org/mate/desktop/keybindings/$1/"
    gsettings set "$S" name "$2" && gsettings set "$S" action "$3" && gsettings set "$S" binding "$4"
}

gnome_add_to_list() {  # path
    local P="$1" CUR NEW
    CUR="$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings 2>/dev/null)"
    case "$CUR" in
        *"$P"*) return 0 ;;
    esac
    case "$CUR" in
        "@as []"|"[]"|"") NEW="['$P']" ;;
        *) NEW="${CUR%]}, '$P']" ;;
    esac
    gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$NEW"
}

gnome_set() {  # id name command key
    local P="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/$1/"
    local S="org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$P"
    gsettings set "$S" name "$2" || return 1
    gsettings set "$S" command "$3" || return 1
    gsettings set "$S" binding "$4" || return 1
    gnome_add_to_list "$P"
}

gnome_conflicts() {
    # ينبه لو مفتاح من الخمسة محجوز لاختصار تاني على GNOME
    command -v gsettings >/dev/null 2>&1 || return 0
    local LIST ID B
    LIST="$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings 2>/dev/null)"
    for ID in $(printf '%s' "$LIST" | tr -d "[]'," ); do
        case "$ID" in
            *orca-last-spoken*) continue ;;
            "") continue ;;
        esac
        B="$(gsettings get "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$ID" binding 2>/dev/null)"
        case "$B" in
            "'F12'"|"'<Shift>F11'"|"'<Shift>F12'"|"'<Control><Shift>F11'"|"'<Control><Alt>w'"|"'<Alt><Control>w'")
                say "تنبيه: فيه اختصار تاني على $B في $ID. لازم تشيله أو تغيّره من Keyboard Shortcuts." ;;
        esac
    done
}

mate_conflicts() {
    command -v dconf >/dev/null 2>&1 || return 0
    dconf dump /org/mate/desktop/keybindings/ 2>/dev/null | awk '
      /^\[/ {sec=$0}
      /^binding=/ && sec !~ /orca-last-spoken/ && ($0 ~ /binding=.F12.$/ || $0 ~ /binding=.<(Control|Primary)><Shift>F11.$/ || $0 ~ /binding=.<Shift><(Control|Primary)>F11.$/ || $0 ~ /binding=.<(Control|Primary)><(Alt|Mod1)>[wW].$/ || $0 ~ /binding=.<(Alt|Mod1)><(Control|Primary)>[wW].$/ || $0 ~ /binding=.<Shift>F1[12].$/ || $0 ~ /binding=.<Shift><Mod[0-9]*>F1[12].$/) {print "تنبيه: فيه اختصار تاني على " $0 " في " sec ". لازم تشيله أو تغيّره من Keyboard Shortcuts."}'
}

set_shortcuts() {
    CMD="$BIN/orca-copy-last"
    DESK="${XDG_CURRENT_DESKTOP:-}"
    DONE=0

    if echo "$DESK" | grep -qi mate && command -v gsettings >/dev/null 2>&1; then
        mate_conflicts
        mate_set orca-last-spoken "Copy last Orca speech" "$CMD" "F12" \
          && mate_set orca-last-spoken-prev "Orca previous sentence" "$CMD --prev" "<Shift>F11" \
          && mate_set orca-last-spoken-next "Orca next sentence" "$CMD --next" "<Shift>F12" \
          && mate_set orca-last-spoken-list "Orca sentence list" "$CMD --list" "<Control><Shift>F11" \
          && mate_set orca-last-spoken-doc "Orca spoken text window" "$CMD --doc" "<Control><Alt>w" && DONE=1
        if [ "$DONE" = 1 ]; then
            # تأكيد بالقراءة: بنقرا القيم اللي اتخزنت فعلًا، مش بس إن الأمر رجع بنجاح
            MISS=""
            for PAIR in "orca-last-spoken:F12" "orca-last-spoken-prev:<Shift>F11" \
                        "orca-last-spoken-next:<Shift>F12" "orca-last-spoken-list:<Control><Shift>F11" \
                        "orca-last-spoken-doc:<Control><Alt>w"; do
                KID="${PAIR%%:*}"
                WANT="${PAIR#*:}"
                GOT=$(gsettings get "org.mate.control-center.keybinding:/org/mate/desktop/keybindings/$KID/" binding 2>/dev/null)
                case "$GOT" in
                    *"$WANT"*) say "اتأكد: $KID على $WANT" ;;
                    *) MISS="$MISS $KID" ;;
                esac
            done
            if [ -n "$MISS" ]; then
                DONE=0
                say "الاختصارات دي ماتأكدتش:$MISS"
            fi
        fi
    elif echo "$DESK" | grep -qiE "gnome|unity|ubuntu" && command -v gsettings >/dev/null 2>&1; then
        gnome_conflicts
        gnome_set orca-last-spoken "Copy last Orca speech" "$CMD" "F12" \
          && gnome_set orca-last-spoken-prev "Orca previous sentence" "$CMD --prev" "<Shift>F11" \
          && gnome_set orca-last-spoken-next "Orca next sentence" "$CMD --next" "<Shift>F12" \
          && gnome_set orca-last-spoken-list "Orca sentence list" "$CMD --list" "<Control><Shift>F11" \
          && gnome_set orca-last-spoken-doc "Orca spoken text window" "$CMD --doc" "<Control><Alt>w" && DONE=1
        if [ "$DONE" = 1 ]; then
            MISS=""
            for PAIR in "orca-last-spoken:F12" "orca-last-spoken-prev:<Shift>F11" \
                        "orca-last-spoken-next:<Shift>F12" "orca-last-spoken-list:<Control><Shift>F11" \
                        "orca-last-spoken-doc:<Control><Alt>w"; do
                KID="${PAIR%%:*}"
                WANT="${PAIR#*:}"
                P="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/$KID/"
                GOT=$(gsettings get "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:$P" binding 2>/dev/null)
                case "$GOT" in
                    *"$WANT"*) say "اتأكد: $KID على $WANT" ;;
                    *) MISS="$MISS $KID" ;;
                esac
            done
            if [ -n "$MISS" ]; then
                DONE=0
                say "الاختصارات دي ماتأكدتش:$MISS"
            fi
        fi
    fi

    if [ "$DONE" = 1 ]; then
        say "اختصارات النظام الخمسة اتسجلت."
    else
        say "اختصارات النظام محتاجة تتسجل بإيدك. من Settings ثم Keyboard ثم Keyboard Shortcuts، ضيف الخمسة دول:"
        say "  Copy last Orca speech      الأمر: $CMD          المفتاح: F12"
        say "  Orca previous sentence     الأمر: $CMD --prev   المفتاح: Shift+F11"
        say "  Orca next sentence         الأمر: $CMD --next   المفتاح: Shift+F12"
        say "  Orca sentence list         الأمر: $CMD --list   المفتاح: Ctrl+Shift+F11"
        say "  Orca spoken text window    الأمر: $CMD --doc    المفتاح: Alt+Ctrl+W"
    fi
}

print_addon_state() {
    # نتيجة آخر تسجيل مفاتيح جوه أوركا، من الملف اللي الإضافة بتكتبه
    [ -f "$ADDON_STATE" ] || return 0
    python3 - "$ADDON_STATE" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        state = json.load(handle)
except Exception:
    raise SystemExit(0)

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


print("آخر تسجيل مفاتيح جوه أوركا: %s" % state.get("time", "؟"))
for entry in state.get("registered") or []:
    print("  شغال: %s (%s، %s)" % (entry.get("label"), entry.get("keysym"),
                                   clicks_label(entry.get("clicks"))))
for entry in state.get("took_over") or []:
    print("  شال مفتاح أمر أوركا: %s (الأمر: %s)"
          % (entry.get("label"), entry.get("took_over")))
for entry in state.get("takeover_failed") or []:
    print("  تنبيه: ماقدرتش يشيل مفتاح أمر أوركا لـ %s" % entry.get("label"))
for entry in state.get("skipped") or []:
    print("  مشغول عند أوركا ومش هناخده: %s (%s)" % (entry.get("label"), entry.get("taken_by")))
for entry in state.get("failed") or []:
    print("  فشل: %s (%s)" % (entry.get("label"), entry.get("reason")))
for line in state.get("duplicates") or []:
    print("  تعارض بعد التشغيل: %s" % line)
PY
}

print_takeover_state() {
    # مين كان واخد Insert+Shift+R من أوامر أوركا، وإزاي ترجّعه
    [ -f "$TAKEOVER_FILE" ] || return 0
    python3 - "$TAKEOVER_FILE" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
except Exception:
    raise SystemExit(0)

records = data.get("records") if isinstance(data, dict) else data
for record in records or []:
    print("مفتاح أوامر أوركا: %s شايله الإضافة عن الأمر %s"
          % (record.get("label") or "؟", record.get("command") or "؟"))
    print("  عشان ترجّعه زي ما كان: bash install.sh remove")
    print("  أو من غير شيل: python3 ~/.local/share/orca/khaled_orca_addon.py --restore-keybinding")
PY
}

case "$ACTION" in
    install)
        for f in khaled_orca_addon.py khaled_windows.py khaled_notif_watch.py khaled_doctor.py; do
            if [ ! -f "$HERE/$f" ]; then
                say "ملف ناقص جانب السكربت: $f"
                exit 1
            fi
        done
        for f in recorder.py orca-copy-last orca-clip-read; do
            if [ ! -f "$HERE/$f" ]; then
                say "ملف ناقص جانب السكربت: $f"
                exit 1
            fi
        done

        mkdir -p "$ORCADIR" "$STATE" "$STATE/cmds" "$BIN" || { say "مش قادر أعمل المجلدات"; exit 1; }

        say "1/6 نسخ الملفات..."
        for f in khaled_orca_addon.py khaled_windows.py khaled_notif_watch.py khaled_doctor.py; do
            cp "$HERE/$f" "$ORCADIR/$f" || { say "مش قادر أنسخ $f"; exit 1; }
        done
        cp "$HERE/install.sh" "$ORCADIR/install.sh" 2>/dev/null
        install -m 755 "$HERE/orca-clip-read" "$ORCADIR/orca-clip-read" || { say "مش قادر أنسخ orca-clip-read"; exit 1; }
        chmod +x "$ORCADIR/khaled_windows.py" "$ORCADIR/khaled_notif_watch.py" "$ORCADIR/orca-clip-read" 2>/dev/null
        INSTALLED_VER=$(grep -m1 '^VERSION = ' "$ORCADIR/khaled_orca_addon.py" | cut -d'"' -f2)
        say "الإصدار اللي اتنسخ: ${INSTALLED_VER:-مش معروف}"
        install -m 644 "$HERE/recorder.py" "$STATE/recorder.py" || { say "مش قادر أنسخ recorder.py"; exit 1; }
        install -m 755 "$HERE/orca-copy-last" "$BIN/orca-copy-last" || { say "مش قادر أنسخ orca-copy-last"; exit 1; }

        say "2/6 فحص أداة الكليبورد وأداة الصوت..."
        if ! command -v wl-copy >/dev/null 2>&1 && ! command -v xclip >/dev/null 2>&1 \
           && ! command -v xsel >/dev/null 2>&1; then
            say "مفيش أداة كليبورد. النسخ للكليبورد مش هيشتغل لحد ما تسطب واحدة:"
            if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
                say "  sudo apt install -y wl-clipboard"
            else
                say "  sudo apt install -y xclip"
            fi
        else
            for clip in wl-copy xclip xsel; do
                command -v "$clip" >/dev/null 2>&1 && say "أداة الكليبورد: $clip"
            done
        fi

        PLAYER=""
        for snd in paplay aplay play canberra-gtk-play ffplay; do
            if command -v "$snd" >/dev/null 2>&1; then PLAYER="$snd"; break; fi
        done
        if [ -z "$PLAYER" ]; then
            say "مفيش أداة صوت على الجهاز، فالنغمات مش هتشتغل."
            say "سطب الأمر ده وبعدها شغل التثبيت تاني: sudo apt install -y pulseaudio-utils alsa-utils"
        else
            say "أداة الصوت: $PLAYER. بجرب نغمة دلوقتي."
            if python3 "$ORCADIR/khaled_orca_addon.py" --tone-test; then
                say "النغمة اشتغلت."
            else
                say "النغمة ماشتغلتش. جرب: sudo apt install -y pulseaudio-utils alsa-utils"
                say "وبعدين شغل الفحص: bash install.sh doctor"
            fi
        fi

        say "3/6 توصيل الإضافتين بأوركا..."
        backup_custom
        ensure_custom_file || { say "مش قادر أعمل مجلد أوركا أو ملف التخصيص"; exit 1; }
        strip_block "$KBEGIN" "$KEND"
        strip_block "$LBEGIN" "$LEND"

        {
            printf '%s\n' "$KBEGIN"
            printf '%s\n' '# إضافة خالد لأوركا 50.2. مفتوحة بالواجهة الرسمية command_manager.add_command.'
            printf '%s\n' 'import os, sys'
            printf '%s\n' '_khaled_dir = os.path.dirname(os.path.abspath(__file__))'
            printf '%s\n' 'if _khaled_dir not in sys.path:'
            printf '%s\n' '    sys.path.insert(0, _khaled_dir)'
            printf '%s\n' 'try:'
            printf '%s\n' '    import khaled_orca_addon'
            printf '%s\n' '    khaled_orca_addon.install()'
            printf '%s\n' 'except Exception as _khaled_err:'
            printf '%s\n' '    import traceback as _khaled_tb'
            printf '%s\n' '    _khaled_tb.print_exc()'
            printf '%s\n' '    print("khaled-orca-addon failed:", _khaled_err)'
            printf '%s\n' "$KEND"
        } >> "$CUST"

        {
            printf '%s\n' "$LBEGIN"
            printf '%s\n' 'try:'
            printf '%s\n' '    import importlib.util as _u, os as _os'
            printf '%s\n' '    _p = _os.path.join(_os.environ.get("XDG_DATA_HOME") or _os.path.expanduser("~/.local/share"), "orca-last-spoken", "recorder.py")'
            printf '%s\n' '    _s = _u.spec_from_file_location("orca_last_spoken_recorder", _p)'
            printf '%s\n' '    _m = _u.module_from_spec(_s)'
            printf '%s\n' '    _s.loader.exec_module(_m)'
            printf '%s\n' '    _m.install()'
            printf '%s\n' 'except Exception as _err:'
            printf '%s\n' '    print("orca-last-spoken failed:", _err)'
            printf '%s\n' "$LEND"
        } >> "$CUST"

        say "4/6 بنتأكد إن ملف التخصيص سليم..."
        if python3 -m py_compile "$CUST" 2>/dev/null; then
            say "ملف التخصيص سليم."
        else
            say "تنبيه: ملف التخصيص فيه خطأ صيغة. ده مش المفروض يحصل. شغّل: bash install.sh doctor"
        fi

        say "5/6 تسجيل اختصارات النظام..."
        set_shortcuts

        say "6/6 خلص."
        if pgrep -u "$(id -u)" -x orca >/dev/null 2>&1; then
            say "أوركا شغال دلوقتي، ومش هيحمّل التعديل ده غير لما تقفله وتفتحه."
        fi
        say "لازم تعيد تشغيل أوركا عشان الإضافتين يشتغلوا. السكربت مابيعملهاش لوحده."
        say "من الترمنال: orca --replace"
        say "وبعد ما أوركا يقوم، شغل الفحص ده مرة: bash install.sh doctor"
        ;;

    remove)
        stop_watcher
        rm -f "$OFF_FILE"
        if [ -f "$ORCADIR/khaled_orca_addon.py" ] && [ -f "$TAKEOVER_FILE" ]; then
            say "برجّع مفتاح أمر أوركا اللي الإضافة كانت شالته..."
            python3 "$ORCADIR/khaled_orca_addon.py" --restore-keybinding 2>&1 | sed 's/^/  /'
        fi
        strip_block "$KBEGIN" "$KEND"
        strip_block "$LBEGIN" "$LEND"
        rm -f "$ORCADIR/khaled_orca_addon.py" "$ORCADIR/khaled_windows.py" \
              "$ORCADIR/khaled_notif_watch.py" "$ORCADIR/khaled_doctor.py" \
              "$ORCADIR/orca-clip-read" \
              "$ORCADIR/install.sh" "$ADDON_STATE" "$TAKEOVER_FILE"
        rm -rf "$STATE"
        rm -f "$BIN/orca-copy-last"
        if command -v dconf >/dev/null 2>&1; then
            for n in orca-last-spoken orca-last-spoken-prev orca-last-spoken-next \
                     orca-last-spoken-list orca-last-spoken-doc; do
                dconf reset -f /org/mate/desktop/keybindings/$n/ 2>/dev/null
                dconf reset -f /org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/$n/ 2>/dev/null
            done
        fi
        if command -v gsettings >/dev/null 2>&1; then
            # نشيل المسارات من قايمة الاختصارات بتاعة GNOME
            CUR="$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings 2>/dev/null)"
            if [ -n "${CUR:-}" ]; then
                NEW="$CUR"
                for n in orca-last-spoken orca-last-spoken-prev orca-last-spoken-next \
                         orca-last-spoken-list orca-last-spoken-doc; do
                    NEW="$(printf '%s' "$NEW" | sed "s# *'[^']*/$n/' *,*##g; s#,* *'[^']*/$n/'##g")"
                done
                NEW="$(printf '%s' "$NEW" | sed 's/, *]/]/; s/\[ *,/[/; s/  */ /g')"
                [ "$NEW" != "$CUR" ] && gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "$NEW"
            fi
        fi
        say "تم شيل الإضافتين، وتسجيلات الإشعارات وقفت."
        say "ملفات الإشعارات القديمة في ~/Downloads/notifications مالمستهاش."
        say "من الترمنال: orca --replace"
        ;;

    notif-off)
        stop_watcher
        printf '%s' "off" > "$OFF_FILE"
        say "تسجيل الإشعارات وقف، وهيفضل واقف لحد ما تشغله."
        ;;

    notif-on)
        rm -f "$OFF_FILE"
        say "تسجيل الإشعارات هيرجع يشتغل مع أول تشغيل لأوركا، أو دوس Insert+Shift+N."
        ;;

    debug)
        LOGDIR="${XDG_CACHE_HOME:-$HOME/.cache}/khaled-orca"
        LOGFILE="$LOGDIR/addon.log"
        say "=============================================="
        say "تشخيص إضافة خالد (Insert+F9 وغيره)"
        say "=============================================="

        say ""
        say "1) النسخة المثبتة"
        if [ -f "$ORCADIR/khaled_orca_addon.py" ]; then
            VER=$(grep -m1 '^VERSION = ' "$ORCADIR/khaled_orca_addon.py" | cut -d'"' -f2)
            say "   الملف: $ORCADIR/khaled_orca_addon.py"
            say "   الإصدار: ${VER:-مش معروف}"
            say "   تاريخ آخر تعديل: $(date -r "$ORCADIR/khaled_orca_addon.py" '+%Y-%m-%d %H:%M')"
            if grep -q 'khaled_copy_last' "$ORCADIR/khaled_orca_addon.py"; then
                say "   فيه أمر Insert+F9 جوه الملف: أيوه"
            else
                say "   فيه أمر Insert+F9 جوه الملف: لأ. ده الملف القديم، شغل install تاني."
            fi
        else
            say "   الملف مش موجود خالص. الإضافة مش متثبتة."
        fi

        say ""
        say "2) ملف التخصيص"
        if [ -f "$CUST" ]; then
            say "   الملف: $CUST"
            if grep -q "khaled-orca-addon" "$CUST"; then
                say "   بلوك الإضافة: موجود"
                grep -n "khaled_orca_addon" "$CUST" | sed 's/^/     /'
            else
                say "   بلوك الإضافة: مش موجود. شغل install تاني."
            fi
            if grep -q "BEGIN orca-last-spoken" "$CUST"; then
                say "   بلوك آخر كلام منطوق: موجود"
            else
                say "   بلوك آخر كلام منطوق: مش موجود"
            fi
            if python3 -m py_compile "$CUST" 2>/dev/null; then
                say "   الملف سليم لغوياً: أيوه"
            else
                say "   الملف فيه خطأ صيغة: أيوه. ده يمنع أوركا من تحميل أي إضافة."
            fi
        else
            say "   مفيش ملف تخصيص أصلاً. شغل install."
        fi

        say ""
        say "3) أوركا"
        if pgrep -u "$(id -u)" -x orca >/dev/null 2>&1; then
            say "   أوركا شغال دلوقتي."
            ps -u "$(id -u)" -o lstart=,etime=,args= -C orca 2>/dev/null | sed 's/^/     /' | head -3
            ELAPSED=$(ps -u "$(id -u)" -o etimes= -C orca 2>/dev/null | head -1 | tr -d ' ')
            if [ -n "${ELAPSED:-}" ] && [ -f "$ORCADIR/khaled_orca_addon.py" ]; then
                FILE_AGE=$(( $(date +%s) - $(date -r "$ORCADIR/khaled_orca_addon.py" +%s) ))
                if [ "$ELAPSED" -gt "$FILE_AGE" ]; then
                    say "   أوركا اشتغل قبل آخر تثبيت للملف، يعني شغال على النسخة القديمة."
                    say "   لازم: orca --replace"
                else
                    say "   أوركا اشتغل بعد آخر تثبيت، فمفروض حامل النسخة الجديدة."
                fi
            fi
        else
            say "   أوركا مش شغال دلوقتي."
        fi

        say ""
        say "4) تسجيل المفاتيح جوه أوركا"
        if [ -f "$ADDON_STATE" ]; then
            print_addon_state | sed 's/^/   /'
        else
            say "   مفيش ملف حالة. الإضافة ماشتغلتش جوه أوركا من بعد التثبيت،"
            say "   أو أوركا شغال من قبل التثبيت. اعمل: orca --replace"
        fi

        say ""
        say "5) الصوت"
        if [ ! -f "$ORCADIR/khaled_orca_addon.py" ]; then
            say "   مفيش ملف إضافة، فمفيش اختبار نغمة."
        elif python3 "$ORCADIR/khaled_orca_addon.py" --tone-test; then
            say "   النغمة اشتغلت من بره أوركا."
        else
            say "   النغمة ماشتغلتش من بره أوركا."
        fi
        for snd in paplay aplay play canberra-gtk-play ffplay; do
            command -v "$snd" >/dev/null 2>&1 && say "   متاح: $snd"
        done

        say ""
        say "6) سجل الإضافة (آخر 20 سطر)"
        if [ -f "$LOGFILE" ]; then
            say "   الملف: $LOGFILE"
            tail -20 "$LOGFILE" | sed 's/^/     /'
            if tail -40 "$LOGFILE" | grep -q "Insert+F9 اتضغط"; then
                say "   معناها: المفتاح وصل للإضافة قبل كده."
            else
                say "   معناها: الإضافة عمرها ما شافت ضغطة Insert+F9."
                say "   لو خالد داس المفتاح بعد آخر تشغيل لأوركا، يبقى الربط مش واصل."
            fi
            if grep -q "اتسجل Insert+F9" "$LOGFILE"; then
                say "   آخر تسجيل للربط:"
                grep "اتسجل Insert+F9" "$LOGFILE" | tail -1 | sed 's/^/     /'
            fi
        else
            say "   مفيش سجل لسه: $LOGFILE"
            say "   ده معناه إن الإضافة ماشتغلتش جوه أوركا من بعد التثبيت."
        fi

        say ""
        say "7) سجل أوركا نفسه"
        ORCALOG=$(ls -t "$ORCADIR"/*.log 2>/dev/null | head -1)
        if [ -n "$ORCALOG" ]; then
            say "   الملف: $ORCALOG"
            tail -20 "$ORCALOG" | sed 's/^/     /'
        else
            say "   أوركا مابيسيبش ملف سجل عندك."
            say "   لو عايز سجل كامل، اقفل أوركا وشغله كده:"
            say "     orca --replace --debug > ~/orca-log.txt 2>&1"
            say "   وبعدين ابعت آخر 40 سطر من الملف ده."
        fi

        say ""
        say "8) مسجل الكلام (ذاكرة آخر الكلام)"
        if [ -f "$STATE/recorder.py" ]; then
            say "   ملف المسجل: موجود ($STATE/recorder.py)"
        else
            say "   ملف المسجل: ناقص. شغل install تاني."
        fi
        if [ -f "$STATE/last.txt" ]; then
            say "   ملف آخر نص: موجود، وحجمه $(wc -c < "$STATE/last.txt") بايت"
            say "   أول 60 حرف منه: $(head -c 60 "$STATE/last.txt")"
        else
            say "   ملف آخر نص: مش موجود، يعني مفيش كلام اتسجل لسه."
        fi
        if [ -f "$LOGFILE" ] && grep -q "المسجل:" "$LOGFILE"; then
            say "   آخر حالة للمسجل من السجل:"
            grep "المسجل:" "$LOGFILE" | tail -1 | sed 's/^/     /'
        fi

        say ""
        say "9) آخر ضغطة Insert+F9"
        if [ -f "$LOGFILE" ]; then
            LAST=$(grep "نتيجة:" "$LOGFILE" 2>/dev/null | tail -1)
            if [ -n "$LAST" ]; then
                say "   $LAST"
            else
                say "   مفيش نتيجة متسجلة. لو خالد داس المفتاح، يبقى الضغطة مش واصلة للدالة."
            fi
        else
            say "   مفيش سجل."
        fi

        say ""
        say "10) الخلاصة"
        say "   لو ملف الحالة مافيهوش \"شغال: Insert+F9\" بعد ما تدوس المفتاح:"
        say "     - اتأكد إن أوركا اتقفل واتفتح بعد التثبيت (orca --replace)."
        say "     - شغل install تاني من نفس مجلد الزيب الجديد."
        say "   ولو المفتاح متسجل ومافيش نغمة:"
        say "     - المشكلة في الصوت مش في الربط. جرب: sudo apt install -y pulseaudio-utils"
        ;;

    doctor)
        if [ -f "$ORCADIR/khaled_doctor.py" ]; then
            python3 "$ORCADIR/khaled_doctor.py"
        else
            python3 "$HERE/khaled_doctor.py"
        fi
        ;;

    status)
        if [ -f "$ORCADIR/khaled_orca_addon.py" ]; then
            VER=$(grep -m1 '^VERSION = ' "$ORCADIR/khaled_orca_addon.py" | cut -d'"' -f2)
            say "الإصدار المثبت: ${VER:-مش معروف}"
        else
            say "الإضافة مش متثبتة."
        fi
        for f in khaled_orca_addon.py khaled_windows.py khaled_notif_watch.py; do
            [ -f "$ORCADIR/$f" ] && say "موجود: $f" || say "ناقص: $f"
        done
        [ -f "$STATE/recorder.py" ] && say "موجود: recorder.py" || say "ناقص: recorder.py"
        [ -f "$BIN/orca-copy-last" ] && say "موجود: orca-copy-last" || say "ناقص: orca-copy-last"
        [ -x "$ORCADIR/orca-clip-read" ] && say "موجود: orca-clip-read" || say "ناقص: orca-clip-read"
        if [ -f "$CUST" ] && grep -q "khaled-orca-addon" "$CUST"; then
            say "تخصيص إضافة خالد: متسجل"
        else
            say "تخصيص إضافة خالد: مش متسجل"
        fi
        if [ -f "$CUST" ] && grep -q "BEGIN orca-last-spoken" "$CUST"; then
            say "تخصيص آخر كلام منطوق: متسجل"
        else
            say "تخصيص آخر كلام منطوق: مش متسجل"
        fi
        print_addon_state
        print_takeover_state
        [ -f "$OFF_FILE" ] && say "تسجيل الإشعارات: مقفول" || say "تسجيل الإشعارات: مفتوح"
        [ -d "$HOME/Downloads/notifications" ] \
            && say "مجلد الإشعارات: $HOME/Downloads/notifications" \
            || say "مجلد الإشعارات لسه اتعملش"
        [ -d "$HOME/Downloads/orca-copy" ] \
            && say "مجلد النسخ: $HOME/Downloads/orca-copy" \
            || say "مجلد النسخ لسه اتعملش"
        say "للفحص الكامل اللي بيقول السبب: bash install.sh doctor"
        ;;

    *)
        say "استخدم: bash install.sh [install|remove|status|doctor|debug|notif-on|notif-off]"
        exit 1
        ;;
esac

exit 0
