from __future__ import annotations

import ctypes
import hashlib
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
MODEL_NAME = "yolo26n_csgo_20260727-231745.pt"
MODEL_URL = (
    "https://huggingface.co/fvossel/csgo-player-detection/resolve/main/"
    + MODEL_NAME
)
MODEL_PATH = APP_DIR / "models" / MODEL_NAME
SETTINGS_PATH = APP_DIR / "settings.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    "sensitivity": 2.0,
    "m_yaw": 0.022,
    "m_pitch": 0.022,
    "horizontal_fov_degrees": 106.0,
    "aim_gain": 0.30,
    "max_step_counts": 18,
    "max_fov_pixels": 250,
    "confidence": 0.25,
    "target_mode": "head_priority",
    "target_side": "all",
}

# Win32 constants and input structures. This uses ordinary SendInput only;
# there is no driver, injection into the game process, or anti-cheat bypass.
VK_LBUTTON = 0x01
VK_F5 = 0x74
VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_Q = 0x51
VK_ESCAPE = 0x1B
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", INPUT_UNION)]


def load_settings() -> dict[str, Any]:
    if not SETTINGS_PATH.exists():
        SETTINGS_PATH.write_text(
            json.dumps(DEFAULT_SETTINGS, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return DEFAULT_SETTINGS.copy()
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        settings = DEFAULT_SETTINGS.copy()
        settings.update(data)
        return settings
    except Exception as exc:
        print(f"settings.json could not be read: {exc}")
        print("Using default settings.")
        return DEFAULT_SETTINGS.copy()


def download_model() -> None:
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1_000_000:
        print(f"Model already exists: {MODEL_PATH.name}")
        return

    temp_path = MODEL_PATH.with_suffix(MODEL_PATH.suffix + ".part")
    print("Downloading the public CS2 head/body detection model...")
    request = urllib.request.Request(
        MODEL_URL,
        headers={"User-Agent": "CS2-Offline-Head-Assist/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temp_path.open("wb") as out:
            total_header = response.headers.get("Content-Length")
            total = int(total_header) if total_header and total_header.isdigit() else 0
            downloaded = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if total:
                    percent = min(100, downloaded * 100 // total)
                    print(f"\rModel download: {percent}%", end="", flush=True)
        print()
        if temp_path.stat().st_size < 1_000_000:
            raise RuntimeError("The downloaded file is too small; the model was not downloaded correctly.")
        temp_path.replace(MODEL_PATH)
        print("Model downloaded.")
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def get_async_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def send_relative_mouse(dx: int, dy: int) -> bool:
    if dx == 0 and dy == 0:
        return True
    event = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(
            dx=int(dx),
            dy=int(dy),
            mouseData=0,
            dwFlags=MOUSEEVENTF_MOVE,
            time=0,
            dwExtraInfo=0,
        ),
    )
    sent = ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))
    return sent == 1


def get_foreground_pid() -> int | None:
    hwnd = ctypes.windll.user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = ctypes.c_ulong(0)
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) if pid.value else None

def get_cs2_process_state(psutil: Any) -> tuple[int | None, bool, str]:
    """Return (pid, has_insecure_flag, status). Fail closed on uncertainty."""
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name != "cs2.exe":
                continue
            cmdline = proc.info.get("cmdline") or []
            args = [str(arg).lower() for arg in cmdline]
            insecure = "-insecure" in args
            if insecure:
                return int(proc.info["pid"]), True, "insecure"
            return int(proc.info["pid"]), True, "ok"
        except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.ZombieProcess):
            continue
    return None, True, "not_found"

def angle_to_mouse_counts(
    dx_pixels: float,
    dy_pixels: float,
    monitor_width: int,
    settings: dict[str, Any],
) -> tuple[int, int]:
    hfov = float(settings["horizontal_fov_degrees"])
    focal = monitor_width / (2.0 * math.tan(math.radians(hfov) / 2.0))
    yaw_deg = math.degrees(math.atan(dx_pixels / focal))
    pitch_deg = math.degrees(math.atan(dy_pixels / focal))

    sensitivity = max(0.01, float(settings["sensitivity"]))
    m_yaw = max(0.0001, float(settings["m_yaw"]))
    m_pitch = max(0.0001, float(settings["m_pitch"]))
    gain = max(0.01, min(1.0, float(settings["aim_gain"])))

    mx = yaw_deg / (sensitivity * m_yaw) * gain
    my = pitch_deg / (sensitivity * m_pitch) * gain
    limit = max(1, int(settings["max_step_counts"]))
    mx = max(-limit, min(limit, mx))
    my = max(-limit, min(limit, my))
    return int(round(mx)), int(round(my))


