"""Compare screening decisions and elapsed scan time on the same GKG ZIPs."""

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import statistics
import time

import gdelt
import relevance


def scan(paths, backend):
    os.environ["ARGUS_MATCHER"] = backend
    importlib.reload(relevance)
    gdelt.route = relevance.route
    started = time.perf_counter()
    digest = hashlib.sha256()
    scanned = candidates = 0
    for path in paths:
        # The archive member includes the official slot, even for renamed ZIPs.
        import zipfile

        with zipfile.ZipFile(path) as archive:
            (member,) = archive.namelist()
        with path.open("rb") as stream:
            rows, issues, total = gdelt.parse(stream, gdelt.BASE + member + ".zip")
        scanned += total
        candidates += len(rows)
        digest.update(json.dumps([issues, rows], sort_keys=True).encode())
    return time.perf_counter() - started, scanned, candidates, digest.hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path)
    args = parser.parse_args()
    results = {
        backend: [scan(args.archives, backend) for _ in range(3)]
        for backend in ("regex", "aho")
    }
    for backend, runs in results.items():
        _, scanned, candidates, digest = runs[0]
        print(
            backend,
            f"{statistics.median(r[0] for r in runs):.3f}s median",
            scanned,
            candidates,
            digest,
        )
    raise SystemExit(len({run[3] for runs in results.values() for run in runs}) != 1)
