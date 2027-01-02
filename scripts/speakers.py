"""One ID for a person across recordings (D179, D180), from the voices that `turns.py segment` separated within each.

  speakers.py prints   (GPU)  voiceprints of every recording that has none yet -> prints/<id>.npz
  speakers.py assign          each new voice gets the ID of the person it sounds like, or a new one; IDs given never change

Everything is under SPEAKERS and private, names above all: this repo is public. It gets only the IDs, through export.py.
  voices.tsv: recording, voice (its "speaker" in turns/), person, id (as published: "S005"; "Music" for singing and jingles)
  people.tsv: person, kind (child, music or empty), name
A child's voice has another ID in each recording, so that nobody can follow a child. So has a voice too short to match.
Common Voice is never matched, only given IDs: its terms forbid finding out who the speakers are. `prints` needs the whisperx env.
"""
import collections
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

from turns import DATA, SR, WORK, audio, rows

SPEAKERS = Path(os.environ.get("SPEAKERS_WORK", DATA / "speakers"))
LENGTHS, CLIPS = (6.0, 4.0, 3.0, 2.0, 1.5, 1.0), 12  # seconds of a clip, and clips of a voice
SAME, ENOUGH = 0.6, 12.0  # a voice this like a person is theirs (D179); an unknown voice needs this many seconds of clips to be a new person


def clips(turns):
    """[(voice, start, length)]: up to CLIPS clips of each voice, from its longest turns"""
    own = collections.defaultdict(list)
    for t in turns:
        if t["kind"] == "turn":
            own[t["speaker"]].append(t)
    out = []
    for voice, ts in own.items():
        mine = []
        for t in sorted(ts, key=lambda t: t["start"] - t["end"])[:CLIPS]:
            a, b = t["start"] + 0.1, t["end"] - 0.1
            length = next((x for x in LENGTHS if b - a >= x), None)
            if length:
                k = max(1, min(int((b - a) // length), -(-CLIPS // len(ts))))
                mine += [(voice, round(a + (b - a - length) * (i + 0.5) / k, 2), length) for i in range(k)]
        out += mine[:CLIPS]
    return out


def prints():
    left = [f.stem for f in sorted((WORK / "turns").glob("*.jsonl")) if not f.stem.startswith(("sps-", "loayr-")) and not (SPEAKERS / "prints" / f"{f.stem}.npz").exists()]
    print(f"prints: {len(left)} recordings to do", flush=True)
    if not left:
        return
    import torch
    from pyannote.audio import Pipeline
    pipe = Pipeline.from_pretrained("pyannote/speaker-diarization-community-1", token=open(os.environ["HF_HOME"] + "/token").read().strip())
    pipe.to(torch.device("cuda"))
    for rid in left:
        turns = rows(WORK / "turns" / f"{rid}.jsonl")
        found, got = clips(turns), []
        x = audio(turns[0]["wav"]) if found else None
        for voice, start, length in found:
            clip = x[int(start * SR):int((start + length) * SR)]
            clip = np.pad(clip, (0, int(length * SR) - len(clip)))
            got.append(pipe._embedding(torch.from_numpy(clip.copy())[None, None])[0])
        E = np.array(got, dtype="float32").reshape(len(got), -1)
        ok = np.isfinite(E).all(axis=1) if len(got) else []
        found, E = [c for c, o in zip(found, ok) if o], E[ok] if len(got) else E
        save(rid, E / np.linalg.norm(E, axis=1, keepdims=True) if len(E) else E, found)


def save(rid, E, found):
    (SPEAKERS / "prints").mkdir(parents=True, exist_ok=True)
    np.savez(SPEAKERS / "prints" / f"{rid}.tmp.npz", E=E, voice=np.array([c[0] for c in found], dtype=int), start=np.array([c[1] for c in found]), length=np.array([c[2] for c in found]))
    (SPEAKERS / "prints" / f"{rid}.tmp.npz").replace(SPEAKERS / "prints" / f"{rid}.npz")


def unit(x):
    return x / np.linalg.norm(x)


def voiceprints(rid):
    """{voice: (voiceprint, seconds of clips)}"""
    z = np.load(SPEAKERS / "prints" / f"{rid}.npz")
    return {int(v): (unit((z["E"] * z["length"][:, None])[z["voice"] == v].sum(0)), float(z["length"][z["voice"] == v].sum())) for v in np.unique(z["voice"])}


def table(name):
    return list(csv.DictReader(open(SPEAKERS / name, encoding="utf-8"), delimiter="\t"))


def write(name, head, lines):
    tmp = SPEAKERS / (name + ".tmp")
    tmp.write_text("".join("\t".join(map(str, l)) + "\n" for l in [head, *lines]), encoding="utf-8")
    tmp.replace(SPEAKERS / name)


def assign():
    voices, people = [list(r.values()) for r in table("voices.tsv")], [list(r.values()) for r in table("people.tsv")]
    known, kind = {(rid, voice) for rid, voice, *_ in voices}, {int(p[0]): p[1] for p in people}
    last = max([*kind, *(int(v[3][1:]) for v in voices if v[3] != "Music")])
    total = collections.defaultdict(float)
    for rid, voice, person, _ in voices:
        if person and (got := voiceprints(rid).get(int(voice))) and got[1] >= ENOUGH:
            total[int(person)] = total[int(person)] + got[0]
    new = 0
    for f in sorted((WORK / "turns").glob("*.jsonl")):
        rid = f.stem
        here = [] if rid.startswith("loayr-") else [v for v in dict.fromkeys(t["speaker"] for t in rows(f) if t["kind"] == "turn") if (rid, str(v)) not in known]
        prints_ = voiceprints(rid) if here and not rid.startswith("sps-") else {}
        for voice in here:
            person, (print_, seconds) = "", prints_.get(voice, (None, 0))
            if seconds:
                person = max(total, key=lambda p: unit(total[p]) @ print_)
                person = person if unit(total[person]) @ print_ >= SAME else ""
            if not person or kind[person] == "child":
                last += 1
            id_ = f"S{last:03d}"
            if seconds >= ENOUGH and not person:
                person, kind[last] = last, ""
                people.append([last, "", ""])
            elif person and kind[person] != "child":
                id_ = "Music" if kind[person] == "music" else f"S{person:03d}"
            if person and seconds >= ENOUGH:
                total[person] = total[person] + print_
            voices.append([rid, voice, person, id_])
            new += 1
    write("people.tsv", ["person", "kind", "name"], people)
    write("voices.tsv", ["recording", "voice", "person", "id"], voices)
    print(f"assign: {new} new voices, {len(people)} people")


if __name__ == "__main__":
    {"prints": prints, "assign": assign}[sys.argv[1]]()
