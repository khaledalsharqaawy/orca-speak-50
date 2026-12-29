# OrcaSpeak50 — Khaled's add-on for Orca 50.2

[النسخة العربية](README.md)

**By Khaled Alsharqaawy.**

Version **14.3** — tested on **Ubuntu 26.04** (GNOME, Wayland) with **Orca 50.2**.

One package that installs **two add-ons** inside Orca with a single command:

1. **Khaled's add-on:** the element's name and position, spelling letter by letter, reading the clipboard, the pins list, the windows list, notification logging, and the progress-bar beep.
2. **The last spoken words add-on:** a memory of the last 100 sentences Orca spoke, with copying, navigation, a list and a text window.

## Why an add-on inside Orca and not a separate program?

That is **deliberate**. The add-on installs inside Orca itself, through Orca's official customisation file (`~/.local/share/orca/orca-customizations.py`), because it:

- speaks **with Orca's own voice**, its settings, its rate and its voice, not with a second voice beside it.
- runs on **Orca's main thread**, so no other screen reader competes with it for the keyboard or for speech.
- shows its shortcuts in **Orca's preferences** under the name "Khaled's add-on", changeable there like any Orca command.

So you will not find another program on the machine that talks; everything is inside Orca. The add-on **patches nothing in Orca** and replaces none of its functions; the commands are registered through the official interface `command_manager.add_command` with `keybindings.KeyBinding`, the same way Orca registers its own commands.

## Installation — one command

Open the terminal (**Ctrl+Alt+T**) and paste this whole command once:

```bash
cd ~/Downloads && curl -LO https://github.com/khaledalsharqaawy/orca-speak-50/releases/download/v14.3/orca-speak-50-v14.3.zip && unzip -o orca-speak-50-v14.3.zip && bash orca-speaking/install.sh
```

When it finishes, **you must restart Orca** (the script does not do it itself, and it neither closes nor starts Orca):

```bash
orca --replace
```

And after Orca comes up, run the check once:

```bash
bash ~/.local/share/orca/install.sh doctor
```

If `unzip` is missing: `sudo apt install -y unzip`, then run the install command again.

And if you want to reinstall later, run the script from the `orca-speaking` folder you unpacked. The copy in `~/.local/share/orca/install.sh` is for checking, status and removal (`doctor`, `status` and `remove`); installing from it will not work because it needs the files beside it.

The script **needs no `sudo`**, runs more than once without problems, and if an old version is installed it replaces it by itself and takes a backup of the customisation file before touching it.

## What exactly it adds

| Feature | In brief |
| --- | --- |
| Element position | Says the name of the element you are on and its position out of the total (for example: "Send button, 3 of 20") |
| Spelling letter by letter | Spells the element's name letter by letter in a slower voice |
| Reading the clipboard | Speaks what is in the clipboard in Orca's voice, and says so if it is a file or an image |
| Pins | You pin texts you use often (limit 30), open the pins list and copy from it |
| Windows list | A taskbar alternative: the open windows only, without the panel and the desktop |
| Notification logging | Every Linux notification is collected in a daily file in `~/Downloads/notifications` |
| Last notification | Speaks the last logged notification with one key |
| Last spoken words | A memory of the last 100 sentences, with copying the last sentence, moving sentence by sentence, a list, and a text window |
| Progress-bar beep | A beep like NVDA's when a program shows a real progress bar |
| Confirmation tones | A confirmation tone when it copies, and an error tone when there is nothing |

## All the shortcuts

Two kinds: keys **with Orca's modifier** (`Insert`), and keys **system-wide** from any program.

### 1) Orca keys (`Insert` + ...)

| Key | What it does |
| --- | --- |
| `Insert` + up arrow (once) | Speaks the current element's name and its position out of the total |
| `Insert` + up arrow (twice quickly) | Spells the element's name letter by letter; the two presses must be within half a second |
| `Insert` + `C` | Reads the clipboard and speaks it in Orca's voice |
| `Insert` + `Ctrl` + `D` | Pins what is in the clipboard at once, without the list |
| `Insert` + `Ctrl` + `V` | Opens the pins list only |
| `Insert` + down arrow | In the list: the newest item (always a fallback) |
| `Insert` + `Ctrl` + up arrow | In the list: the oldest item (always a fallback) |
| `Insert` + `Ctrl` + `Return` | Copies the item you are on and says "Copied" |
| `Insert` + `Shift` + `P` | Unpins the item you are on |
| `Insert` + `Escape` | Closes the pins list |
| `Insert` + `F10` | The open windows list |
| `Insert` + `F9` | Copies the last spoken words; works inside menus and dialogs |
| `Insert` + `Shift` + `N` | Turns notification logging on and off |
| `Insert` + `Shift` + `R` | Reads the last logged notification |

