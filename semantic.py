"""CPU multilingual sentence embeddings. Similarity supplies review evidence only."""

import os, threading, hashlib
from pathlib import Path
from functools import lru_cache
import numpy as np
from taxonomy import knowledge

lock = threading.Lock()
model_id = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
files = {
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    "model_quint8_avx2.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}


class Encoder:
    def __init__(self, path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, h in files.items():
            with (path / name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != h:
                    raise ValueError("unexpected model digest")
        self.tok = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tok.enable_truncation(max_length=128)
        self.tok.enable_padding(pad_id=self.tok.token_to_id("<pad>") or 0)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(path / "model_quint8_avx2.onnx"),
            opts,
            providers=["CPUExecutionProvider"],
        )
        self.topics = {row["id"]: row["name"] for row in knowledge["records"]}
        self.topics.update(knowledge.get("retrieval_queries", {}))
        self.ids = list(self.topics)
        self.matrix = self.embed(list(self.topics.values()))

    def embed(self, texts):
        outputs = []
        for i in range(0, len(texts), 24):
            tokens = self.tok.encode_batch(texts[i : i + 24])
            feeds = {
                key: np.array([getattr(t, attr) for t in tokens], dtype=np.int64)
                for key, attr in (
                    ("input_ids", "ids"),
                    ("attention_mask", "attention_mask"),
                    ("token_type_ids", "type_ids"),
                )
            }
            hidden = self.session.run(None, feeds)[0]
            pooled = (hidden * feeds["attention_mask"][:, :, None]).sum(axis=1)
            outputs.append(
                pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)
            )
        return np.vstack(outputs)

    def rank(self, texts):
        scores = self.embed(texts) @ self.matrix.T
        return [(self.ids[row.argmax()], round(float(row.max()), 4)) for row in scores]


@lru_cache(maxsize=1)
def engine(path):
    try:
        return Encoder(Path(path)), None
    except Exception as exc:
        return None, type(exc).__name__


def score(rows):
    path = os.getenv("ARGUS_MODEL_DIR")
    stats = {
        "model": model_id,
        "status": "disabled" if not path else "ready",
        "evaluated": 0,
        "matches": 0,
    }
    if not path or not rows:
        return stats
    with lock:
        model, error = engine(path)
        if error:
            return dict(stats, status="unavailable", error=error)
        try:
            threshold = float(os.getenv("ARGUS_SIMILARITY", "0.45"))
            if not 0 < threshold <= 1:
                raise ValueError("similarity")
            texts = [r["title"].removesuffix(" - " + r["publisher"]) for r in rows]
            ranked = dict(
                zip(dict.fromkeys(texts), model.rank(list(dict.fromkeys(texts))))
            )
        except Exception as exc:
            return dict(stats, status="unavailable", error=type(exc).__name__)
    for r, t in zip(rows, texts):
        topic, value = ranked[t]
        r["embedding"] = dict(topic=topic, cosine=value, matched=value >= threshold)
        stats["evaluated"] += 1
        if value >= threshold:
            stats["matches"] += 1
            if not r.get("relevance"):
                r["relevance"] = dict(
                    tier="review",
                    reason="跨語言向量相似，待覆核",
                    title_terms=[],
                    organization_terms=[],
                    theme_terms=[],
                    context=[],
                )
    return stats


def aligned(pairs):
    """Verify headline alignment when multilingual scoring is configured."""
    path = os.getenv("ARGUS_MODEL_DIR")
    if not pairs or not path:
        return {}
    with lock:
        model, error = engine(path)
        if not error:
            try:
                vectors = model.embed([t for pair in pairs.values() for t in pair])
                return dict(
                    zip(
                        pairs,
                        (float(n) for n in (vectors[::2] * vectors[1::2]).sum(axis=1)),
                    )
                )
            except Exception:
                pass
    return dict.fromkeys(pairs, -1.0)
