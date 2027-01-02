"""Machine English for the Manx that has no human English (D164-D171, D176-D178): run on titan, on a GPU, after every export and punctuate.py.

  /exp/exp3/acp24csb/envs/gvmt/bin/python scripts/translate.py [MODEL]   adds the column MachineEnglish to document.csv
  ... scripts/translate.py score    BLEU and TER on the lines whose human English the model was not trained on

MODEL holds gv-mt's nllb_infer.py and its models (R7, as live on gaelgai.im). Each line is translated alone, in its punctuated text if it has one.
Spoken English is left out. The manifest's translation_model names the model. CACHE keeps each translation under the exact Manx it was made
from, as the model wrote it, so a fix needs no GPU, a line whose Manx changes is done again, a stopped run carries on, and a repeated line is done once.
"""
import json
import os
import random
import re
import sys
import time
from pathlib import Path

from corrections import DATA, REPO, TRANSLATED, load, needs_english, read, write

GVMT = Path("/exp/exp3/acp24csb/gv-mt")
SCORE = sys.argv[1:] == ["score"]
MODEL = Path(sys.argv[1] if sys.argv[1:] and not SCORE else GVMT / "deploy").resolve()
CACHE = Path(os.environ.get("TRANSLATION_CACHE", "/store/store3/data/Manx_Resources/manx_speech_corpus/translated/R7.jsonl"))
VERSION = "gv-mt R7"
FIXES = REPO / "registers/translation_fixes.tsv"  # manx, english: whole lines that the model is known to get wrong
CHUNK = 1024


def shown(r):
    return " ".join((r.get("Punctuated") or r["Manx"]).split())


def translate(texts):
    """Yields (Manx, English), the longest first, so that a batch holds lines of one length and memory runs out at once or never."""
    sys.path.insert(0, str(MODEL))
    import nllb_infer
    model = nllb_infer.Translator()
    texts = sorted(texts, key=lambda t: (-len(t), t))
    for i in range(0, len(texts), CHUNK):
        part, out = texts[i:i + CHUNK], None
        # no AI line is over 250 characters, so half the room for its translation is enough
        nllb_infer.BATCH, nllb_infer.MAX_LENGTH = (96, 128) if len(part[0]) <= 250 else (64, 256)
        while out is None:
            try:
                out = model.translate("\n".join(part), "gv2en").split("\n")
            except RuntimeError as e:
                if "out of memory" not in str(e) or nllb_infer.BATCH == 1:
                    raise
            if out is None:  # outside the except, which would keep the memory in use
                model.torch.cuda.empty_cache()
                nllb_infer.BATCH //= 2
                print(f"translate: out of memory, {nllb_infer.BATCH} lines at a time", flush=True)
        yield from zip(part, out, strict=True)
        print(f"translate: {i + len(part)} of {len(texts)}", flush=True)


def bare(text):
    return re.sub(r"[\W_]+", " ", text.lower()).strip()


def without_notes(gv, en):
    """The translation without the notes the model learned from dictionaries: "(see Animals)", "(pl)", "six (6)", "today (today)" (D178)."""
    if "(" in gv:
        return en

    def keep(m):
        note, before = bare(m[1]), bare(en[:m.start()])
        dictionary = re.fullmatch(r"see [A-Z].*|pl|plural|years|person|beginning|\d{1,2}", m[1])
        return "" if dictionary or f" {before}".endswith(f" {note}") else m[0]
    return re.sub(r"\s*\(([^()]+)\)", keep, en).strip() or en


def finished(gv, en, fixes):
    """The English to show: the fix for a line the model is known to get wrong, with the line's own capital and last mark, or the model's."""
    if fix := fixes.get(bare(gv)):
        return (fix[0].upper() + fix[1:] if gv[0].isupper() else fix) + re.search(r"[.,?!]?$", gv)[0]
    return without_notes(gv, en)


