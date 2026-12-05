"""Redefluss: lokal diktieren mit Whisper. Knopf oder Tastenkürzel, Text landet im aktiven Fenster.

Start über Redefluss.lnk. Einstellungen in config.json. Test ohne Mikrofon:
    .venv\\Scripts\\python.exe redefluss.pyw --datei aufnahme.wav
"""
import ctypes
import ctypes.wintypes as wt
import json
import logging
import os
import queue
import re
import subprocess
import sys
import threading
import time
import winreg
from collections import deque
from pathlib import Path

ORDNER = Path(__file__).resolve().parent
CONFIG = ORDNER / "config.json"
LOGDATEI = ORDNER / "redefluss.log"

STANDARD = {
    "tastenkuerzel": "ctrl+alt+d",
    "modell": "auto",
    "sprache": "de",
    "geraet": "auto",
    "eigene_woerter": [],
    "fuellwoerter_entfernen": True,
    "zwischenablage_wiederherstellen": True,
    "modell_entladen_nach_minuten": 0,
    "mikrofon": None,
    "knopf_groesse": 44,
    "minimiert": False,
    "ziel": None,
    "absenden": False,
    "position": None,
}

log = logging.getLogger("redefluss")


def cfg_laden():
    cfg = dict(STANDARD)
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except Exception:
        log.exception("config.json ist kaputt, nehme Standardwerte")
        return cfg
    cfg_speichern(cfg)
    return cfg


def cfg_speichern(cfg):
    CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- Windows

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.IsWindow.argtypes = [wt.HWND]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
user32.OpenClipboard.argtypes = [wt.HWND]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_uint]
kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.CreateMutexW.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateIcon.argtypes = [wt.HINSTANCE, ctypes.c_int, ctypes.c_int, ctypes.c_ubyte, ctypes.c_ubyte,
                              ctypes.c_char_p, ctypes.c_char_p]
user32.CreateIcon.restype = wt.HICON
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindow.restype = wt.HWND
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsIconic.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON)]


# Fenster der Taskleiste: dorthin wird nie eingefügt
TASKLEISTE = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
              "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow"}

CF_UNICODETEXT = 13
VK_STRG, VK_V = 0x11, 0x56
MODIFIKATOREN = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Strg, Alt, Win links/rechts

MOD = {"alt": 1, "ctrl": 2, "strg": 2, "shift": 4, "umschalt": 4, "win": 8}
TASTEN = {
    "space": 0x20, "leertaste": 0x20, "pause": 0x13, "insert": 0x2D, "einfg": 0x2D,
    "scrolllock": 0x91, "rollen": 0x91, "capslock": 0x14, "tab": 0x09, "home": 0x24,
    "pos1": 0x24, "end": 0x23, "ende": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "<": 0xE2, "^": 0xDC, "#": 0xBF, "+": 0xBB, "-": 0xBD, ",": 0xBC, ".": 0xBE,
}


def kuerzel_lesen(text):
    """'ctrl+alt+space' -> (Modifikatoren, virtueller Tastencode)"""
    mods, vk = 0, None
    for teil in (t.strip().lower() for t in text.replace(" ", "").split("+") if t.strip()):
        if teil in MOD:
            mods |= MOD[teil]
        elif teil in TASTEN:
            vk = TASTEN[teil]
        elif re.fullmatch(r"f\d{1,2}", teil):
            vk = 0x6F + int(teil[1:])
        elif len(teil) == 1 and teil.isalnum():
            vk = ord(teil.upper())
        else:
            raise ValueError(f"Unbekannte Taste: {teil}")
    if vk is None:
        raise ValueError(f"Kein Tastenkürzel erkannt: {text}")
    return mods, vk


