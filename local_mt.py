import json, os
from pathlib import Path
from functools import lru_cache
from threading import Lock

guard = Lock()


@lru_cache(maxsize=4)
def load(folder, lang):
    import ctranslate2, sentencepiece

    for file in sorted(Path(folder).glob("*/metadata.json")):
        meta = json.loads(file.read_text())
        if meta.get("from_code") == lang and meta.get("to_code") == "en":
            root = file.parent
            return sentencepiece.SentencePieceProcessor(
                model_file=str(root / "sentencepiece.model")
            ), ctranslate2.Translator(
                str(root / "model"), device="cpu", intra_threads=2
            )
    raise ValueError("no translation pack")


def translate_many(texts, source):
    with guard:
        tok, model = load(os.environ["ARGUS_MT_DIR"], source.partition("-")[0])
        segments = [tok.encode(t, out_type=str) for t in texts]
        if any(len(s) > 400 for s in segments):
            raise ValueError("oversize")
        out = model.translate_batch(segments, beam_size=3, max_decoding_length=512)
        return [tok.decode(o.hypotheses[0]) for o in out]
