"""Sinais de imagem: movimento da gameplay, flashes/explosões, cortes de cena (PySceneDetect),
reação na webcam e amostras de rosto para localizar a webcam.

Uma única passada em streaming, com quadros pequenos (320 px, 4 fps). Em vez de guardar
quadros, guardamos só o movimento numa grade 8×8 por quadro — dá para calcular depois o
movimento dentro e fora da webcam sem reler o vídeo.
"""
from __future__ import annotations

import numpy as np

from .audio_signals import rolling_median, squash
from .ingest import VideoInfo, iter_frames
from .webcam import face_key

MAX_EDGE_KEYS = 48   # limita a memória: só as posições de rosto mais frequentes

GRID = 8
FACE_EVERY_S = 2.0


def _face_detector():
    import cv2

    front = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    prof = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
    return front, prof


def _detect_faces(gray, front, prof):
    import cv2

    h, w = gray.shape
    big = cv2.resize(gray, (w * 2, h * 2), interpolation=cv2.INTER_LINEAR)
    big = cv2.equalizeHist(big)
    out = []
    for det in (front, prof):
        faces = det.detectMultiScale(big, scaleFactor=1.1, minNeighbors=6, minSize=(36, 36))
        for (x, y, fw, fh) in faces:
            out.append([x / (2 * w), y / (2 * h), fw / (2 * w), fh / (2 * h)])
        if out:
            break
    return out


class _CutDetector:
    """Usa o ContentDetector do PySceneDetect quadro a quadro; se a API mudar, cai num
    detector equivalente (diferença de HSV) para não travar a análise."""

    def __init__(self, fps: float):
        self.fps = fps
        self.det = None
        self.prev_hsv = None
        try:
            from scenedetect.detectors import ContentDetector

            self.det = ContentDetector(threshold=27.0, min_scene_len=max(2, int(fps)))
            self.backend = "pyscenedetect"
        except Exception:
            self.backend = "hsv-fallback"

    def __call__(self, idx: int, rgb: np.ndarray) -> bool:
        import cv2

        bgr = rgb[:, :, ::-1].copy()
        if self.det is not None:
            try:
                return bool(self.det.process_frame(idx, bgr))
            except TypeError:
                try:
                    from scenedetect import FrameTimecode

                    return bool(self.det.process_frame(FrameTimecode(idx, self.fps), bgr))
                except Exception:
                    self.det = None
                    self.backend = "hsv-fallback"
            except Exception:
                self.det = None
                self.backend = "hsv-fallback"
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
        cut = self.prev_hsv is not None and np.abs(hsv - self.prev_hsv).mean() > 30
        self.prev_hsv = hsv
        return bool(cut)