### 2) System-wide keys (from any program)

| Key | What it does |
| --- | --- |
| `F12` | Copies the last sentence Orca spoke, and saves it to a file in `~/Downloads/orca-copy` |
| `Shift` + `F11` | Walks back through the speech, sentence by sentence (up to 100 sentences) |
| `Shift` + `F12` | Walks forward towards the newest |
| `Ctrl` + `Shift` + `F11` | Opens a list of the last sentences, newest first |
| `Alt` + `Ctrl` + `W` | Opens the last spoken words as a document in a text window |

### 3) Inside the pins list (`Insert`+`Ctrl`+`V`)

| Key | What it does |
| --- | --- |
| Down / right arrow | Newer |
| Up / left arrow | Older |
| `Enter` | Copies the item, says "Copied" and closes |
| `Insert` + `Escape` | Closes without copying |

### 4) Inside the windows list (`Insert`+`F10`)

| Key | What it does |
| --- | --- |
| Up / down arrow | Moves between the windows, and Orca speaks each window's title |
| `Enter` | Takes you to the window; it closes nothing |
| `Escape` | Closes the list |

### 5) Inside the sentences list (`Ctrl`+`Shift`+`F11`)

| Key | What it does |
| --- | --- |
| Up / down arrow | Moves, and Orca speaks each sentence |
| `Ctrl` + `C` | Copies the sentence and the list stays open |
| `Enter` | Copies and closes |
| `Ctrl` + `S` | Saves the whole list in `~/Downloads/orca-copy` |
| `Escape` | Closes without copying |
| `Tab` | Moves to the buttons (copy, save, close) |

### 6) Inside the text window (`Alt`+`Ctrl`+`W`)

| Key | What it does |
| --- | --- |
| Right / left arrow | Letter by letter |
| `Ctrl` + right / left | Word by word |
| Down / up arrow | Line by line, and Orca speaks the line |
| `Ctrl` + `Home` / `Ctrl` + `End` | The start of the document / its end |
| `Shift` + arrows | Select |
| `Ctrl` + `C` | Copies the selection, and if there is none it copies the line |
| `Enter` | Copies the line you are on |
| `Ctrl` + `S` | Saves all the text in `~/Downloads/orca-copy` |
| `Escape` | Closes the window |

The document is read-only: if you press a letter by mistake nothing in it changes.

## Every feature step by step

### Element position and spelling

