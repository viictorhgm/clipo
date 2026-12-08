"""Detecção automática da webcam e ajuste manual.

Estratégia: o rosto do streamer aparece quase sempre no mesmo lugar. Agrupamos as detecções
de rosto ao longo do vídeo e pegamos a posição mais estável. Depois medimos a moldura real
da webcam: somando as bordas (Canny) dos quadros em que o rosto está ali, a moldura fica
parada e "acende", enquanto a gameplay vira ruído. Raios saindo do rosto encontram essa
moldura (redonda ou retangular). Sem moldura visível, cai na estimativa pelo tamanho do
rosto. O resultado sempre pode ser corrigido à mão (método "manual").
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from .config import bin_path

CAM_ASPECT = 16 / 9
KEY_STEP = 0.06


def face_key(box) -> tuple[int, int]:
    """Posição quantizada do centro do rosto (mesma grade usada no agrupamento)."""
    return (int(np.round((box[0] + box[2] / 2) / KEY_STEP)),
            int(np.round((box[1] + box[3] / 2) / KEY_STEP)))


def _edge_map(edges: dict | None, best) -> np.ndarray | None:
    """Média das bordas dos quadros com o rosto no agrupamento vencedor (e vizinhos)."""
    if not edges or len(edges.get("counts", [])) == 0:
        return None
    keys, sums, counts = np.asarray(edges["keys"]), edges["sums"], np.asarray(edges["counts"])
    sel = [i for i, k in enumerate(keys) if max(abs(k[0] - best[0]), abs(k[1] - best[1])) <= 1]
    if not sel or counts[sel].sum() < 3:
        return None
    return sum(np.asarray(sums[i], np.float32) for i in sel) / float(counts[sel].sum())


def _measure_frame(m: np.ndarray, face) -> dict | None:
    """Procura a moldura da webcam com 72 raios saindo do centro do rosto. Em cada raio
    fica a borda mais persistente (≥ 0,35 e ≥ 2× o fundo do raio); raio que sai do quadro
    sem achar borda indica webcam encostada na borda do vídeo."""
    import cv2

    H, W = m.shape
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))  # tolera tremidas de 1 px
    fx, fy, fw, fh = face
    cx, cy = (fx + fw / 2) * W, (fy + fh / 2) * H
    fr = max(fw * W, fh * H) / 2
    pts, n_edge, n_border = [], 0, 0
    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    for ang in angles:
        dx, dy = np.cos(ang), np.sin(ang)
        rs = np.arange(0.9 * fr, 5 * fr, 0.5)
        xs, ys = cx + dx * rs, cy + dy * rs
        ins = (xs >= 0) & (xs <= W - 1) & (ys >= 0) & (ys <= H - 1)
        border = not ins.all()
        k = int(np.argmin(ins)) if border else len(rs)
        xs, ys = xs[:k], ys[:k]
        v = m[np.round(ys).astype(int), np.round(xs).astype(int)] if k else np.zeros(0)
        idx = np.where(v >= max(0.35, 2 * float(np.median(v))))[0] if k else np.zeros(0, int)
        if len(idx):
            j = idx[np.argmax(v[idx])]
            pts.append((xs[j], ys[j])); n_edge += 1
        elif border:
            r = (rs[k - 1] + 1) if k else 0.9 * fr
            pts.append((min(max(cx + dx * r, 0), W - 1), min(max(cy + dy * r, 0), H - 1))); n_border += 1
    if n_edge < 0.4 * len(angles) or (n_edge + n_border) < 0.75 * len(angles):
        return None
    P = np.array(pts)
    x0, y0 = np.percentile(P[:, 0], 3) / (W - 1), np.percentile(P[:, 1], 3) / (H - 1)
    x1, y1 = np.percentile(P[:, 0], 97) / (W - 1), np.percentile(P[:, 1], 97) / (H - 1)
    x0, y0 = (0.0 if x0 < 0.02 else x0), (0.0 if y0 < 0.02 else y0)
    x1, y1 = (1.0 if x1 > 0.98 else x1), (1.0 if y1 > 0.98 else y1)
    w, h = x1 - x0, y1 - y0
    # precisa conter o centro do rosto, ser maior que ele e menor que meia tela
    if not (x0 <= fx + fw / 2 <= x1 and y0 <= fy + fh / 2 <= y1):
        return None
    if w < fw * 1.1 or h < fh * 1.1 or w > 0.6 or h > 0.75:
        return None
    return {"x": float(x0), "y": float(y0), "w": float(w), "h": float(h),
            "raios_com_borda": round(n_edge / len(angles), 2)}


def detect_webcam(faces: list[dict], frame_aspect: float, edges: dict | None = None) -> dict:
    """faces: [{"t", "boxes": [[x,y,w,h] normalizados]}]; edges: bordas somadas por
    posição de rosto (de video_signals.scan_video), opcional."""
    samples = len(faces)
    boxes = [b for f in faces for b in f["boxes"]]
    if samples == 0 or not boxes:
        return {"tipo": "nao_detectada", "metodo": "auto", "confianca": 0.0,
                "x": None, "y": None, "w": None, "h": None,
                "observacao": "Nenhum rosto encontrado. Defina a webcam manualmente."}

    arr = np.array(boxes)
    centers = arr[:, :2] + arr[:, 2:] / 2
    keys = [tuple(k) for k in np.round(centers / KEY_STEP).astype(int)]
    uniq, counts = np.unique(np.array(keys), axis=0, return_counts=True)
    best = uniq[counts.argmax()]
    sel = np.array([k == tuple(best) for k in keys])
    # Considera também vizinhos imediatos do agrupamento vencedor
    sel |= np.array([max(abs(k[0] - best[0]), abs(k[1] - best[1])) <= 1 for k in keys])
    fx, fy, fw, fh = np.median(arr[sel], axis=0)
    frames_with_face = sum(
        1 for f in faces
        if any(max(abs(round((b[0] + b[2] / 2) / 0.06) - best[0]),
                   abs(round((b[1] + b[3] / 2) / 0.06) - best[1])) <= 1 for b in f["boxes"])
    )
    stability = frames_with_face / samples
    cx, cy = fx + fw / 2, fy + fh / 2
    if stability < 0.1:  # "rosto" raro e solto: quase sempre falso positivo na gameplay
        return {"tipo": "nao_detectada", "metodo": "auto", "confianca": round(float(stability), 2),
                "x": None, "y": None, "w": None, "h": None,
                "observacao": f"Rosto só em {int(stability * 100)}% das amostras — sem webcam fixa. "
                              "Se houver webcam, defina manualmente."}

    if fw > 0.18:  # rosto grande: câmera ocupando a tela (just chatting / IRL)
        return {"tipo": "tela_cheia", "metodo": "auto", "confianca": round(float(stability), 2),
                "x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0,
                "rosto": [round(float(v), 4) for v in (fx, fy, fw, fh)],
                "observacao": "Câmera em tela cheia — sem gameplay separada."}

    face = [round(float(v), 4) for v in (fx, fy, fw, fh)]
    m = _edge_map(edges, best)
    medida = _measure_frame(m, (fx, fy, fw, fh)) if m is not None else None
    if medida:
        conf = 0.4 * min(1.0, stability / 0.5) + 0.6 * medida["raios_com_borda"]
        return {"tipo": "sobreposta", "metodo": "auto-moldura", "confianca": round(float(conf), 2),
                "x": round(medida["x"], 4), "y": round(medida["y"], 4),
                "w": round(medida["w"], 4), "h": round(medida["h"], 4), "rosto": face,
                "observacao": (f"Moldura da webcam medida pelas bordas fixas ({int(medida['raios_com_borda'] * 100)}% "
                               f"dos raios acharam a borda; rosto em {int(stability * 100)}% das amostras). "
                               "Confira webcam_preview.jpg.")}

    # Sem moldura visível: estimativa pelo tamanho do rosto (~1/3 da largura da webcam)
    w = min(fw * 3.2, 0.5)
    h = w * frame_aspect / CAM_ASPECT  # frame_aspect = largura/altura do vídeo
    h = max(h, fh * 2.2)
    x = float(np.clip(cx - w / 2, 0, 1 - w))
    y = float(np.clip(cy - h * 0.45, 0, 1 - h))
    # Webcams quase sempre ficam encostadas num canto/borda: se estiver perto, encosta.
    if x < 0.04: x = 0.0
    if x + w > 0.96: x = 1 - w
    if y < 0.04: y = 0.0
    if y + h > 0.96: y = 1 - h
    conf = float(stability) * (1.0 if 0.03 < fw < 0.15 else 0.6)
    return {"tipo": "sobreposta", "metodo": "auto", "confianca": round(conf, 2),
            "x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4),
            "rosto": face,
            "observacao": "Estimativa pelo tamanho do rosto (moldura não encontrada). "
                          "Confira a imagem webcam_preview.jpg e ajuste se precisar."}


def manual_webcam(x: float, y: float, w: float, h: float, width: int | None = None,
                  height: int | None = None) -> dict:
    """Aceita pixels (se width/height informados) ou valores normalizados 0–1."""
    if width and height and max(x, y, w, h) > 1:
        x, w = x / width, w / width
        y, h = y / height, h / height
    for v in (x, y, w, h):
        if not 0 <= v <= 1:
            raise ValueError("Coordenadas fora do quadro.")
    if x + w > 1.0001 or y + h > 1.0001 or w <= 0 or h <= 0:
        raise ValueError("Retângulo da webcam sai do quadro.")
    return {"tipo": "sobreposta", "metodo": "manual", "confianca": 1.0,
            "x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4),
            "observacao": "Definida manualmente."}


def save_preview(video_path: str, at: float, cam: dict, out: Path, width: int, height: int) -> Path:
    """Salva um quadro com o retângulo da webcam desenhado, para conferência."""
    import cv2

    cmd = [bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error", "-ss", f"{at:.2f}",
           "-i", video_path, "-frames:v", "1", "-vf", "scale=960:-2", "-f", "image2pipe",
           "-vcodec", "png", "-"]
    png = subprocess.run(cmd, capture_output=True, check=True).stdout
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    H, W = img.shape[:2]
    if cam.get("x") is not None:
        x0, y0 = int(cam["x"] * W), int(cam["y"] * H)
        x1, y1 = int((cam["x"] + cam["w"]) * W), int((cam["y"] + cam["h"]) * H)
        cv2.rectangle(img, (x0, y0), (x1 - 1, y1 - 1), (136, 46, 255), 3)  # magenta CLIPØ
        label = f"WEBCAM {cam['metodo']} {int(cam['confianca'] * 100)}%"
        cv2.putText(img, label, (x0 + 6, max(18, y0 + 22)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, (198, 224, 0), 2, cv2.LINE_AA)
    if cam.get("rosto"):
        fx, fy, fw, fh = cam["rosto"]
        cv2.rectangle(img, (int(fx * W), int(fy * H)), (int((fx + fw) * W), int((fy + fh) * H)),
                      (61, 138, 255), 1)
    cv2.imwrite(str(out), img)
    return out


def load_webcam(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None
