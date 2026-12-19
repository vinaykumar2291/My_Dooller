import sys
import threading
import time

import psutil
from pynput import keyboard

WPM = 35
CHARS_PER_WORD = 5
CHAR_DELAY = 60.0 / (WPM * CHARS_PER_WORD)

BLOCKED_PROCESSES = {
    "safeexambrowser.exe",
    "seb.exe",
    "lockdownbrowser.exe",
}

VK_O = 0x4F
VK_P = 0x50
ALT_KEYS = {keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr}

IDLE, TYPING, PAUSED, DONE, STOPPED = "IDLE", "TYPING", "PAUSED", "DONE", "STOPPED"


class PacedTyper:
    def __init__(self, text):
        self.text = text
        self.position = 0
        self.state = IDLE
        self.stop_reason = ""
        self._lock = threading.Lock()
        self._active = threading.Event()
        self._quit = threading.Event()
        self._alt_down = threading.Event()
        self._controller = keyboard.Controller()
        self._worker = threading.Thread(target=self._run, daemon=True)

    def start_or_resume(self):
        with self._lock:
            if self.state in (IDLE, PAUSED):
                self.state = TYPING
                self._active.set()

    def pause(self):
        with self._lock:
            if self.state == TYPING:
                self.state = PAUSED
                self._active.clear()

    def shutdown(self, reason):
        with self._lock:
            if self.state != STOPPED:
                self.state = STOPPED
                self.stop_reason = reason
        self._active.clear()
        self._quit.set()

    def _run(self):
        next_tick = None
        while not self._quit.is_set():
            if not self._active.wait(timeout=0.1):
                next_tick = None
                continue
            while self._alt_down.is_set() and not self._quit.is_set():
                time.sleep(0.01)
            with self._lock:
                if self.state != TYPING:
                    continue
                if self.position >= len(self.text):
                    self.state = DONE
                    self._active.clear()
                    continue
                char = self.text[self.position]
            self._controller.type(char)
            with self._lock:
                self.position += 1
            now = time.monotonic()
            next_tick = (next_tick or now) + CHAR_DELAY
            wait = next_tick - now
            if wait > 0:
                time.sleep(wait)
            else:
                next_tick = now

    def on_press(self, key):
        if key in ALT_KEYS:
            self._alt_down.set()
            return
        if not self._alt_down.is_set():
            return
        vk = getattr(key, "vk", None)
        if vk == VK_O:
            self.pause()
        elif vk == VK_P:
            self.start_or_resume()

    def on_release(self, key):
        if key in ALT_KEYS:
            self._alt_down.clear()

    def status_line(self):
        with self._lock:
            total = max(len(self.text), 1)
            percent = 100 * self.position // total
            return f"[{self.state}] {self.position}/{len(self.text)} chars ({percent}%) @ {WPM} WPM"

    def run(self):
        self._worker.start()
        listener = keyboard.Listener(on_press=self.on_press, on_release=self.on_release)
        listener.start()
        try:
            while not self._quit.is_set():
                blocked = find_blocked_process()
                if blocked:
                    self.shutdown(f"assessment environment detected: {blocked}")
                    break
                print("\r" + self.status_line().ljust(70), end="", flush=True)
                if self.state == DONE:
                    break
                time.sleep(0.2)
        except KeyboardInterrupt:
            self.shutdown("interrupted")
        finally:
            listener.stop()
            self._quit.set()
            print("\r" + self.status_line().ljust(70))
            if self.stop_reason:
                print(f"Stopped: {self.stop_reason}")


def find_blocked_process():
    for proc in psutil.process_iter(["name"]):
        name = (proc.info.get("name") or "").lower()
        if name in BLOCKED_PROCESSES:
            return name
    return None


def main():
    if len(sys.argv) != 2:
        print("usage: python paced_typer.py <file-to-type>")
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as handle:
        text = handle.read()
    blocked = find_blocked_process()
    if blocked:
        print(f"Not starting: assessment environment detected ({blocked}).")
        sys.exit(1)
    print("Focus the target window, then press Alt+P to start. Alt+O pauses, Alt+P resumes.")
    PacedTyper(text).run()


if __name__ == "__main__":
    main()