1. Move the focus to any element in any program (a button, a link, a field, a menu item).
2. Press `Insert` + up arrow **once**: Orca speaks the element's name and its position, for example "Send button, 3 of 20".
3. If you want its name letter by letter: press `Insert` + up arrow **twice quickly** (both presses within half a second, because that is Orca's own double-press window). Each letter is spoken on its own in a slower voice.

### Reading the clipboard (`Insert` + `C`)

1. Copy anything (`Ctrl`+`C`) from any program.
2. Press `Insert` + `C`: Orca speaks what is in the clipboard in its own voice.
3. The speech depends on what is in the clipboard:
   - **Text**: it speaks it, and if it is longer than 500 characters it shortens it and says "the text is longer than that".
   - **File**: it says "File: the name".
   - **Image**: it says "Image: the name", and an image with no name says "Image".
   - **Empty or unreadable**: "I cannot find anything in the clipboard".
4. The read happens on a separate thread with a one-second timeout, so it **never stalls Orca** if the tool is slow.
5. Every read attempt is written to `~/.cache/khaled-orca/addon.log`.

### Pins — texts you come back to (`Insert` + `Ctrl` + `D`)

This is the alternative to a long clipboard: you pin texts you use often, and they stay even after you close Orca and open it again.

1. **Pin**: copy the text, then `Insert` + `Ctrl` + `D`. Orca says "Pinned".
   - Clipboard empty or holding an image: "The clipboard is empty".
   - Text already pinned: "Already pinned".
   - The limit is reached: "The pins reached 30, unpin one first".
2. **Open the list**: `Insert` + `Ctrl` + `V`. Orca speaks the count and the first item. No window and no focus change.
3. **Move**: the normal arrow keys (down/right = newer, up/left = older). And if the arrows are not available in a given program, use `Insert` + down arrow and `Insert` + `Ctrl` + up arrow.
4. **Copy**: `Enter` copies the item, says "Copied" and closes the list. And if `Enter` is not available: `Insert` + `Ctrl` + `Return`.
5. **Unpin**: `Insert` + `Shift` + `P` on the item you are on, and it says "Unpinned".
6. **Close**: `Insert` + `Escape`, or any other command of the add-on.
7. **Safety timer**: if there is no movement, the list closes by itself after 60 seconds **with no speech at all** and gives the arrows back to the program.
8. **The limit is 30** items, stored in `~/.cache/khaled-orca/clip-history.json`. There is no polling and no background process: the file is read once when it opens and written once when pinning or unpinning.

### Windows list (`Insert` + `F10`)

1. Press `Insert` + `F10`: Orca opens the list of open windows and speaks the first window's title.
2. Up/down arrow to move, `Enter` takes you to the window, and `Escape` closes.
3. The list shows **real windows only**: the panel, the desktop and the icons do not appear, and `Enter` moves you and closes nothing.

### Notification logging (`Insert` + `Shift` + `N`)

1. Press `Insert` + `Shift` + `N`: Orca plays a tone and says "Notification logging is on".
2. Every Linux notification is collected in one folder: `~/Downloads/notifications`, **one file per day** named by the date (`notifications-2026-12-04.txt`).
3. One line per notification, the newest **at the top**, and the line looks like: `2026-12-04 22:47:56 | Thunar | Copying file: the copy is done`.
4. Turn it off with the same key, or from the terminal: `bash ~/.local/share/orca/install.sh notif-off`, and on: `notif-on`.
5. Logging works as long as Orca is running, and it does not replace the GNOME notification service, so notifications still appear normally.

### Last notification (`Insert` + `Shift` + `R`)

It speaks the last logged notification without opening the file. Note that Orca 50.2 puts the command "Select the header row of columns" on the same key, and the add-on removes its key at install time (the command itself is not deleted) and restores it exactly at removal — details below.

### Last spoken words

1. **`F12`** — copies the last sentence Orca spoke, and saves it to a file in `~/Downloads/orca-copy` whose name holds the date and time. There is a confirmation tone if it copied, and an error tone if there is no recorded speech.
2. **`Shift` + `F11`** — the first press speaks the last sentence, the second the one before it, and so on back to 100 sentences. When you reach the oldest it says "the oldest sentence".
3. **`Shift` + `F12`** — moves forward towards the newest.
4. **`Ctrl` + `Shift` + `F11`** — a numbered list of the last sentences, newest first. (`Ctrl`+`C` copies and leaves the list open, `Enter` copies and closes, `Ctrl`+`S` saves the list to a file.)
5. **`Alt` + `Ctrl` + `W`** — a text window with the last spoken words as a document, read line by line with the arrows.
6. **`Insert` + `F9`** — the same copy but from **inside Orca**, so it works inside menus, dialogs and the application list (`Alt`+`F1`), which `F12` cannot do while a menu holds the keyboard. Every press plays a tone: confirmation if it copied, error if there is no recorded speech.

The memory is cleared when Orca closes and opens, but `F12` keeps working on the last saved sentence. The single letters Orca speaks while you type (echo) are not recorded, so the memory does not fill up with them.

### Progress-bar beep

A beep like NVDA's, working only with programs that show a real progress bar to the system (such as Firefox and GTK programs). The add-on turns it on from Orca's new settings (gsettings) **at run time only**, so it is not stored in your settings and changes nothing on your machine.

## The files it installs

```
~/.local/share/orca/khaled_orca_addon.py      Khaled's add-on
~/.local/share/orca/khaled_windows.py         the windows list
~/.local/share/orca/khaled_notif_watch.py     notification logging
~/.local/share/orca/khaled_doctor.py          the check
~/.local/share/orca/install.sh                the same install script
~/.local/share/orca/orca-customizations.py    two loading blocks are added to it
~/.local/share/orca/khaled_addon_state.json   the result of the last key registration inside Orca
~/.local/share/orca-last-spoken/recorder.py   the speech recorder
~/.local/bin/orca-copy-last                   the program behind the five shortcuts
```

And the working folders: `~/Downloads/orca-copy` (the copy files), `~/Downloads/notifications` (the notifications), `~/.cache/khaled-orca` (the add-on log and the pins).

## Status and checking

```bash
bash ~/.local/share/orca/install.sh status
```

It tells you: whether the files are present, whether the blocks are registered, and the result of the last key registration inside Orca (whether each key works, and who holds it).

```bash
bash ~/.local/share/orca/install.sh doctor
```

The full check: the Orca version, the customisation file, the modules, the `KeyBinding` signature, that `add_command` exists, that the keys really register, that a press reaches the right function, the keypad numbers on your layout, the sound, the clipboard, and the windows list. It also confirms that no command in the add-on starts or stops Orca.

And if `Insert`+`F9` does not work: `bash ~/.local/share/orca/install.sh debug`.

## Going back / removal

```bash
bash ~/.local/share/orca/install.sh remove
```

It removes both add-ons together, stops notification logging, removes the five system shortcuts, and gives the `Insert`+`Shift`+`R` key back to Orca's command exactly as it was. **The notification files and the old copies are not deleted.**

And after removal, restart Orca: `orca --replace`.

## Important warnings

- **This is an add-on inside Orca, not a separate program.** It installs into Orca's customisation file. Do not try to run it on its own.
- **The add-on takes `Insert`+`Shift`+`R`** from Orca's command "Select the header row of columns" at install time. The command itself is not deleted, but it stays without a key until you remove the add-on. If it had a custom shortcut on your machine, the add-on saves it and restores it as it was at removal. And if you want the key back without removing the add-on: `python3 ~/.local/share/orca/khaled_orca_addon.py --restore-keybinding`.
- **The five system shortcuts take the keys from every program**: `F12` will not open the browser's developer tools, and `Alt`+`Ctrl`+`W` will not close a window in Firefox. If you want to change them: Settings, Keyboard, Keyboard Shortcuts, and you will find these names at the end of the list: `Copy last Orca speech`, `Orca previous sentence`, `Orca next sentence`, `Orca sentence list`, `Orca spoken text window`.
- **The script never starts or stops Orca** in any case, even on an error. You must run `orca --replace` yourself.
- **The windows list on Wayland**: the old sources (wnck, X11 and wmctrl) see X11 programs only, so if your programs are Wayland the list may be incomplete.
- It needs a clipboard tool (`wl-clipboard` on Wayland or `xclip`) for speaking and copying from the clipboard, and a sound tool (`pulseaudio-utils` or `alsa-utils`) for the tones. The script tells you if one is missing, and does not install it by itself.

## What was tested and what was not

**Tested:** the whole code was read against the real Orca 50.2 sources (tag 50.2) and every call to an Orca interface was confirmed to exist there by static analysis; every Python file was checked with `py_compile` and the script with `bash -n`; key registration was tested with an Orca 50.2 simulator; the conflict with Orca's commands was tested; installing, status, checking and removal were tested in a complete virtual home (a temporary HOME), including installing twice in a row with no duplication; the pins were tested with 160 automated checks; and it was confirmed that the script never starts or stops Orca.

**Not tested:** a real Orca with audible speech, real key presses on Wayland, registering GNOME shortcuts on a real GNOME machine, and the windows list with Wayland programs. The full details are in `orca-speaking/README.txt`.

## Licence and thanks

- **The add-on is by Khaled Alsharqaawy.**
- **The package itself holds no licence file (LICENSE)**, and the code is by Khaled Alsharqaawy with all rights reserved to its author.
- **Thanks to the original "last spoken words" add-on** (orca-speaking, version 6 and later), which was the basis for the speech memory, the copying, the lists and the text window in this package.
- **Orca itself** is a free project under LGPL-2.1, and this package includes none of its code; it only uses its official interfaces.

**Code by Khaled Alsharqaawy — all rights reserved to its author.**
