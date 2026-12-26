# nspire: the TI-Nspire CX II

**Claude never installs, upgrades or downgrades the OS of the real calculator**, by no route and for no test. `Calculator.os_send` in
`link.py` refuses while `CLAUDECODE` is set, right before the library call; keep the check there, and its test. Try OS work with `NSPIRE_FAKE=<folder>` only.

- `nspire` (feature `nspire`, `modules/nspire.nix`): `link.py` libnspire through ctypes (`Calculator`) and a folder with the same methods
  (`FakeCalculator`), `cli.py` the commands (`--json` for the window), `check.py` = `nspire test`, run it after a change. The window
  `config/apps/nspireapp.py` (`hub.nspire`) only runs the command, so a hang or crash of the C library cannot take it down. Data: `~/doc/nspire`.
- One command is one connection: `nspire_init` resets the USB port. A lock keeps two commands apart. `plugged()` reads sysfs, so looking costs nothing.
- libnspire prints to stdout (`Calculator` sends that to /dev/null) and can wait ten minutes for a silent calculator (`_call` gives up earlier, except for the OS).
- Versions are packed: 6, 30, 119 is OS 6.3.0.119 (`version()`), in OS files too ("TI-Nspire.tct2 ... 6.40.74"; the format is from Firebird's source, not seen in a real file).
- `/NspireLogs.zip` is made anew for every read and its listed size is wrong: the backup leaves it out. Dates in listings are nonsense (no clock).
- No udev rule: systemd's hwdb marks the calculator (`ID_PDA`), which gives it to the logged-in user.
- Uploads: a replaced file goes only after the new one arrived under `hub-upload.tns`. The window recognises the refusal by the words `already on the calculator`.
- Tried on the real CX II-T (OS 6.3.0.119, 2026-12-25): info, ls, get, put, replace, mv, cp, rm, mkdir, backup, shot, make --send. Never tried: `exit-test`, `os`.
- Ndless (needed to read out the boot files for Firebird) supports 6.2.0.333 and 6.4.0.74 on the CX II, not 6.3.
- Firebird 1.6 is patched in `modules/nspire.nix` (byte order of the CX II's hardware flags): without it the touchpad is dead and the debugger prints `FIXME: TPAD read 040c`. The OS picks its touchpad driver while booting, so a snapshot made with the unpatched one needs a restart of the emulation.
- `pkgs/firebird-emu-pointer.patch` is ours: a click on Firebird's screen slides the OS's pointer there (`pointer_tick` in core/keypad.cpp steers by the LCD's hardware cursor) and presses. If the pointer cannot get there it does not press. Tried on OS 6.2.0.333 and 6.4.0.74.
- `templates/ndless` (`hub new ndless`): the SDK is the project's nightly `.deb`, pinned in `ndless-sdk.nix` there, so a deleted download only breaks new projects, never the system. When it is gone: new `version` and `hash`.
  Tried 2026-12-26: the example and the SDK's samples compile, `make send` into `NSPIRE_FAKE`; the example runs in Firebird on OS 6.4.0.74, never run on the calculator.
  `make emu` sends `ln st`/`ln s` to Firebird's remote debugger (127.0.0.1:3334, on by default); it cannot report a failed transfer, Firebird's status bar does.
  `--uses-lcd-blit true` in its Makefile: without it a program that never calls `lcd_blit` (only dialogs) starts in Ndless's compatibility mode and its dialogs stay black.
  `.clangd` names `nspire-g++` so the editor finds the SDK's headers; nvim's clangd gets the devshell through direnv (`config/nvim/lua/plugins/lsp.lua`).
- The emulator in `~/doc/nspire/emu` has Ndless r2023 with its auto-start (`persistent_6.2.0-6.4.0.tns`); `before-ndless/flash.bin` is the state before. A snapshot belongs to the flash file it was made with.
- `~/doc/nspire/ndless.md` (how to program it, hooks; every example ran in the emulator) and `ndless-addresses.txt` (function addresses of the CX II-T's OS 6.4.0.74 with safe hook places) are the user's own documents, not in this repo.
