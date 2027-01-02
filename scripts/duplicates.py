"""Which recordings are in the corpus twice, found by ear (CHR-188): run on titan, after every export. Takes under a minute.

  python scripts/duplicates.py   -> registers/duplicates.tsv: id, same_as (the other copies' ids), and the same in the manifests

Two recordings that share an address, a title or some words, and differ by a tenth in length at most, are compared by sound. The same words
read twice are not the same recording, and nor is an extract of a longer one. export.py copies the register to the manifests it writes. Needs speechbrain's env.
"""
import collections
import csv
import json
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile

from corrections import DATA, read
from remove import DUPLICATES, RECORDINGS, table

SR = 8000
SAME = 0.8  # the same sound scores 0.94 or more; clips that share a title tune and some words, up to 0.56 (2027-01-02)
SNIPPET, SLACK, LENGTH = 20.0, 6.0, 0.9  # seconds, seconds, the shorter's part of the longer
COMMON = 12  # words in more recordings than this say nothing


def address(url):
    video = re.search(r"(?:v=|youtu\.be/|embed/)([\w-]{11})", url)
    return video[1] if video else re.sub(r"^https?://(www\.)?|/+$", "", url.lower())


def candidates(works):
    """Pairs of ids worth listening to, the shorter first"""
    at, runs = collections.defaultdict(set), {}
    for rid, (m, words) in works.items():
        for url in filter(None, [m["source"], *m["alt_urls"]]):
            at["address", address(url)].add(rid)
        at["title", m["name"].lower()].add(rid)
        at["text", " ".join(words)].add(rid)
        runs[rid] = {" ".join(words[i:i + 3]) for i in range(len(words) - 2)}
    pairs = {(a, b) for (kind, key), ids in at.items() if key for a in ids for b in ids if a < b}
    holds, shared = collections.defaultdict(list), collections.Counter()
    for rid, own in runs.items():
        for run in own:
            holds[run].append(rid)
    for ids in holds.values():
        if len(ids) <= COMMON:
            shared.update((min(a, b), max(a, b)) for i, a in enumerate(ids) for b in ids[i + 1:])
    pairs |= {(a, b) for (a, b), n in shared.items() if n >= 0.05 * min(len(runs[a]), len(runs[b]))}
    length = {rid: m.get("duration") or 0 for rid, (m, _) in works.items()}
    pairs = {tuple(sorted(p, key=lambda rid: (length[rid], rid))) for p in pairs}
    return sorted((a, b) for a, b in pairs if length[a] and length[a] >= LENGTH * length[b])


def sound(wav, start, seconds):
    with soundfile.SoundFile(wav) as f:
        f.seek(min(f.frames, max(0, int(start * f.samplerate))))
        x = f.read(int(seconds * f.samplerate), dtype="float32", always_2d=True).mean(1)
        width = max(1, f.samplerate // SR)
        x = np.convolve(x, np.ones(width) / width, "same") if len(x) else x
        return np.interp(np.arange(0, len(x), f.samplerate / SR), np.arange(len(x)), x) if len(x) else x


def alike(short, long):
    """How well the middle of one recording is found in the other, 0 to 1: the highest normalised correlation"""
    a, b = soundfile.info(short).duration, soundfile.info(long).duration
    n = min(SNIPPET, a, b)
    start = max(0, a / 2 - n / 2)
    x, y = sound(short, start, n), sound(long, max(0, start - SLACK), n + abs(b - a) + 2 * SLACK)
    x = x[:len(y)] - x[:len(y)].mean()
    size = 2 ** int(np.ceil(np.log2(len(x) + len(y))))
    found = np.fft.irfft(np.fft.rfft(y, size) * np.conj(np.fft.rfft(x, size)), size)[:len(y) - len(x) + 1]
    power = np.cumsum(np.r_[0, y ** 2])
    power = power[len(x):] - power[:len(power) - len(x)]
    return float((np.abs(found) / np.sqrt(np.maximum(power, 1e-9) * max((x ** 2).sum(), 1e-9))).max())


def main():
    works, files, wavs = {}, {}, {}
    for f in sorted(DATA.rglob("manifest.json.txt")):
        m = json.loads(f.read_text(encoding="utf-8"))
        text = " ".join(r["Manx"] for r in read(f.parent / "document.csv"))
        works[m["resource_id"]] = m, re.sub(r"[^\w' ]", " ", text.lower()).split()
        files[m["resource_id"]] = f
    for r in table(RECORDINGS):
        wavs.setdefault(r["id"], r["audio"])  # two ids are in it twice; the export uses the first row too
    pairs = [(a, b) for a, b in candidates(works) if wavs.get(a) and wavs.get(b)]
    with ThreadPoolExecutor(6) as pool:
        scores = list(pool.map(lambda p: alike(wavs[p[0]], wavs[p[1]]), pairs))
    group = {}
    for (a, b), score in zip(pairs, scores):
        if score >= SAME:
            both = group.get(a, {a}) | group.get(b, {b})
            group.update(dict.fromkeys(both, both))
            print(f"  {score:.2f}  {a} {works[a][0]['name']}  =  {b} {works[b][0]['name']}")
    with open(DUPLICATES, "w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, delimiter="\t", lineterminator="\n")
        w.writerows([["id", "same_as"], *([rid, " ".join(sorted(group[rid] - {rid}))] for rid in sorted(group))])
    for rid, (m, _) in works.items():
        same = [works[x][0]["ident"] for x in sorted(group.get(rid, {rid}) - {rid})]
        if same != m.get("same_as", []):
            m = {**{k: v for k, v in m.items() if k != "same_as"}, **({"same_as": same} if same else {})}
            files[rid].write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    other = max([s for s in scores if s < SAME], default=0)
    print(f"duplicates: {len(pairs)} pairs compared, {len(group)} recordings have a copy; the likest of the others scored {other:.2f}")


if __name__ == "__main__":
    main()
