"""Provision pinned CPU weights outside Git; no downloads during the morning job."""

import argparse, hashlib, shutil, tempfile, zipfile
from pathlib import Path
import httpx
from semantic import files, model_id

packs = {
    "de": ("1_3", "becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637"),
    "ja": ("1_1", "623e3477959a815eb0a5ef53e09079ae8f1f9d3bbcd230473baf28c03fb83335"),
    "ko": ("1_1", "6da8f3db6ca40f42b1875570a1c06856f6e17c7ef62845d85de217ba548c1471"),
}


def download(target, url, digest):
    if target.is_file():
        with target.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == digest:
                return
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        path = Path(temp) / "part"
        checksum = hashlib.sha256()
        with httpx.stream(
            "GET", url, follow_redirects=True, timeout=120
        ) as r, path.open("wb") as output:
            r.raise_for_status()
            for chunk in r.iter_bytes():
                checksum.update(chunk)
                output.write(chunk)
        if checksum.hexdigest() != digest:
            raise ValueError("model checksum mismatch: " + target.name)
        path.replace(target)


def install(root, languages):
    root.mkdir(exist_ok=True, parents=True)
    for name, digest in files.items():
        prefix = "onnx/" if name.endswith(".onnx") else ""
        download(
            root / name,
            f"https://huggingface.co/{model_id}/resolve/main/{prefix}{name}",
            digest,
        )
    for lang in languages:
        version, digest = packs[lang]
        path = root / (lang + ".zip")
        download(
            path,
            f"https://argos-net.com/v1/translate-{lang}_en-{version}.argosmodel",
            digest,
        )
        target = root / lang
        if target.exists():
            continue
        with tempfile.TemporaryDirectory(dir=root) as tmp, zipfile.ZipFile(
            path
        ) as archive:
            folder = Path(tmp) / "pack"
            for name in archive.namelist():
                rel = Path(*Path(name).parts[1:])
                if ".." in rel.parts or name.endswith("/"):
                    continue
                if str(rel) not in ("metadata.json", "sentencepiece.model") and not str(
                    rel
                ).startswith("model/"):
                    continue
                out = folder / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as src, out.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
            folder.rename(target)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--languages", nargs="*", choices=list(packs), default=list(packs))
    args = p.parse_args()
    install(args.root, args.languages)
