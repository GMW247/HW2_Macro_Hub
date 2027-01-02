"""Windows keyboard trace, used to diagnose misread keys (e.g. Numpad seen as CapsLock).

Records the virtual-key codes Windows delivers, with a timestamp per down and per up.
Read-only: the hook returns without changing the key, so nothing is blocked or injected.

The trace needs a low-level keyboard hook (WH_KEYBOARD_LL). A plain message loop only
sees keys sent to this window's own queue, which is empty while the game has focus.
"""
import ctypes
import ctypes.wintypes as wt
import pathlib
import time

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
HC_ACTION = 0
LLKHF_INJECTED = 0x10

user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD]
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, ctypes.c_ssize_t]
kernel32.GetModuleHandleW.restype = ctypes.c_void_p
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]

# KBDLLHOOKSTRUCT: vkCode, scanCode, flags, time, dwExtraInfo
class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_ssize_t)]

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


def watch(stop_event, log_path, on_key=None):
    """Record every keyboard event Windows delivers, until `stop_event` is set.

    Returns the number of key events recorded.
    """
    log_path = pathlib.Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"--- trace started {_stamp()} ---"]
    # The callback must stay referenced for as long as the hook is installed.
    holder = []

    def proc(nCode, wParam, lParam):
        if nCode == HC_ACTION and lParam:
            info = ctypes.cast(lParam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
            vk = info.vkCode & 0xFFFF
            # WM_KEYDOWN 0x100 / WM_KEYUP 0x101; WM_SYSKEYDOWN/UP add 0x100.
            if wParam in (0x0100, 0x0104):
                name, down = key_name(vk), True
            elif wParam in (0x0101, 0x0105):
                name, down = key_name(vk), False
            else:
                name, down = None, False
            if name:
                lines.append(f"[{_stamp()}] {'down' if down else 'up  '} {name}")
                if on_key:
                    on_key(name, down)
        return user32.CallNextHookEx(None, nCode, wParam, lParam)

    cb = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, ctypes.c_ssize_t)(proc)
    holder.append(cb)  # keep alive; a GC'd callback crashes the process
    hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, ctypes.cast(cb, ctypes.c_void_p),
                                     kernel32.GetModuleHandleW(None), 0)
    if not hook:
        raise OSError(f"SetWindowsHookExW failed (WinError {ctypes.get_last_error()})")
    try:
        # The hook callback only runs while this thread pumps messages.
        msg = wt.MSG()
        while not stop_event.is_set():
            if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1) == 0:
                time.sleep(0.005)
                continue
            if msg.message == 0x0003:  # WM_QUIT
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    finally:
        user32.UnhookWindowsHookEx(hook)
        holder.clear()

    with open(log_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return len(lines) - 1