def scan_video(info: VideoInfo, fps: float, width: int, limit: float | None) -> dict:
    """Passada única: grade de movimento, brilho, cortes, rostos."""
    import cv2

    front, prof = _face_detector()
    cuts = _CutDetector(fps)
    grid_motion, brightness, cut_flags, faces = [], [], [], []
    # Bordas somadas por posição do rosto: a moldura da webcam fica parada e "acende";
    # as bordas da gameplay mudam o tempo todo e viram ruído. Usado para medir a webcam.
    edge_acc: dict[tuple[int, int], list] = {}
    prev = None
    next_face_t = 0.0
    for i, (t, rgb) in enumerate(iter_frames(info, fps, width, limit)):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        brightness.append(float(gray.mean()))
        if prev is None:
            grid_motion.append(np.zeros((GRID, GRID), np.float32))
        else:
            diff = cv2.absdiff(gray, prev).astype(np.float32)
            h, w = diff.shape
            g = diff[: h - h % GRID, : w - w % GRID].reshape(GRID, h // GRID, GRID, w // GRID).mean(axis=(1, 3))
            grid_motion.append(g)
        prev = gray
        cut_flags.append(cuts(i, rgb))
        if t >= next_face_t:
            boxes = _detect_faces(gray, front, prof)
            faces.append({"t": round(t, 2), "boxes": boxes})
            next_face_t = t + FACE_EVERY_S
            if boxes:
                edges = cv2.Canny(gray, 60, 150) > 0
                for k in {face_key(b) for b in boxes}:
                    if k not in edge_acc and len(edge_acc) >= MAX_EDGE_KEYS:
                        del edge_acc[min(edge_acc, key=lambda kk: edge_acc[kk][1])]
                    acc = edge_acc.setdefault(k, [np.zeros(gray.shape, np.uint16), 0])
                    acc[0] += edges
                    acc[1] += 1
    return {
        "fps": fps,
        "grid_motion": np.array(grid_motion, np.float32),
        "brightness": np.array(brightness, np.float32),
        "cuts": np.array(cut_flags, bool),
        "faces": faces,
        "cut_backend": cuts.backend,
        "edges": {
            "keys": np.array(list(edge_acc.keys()), np.int32).reshape(-1, 2),
            "sums": (np.stack([v[0] for v in edge_acc.values()]) if edge_acc
                     else np.zeros((0, 1, 1), np.uint16)),
            "counts": np.array([v[1] for v in edge_acc.values()], np.int32),
        },
    }


def _cells_mask(box: dict | None) -> np.ndarray:
    """Máscara 8×8 das células cobertas pela webcam (coordenadas normalizadas)."""
    m = np.zeros((GRID, GRID), bool)
    if not box:
        return m
    x0, y0 = int(box["x"] * GRID), int(box["y"] * GRID)
    x1 = int(np.ceil((box["x"] + box["w"]) * GRID))
    y1 = int(np.ceil((box["y"] + box["h"]) * GRID))
    m[max(0, y0):min(GRID, y1), max(0, x0):min(GRID, x1)] = True
    return m


def per_second_visual(scan: dict, n_seconds: int, webcam: dict | None) -> dict:
    fps = scan["fps"]
    gm = scan["grid_motion"]
    mask = _cells_mask(webcam)
    full_cam = webcam is not None and webcam.get("tipo") == "tela_cheia"
    if len(gm):
        game = gm[:, ~mask].mean(axis=1) if (~mask).any() else gm.mean(axis=(1, 2))
        cam = gm[:, mask].mean(axis=1) if mask.any() else np.zeros(len(gm))
    else:
        game = cam = np.zeros(0)
    bright = scan["brightness"]
    bdelta = np.abs(np.diff(bright, prepend=bright[:1])) if len(bright) else bright
    cuts = scan["cuts"]

    def agg(arr, fn):
        out = np.zeros(n_seconds)
        for s in range(n_seconds):
            a, b = int(s * fps), int((s + 1) * fps)
            if a < len(arr):
                out[s] = fn(arr[a:b])
        return out

    motion = agg(game, np.mean)
    cam_m = agg(cam, np.mean)
    flash = agg(bdelta, np.max)
    cut = agg(cuts.astype(float), np.max)

    motion_rel = motion / (rolling_median(motion, 120) + 1.0)
    cam_rel = cam_m / (rolling_median(cam_m, 120) + 0.5)

    acao = squash(motion_rel, 2.0, 0.35)
    explosao = squash(flash, 35, 6)
    reacao = squash(cam_rel, 2.2, 0.4) if (mask.any() or full_cam) else np.zeros(n_seconds)
    if full_cam:  # câmera em tela cheia: o movimento todo é reação
        reacao = squash(motion_rel, 2.0, 0.35)
        acao = np.zeros(n_seconds)

    return {
        "movimento": motion.round(2).tolist(),
        "movimento_rel": np.round(motion_rel, 3).tolist(),
        "flash": flash.round(2).tolist(),
        "corte_cena": cut.tolist(),
        "acao": np.round(acao, 3).tolist(),
        "explosao": np.round(explosao, 3).tolist(),
        "reacao_cam": np.round(reacao, 3).tolist(),
    }
