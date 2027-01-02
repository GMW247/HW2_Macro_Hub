"""Windows keyboard trace, used to diagnose misread keys (e.g. Numpad seen as CapsLock).

Records the virtual-key codes Windows delivers to the foreground window, with a timestamp
per down and per up. Read-only: nothing is injected and nothing is sent to the game.
"""
import ctypes
import ctypes.wintypes as wt
import pathlib
import time

user32 = ctypes.windll.user32

# Virtual-key code -> AHK key name, for the keys Macro Hub can bind.
VK_NAME = {0x20: "Space", 0x09: "Tab", 0x0D: "Enter", 0x08: "Backspace", 0x2E: "Delete",
            0x2D: "Insert", 0x24: "Home", 0x23: "End", 0x21: "PgUp", 0x22: "PgDn",
            0x26: "Up", 0x28: "Down", 0x25: "Left", 0x27: "Right", 0x14: "CapsLock",
            0x91: "ScrollLock", 0x13: "Pause", 0x1B: "Escape", 0x10: "Shift", 0x11: "Ctrl",
            0x12: "Alt", 0x5B: "LWin", 0x5C: "RWin", 0xA0: "LShift", 0xA1: "RShift",
            0xA2: "LCtrl", 0xA3: "RCtrl", 0xA4: "LAlt", 0xA5: "RAlt",
            0x6F: "NumpadDiv", 0x6A: "NumpadMult", 0x6B: "NumpadAdd", 0x6D: "NumpadSub",
            0x6E: "NumpadDot"}
VK_NAME.update({0x41 + i: chr(ord("a") + i) for i in range(26)})
VK_NAME.update({0x30 + i: str(i) for i in range(10)})
VK_NAME.update({0x60 + i: f"Numpad{i}" for i in range(10)})
VK_NAME.update({0x70 + i: f"F{i + 1}" for i in range(24)})


def key_name(vk):
    """AHK key name for a virtual-key code, or 'VK 0xNN' if unknown."""
    return VK_NAME.get(vk, f"VK 0x{vk:02X}")


def _stamp():
    return time.strftime("%H:%M:%S") + f".{int(time.time() * 1000) % 1000:03d}"


def watch(seconds, log_path, on_line=None):
    """Record keyboard events for `seconds` and append them to log_path.

    Returns the number of key events recorded.
    """
    log_path = pathlib.Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"--- trace started {_stamp()} ---"]

    def on_key(name, down):
        lines.append(f"[{_stamp()}] {'down' if down else 'up  '} {name}")
        if on_line:
            on_line(name, down)

    msg = wt.MSG()
    stop_at = time.monotonic() + seconds
    while time.monotonic() < stop_at:
        if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1) == 0:
            time.sleep(0.005)  # no message pending; stay responsive to Ctrl+C
            continue
        if msg.message == 0x0003:  # WM_QUIT
            break
        if msg.message == 0x0100 and msg.wParam:  # WM_KEYDOWN
            on_key(key_name(msg.wParam & 0xFFFF), True)
        elif msg.message == 0x0101 and msg.wParam:  # WM_KEYUP
            on_key(key_name(msg.wParam & 0xFFFF), False)
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))

    with open(log_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(lines) - 1