def taste_unten(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def _clip_auf():
    for _ in range(20):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def clip_lesen():
    if not _clip_auf():
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else None
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def clip_setzen(text, ohne_verlauf=False):
    daten = text.encode("utf-16-le") + b"\0\0"
    if not _clip_auf():
        return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(0x0002, len(daten))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, daten, len(daten))
        kernel32.GlobalUnlock(h)
        user32.SetClipboardData(CF_UNICODETEXT, h)
        if ohne_verlauf:  # nicht in den Verlauf von Win+V und nicht in die Cloud
            for name in ("ExcludeClipboardContentFromMonitorProcessing",
                         "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                fmt = user32.RegisterClipboardFormatW(name)
                hh = kernel32.GlobalAlloc(0x0042, 4)
                user32.SetClipboardData(fmt, hh)
        return True
    finally:
        user32.CloseClipboard()


def exe_von(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    pfad, laenge = ctypes.create_unicode_buffer(520), wt.DWORD(520)
    ok = kernel32.QueryFullProcessImageNameW(h, 0, pfad, ctypes.byref(laenge))
    kernel32.CloseHandle(h)
    return os.path.basename(pfad.value).lower() if ok else ""


def fenster_liste():
    """Sichtbare Hauptfenster anderer Programme als (hwnd, exe, titel), das vorderste zuerst."""
    liste = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def jedes(h, _):
        if not user32.IsWindowVisible(h) or user32.GetWindow(h, 4) or user32.GetWindowLongW(h, -20) & 0x80:
            return True  # unsichtbar, gehört einem anderen Fenster oder ist ein Werkzeugfenster
        versteckt, pid = wt.DWORD(), wt.DWORD()
        titel, klasse = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(80)
        dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(versteckt), 4)
        user32.GetWindowTextW(h, titel, 300)
        user32.GetClassNameW(h, klasse, 80)
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if (not versteckt.value and titel.value.strip() and pid.value != os.getpid()
                and klasse.value not in TASKLEISTE and klasse.value != "Progman"):
            liste.append((h, exe_von(pid.value), titel.value.strip()))
        return True

    user32.EnumWindows(jedes, 0)
    return liste


def nach_vorn(h):
    """Fenster in den Vordergrund holen. Windows verweigert das Hintergrundprogrammen oft, daher drei Anläufe."""
    if user32.IsIconic(h):
        user32.ShowWindow(h, 9)
    for anlauf in range(3):
        if anlauf == 0:
            user32.SetForegroundWindow(h)
        elif anlauf == 1:  # eigene Eingabe an das Vordergrundfenster koppeln
            ich = kernel32.GetCurrentThreadId()
            vorn = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
            user32.AttachThreadInput(ich, vorn, True)
            user32.BringWindowToTop(h)
            user32.SetForegroundWindow(h)
            user32.AttachThreadInput(ich, vorn, False)
        else:  # letzter Ausweg: ein kurzer Alt-Druck gibt das Recht frei
            user32.keybd_event(0x12, 0, 0, 0)
            user32.SetForegroundWindow(h)
            user32.keybd_event(0x12, 0, 2, 0)
        ende = time.time() + 0.4
        while time.time() < ende:
            if user32.GetForegroundWindow() == h:
                return True
            time.sleep(0.02)
    return False


def einfuegen(text, wiederherstellen=True, zusatztaste=0, ziel=None, absenden=False):
    """Text über die Zwischenablage einfügen (Strg+V): ins aktive Fenster oder ins Fenster ziel.

    Mit absenden folgt ein Enter. Nach einem Fensterwechsel geht der Fokus zurück. False = nicht eingefügt,
    der Text liegt dann noch in der Zwischenablage."""
    alt = clip_lesen() if wiederherstellen else None
    if not clip_setzen(text, ohne_verlauf=wiederherstellen):
        log.error("Zwischenablage ist blockiert")
        return False
    ende = time.time() + 2  # warten, bis vom Tastenkürzel nichts mehr gedrückt ist
    while time.time() < ende and any(taste_unten(v) for v in MODIFIKATOREN + (zusatztaste,) if v):
        time.sleep(0.02)
    vorher = user32.GetForegroundWindow()
    wechsel = bool(ziel) and ziel != vorher
    if wechsel:
        if not nach_vorn(ziel):
            log.error("Das Zielfenster lässt sich nicht nach vorn holen")
            return False
        time.sleep(0.15)
    for vk, flag in ((VK_STRG, 0), (VK_V, 0), (VK_V, 2), (VK_STRG, 2)):
        user32.keybd_event(vk, 0, flag, 0)
    if absenden:
        time.sleep(0.3)
        user32.keybd_event(0x0D, 0, 0, 0)
        user32.keybd_event(0x0D, 0, 2, 0)
    if wechsel and vorher:
        time.sleep(0.3)
        nach_vorn(vorher)
    if alt is not None:
        time.sleep(0.6)
        clip_setzen(alt)
    return True


def autostart_befehl():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{Path(__file__).resolve()}"'


RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_an():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return winreg.QueryValueEx(k, "Redefluss")[0] == autostart_befehl()
    except OSError:
        return False


def autostart_setzen(an):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
        if an:
            winreg.SetValueEx(k, "Redefluss", 0, winreg.REG_SZ, autostart_befehl())
        else:
            try:
                winreg.DeleteValue(k, "Redefluss")
            except OSError:
                pass


# ---------------------------------------------------------------- Text

_F = r"(?:ä+h*m+|ä+h+|ö+h*m+|ö+h+|e+h+m+|h+m+|m+h+m+)"
FUELLWORT = re.compile(rf"(?:,\s*)?(?<!\w){_F}(?!\w)(?:\s*,)?", re.I)
# "eh" und "m" sind nur zwischen Kommas sicher Füllwörter
FUELLWORT_KOMMA = re.compile(r"(^|[.!?…]\s+|,\s*)(?:e+h+|e*m+)\s*,", re.I)
ERFUNDEN = re.compile(r"untertitel.*(amara|zdf|funk|ard|wdr|swr)|copyright.*(wdr|zdf|ard)", re.I)


def aufraeumen(text, fuellwoerter=True):
    text = " ".join(text.split())
    if ERFUNDEN.search(text) and len(text) < 80:  # Whisper erfindet das bei Stille
        return ""
    if fuellwoerter:
        text = FUELLWORT.sub("\0", text)
        text = FUELLWORT_KOMMA.sub(lambda m: "\0" if m[1].startswith(",") else m[1] + "\0", text)
        text = re.sub(r"(^|[.!?…]\s*)\0\s*(\w)", lambda m: m[1] + m[2].upper(), text)
        text = text.replace("\0", " ")
    text = re.sub(r"\s+([,.!?;:])", r"\1", " ".join(text.split()))
    return text.lstrip(",.;: ").strip()


# ---------------------------------------------------------------- Bild


class Bild:
    """Kleine Zeichenfläche mit geglätteten Kanten (vierfach überabgetastet)."""
    SS = 4

    def __init__(self, w, h):
        import numpy as np
        self.np, self.w, self.h = np, w, h
        y, x = np.mgrid[0:h * self.SS, 0:w * self.SS].astype("float32")
        self.x, self.y = (x + 0.5) / self.SS, (y + 0.5) / self.SS
        self.a = np.zeros((h * self.SS, w * self.SS, 4), "float32")

    def _mal(self, maske, farbe):
        self.a[maske] = (*(int(farbe[i:i + 2], 16) for i in (1, 3, 5)), 1)

    def kreis(self, cx, cy, r, farbe):
        self._mal((self.x - cx) ** 2 + (self.y - cy) ** 2 <= r * r, farbe)

    def kapsel(self, x0, y0, x1, y1, farbe):
        r = min(x1 - x0, y1 - y0) / 2
        dx = self.x - self.np.clip(self.x, x0 + r, x1 - r)
        dy = self.y - self.np.clip(self.y, y0 + r, y1 - r)
        self._mal(dx * dx + dy * dy <= r * r, farbe)

    def bogen(self, cx, cy, r, dicke, farbe):
        abstand = ((self.x - cx) ** 2 + (self.y - cy) ** 2) ** 0.5
        self._mal((abs(abstand - r) <= dicke / 2) & (self.y >= cy), farbe)

    def fertig(self):
        """Farbe (schon mit der Deckung multipliziert) und Deckung je Pixel"""
        a = self.a.reshape(self.h, self.SS, self.w, self.SS, 4).mean(axis=(1, 3))
        return a[..., :3], a[..., 3:]


def knopf_bild(d, w, zustand, takt, pegel, minus):
    """Runder Knopf (Durchmesser d) unten links im Quadrat w, oben rechts das Minimieren-Feld."""
    b = Bild(w, w)
    cx, cy, rot = d / 2, w - d / 2, zustand == "aufnahme"
    b.kreis(cx, cy, d / 2, "#ff8a95" if rot else "#6a6a76")
    b.kreis(cx, cy, d / 2 - max(1.2, d * 0.035), "#d3283a" if rot else "#1d1d21")
    if rot:
        breit = d * 0.075
        for i, p in enumerate(pegel):
            x = cx + (i - len(pegel) // 2) * d * 0.14
            hoch = max(breit / 2, min(1.0, p * 9) ** 0.6 * d * 0.27)
            b.kapsel(x - breit / 2, cy - hoch, x + breit / 2, cy + hoch, "#ffffff")
    elif zustand in ("arbeitet", "laedt"):
        for i in range(3):
            b.kreis(cx + (i - 1) * d * 0.2, cy, d * 0.065, "#f5b93a" if i == takt // 3 % 3 else "#6d5a2c")
    else:  # Mikrofon
        f, y = "#ff5d6c" if zustand == "fehler" else "#d6d6de", cy - d * 0.03
        b.kapsel(cx - d * 0.1, y - d * 0.27, cx + d * 0.1, y + d * 0.08, f)
        b.bogen(cx, y, d * 0.18, d * 0.05, f)
        b.kapsel(cx - d * 0.025, y + d * 0.17, cx + d * 0.025, y + d * 0.3, f)
        b.kapsel(cx - d * 0.1, y + d * 0.26, cx + d * 0.1, y + d * 0.31, f)
    if minus:
        r = d * 0.2
        b.kreis(w - r, r, r, "#6a6a76")
        b.kreis(w - r, r, r - max(1.0, d * 0.03), "#2f2f37")
        b.kapsel(w - r * 1.5, r - d * 0.025, w - r * 0.5, r + d * 0.025, "#ffffff")
    return b


def tray_bild(n, zustand):
    b = Bild(n, n)
    rot = zustand == "aufnahme"
    b.kreis(n / 2, n / 2, n / 2 - 0.5, "#ff8a95" if rot else "#9a9aa6")
    b.kreis(n / 2, n / 2, n / 2 - 0.5 - max(1.0, n * 0.08), "#d3283a" if rot else "#1d1d21")
    punkt = {"aufnahme": "#ffffff", "arbeitet": "#f5b93a", "fehler": "#ff5d6c"}.get(zustand, "#d6d6de")
    b.kreis(n / 2, n / 2, n * 0.19, punkt)
    return b


class Tray:
    """Symbol unten rechts in der Taskleiste. Klicks landen als ("tray", "links"/"rechts") bei melden()."""
    NACHRICHT = 0x8001

    def __init__(self, melden):
        self.melden, self.hwnd, self.icons, self.zustand = melden, None, {}, "arbeitet"
        bereit = threading.Event()
        threading.Thread(target=self._lauf, args=(bereit,), daemon=True).start()
        bereit.wait(5)

    def _daten(self, flags):
        d = NOTIFYICONDATAW()
        d.cbSize, d.hWnd, d.uID, d.uFlags = ctypes.sizeof(d), self.hwnd, 1, flags
        d.uCallbackMessage, d.hIcon, d.szTip = self.NACHRICHT, self.icons.get(self.zustand), "Redefluss"
        return d

    def _dazu(self):
        for _ in range(30):  # direkt nach der Anmeldung ist die Taskleiste manchmal noch nicht so weit
            if shell32.Shell_NotifyIconW(0, ctypes.byref(self._daten(7))):
                return
            time.sleep(1)

    def _lauf(self, bereit):
        np = __import__("numpy")
        n = user32.GetSystemMetrics(49)
        for z in ("bereit", "aufnahme", "arbeitet", "fehler"):
            farbe, deckung = tray_bild(n, z).fertig()
            bgra = np.concatenate([(farbe / np.maximum(deckung, 1e-6))[..., ::-1], deckung * 255], axis=2)
            self.icons[z] = user32.CreateIcon(None, n, n, 1, 32, bytes((n + 15) // 16 * 2 * n),
                                              bgra.round().astype("uint8").tobytes())
        # Im Ruhezustand das Logo zeigen; Aufnahme, Rechnen und Fehler behalten ihre Farbpunkte
        user32.LoadImageW.restype = wt.HANDLE
        user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
        logo = user32.LoadImageW(None, str(ORDNER / "logo.ico"), 1, n, n, 0x10)
        if logo:
            self.icons["bereit"] = logo
        taskleiste_neu = user32.RegisterWindowMessageW("TaskbarCreated")

        def proc(hwnd, msg, wp, lp):
            if msg == self.NACHRICHT and lp in (0x0202, 0x0205):
                self.melden(("tray", "links" if lp == 0x0202 else "rechts"))
            elif msg == taskleiste_neu:
                self._dazu()
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        self._proc = WNDPROC(proc)
        wc = WNDCLASSW()
        wc.lpfnWndProc, wc.hInstance, wc.lpszClassName = self._proc, kernel32.GetModuleHandleW(None), "RedeflussTray"
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, "RedeflussTray", "Redefluss", 0, 0, 0, 0, 0, None, None, wc.hInstance, None)
        self._dazu()
        bereit.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(msg))

    def setze(self, zustand):
        zustand = "arbeitet" if zustand == "laedt" else zustand
        if zustand != self.zustand:
            self.zustand = zustand
            shell32.Shell_NotifyIconW(1, ctypes.byref(self._daten(2)))

    def weg(self):
        shell32.Shell_NotifyIconW(2, ctypes.byref(self._daten(0)))


class Erkenner:
    def __init__(self, cfg):
        self.cfg, self.modell = cfg, None

    def laden(self):
        if self.modell:
            return
        # CUDA-Bibliotheken aus den pip-Paketen nvidia-cublas-cu12 / nvidia-cudnn-cu12 auffindbar machen
        cuda_pakete = list((Path(sys.prefix) / "Lib" / "site-packages" / "nvidia").glob("*/bin"))
        for bin_ in cuda_pakete:
            os.environ["PATH"] = f"{bin_};{os.environ['PATH']}"
            os.add_dll_directory(str(bin_))
        import ctranslate2
        from faster_whisper import WhisperModel
        t0 = time.time()
        geraet, wurzel = self.cfg["geraet"], str(ORDNER / "modelle")
        if geraet == "auto":  # Grafikkarte nur mit NVIDIA-Treiber und installierten CUDA-Paketen
            try:
                geraet = "cuda" if cuda_pakete and ctranslate2.get_cuda_device_count() else "cpu"
            except Exception:
                geraet = "cpu"

        def bauen(geraet):
            name = self.cfg["modell"]
            if name == "auto":
                name = "large-v3-turbo" if geraet == "cuda" else CPU_MODELL
            art = {"device": geraet, "compute_type": "float16" if geraet == "cuda" else "int8", "download_root": wurzel,
                   "cpu_threads": min(8, max(2, (os.cpu_count() or 4) // 2))}  # etwa die echten Kerne
            try:  # liegt das Modell schon in modelle\, bleibt das Netz aus
                return name, WhisperModel(name, local_files_only=True, **art)
            except Exception:
                return name, WhisperModel(name, **art)

        try:
            name, self.modell = bauen(geraet)
        except Exception:
            if geraet != "cuda":
                raise
            log.exception("Grafikkarte nicht nutzbar, nehme die CPU")
            geraet = "cpu"
            name, self.modell = bauen("cpu")
        import numpy as np
        t1 = time.time()  # einmal warmlaufen, sonst wartet das erste Diktat auf die Grafikkarte
        rauschen = (np.random.default_rng(0).standard_normal(RATE) * 0.01).astype("float32")
        list(self.modell.transcribe(rauschen, language="de", beam_size=1)[0])
        list(self.modell.transcribe(rauschen, language="de", beam_size=1, vad_filter=True)[0])
        log.info("Modell %s auf %s geladen in %.1f s, warm nach %.1f s", name, geraet, t1 - t0, time.time() - t1)
        self.info = f"Modell {name}, läuft auf {'der Grafikkarte' if geraet == 'cuda' else 'der CPU'}"

    def entladen(self):
        import gc
        self.modell = None
        gc.collect()
        log.info("Modell entladen")

    def text(self, audio):
        self.laden()
        sprache = self.cfg["sprache"] or None
        woerter = " ".join(self.cfg["eigene_woerter"]) or None
        segmente, _ = self.modell.transcribe(
            audio, language=sprache, beam_size=5, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 600},
            condition_on_previous_text=False, hotwords=woerter,
            initial_prompt="Hier folgt ein sauber geschriebener Text mit korrekter Zeichensetzung."
            if sprache == "de" else None,
        )
        roh = " ".join(s.text.strip() for s in segmente)
        return aufraeumen(roh, self.cfg["fuellwoerter_entfernen"])


# ---------------------------------------------------------------- Programm

RATE = 16000
CPU_MODELL = "small"  # ohne NVIDIA-Karte: klein genug für ein Notebook
HALTEN_AB = 0.5  # Sekunden: länger gedrückt = Aufnahme endet beim Loslassen


class App:
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        self.cfg = cfg_laden()
        self.zustand = "laedt"
        self.ui = queue.Queue()
        self.jobs = queue.Queue()
        self.stream = None
        self.stuecke = []
        self.pegel = 0.0
        self.verlauf = deque([0.0] * 5, maxlen=5)
        self.taste_startete = False
        self.letzter_text = ""
        self.vk = 0
        self.takt = 0
        self.hover = False
        self.ziel = None  # zuletzt aktives fremdes Fenster

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.root = root = tk.Tk()
        root.report_callback_exception = lambda *fehler: log.error("Fehler in der Oberfläche", exc_info=fehler)
        s = root.winfo_fpixels("1i") / 96
        self.d = round(max(24, min(200, self.cfg["knopf_groesse"])) * s)
        self.w = self.d + round(self.d * 0.12)
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-transparentcolor", "#010101")
        root.attributes("-alpha", 0.95)
        self.c = tk.Canvas(root, width=self.w, height=self.w, bg="#010101", highlightthickness=0, cursor="hand2")
        self.c.pack()
        self.foto = None
        self.bild_id = self.c.create_image(0, 0, anchor="nw")
        x, y = self.cfg["position"] or ((root.winfo_screenwidth() - self.w) // 2, 4)
        vx, vy, vw, vh = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        x = min(max(x, vx), vx + vw - self.w)
        y = min(max(y, vy), vy + vh - self.w)
        root.geometry(f"{self.w}x{self.w}+{x}+{y}")
        root.update_idletasks()
        # Fenster nimmt keinen Fokus: das Zielfenster bleibt beim Klick auf den Knopf aktiv
        self.hwnd = int(root.frame(), 16)
        stil = user32.GetWindowLongW(self.hwnd, -20)
        user32.SetWindowLongW(self.hwnd, -20, stil | 0x08000000 | 0x00000080)
        root.withdraw()
        if not self.cfg["minimiert"]:
            root.deiconify()
        self.tray = Tray(self.ui.put)

        self.c.bind("<ButtonPress-1>", self.maus_runter)
        self.c.bind("<B1-Motion>", self.maus_zieht)
        self.c.bind("<ButtonRelease-1>", self.maus_hoch)
        self.c.bind("<Button-3>", self.rechtsklick)
        self.c.bind("<Enter>", lambda e: self.schweben(True))
        self.c.bind("<Leave>", lambda e: self.schweben(False))

        self.auto = tk.BooleanVar(value=autostart_an())
        self.menue = m = tk.Menu(root, tearoff=0)
        m.add_command(label="Diktat starten", command=self.umschalten)
        m.add_command(label="Minimieren", command=lambda: self.zeigen(self.cfg["minimiert"]))
        m.add_separator()
        self.ziel_hwnd = None
        self.ziel_wahl = tk.StringVar()
        self.ziel_menue = tk.Menu(m, tearoff=0)
        self.absenden = tk.BooleanVar(value=bool(self.cfg["absenden"]))
        m.add_cascade(label="Ziel", menu=self.ziel_menue)
        m.add_checkbutton(label="Nach dem Einfügen absenden", variable=self.absenden, command=self.absenden_merken)
        m.add_separator()
        m.add_command(label="Letzten Text kopieren", command=lambda: clip_setzen(self.letzter_text))
        m.add_checkbutton(label="Mit Windows starten", variable=self.auto,
                          command=lambda: autostart_setzen(self.auto.get()))
        m.add_command(label="Einstellungen", command=lambda: os.startfile(CONFIG))
        m.add_command(label="Neu starten", command=self.neustart)
        m.add_separator()
        m.add_command(label="Beenden", command=self.beenden)

        threading.Thread(target=self.arbeiter, daemon=True).start()
        threading.Thread(target=self.tastenkuerzel, daemon=True).start()
        self.zeichnen()
        root.after(30, self.schleife)
        root.after(60, self.animation)
        root.after(2000, self.oben_halten)

    # ---- Oberfläche

    def zeichnen(self):
        if self.cfg["minimiert"]:
            return
        bild = knopf_bild(self.d, self.w, self.zustand, self.takt, self.verlauf, self.hover)
        farbe, deckung = bild.fertig()
        # Durchsichtig ist nur exakt #010101; halb gedeckte Randpixel werden dunkel und wirken wie ein Schatten
        rgb = (farbe + (1 - deckung)).round().astype("uint8")
        self.foto = self.tk.PhotoImage(data=b"P6 %d %d 255 " % (self.w, self.w) + rgb.tobytes(), format="ppm")
        self.c.itemconfigure(self.bild_id, image=self.foto)

    def setze(self, zustand):
        self.zustand = zustand
        self.tray.setze(zustand)
        self.zeichnen()

    def animation(self):
        if self.zustand in ("aufnahme", "arbeitet", "laedt"):
            self.takt += 1
            self.verlauf.append(self.pegel)
            self.zeichnen()
        self.root.after(60, self.animation)

    def oben_halten(self):
        self.root.attributes("-topmost", True)
        self.root.after(2000, self.oben_halten)

    def schweben(self, an):
        self.hover = an
        self.zeichnen()

    def zeigen(self, sichtbar):
        """Knopf einblenden oder in die Taskleiste minimieren"""
        self.cfg["minimiert"] = not sichtbar
        cfg_speichern(self.cfg)
        if sichtbar:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.zeichnen()
        else:
            self.hover = False
            self.root.withdraw()

    def maus_runter(self, e):
        self.griff = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y())
        self.gezogen = False
        r = self.d * 0.2
        self.auf_minus = (e.x - (self.w - r)) ** 2 + (e.y - r) ** 2 <= (r * 1.15) ** 2

    def maus_zieht(self, e):
        gx, gy, fx, fy = self.griff
        if self.gezogen or abs(e.x_root - gx) + abs(e.y_root - gy) > 5:
            self.gezogen = True
            self.root.geometry(f"+{fx + e.x_root - gx}+{fy + e.y_root - gy}")

    def maus_hoch(self, e):
        if self.gezogen:
            self.cfg["position"] = [self.root.winfo_x(), self.root.winfo_y()]
            cfg_speichern(self.cfg)
        elif self.auf_minus:
            self.zeigen(False)
        else:
            self.umschalten()

    def rechtsklick(self, e):
        if self.zustand == "aufnahme":  # Rechtsklick während der Aufnahme verwirft sie
            self.stopp(verwerfen=True)
        else:
            self.menue_zeigen(e.x_root, e.y_root)

    def menue_zeigen(self, x, y):
        aufnahme = self.zustand == "aufnahme"
        self.menue.entryconfigure(0, label="Diktat beenden" if aufnahme else "Diktat starten",
                                  state="normal" if self.zustand in ("bereit", "fehler", "aufnahme") else "disabled")
        self.menue.entryconfigure(1, label="Knopf zeigen" if self.cfg["minimiert"] else "Minimieren")
        self.ziele_auflisten()
        user32.SetForegroundWindow(self.hwnd)  # sonst schließt das Menü nicht beim Klick daneben
        try:
            self.menue.tk_popup(x, y)
        finally:
            self.menue.grab_release()
            if self.ziel and user32.IsWindow(self.ziel):  # Fokus zurück, damit der Text dort landet
                user32.SetForegroundWindow(self.ziel)

    # ---- festes Zielfenster

    def ziel_fenster(self):
        """hwnd des gewählten Ziels. None = aktives Fenster, 0 = Ziel gewählt, aber gerade nicht offen."""
        z = self.cfg["ziel"]
        if not z:
            return None
        gleiche = [f for f in fenster_liste() if f[1] == z["exe"]]
        for h, _, titel in gleiche:  # erst das gemerkte Fenster, dann derselbe Titel, sonst das vorderste des Programms
            if h == self.ziel_hwnd:
                return h
        for h, _, titel in gleiche:
            if titel == z["titel"]:
                return h
        return gleiche[0][0] if gleiche else 0

    def ziel_setzen(self, ziel, hwnd=None):
        self.cfg["ziel"], self.ziel_hwnd = ziel, hwnd
        cfg_speichern(self.cfg)

    def absenden_merken(self):
        self.cfg["absenden"] = self.absenden.get()
        cfg_speichern(self.cfg)

    def ziele_auflisten(self):
        m, z = self.ziel_menue, self.cfg["ziel"]
        m.delete(0, "end")
        gewaehlt = f"{z['exe']}|{z['titel']}" if z else ""
        self.ziel_wahl.set(gewaehlt)
        m.add_radiobutton(label="Aktives Fenster", variable=self.ziel_wahl, value="",
                          command=lambda: self.ziel_setzen(None))
        m.add_separator()
        aktuell = self.ziel_fenster()
        for h, exe, titel in fenster_liste():
            kurz = titel if len(titel) <= 48 else titel[:47] + "…"
            m.add_radiobutton(label=f"{kurz}  ({exe.removesuffix('.exe')})", variable=self.ziel_wahl,
                              value=gewaehlt if h == aktuell else f"{exe}|{titel}|{h}",
                              command=lambda h=h, exe=exe, titel=titel: self.ziel_setzen({"exe": exe, "titel": titel}, h))
        if z and not aktuell:
            m.add_radiobutton(label=f"{z['titel'][:48]}  (nicht offen)", variable=self.ziel_wahl, value=gewaehlt)

    def ziel_merken(self):
        h = user32.GetForegroundWindow()
        if not h:
            return
        pid, name = wt.DWORD(), ctypes.create_unicode_buffer(80)
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        user32.GetClassNameW(h, name, 80)
        if pid.value != os.getpid() and name.value not in TASKLEISTE:
            self.ziel = h

    def neustart(self):
        kernel32.CloseHandle(MUTEX)
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())])
        self.beenden()

    def beenden(self):
        if self.stream:
            self.stream.abort()
        self.tray.weg()
        self.root.destroy()
        os._exit(0)

    # ---- Aufnahme

    def umschalten(self):
        if self.zustand in ("bereit", "fehler"):
            self.start()
        elif self.zustand == "aufnahme":
            self.stopp()

    def _audio(self, daten, frames, zeit, status):
        self.stuecke.append(daten.copy())
        self.pegel = float((daten ** 2).mean() ** 0.5)

    def start(self):
        import sounddevice as sd
        self.stuecke = []
        try:
            self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=RATE // 20,
                                         device=self.cfg["mikrofon"], callback=self._audio)
            self.stream.start()
        except Exception:
            log.exception("Mikrofon lässt sich nicht öffnen")
            self.stream = None
            self.fehler()
            return
        self.setze("aufnahme")

    def stopp(self, verwerfen=False):
        import numpy as np
        self.taste_startete = False
        stream, self.stream = self.stream, None
        if stream:
            stream.stop()
            stream.close()
        audio = np.concatenate(self.stuecke)[:, 0] if self.stuecke else np.zeros(0, "float32")
        self.stuecke = []
        if verwerfen or len(audio) < RATE * 0.3:
            self.setze("bereit")
            return
        self.setze("arbeitet")
        self.jobs.put(audio)

    def fehler(self):
        self.setze("fehler")
        self.root.after(1500, lambda: self.zustand == "fehler" and self.setze("bereit"))

    # ---- Hintergrund

    def schleife(self):
        try:
            while True:
                was, wert = self.ui.get_nowait()
                if was == "zustand":
                    self.fehler() if wert == "fehler" else self.setze(wert)
                elif was == "runter":
                    self.taste_startete = self.zustand in ("bereit", "fehler")
                    self.umschalten()
                elif was == "hoch":
                    if self.taste_startete and self.zustand == "aufnahme" and wert >= HALTEN_AB:
                        self.stopp()
                    self.taste_startete = False
                elif was == "tray" and wert == "links":
                    self.zeigen(self.cfg["minimiert"])
                elif was == "tray":
                    punkt = wt.POINT()
                    user32.GetCursorPos(ctypes.byref(punkt))
                    self.menue_zeigen(punkt.x, punkt.y)
        except queue.Empty:
            pass
        self.takt_ziel = getattr(self, "takt_ziel", 0) + 1
        if self.takt_ziel % 8 == 0:
            self.ziel_merken()
        self.root.after(30, self.schleife)

    def tastenkuerzel(self):
        try:
            mods, self.vk = kuerzel_lesen(self.cfg["tastenkuerzel"])
            if not user32.RegisterHotKey(None, 1, mods | 0x4000, self.vk):
                raise OSError("wird schon von einem anderen Programm benutzt")
        except Exception as e:
            log.exception("Tastenkürzel")
            user32.MessageBoxW(None, f"Tastenkürzel „{self.cfg['tastenkuerzel']}“ geht nicht: {e}\n\n"
                               "Anderes Kürzel in config.json eintragen (Rechtsklick auf den Knopf, Einstellungen).",
                               "Redefluss", 0x30)
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                t0 = time.time()
                self.ui.put(("runter", None))
                while taste_unten(self.vk):
                    time.sleep(0.02)
                self.ui.put(("hoch", time.time() - t0))

    def arbeiter(self):
        erkenner = Erkenner(self.cfg)
        try:
            import sounddevice  # jetzt laden, damit die erste Aufnahme sofort startet
            erkenner.laden()
        except Exception as e:
            log.exception("Modell lässt sich nicht laden")
            user32.MessageBoxW(None, f"Das Modell lässt sich nicht laden:\n{e}\n\nMehr in {LOGDATEI}", "Redefluss", 0x10)
            os._exit(1)
        self.ui.put(("zustand", "bereit"))
        zuletzt = time.time()
        while True:
            try:
                audio = self.jobs.get(timeout=20)
            except queue.Empty:
                minuten = self.cfg["modell_entladen_nach_minuten"]
                if minuten and erkenner.modell and time.time() - zuletzt > minuten * 60:
                    erkenner.entladen()
                continue
            ergebnis = "bereit"
            try:
                t0 = time.time()
                text = erkenner.text(audio)
                log.info("%.1f s Aufnahme, %.2f s Rechenzeit, %d Zeichen", len(audio) / RATE, time.time() - t0, len(text))
                if text:
                    self.letzter_text = text
                    ziel, absenden = self.ziel_fenster(), bool(self.cfg["absenden"])
                    if ziel == 0:
                        log.warning("Das Zielfenster ist nicht offen, der Text liegt in der Zwischenablage")
                        clip_setzen(text)
                        ergebnis = "fehler"
                    elif not einfuegen(text if absenden else text + " ", self.cfg["zwischenablage_wiederherstellen"],
                                       self.vk, ziel, absenden):
                        ergebnis = "fehler"
            except Exception:
                log.exception("Transkription")
                ergebnis = "fehler"
            zuletzt = time.time()
            self.ui.put(("zustand", ergebnis))


