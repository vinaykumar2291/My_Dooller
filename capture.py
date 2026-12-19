"""DPI-aware multi-monitor screenshot capture, WinRT OCR, and text-friendly JPEG compression."""

from __future__ import annotations

import asyncio
import base64
import ctypes
import io
import sys
import time
from pathlib import Path
from typing import Any, Callable

import mss
from PIL import Image, ImageEnhance, ImageOps

DEFAULT_MAX_WIDTH = 1600
MIN_TEXT_WIDTH = 1280
DEFAULT_JPEG_QUALITY = 85
DEFAULT_HIDE_DELAY_MS = 200

_dpi_initialized = False


class ScreenCaptureError(RuntimeError):
    """Raised when capturing the screen fails."""


def _open_mss():
    """Return an mss screen-grabber context manager across mss 9.x and 10.x."""
    factory = getattr(mss, "MSS", None) or getattr(mss, "mss")
    return factory()


def enable_dpi_awareness() -> bool:
    """Make this process per-monitor DPI aware on Windows so captures use physical pixels."""
    global _dpi_initialized
    if sys.platform != "win32":
        return False
    if _dpi_initialized:
        return True
    try:
        shcore = getattr(ctypes.windll, "shcore", None)
        if shcore is not None and shcore.SetProcessDpiAwareness(2) in (0, -2147024891):
            _dpi_initialized = True
            return True
    except Exception:
        pass
    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            _dpi_initialized = True
            return True
    except Exception:
        pass
    return False


