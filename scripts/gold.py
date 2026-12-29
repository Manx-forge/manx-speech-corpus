"""The gold set (D96–D110): AI segments that Chris transcribes from the audio alone, to measure confidence against.

  python scripts/gold.py draw [DIR]          choose the segments -> DIR/draw.tsv, and the typo check's words -> DIR/words.txt
  python scripts/gold.py serve [DIR] [PORT]  the transcription page, on this machine only (reach it through an ssh tunnel)

draw.tsv, in the order shown: segment, recording, title, source, audio, start, end, band, trained (whether Whisper trained on
it), confidence, group_size and group_drawn (segments in its source × band × trained group, and how many were drawn: the weight
is size / drawn), repeat (yes: transcribed again a week or more later).
DIR/answers.jsonl gains a line per save, {segment, pass, text, saved}; the last one counts. Text "" means nothing is said.
The page is never sent the machine text, the band or the training status.
"""
import csv
import io
import json
import random
import re
import subprocess
import sys
import wave
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO = Path(__file__).resolve().parents[1]
DATA = Path("/store/store3/data/Manx_Resources/manx_speech_corpus")
DICTIONARY = Path("/store/store3/data/Manx_Resources/text/dictionaries/P Kelly.dict")
GOLD = DATA / "work/gold"
SHARES = {"manx_radio": 200, "learn_manx": 110, "youtube": 50, "saysomething": 40}
PER_RECORDING = {"saysomething": 2}
# Their transcripts are of other recordings, which have the same IDs in the shared dataset (D112)
WRONG_AUDIO = set("""
    016424 022845 027164 027374 081236 081385 081413 082325 082460 082712 082855 083624 083778 083846 083858 084150
    084655 084806 084824 085216 085424 085535 085583 085803 085994 086055 086102 086350 086356 086484 086529 086614
    086941 08770 087976 088105 088140 088147
""".split())
REPEATS, WAIT, LONGEST, CONTEXT = 40, timedelta(days=7), 30.0, 6.0
COLS = ["segment", "recording", "title", "source", "audio", "start", "end", "band", "trained", "confidence", "group_size",
        "group_drawn", "repeat"]
SOURCES = {"manx_radio": "Manx Radio", "learn_manx": "Learn Manx", "youtube": "YouTube", "saysomething": "Say Something in Manx"}


def rows(f, delimiter="\t", errors="strict"):
    with open(f, encoding="utf-8-sig", errors=errors, newline="") as h:
        return list(csv.DictReader(h, delimiter=delimiter))


def plain(word):
    """A word as the typo check compares it: no capitals, cedilla or punctuation around it"""
    return re.sub(r"^[^\w']+|[^\w']+$", "", word.lower().replace("’", "'").replace("ç", "c"))