def score():
    import sacrebleu
    seen = set()
    for r in map(lambda l: l.split("\t"), (GVMT / "data/v6/train.tsv").read_text(encoding="utf-8").split("\n")[1:]):
        seen.update(map(bare, r[:2]))
    pairs = {shown(r): " ".join(r["English"].split()) for f in DATA.rglob("document.csv") for r in read(f) if (r.get("English") or "").strip()}
    fair = sorted((gv, en) for gv, en in pairs.items() if bare(gv) not in seen and bare(en) not in seen and len(gv.split()) > 3)
    print(f"score: {len(pairs)} different lines have human English; {len(fair)} of over 3 words are not in the training data")
    fair = dict(fair)
    start = time.time()
    out = list(translate(fair))
    # the human English has neither capitals nor punctuation, so the score ignores them
    hyp, ref = [bare(en) for _, en in out], [bare(fair[gv]) for gv, _ in out]
    print(f"BLEU {sacrebleu.corpus_bleu(hyp, [ref]).score:.1f}  TER {sacrebleu.corpus_ter(hyp, [ref]).score:.1f}  lines {len(out)}  {time.time() - start:.0f} s")
    for gv, en in random.Random(1).sample(out, min(12, len(out))):
        print(f"\nManx     {gv}\nmachine  {en}\nhuman    {fair[gv]}")


def main():
    works = []
    for mf in sorted(DATA.rglob("manifest.json.txt")):
        doc = read(mf.parent / "document.csv")
        if any(map(needs_english, doc)):
            works.append((mf, doc))
        elif "translation_model" in (m := json.loads(mf.read_text(encoding="utf-8"))):  # it has no Manx left to translate
            del m["translation_model"]
            mf.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            write(mf.parent / "document.csv", [c for c in doc[0] if c != "MachineEnglish"],
                  [{c: v for c, v in r.items() if c != "MachineEnglish"} for r in doc])
    CACHE.parent.mkdir(exist_ok=True)
    have = {}
    if CACHE.exists():
        text = CACHE.read_text(encoding="utf-8")
        if not text.endswith("\n"):  # a run stopped in the middle of a line
            text = text[:text.rfind("\n") + 1]
            CACHE.write_text(text, encoding="utf-8")
        have = {x["gv"]: x["en"] for x in map(json.loads, text.split("\n")[:-1])}
    corrections = load()
    corrected = sorted({(mf.parent.name, " ".join(own[r["Segment"]]["text"].split())) for mf, doc in works
                        if (own := corrections.get(mf.parent.relative_to(DATA))) for r in doc
                        if needs_english(r) and own.get(r["Segment"], {}).get("text", "").strip()})
    todo = ({shown(r) for _, doc in works for r in doc if needs_english(r)} | {gv for _, gv in corrected}) - have.keys()
    print(f"translate: {len(todo)} different lines to do, {len(have)} done before", flush=True)
    if todo:
        with CACHE.open("a", encoding="utf-8") as f:
            for gv, en in translate(todo):
                f.write(json.dumps({"gv": gv, "en": en}, ensure_ascii=False) + "\n")
                have[gv] = en
    fixes = {bare(r[0]): r[1] for r in (x.split("\t") for x in FIXES.read_text(encoding="utf-8").split("\n")[1:-1])} if FIXES.exists() else {}
    for mf, doc in works:
        cols = [c for c in doc[0] if c != "MachineEnglish"]
        cols.insert(max(cols.index(c) for c in ("Manx", "Punctuated", "English") if c in cols) + 1, "MachineEnglish")
        for r in doc:
            r["MachineEnglish"] = finished(shown(r), have[shown(r)], fixes) if needs_english(r) else ""
        write(mf.parent / "document.csv", cols, doc)
        m = json.loads(mf.read_text(encoding="utf-8"))
        m["translation_model"] = VERSION
        mf.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if corrected or TRANSLATED.exists():
        TRANSLATED.parent.mkdir(exist_ok=True)
        TRANSLATED.write_text("id\tmanx\tenglish\n" + "".join(f"{rid}\t{gv}\t{finished(gv, have[gv], fixes)}\n" for rid, gv in corrected), encoding="utf-8")
    print(f"translate: {len(works)} recordings have machine English")


if __name__ == "__main__":
    score() if SCORE else main()