def label_side(label: str) -> str:
    label = label.lower()
    if label.startswith("ct_"):
        return "ct"
    if label.startswith("t_"):
        return "t"
    return "unknown"


def choose_target(detections: list[dict[str, Any]], mode: str, side: str, max_radius: float):
    eligible = []
    for item in detections:
        label = item["label"].lower()
        if side != "all" and label_side(label) != side:
            continue
        if not (label.endswith("_head") or label.endswith("_body")):
            continue
        dx = item["cx"] - 320.0
        dy = item["cy"] - 320.0
        distance = math.hypot(dx, dy)
        if distance <= max_radius:
            item["distance"] = distance
            eligible.append(item)

    heads = [item for item in eligible if item["label"].lower().endswith("_head")]
    bodies = [item for item in eligible if item["label"].lower().endswith("_body")]

    # Head priority: use the closest visible head; only fall back to a body
    # when no suitable head is detected in the configured FOV radius.
    if mode == "head_priority":
        pool = heads if heads else bodies
    elif mode == "head_only":
        pool = heads
    else:
        pool = bodies
    return min(pool, key=lambda item: item["distance"]) if pool else None


def main() -> int:
    if os.name != "nt":
        print("This package is for Windows 10/11 only.")
        return 1

    settings = load_settings()
    try:
        download_model()
        import cv2
        import mss
        import numpy as np
        import psutil
        import torch
        from ultralytics import YOLO
    except Exception as exc:
        print(f"Startup error: {exc}")
        return 1

    print("Loading the CS2 detection model...")
    try:
        model = YOLO(str(MODEL_PATH))
    except Exception as exc:
        print(f"Could not load model: {exc}")
        return 1

    names = model.names
    print("Model classes:")
    for class_id, class_name in names.items():
        print(f"  {class_id}: {class_name}")

    cuda_available = torch.cuda.is_available()
    device = 0 if cuda_available else "cpu"
    if cuda_available:
        print(f"GPU: {torch.cuda.get_device_name(0)}")
    else:
        print("CUDA is unavailable; using CPU. Inference may be slower.")

    print("\nOFFLINE ONLY: mouse movement is unlocked only when the foreground CS2 process has -insecure.")
    print("Hold LEFT MOUSE BUTTON to activate head-priority tracking.")
    print("F5 = head priority, F6 = body only, F7 = CT targets, F8 = T targets, F9 = all teams, Q/ESC = quit.\n")

    previous_keys: dict[int, bool] = {}

    def key_pressed_once(vk: int) -> bool:
        down = get_async_down(vk)
        was_down = previous_keys.get(vk, False)
        previous_keys[vk] = down
        return down and not was_down

    mode = str(settings.get("target_mode", "head_priority"))
    if mode not in {"head_priority", "head_only", "body_only"}:
        mode = "head_priority"
    side = str(settings.get("target_side", "all")).lower()
    if side not in {"ct", "t", "all"}:
        side = "all"

    window_name = "CS2 Offline Head Assist - Q to quit"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 640, 640)

    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            width = int(monitor["width"])
            height = int(monitor["height"])
            if width < 640 or height < 640:
                raise RuntimeError(f"Primary monitor {width}x{height} is smaller than 640x640.")
            left = int(monitor["left"]) + (width - 640) // 2
            top = int(monitor["top"]) + (height - 640) // 2
            region = {"left": left, "top": top, "width": 640, "height": 640}

            # Keep the preview outside the central capture crop on common displays.
            preview_x = max(0, int(monitor["left"]) + width - 640)
            preview_y = max(0, int(monitor["top"]) + height - 640)
            cv2.moveWindow(window_name, preview_x, preview_y)
            try:
                cv2.setWindowProperty(window_name, cv2.WND_PROP_TOPMOST, 1)
            except Exception:
                pass

            cached_pid: int | None = None
            cached_insecure = False
            cached_status = "CS2 not found"
            last_process_check = 0.0
            last_mouse_send_ok = True

            while True:
                now = time.monotonic()
                if now - last_process_check >= 0.5:
                    cached_pid, cached_insecure, cached_status = get_cs2_process_state(psutil)
                    last_process_check = now

                raw = np.asarray(sct.grab(region))
                frame = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
                try:
                    results = model.track(
                        frame,
                        persist=True,
                        tracker="bytetrack.yaml",
                        imgsz=640,
                        conf=float(settings["confidence"]),
                        iou=0.50,
                        device=device,
                        verbose=False,
                    )
                except Exception as exc:
                    print(f"Inference error: {exc}")
                    break

                result = results[0]
                annotated = frame.copy()
                detections: list[dict[str, Any]] = []
                boxes = result.boxes
                if boxes is not None:
                    for index, box in enumerate(boxes):
                        class_id = int(box.cls.item())
                        label = str(names.get(class_id, class_id)).lower()
                        if label == "none":
                            continue
                        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                        conf = float(box.conf.item())
                        track_id = None
                        if boxes.id is not None and index < len(boxes.id):
                            track_id = int(boxes.id[index].item())
                        item = {
                            "label": label,
                            "x1": x1,
                            "y1": y1,
                            "x2": x2,
                            "y2": y2,
                            "cx": (x1 + x2) / 2.0,
                            "cy": (y1 + y2) / 2.0,
                            "conf": conf,
                            "track_id": track_id,
                        }
                        detections.append(item)
                        cv2.rectangle(annotated, (x1, y1), (x2, y2), (70, 190, 70), 1)
                        tag = f"{label} {conf:.2f}"
                        if track_id is not None:
                            tag += f" ID:{track_id}"
                        cv2.putText(
                            annotated, tag, (x1, max(18, y1 - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.42, (70, 220, 70), 1, cv2.LINE_AA,
                        )

                selected = choose_target(
                    detections,
                    mode,
                    side,
                    float(settings["max_fov_pixels"]),
                )
                lmb_down = get_async_down(VK_LBUTTON)
                foreground_pid = get_foreground_pid()
                game_is_focused = cached_pid is not None and foreground_pid == cached_pid
                input_allowed = cached_insecure and game_is_focused
                status = cached_status
                if cached_insecure and not game_is_focused:
                    status = "-insecure OK; click CS2 to focus it"

                # The assist only reacts while LMB is held, and only if CS2 is
                # foregrounded and its process command line contains -insecure.
                if lmb_down and selected is not None and input_allowed:
                    dx = selected["cx"] - 320.0
                    dy = selected["cy"] - 320.0
                    mx, my = angle_to_mouse_counts(dx, dy, width, settings)
                    if abs(dx) >= 3.0 or abs(dy) >= 3.0:
                        last_mouse_send_ok = send_relative_mouse(mx, my)
                    else:
                        last_mouse_send_ok = True

                # Crosshair reference in the center of the captured 640x640 crop.
                cv2.drawMarker(annotated, (320, 320), (255, 255, 255), cv2.MARKER_CROSS, 18, 1)
                if selected is not None:
                    target_x = int(round(selected["cx"]))
                    target_y = int(round(selected["cy"]))
                    cv2.line(annotated, (320, 320), (target_x, target_y), (0, 180, 255), 2)
                    cv2.circle(annotated, (target_x, target_y), 8, (0, 0, 255), 2)
                    target_label = selected["label"].upper()
                    if selected["track_id"] is not None:
                        target_label += f" ID:{selected['track_id']}"
                    cv2.putText(
                        annotated, f"TARGET: {target_label}", (10, 52),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 180, 255), 2, cv2.LINE_AA,
                    )
                else:
                    cv2.putText(
                        annotated, "TARGET: none in FOV", (10, 52),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 180, 255), 1, cv2.LINE_AA,
                    )

                mode_label = {"head_priority": "HEAD PRIORITY", "head_only": "HEAD ONLY", "body_only": "BODY ONLY"}[mode]
                lmb_text = "LMB: ACTIVE" if lmb_down and input_allowed else "HOLD LMB: aim assist"
                if lmb_down and not input_allowed:
                    lmb_text = "LOCKED: launch CS2 with -insecure and focus game"
                elif lmb_down and selected is None:
                    lmb_text = "NO TARGET IN FOV"
                cv2.putText(
                    annotated, f"{mode_label} | TEAM: {side.upper()} | {lmb_text}", (10, 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA,
                )
                cv2.putText(
                    annotated, status[:78], (10, 625),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.40, (220, 220, 220), 1, cv2.LINE_AA,
                )
                if not last_mouse_send_ok and lmb_down:
                    cv2.putText(
                        annotated, "Windows did not accept SendInput", (10, 600),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 255), 1, cv2.LINE_AA,
                    )

                cv2.imshow(window_name, annotated)
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")):
                    break

                if key_pressed_once(VK_F5):
                    mode = "head_priority"
                if key_pressed_once(VK_F6):
                    mode = "body_only"
                if key_pressed_once(VK_F7):
                    side = "ct"
                if key_pressed_once(VK_F8):
                    side = "t"
                if key_pressed_once(VK_F9):
                    side = "all"

    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"Runtime error: {exc}")
        return 1
    finally:
        cv2.destroyAllWindows()

    print("Tracker stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
