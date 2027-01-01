"""Punctuation and capitals for the text that has none (D91, D115): run on titan after every export.

  python scripts/punctuate.py [MODEL]    adds the column Punctuated to document.csv, beside Manx, which stays as it is

For human recordings whose transcript was normalised; text that turns.py cuts into segments gets its punctuation there, first. MODEL holds the model and the code that runs it (from the
private repo Manx-forge/manx-punctuation). A checked segment is read as context, in its corrected words, and gets no marks
(D93). The manifest's punctuation_model names the model. Results are kept in CACHE, so only what has changed is done again.
"""
import collections
import csv
import hashlib
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import corrections
from corrections import DATA, read, write

HOME = Path("/store/store3/data/Manx_Resources/manx_speech_corpus")
MODEL = Path(sys.argv[1] if len(sys.argv) > 1 else HOME / "models/punctuation").resolve()
CACHE = Path(os.environ.get("PUNCTUATION_CACHE", HOME / "punctuated"))
WORKERS, THREADS = 3, 4


def eligible(m, doc):
    return m.get("transcript_form") == "normalised" and not ("punctuation_model" in m and re.search(r"-s\d+$", doc[0]["Segment"]))


def start():
    global model
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["OMP_NUM_THREADS"] = str(THREADS)
    sys.path.insert(0, str(MODEL))
    from manx_punctuation import Punctuator
    model = Punctuator.load(MODEL)


def punctuate(job):
    rid, key, segments, times, checked = job
    text = model.punctuate(segments, times, checked)
    (CACHE / f"{rid}.tmp").write_text(json.dumps({"key": key, "text": text}, ensure_ascii=False), encoding="utf-8")
    (CACHE / f"{rid}.tmp").replace(CACHE / f"{rid}.json")
    return rid


def main():
    version = "manx-punctuation " + json.loads((MODEL / "punctuator.json").read_text())["version"]
    corrected = corrections.load()
    CACHE.mkdir(parents=True, exist_ok=True)
    works, jobs = [], []
    for mf in sorted(DATA.rglob("manifest.json.txt")):
        m = json.loads(mf.read_text(encoding="utf-8"))
        doc = read(mf.parent / "document.csv")
        if not doc or not eligible(m, doc):
            continue
        done = corrected.get(mf.parent.relative_to(DATA), {})
        times = collections.defaultdict(list)
        for w in read(mf.parent / "words.csv"):
            times[int(w["line"])].append((float(w["start"]), float(w["end"])) if w["start"] else None)
        segments = [done[r["Segment"]]["text"] if r["Segment"] in done else r["Manx"] for r in doc]
        checked = [i for i, r in enumerate(doc) if r["Segment"] in done]
        spans = [None if i in checked else times[i] for i in range(len(doc))]
        key = hashlib.sha256(json.dumps([version, segments, spans, checked]).encode()).hexdigest()
        rid = m["resource_id"]
        works.append((mf, m, doc, checked, rid))
        cached = CACHE / f"{rid}.json"
        if not cached.exists() or json.loads(cached.read_text(encoding="utf-8"))["key"] != key:
            jobs.append((rid, key, segments, spans, checked))
    jobs.sort(key=lambda j: -sum(len(s) for s in j[2]))  # the longest first, so that the workers end together
    print(f"punctuate: {len(jobs)} of {len(works)} recordings to do", flush=True)
    if jobs:
        with ProcessPoolExecutor(min(WORKERS, len(jobs)), initializer=start) as ex:
            for n, _ in enumerate(ex.map(punctuate, jobs), 1):
                if n % 200 == 0:
                    print(f"punctuate: {n} done", flush=True)
    for mf, m, doc, checked, rid in works:
        text = json.loads((CACHE / f"{rid}.json").read_text(encoding="utf-8"))["text"]
        cols = [c for c in doc[0] if c != "Punctuated"]
        cols.insert(cols.index("Manx") + 1, "Punctuated")
        for i, r in enumerate(doc):
            r["Punctuated"] = r["Manx"] if i in checked else text[i]
        write(mf.parent / "document.csv", cols, doc)
        m["punctuation_model"] = version
        mf.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"punctuate: {len(works)} recordings have punctuation")


if __name__ == "__main__":
    main()
