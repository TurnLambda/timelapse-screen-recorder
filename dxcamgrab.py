# -*- coding: utf-8 -*-
"""DXGI Desktop Duplication with system/DXGI topology validation."""
import time
import numpy as np
from PIL import Image, ImageDraw
try:
    import win32gui
except Exception:
    win32gui = None

import monitors as _monitors

try:
    import dxcam
except Exception as exc:
    dxcam = None
    _IMPORT_ERROR = str(exc)
else:
    _IMPORT_ERROR = ""

# Resolve legacy Chinese API names without embedding locale-sensitive identifiers.
_get_monitors = _monitors.__dict__["\u53d6\u663e\u793a\u5668"]
_sort_monitors = _monitors.__dict__["\u6392\u5e8f\u663e\u793a\u5668"]
_compare_topology = _monitors.__dict__["\u6bd4\u8f83\u663e\u793a\u5668\u62d3\u6251"]
_normalize_name = _monitors._normalize_name


class DXGIGrabber(object):
    def __init__(self, overlay_cursor=True):
        self.overlay_cursor = bool(overlay_cursor)
        self.available = False
        self.error = ""
        self.cameras = {}
        self.outputs = {}
        self.last_frames = {}
        self.monitors = []
        self.cursor_image, self.cursor_hotspot = self._make_cursor_image()

    @staticmethod
    def _adapter_count():
        if dxcam is None:
            return 0
        try:
            text = dxcam.device_info() or ""
            count = sum(1 for line in text.splitlines() if line.strip().startswith("Device["))
            return max(1, count)
        except Exception:
            return 1

    @staticmethod
    def _output_metadata():
        result = {}
        if dxcam is None:
            return result
        try:
            raw = dxcam.get_output_metadata() or {}
            for name, value in raw.items():
                result[_normalize_name(name)] = value
        except Exception:
            pass
        return result

    def init(self):
        if dxcam is None:
            self.error = "dxcam unavailable: %s" % _IMPORT_ERROR
            return False
        try:
            self.monitors = _sort_monitors(_get_monitors())
            if not self.monitors or any(m.get("error") for m in self.monitors):
                self.error = "Windows monitor enumeration failed"
                return False

            metadata = self._output_metadata()
            for device_idx in range(self._adapter_count()):
                for output_idx in range(16):
                    try:
                        cam = dxcam.create(
                            device_idx=device_idx,
                            output_idx=output_idx,
                            output_color="RGB",
                        )
                    except (IndexError, ValueError):
                        break
                    except Exception:
                        break
                    if cam is None:
                        break

                    output = getattr(cam, "_output", None)
                    desc = getattr(output, "desc", None)
                    name = _normalize_name(getattr(output, "devicename", ""))
                    if not output or not desc or not name:
                        try:
                            cam.release()
                        except Exception:
                            pass
                        continue
                    if not bool(getattr(output, "attached_to_desktop", True)):
                        try:
                            cam.release()
                        except Exception:
                            pass
                        continue
                    if name in self.cameras:
                        try:
                            cam.release()
                        except Exception:
                            pass
                        self.error = "Duplicate DXGI output: %s" % name
                        self.close()
                        return False

                    rect = desc.DesktopCoordinates
                    resolution = tuple(getattr(output, "resolution", ()) or ())
                    if len(resolution) < 2:
                        surface = tuple(getattr(output, "surface_size", ()) or ())
                        resolution = surface
                    meta = metadata.get(name) or []
                    self.cameras[name] = cam
                    self.outputs[name] = {
                        "name": name,
                        "x": int(rect.left),
                        "y": int(rect.top),
                        "w": int(resolution[0]) if len(resolution) >= 2 else int(rect.right - rect.left),
                        "h": int(resolution[1]) if len(resolution) >= 2 else int(rect.bottom - rect.top),
                        "rotation": int(getattr(output, "rotation_angle", 0) or 0),
                        "adapter": str(meta[0]) if len(meta) > 0 else "",
                        "primary": bool(meta[1]) if len(meta) > 1 else False,
                        "device_idx": device_idx,
                        "output_idx": output_idx,
                        "attached_to_desktop": True,
                    }
                    self.last_frames[name] = None

            if not self.cameras:
                self.error = "No usable DXGI output found"
                return False

            errors = _compare_topology(self.monitors, list(self.outputs.values()))
            if errors:
                self.error = "Display topology mismatch (Windows vs DXGI): " + "; ".join(errors[:4])
                self.close()
                return False
            self.available = True
            self.error = ""
            return True
        except Exception as exc:
            self.error = str(exc)
            self.close()
            return False

    @staticmethod
    def _make_cursor_image():
        scale = 4
        w, h = 28 * scale, 40 * scale
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        points = [(3, 3), (3, 31), (10, 25), (16, 38), (23, 35), (17, 22), (28, 22)]
        pts = [(x * scale, y * scale) for x, y in points]
        shadow = [(x + 2 * scale, y + 2 * scale) for x, y in pts]
        d.polygon(shadow, fill=(0, 0, 0, 110))
        d.polygon(pts, fill=(255, 255, 255, 255), outline=(10, 14, 22, 255), width=2 * scale)
        canvas = canvas.resize((28, 40), Image.LANCZOS)
        return canvas, (3, 3)

    def _overlay_cursor(self, img, bbox):
        if not self.overlay_cursor or win32gui is None or self.cursor_image is None:
            return img
        try:
            flags, _hcur, (x, y) = win32gui.GetCursorInfo()
            if not flags:
                return img
            hx, hy = self.cursor_hotspot
            px = int(x - bbox[0] - hx)
            py = int(y - bbox[1] - hy)
            dx, dy = max(0, px), max(0, py)
            sx, sy = max(0, -px), max(0, -py)
            cw = min(self.cursor_image.width - sx, img.width - dx)
            ch = min(self.cursor_image.height - sy, img.height - dy)
            if cw <= 0 or ch <= 0:
                return img
            cursor = self.cursor_image.crop((sx, sy, sx + cw, sy + ch))
            img.paste(cursor, (dx, dy), cursor)
            cursor.close()
            return img
        except Exception:
            return img

    def _camera_for(self, bbox):
        b = tuple(int(v) for v in bbox[:4])
        for monitor in self.monitors:
            mb = (
                int(monitor["x"]), int(monitor["y"]),
                int(monitor["x"] + monitor["w"]), int(monitor["y"] + monitor["h"]),
            )
            if mb != b:
                continue
            name = _normalize_name(monitor.get("name", ""))
            if name in self.cameras:
                return name, mb
            raise OSError("DXGI output not found for %s" % name)

        # No resolution/geometry guessing: selecting the wrong identical monitor is worse.
        raise OSError("No monitor matches recording rectangle: %s" % str(b))

    def grab_bbox(self, bbox):
        name, mb = self._camera_for(bbox)
        cam = self.cameras[name]
        frame = None
        last_error = None
        try:
            frame = cam.grab()
        except Exception as exc:
            last_error = exc
        if frame is None and self.last_frames.get(name) is None:
            for _ in range(4):
                time.sleep(0.04)
                try:
                    frame = cam.grab()
                except Exception as exc:
                    last_error = exc
                    continue
                if frame is not None:
                    break
        if frame is None:
            frame = self.last_frames.get(name)
        if frame is None:
            raise OSError("DXGI returned no frame%s" % ((": %s" % last_error) if last_error else ""))
        arr = np.array(frame, copy=True)
        self.last_frames[name] = arr
        img = Image.fromarray(arr).convert("RGB")
        ox, oy = int(bbox[0] - mb[0]), int(bbox[1] - mb[1])
        cw, ch = int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
        if (ox, oy, cw, ch) != (0, 0, img.width, img.height):
            img = img.crop((ox, oy, ox + cw, oy + ch))
        return self._overlay_cursor(img, bbox)

    def invalidate(self):
        return None

    def close(self):
        for cam in self.cameras.values():
            try:
                cam.release()
            except Exception:
                pass
        self.cameras.clear()
        self.last_frames.clear()
        self.outputs.clear()
        self.available = False
