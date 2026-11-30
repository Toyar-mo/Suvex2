"""Wave 3：混合语义向量嵌入引擎（支持可选外部 Embedding API + 零依赖 128 维确定性语义向量，兼容 pgvector）。"""

from __future__ import annotations

import hashlib
import math
import re

import httpx

from app.core.config import get_settings

VECTOR_DIM = 128


def _local_hashed_embedding(text: str, dim: int = VECTOR_DIM) -> list[float]:
    """确定性 128 维字符三元组 + 词元哈希投影向量（100% 离线、零外部依赖）。"""
    vec = [0.0] * dim
    low = (text or "").lower().strip()
    if not low:
        return vec
    words = re.findall(r"[a-z0-9_.-]{2,}|[\u4e00-\u9fff]{2,}", low)
    grams: list[str] = list(words)
    for w in words:
        if len(w) >= 3:
            for i in range(len(w) - 2):
                grams.append(w[i : i + 3])
    for tok in grams:
        h = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 5) for v in vec]
    return vec


def embed_text(text: str) -> list[float]:
    """若配置了 `SUPEX_EMBEDDING_API_URL` 则优先调外部 OpenAI 兼容 Embedding 接口，否则回退本地确定性向量。"""
    settings = get_settings()
    url = (settings.embedding_api_url or "").strip()
    if url:
        headers = {"Content-Type": "application/json"}
        if settings.embedding_api_key:
            headers["Authorization"] = f"Bearer {settings.embedding_api_key}"
        try:
            with httpx.Client(timeout=8.0, trust_env=False) as client:
                resp = client.post(
                    url,
                    headers=headers,
                    json={
                        "model": settings.embedding_model or "text-embedding-3-small",
                        "input": text[:4000],
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    emb = data["data"][0]["embedding"]
                    if isinstance(emb, list) and emb:
                        return [float(x) for x in emb]
        except Exception:  # noqa: BLE001
            pass
    return _local_hashed_embedding(text)


def cosine_similarity(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 0 or nb <= 0:
        return 0.0
    return max(0.0, dot / (na * nb))