def get_reference_point() -> tuple[int, int] | None:
    """Return the center of the foreground window (or cursor) in screen coordinates."""
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if hwnd and user32.IsWindow(hwnd):
            rect = (ctypes.c_long * 4)()
            if user32.GetWindowRect(hwnd, rect):
                left, top, right, bottom = rect[0], rect[1], rect[2], rect[3]
                if right > left and bottom > top and left > -30000 and top > -30000:
                    return ((left + right) // 2, (top + bottom) // 2)
        pt = (ctypes.c_long * 2)()
        if user32.GetCursorPos(pt):
            return (int(pt[0]), int(pt[1]))
    except Exception:
        pass
    return None


def pick_monitor(
    monitors: list[dict[str, Any]],
    target_point: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Choose the monitor containing target_point, falling back to primary monitor."""
    if not monitors:
        raise ScreenCaptureError("No display monitors detected.")
    primary = monitors[1] if len(monitors) > 1 else monitors[0]
    if target_point is None:
        return primary

    px, py = target_point
    candidates = monitors[1:] if len(monitors) > 1 else monitors
    for mon in candidates:
        left = int(mon.get("left", 0))
        top = int(mon.get("top", 0))
        width = int(mon.get("width", 0))
        height = int(mon.get("height", 0))
        if left <= px < left + width and top <= py < top + height:
            return mon
    return primary


async def _recognize_image_winrt(image: Image.Image) -> str:
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    rgba = image.convert("RGBA") if image.mode != "RGBA" else image
    width, height = rgba.size
    raw_bytes = rgba.tobytes()

    writer = None
    buf = None
    bitmap = None
    engine = None
    result = None
    try:
        writer = DataWriter()
        writer.write_bytes(raw_bytes)
        buf = writer.detach_buffer()
        bitmap = SoftwareBitmap.create_copy_from_buffer(buf, BitmapPixelFormat.RGBA8, width, height)

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            return ""

        result = await engine.recognize_async(bitmap)
        lines = [line.text.strip() for line in result.lines if line.text and line.text.strip()]
        return "\n".join(lines)
    finally:
        result = None
        engine = None
        bitmap = None
        buf = None
        writer = None


_OCR_QUEUE: Any = None
_OCR_LOCK: Any = None


def _ensure_ocr_worker():
    global _OCR_QUEUE, _OCR_LOCK
    import queue
    import threading

    if _OCR_LOCK is None:
        _OCR_LOCK = threading.Lock()
    with _OCR_LOCK:
        if _OCR_QUEUE is not None:
            return _OCR_QUEUE
        q: queue.Queue = queue.Queue()

        def _worker_loop() -> None:
            ole32 = getattr(getattr(ctypes, "windll", None), "ole32", None)
            if ole32 is not None:
                try:
                    ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED once for daemon life
                except Exception:
                    pass
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            while True:
                img, done_ev, box = q.get()
                try:
                    box[0] = loop.run_until_complete(_recognize_image_winrt(img))
                except Exception:
                    box[0] = ""
                finally:
                    done_ev.set()

        t = threading.Thread(target=_worker_loop, name="WinRTOCRWorker", daemon=True)
        t.start()
        _OCR_QUEUE = q
        return q


def _run_winrt_in_mta(image: Image.Image) -> str:
    import threading

    q = _ensure_ocr_worker()
    done_ev = threading.Event()
    box: list[str] = [""]
    q.put((image, done_ev, box))
    done_ev.wait(timeout=8.0)
    return box[0]


def extract_screen_text(image: Image.Image) -> str:
    """Extract text from a PIL image using persistent daemon Windows WinRT OCR."""
    if sys.platform != "win32":
        return ""
    try:
        return _run_winrt_in_mta(image)
    except Exception:
        return ""


def ocr_text_from_data_url(image_data_url: str) -> str:
    """Decode a base64 JPEG/PNG data URL and extract text via WinRT OCR."""
    if "," not in image_data_url:
        return ""
    try:
        raw = base64.b64decode(image_data_url.split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as img:
            return extract_screen_text(img)
    except Exception:
        return ""


def compress_image_to_jpeg(
    image: Image.Image,
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
) -> bytes:
    """Resize, lightly enhance text contrast/sharpness, and encode as JPEG."""
    rgb_image = image.convert("RGB") if image.mode != "RGB" else image

    if max_width > 0 and rgb_image.width > max_width:
        scale = max_width / float(rgb_image.width)
        target_height = max(1, int(round(rgb_image.height * scale)))
        rgb_image = rgb_image.resize((max_width, target_height), Image.Resampling.LANCZOS)

    # Lightly stretch contrast and sharpen so small quiz/code text stays legible.
    enhanced = ImageOps.autocontrast(rgb_image, cutoff=0.5)
    enhanced = ImageEnhance.Sharpness(enhanced).enhance(1.25)

    buffer = io.BytesIO()
    enhanced.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def encode_jpeg_data_url(jpeg_bytes: bytes) -> str:
    """Encode raw JPEG bytes as a base64 data URL."""
    encoded = base64.b64encode(jpeg_bytes).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _grab_screen_image(
    delay_ms: int = 0,
    before_capture: Callable[[], None] | None = None,
    monitor: str = "active",
) -> Image.Image:
    if before_capture is not None:
        before_capture()

    if delay_ms > 0:
        time.sleep(delay_ms / 1000.0)

    enable_dpi_awareness()
    try:
        with _open_mss() as sct:
            point = get_reference_point() if monitor == "active" else None
            target = pick_monitor(list(sct.monitors), point)
            raw = sct.grab(target)
            return Image.frombytes("RGB", raw.size, raw.rgb)
    except Exception as exc:
        raise ScreenCaptureError(f"Failed to capture screen: {exc}") from exc


def capture_screen_bytes(
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    delay_ms: int = 0,
    before_capture: Callable[[], None] | None = None,
    monitor: str = "active",
) -> bytes:
    """Capture the active (or primary) monitor, resize/enhance, and return JPEG bytes."""
    image = _grab_screen_image(delay_ms=delay_ms, before_capture=before_capture, monitor=monitor)
    try:
        return compress_image_to_jpeg(image, max_width=max_width, quality=quality)
    except Exception as exc:
        raise ScreenCaptureError(f"Failed to process captured screenshot: {exc}") from exc


def capture_screen_data_url(
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    delay_ms: int = DEFAULT_HIDE_DELAY_MS,
    before_capture: Callable[[], None] | None = None,
    monitor: str = "active",
) -> str:
    """Capture the active (or primary) monitor and return a base64 JPEG data URL."""
    jpeg_bytes = capture_screen_bytes(
        max_width=max_width,
        quality=quality,
        delay_ms=delay_ms,
        before_capture=before_capture,
        monitor=monitor,
    )
    return encode_jpeg_data_url(jpeg_bytes)


def capture_screen_payload(
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    delay_ms: int = DEFAULT_HIDE_DELAY_MS,
    before_capture: Callable[[], None] | None = None,
    monitor: str = "active",
) -> tuple[str, str]:
    """Capture the active monitor once and return (jpeg_data_url, winrt_ocr_text)."""
    image = _grab_screen_image(delay_ms=delay_ms, before_capture=before_capture, monitor=monitor)
    ocr_text = extract_screen_text(image)
    try:
        jpeg_bytes = compress_image_to_jpeg(image, max_width=max_width, quality=quality)
    except Exception as exc:
        raise ScreenCaptureError(f"Failed to process captured screenshot: {exc}") from exc
    return encode_jpeg_data_url(jpeg_bytes), ocr_text


def capture_primary_screen_bytes(
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    delay_ms: int = 0,
    before_capture: Callable[[], None] | None = None,
) -> bytes:
    """Capture the primary monitor and return JPEG bytes."""
    return capture_screen_bytes(
        max_width=max_width,
        quality=quality,
        delay_ms=delay_ms,
        before_capture=before_capture,
        monitor="primary",
    )


def capture_primary_screen_data_url(
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    delay_ms: int = DEFAULT_HIDE_DELAY_MS,
    before_capture: Callable[[], None] | None = None,
) -> str:
    """Capture the primary monitor and return a base64 JPEG data URL."""
    return capture_screen_data_url(
        max_width=max_width,
        quality=quality,
        delay_ms=delay_ms,
        before_capture=before_capture,
        monitor="primary",
    )


def save_screenshot(
    output_path: str | Path,
    max_width: int = DEFAULT_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
    delay_ms: int = 0,
    before_capture: Callable[[], None] | None = None,
) -> Path:
    """Capture the primary monitor and write the compressed JPEG to disk."""
    target = Path(output_path)
    jpeg_bytes = capture_primary_screen_bytes(
        max_width=max_width,
        quality=quality,
        delay_ms=delay_ms,
        before_capture=before_capture,
    )
    target.write_bytes(jpeg_bytes)
    return target


def is_light_background_image(image: Image.Image) -> bool:
    sample = image.convert("L").resize((32, 32), Image.Resampling.BILINEAR)
    pixels = sample.tobytes()
    if not pixels:
        return False
    return (sum(pixels) / float(len(pixels))) >= 128.0


def is_light_background_data_url(image_data_url: str) -> bool | None:
    if "," not in image_data_url:
        return None
    try:
        raw = base64.b64decode(image_data_url.split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as img:
            return is_light_background_image(img)
    except Exception:
        return None


def detect_screen_is_light(rect: tuple[int, int, int, int] | None = None) -> bool | None:
    try:
        enable_dpi_awareness()
        with _open_mss() as sct:
            if rect is not None and rect[2] > 0 and rect[3] > 0:
                region = {"left": int(rect[0]), "top": int(rect[1]), "width": int(rect[2]), "height": int(rect[3])}
            else:
                region = pick_monitor(list(sct.monitors), get_reference_point())
            raw = sct.grab(region)
            img = Image.frombytes("RGB", raw.size, raw.rgb)
            return is_light_background_image(img)
    except Exception:
        return None
