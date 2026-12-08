"""Visão semântica local: CLIP ViT-B/32 quantizado (ONNX, MIT, ~150 MB) — roda em CPU, sem rede.

- `embed_imagens(quadros)` → vetores 512-d normalizados (o "significado" do quadro);
- `conceitos(emb)` → probabilidade de cada conceito de `conceitos.CONCEITOS` (zero-shot).
O quadro inteiro do jogo é encaixado num quadrado (letterbox) para não cortar as laterais; a caixa da webcam é
pintada de cinza antes, para o modelo olhar o JOGO.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..config import ROOT

MODELO = ROOT / ".clipo/modelos/hf/hub/models--Xenova--clip-vit-base-patch32/snapshots/6b7c523703ae26e39be4b03774966f8571c7f523"
AQUI = Path(__file__).parent
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)


@lru_cache(maxsize=None)
def _sessao(nome: str):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = 4          # deixa CPU livre para o resto do Mac
    return ort.InferenceSession(str(MODELO / "onnx" / f"{nome}.onnx"), so, providers=["CPUExecutionProvider"])


def preparar(quadro: np.ndarray, cam: list[float] | None = None) -> np.ndarray:
    """uint8 HxWx3 → float 3x224x224 (letterbox), com a webcam mascarada."""
    from PIL import Image
    q = quadro.copy()
    if cam:
        H, W = q.shape[:2]
        x, y, w, h = cam
        q[int(y * H):int((y + h) * H), int(x * W):int((x + w) * W)] = 128
    im = Image.fromarray(q)
    s = 224 / max(im.size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.BICUBIC)
    fundo = Image.new("RGB", (224, 224), (124, 116, 104))
    fundo.paste(im, ((224 - im.width) // 2, (224 - im.height) // 2))
    a = (np.asarray(fundo, np.float32) / 255 - MEAN) / STD
    return a.transpose(2, 0, 1)


def embed_imagens(lote: np.ndarray) -> np.ndarray:
    """lote: N x 3 x 224 x 224 (de `preparar`) → N x 512 normalizado."""
    e = _sessao("vision_model_quantized").run(None, {"pixel_values": lote.astype(np.float32)})[0]
    return e / np.linalg.norm(e, axis=1, keepdims=True)


@lru_cache(maxsize=1)
def textos() -> tuple[list[str], np.ndarray]:
    cache = AQUI / "conceitos_emb.npy"
    d = json.loads((AQUI / "conceitos_ids.json").read_text())
    if cache.exists():
        e = np.load(cache)
        if e.shape[0] == len(d["chaves"]):
            return d["chaves"], e
    e = _sessao("text_model_quantized").run(None, {"input_ids": np.array(d["input_ids"], np.int64)})[0]
    e = e / np.linalg.norm(e, axis=1, keepdims=True)
    np.save(cache, e)
    return d["chaves"], e


def conceitos(emb: np.ndarray, temperatura: float = 100.0) -> np.ndarray:
    """N x 512 → N x C probabilidades (softmax CLIP)."""
    _, t = textos()
    z = temperatura * emb @ t.T
    z -= z.max(axis=1, keepdims=True)
    p = np.exp(z)
    return p / p.sum(axis=1, keepdims=True)