def wav_lesen(datei):
    """WAV-Datei als 16-kHz-Mono für den Testmodus."""
    import wave
    import numpy as np
    with wave.open(str(datei)) as w:
        roh = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768
        roh = roh.reshape(-1, w.getnchannels()).mean(axis=1)
        n = int(len(roh) * RATE / w.getframerate())
    return np.interp(np.linspace(0, len(roh) - 1, n), np.arange(len(roh)), roh).astype("float32")


MUTEX = None


def main():
    global MUTEX
    if LOGDATEI.exists() and LOGDATEI.stat().st_size > 300_000:
        LOGDATEI.unlink()
    logging.basicConfig(filename=LOGDATEI, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    for laut in ("httpx", "huggingface_hub", "faster_whisper"):
        logging.getLogger(laut).setLevel(logging.WARNING)
    if sys.argv[1:] == ["--einrichten"]:  # lädt das Modell herunter und prüft, ob es läuft
        erkenner = Erkenner(cfg_laden())
        erkenner.laden()
        print(erkenner.info)
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--datei":
        erkenner = Erkenner(cfg_laden())
        erkenner.laden()
        for datei in sys.argv[2:]:
            t0 = time.time()
            text = erkenner.text(wav_lesen(datei))
            print(f"[{time.time() - t0:.2f} s] {text}")
        return
    MUTEX = kernel32.CreateMutexW(None, False, "Local\\RedeflussKnopf")
    if ctypes.get_last_error() == 183:  # läuft schon
        return
    try:
        App().root.mainloop()
    except Exception:
        log.exception("Absturz")
        raise


if __name__ == "__main__":
    main()