def draw(folder, seed=20261229):
    from asr import WTRAIN  # the list of segments Whisper trained on
    from remove import removed
    from urllib.parse import unquote
    if (folder / "draw.tsv").exists():
        sys.exit(f"{folder}/draw.tsv exists: a second draw would not match the answers")
    rng = random.Random(seed)
    trained = {line.split(",", 1)[0].split("__")[-1] for line in open(WTRAIN, encoding="utf-8")}
    recs, gone = {}, removed()
    for r in rows(REPO / "registers/recordings.tsv"):
        recs.setdefault(r["id"], r)
    groups = defaultdict(list)
    for s in rows(DATA / "asr/asr_segments.tsv"):
        r = recs.get(s["recording"])
        if r and r["source"] in SHARES and s["recording"] not in gone | WRONG_AUDIO and not (r["dup_of"] and not r["dup_of"].startswith("disk:")) \
                and s["text"].strip() and float(s["end"]) - float(s["start"]) <= LONGEST:
            c = float(s["confidence"])
            groups[r["source"], "green" if c >= 90 else "amber" if c >= 60 else "red",
                   "yes" if s["segment"] in trained else "no"].append(s)
    chosen = []
    for source, share in SHARES.items():
        keys = sorted((k for k in groups if k[0] == source), key=lambda k: len({s["recording"] for s in groups[k]}))
        used = Counter()
        for i, k in enumerate(keys):  # the groups with the fewest recordings choose first
            want, got = share // len(keys) + (i >= len(keys) - share % len(keys)), []
            for s in rng.sample(groups[k], len(groups[k])):
                if len(got) < want and used[s["recording"]] < PER_RECORDING.get(source, 1):
                    used[s["recording"]] += 1
                    got.append(s)
            assert len(got) == want, f"{k}: only {len(got)} of {want}"
            offset = rng.random()
            for j, s in enumerate(got):  # spread each group evenly over the order, so that every batch is a fair mix
                r = recs[s["recording"]]
                cut = DATA / f"asr/wav16k/{r['id']}.wav"
                chosen.append(((j + offset) / want, dict(
                    segment=s["segment"], recording=r["id"], title=unquote(r["title"]).strip(), source=source,
                    audio=cut if cut.exists() else r["audio"], start=s["start"], end=s["end"], band=k[1], trained=k[2],
                    confidence=s["confidence"], group_size=len(groups[k]), group_drawn=want)))
    chosen = [r for _, r in sorted(chosen, key=lambda c: c[0])]
    again = set(rng.sample(range(len(chosen)), REPEATS))
    folder.mkdir(parents=True, exist_ok=True)
    for r in chosen:
        if not str(r["audio"]).endswith(".wav"):
            wav = folder / f"{r['recording']}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(r["audio"]), "-ac", "1", "-ar", "16000", str(wav)], check=True)
            r["audio"] = wav
    known = Counter(plain(w) for f in (REPO / "external/manx-search-data/OpenData").rglob("document.csv")
                    for r in rows(f, ",", "replace") for col in ("Manx", "English") for w in (r.get(col) or "").split())
    words = {w for w, n in known.items() if n > 1}  # a word seen once may be a typo itself
    words |= {plain(w) for w in re.findall(r"[\w'’-]+", DICTIONARY.read_text(encoding="utf-8"))}
    (folder / "words.txt").write_text("\n".join(sorted(words - {""})) + "\n", encoding="utf-8")
    with open(folder / "draw.tsv", "w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, COLS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows({**r, "repeat": "yes" if i in again else "no"} for i, r in enumerate(chosen))
    print(f"gold: {len(chosen)} segments from {len({r['recording'] for r in chosen})} recordings, "
          f"{sum(float(r['end']) - float(r['start']) for r in chosen) / 60:.0f} minutes -> {folder}/draw.tsv")


class Gold:
    """The segments to transcribe and the answers so far. Item n is draw row n, and its repeat is
    n + the number of rows, so that a number never changes its segment while the page is open."""

    def __init__(self, folder):
        self.answers_file = folder / "answers.jsonl"
        self.draw = rows(folder / "draw.tsv")
        self.words = set((folder / "words.txt").read_text(encoding="utf-8").split("\n"))
        self.answers = {}
        if self.answers_file.exists():
            for line in open(self.answers_file, encoding="utf-8"):
                a = json.loads(line)
                self.answers[a["segment"], a["pass"]] = a

    def items(self):
        now = datetime.now(timezone.utc)
        first = [(n, r, 1) for n, r in enumerate(self.draw)]
        due = [(n, r, 2) for n, r in enumerate(self.draw, len(self.draw)) if r["repeat"] == "yes" and (a := self.answers.get((r["segment"], 1)))
               and ((r["segment"], 2) in self.answers or now - datetime.fromisoformat(a["saved"]) >= WAIT)]
        return first + due

    def item(self, n):
        return next((r, p) for i, r, p in self.items() if i == n)

    def listing(self):
        """What the page is told: nothing about the machine text, the band or the training"""
        return [dict(n=n, title=r["title"], source=SOURCES.get(r["source"], r["source"]), seconds=round(float(r["end"]) - float(r["start"]), 1),
                     again=p == 2, text=(self.answers.get((r["segment"], p)) or {}).get("text")) for n, r, p in self.items()]

    def save(self, n, text, nothing):
        """The words to look at again, or raises ValueError with what is wrong"""
        text = " ".join(text.split())
        if nothing:
            text = ""
        elif not text:
            raise ValueError("Type what you hear, or press Nothing said.")
        if re.search(r"\([^()]*[()]?[^()]*$|^[^()]*\)", re.sub(r"\([^()]*\)", "", text)):
            raise ValueError("A bracket is not closed.")
        if re.search(r"[\[\]]", text.replace("[?]", "")):
            raise ValueError("Square brackets are only for [?].")
        r, p = self.item(n)
        a = {"segment": r["segment"], "pass": p, "text": text, "saved": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with open(self.answers_file, "a", encoding="utf-8") as h:
            h.write(json.dumps(a, ensure_ascii=False) + "\n")
        self.answers[a["segment"], p] = a
        ws = [plain(w) for w in text.replace("[?]", " ").replace("(", " ").replace(")", " ").split()]
        return sorted({w for w in ws if w and w not in self.words and not all(x in self.words for x in w.split("-"))})

    def audio(self, n, part):
        r, _ = self.item(n)
        a, b = float(r["start"]), float(r["end"])
        a, b = {"before": (a - CONTEXT, a), "after": (b, b + CONTEXT), "all": (a - CONTEXT, b + CONTEXT)}.get(part, (a, b))
        with wave.open(r["audio"]) as w:
            rate, frames = w.getframerate(), w.getnframes()
            a, b = (min(max(round(t * rate), 0), frames) for t in (a, b))
            w.setpos(a)
            out = io.BytesIO()
            with wave.open(out, "wb") as o:
                o.setparams(w.getparams())
                o.writeframes(w.readframes(b - a))
        return out.getvalue()


def serve(folder, port=5182):
    gold = Gold(folder)

    class Page(BaseHTTPRequestHandler):
        def reply(self, body, kind="application/json", status=200):
            body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path == "/":
                    self.reply(Path(__file__).with_name("gold.html").read_bytes(), "text/html; charset=utf-8")
                elif url.path == "/items":
                    self.reply(gold.listing())
                elif url.path == "/audio":
                    self.reply(gold.audio(int(q["n"]), q.get("part")), "audio/wav")
                else:
                    self.reply({"problem": "not found"}, status=404)
            except (KeyError, ValueError, StopIteration):
                self.reply({"problem": "not found"}, status=404)

        def do_POST(self):
            # a JSON body from this page only: another site's page cannot send one without asking first
            if self.path != "/save" or self.headers.get("Content-Type") != "application/json":
                return self.reply({"problem": "not found"}, status=404)
            try:
                a = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.reply({"unknown": gold.save(int(a["n"]), str(a["text"]), bool(a["nothing"]))})
            except (KeyError, ValueError, StopIteration) as e:
                self.reply({"problem": str(e)}, status=400)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", int(port)), Page)
    print(f"gold: {len(gold.draw)} segments, {len(gold.answers)} answers, http://localhost:{server.server_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    if sys.argv[1:2] == ["draw"]:
        draw(Path(sys.argv[2]) if len(sys.argv) > 2 else GOLD)
    elif sys.argv[1:2] == ["serve"]:
        serve(Path(sys.argv[2]) if len(sys.argv) > 2 else GOLD, *sys.argv[3:4])
    else:
        sys.exit(__doc__)
