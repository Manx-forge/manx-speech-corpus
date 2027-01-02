"""Corrections: accepted edits and confirmations, applied to a copy of OpenData when the site is built (D43, D59).

  python scripts/corrections.py check      the correction files are well-formed and name published segments
  python scripts/corrections.py apply OUT  OpenData with the corrections on top -> OUT, a new folder, with the newest recordings in newdocs.txt

In OUT, Manx is the punctuated text (punctuate.py's column Punctuated) where there is one, and a correction replaces that.

corrections/<recording>.tsv, one row per segment: segment, kind (edit | confirmation), text (empty in an edit: nothing is
said there, D62), seen (the text the contributor saw), nickname, date, random_check (yes | no). Nothing is quoted.
A corrected recording's document.csv gains Status (checked | unchecked); without the column, every line is unchecked.
A checked line has machine English only if it was made from the correction's text (TRANSLATED).
It has the correction's text and no confidence, nor have its words. Its unchanged words keep their times, the others have none (D67).
"""
import csv
import difflib
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "OpenData"
CORRECTIONS = REPO / "corrections"
TRANSLATED = REPO / "registers/corrected_translations.tsv"  # machine English of corrections' texts (translate.py): id, manx, english
COLS = ["segment", "kind", "text", "seen", "nickname", "date", "random_check"]


def read(f):
    with open(f, encoding="utf-8", newline="") as h:
        return list(csv.DictReader(h))


def write(f, cols, rows):
    with open(f, "w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def needs_english(r):
    """Whether a line of document.csv gets a machine translation (D177): it has Manx in it and no human English"""
    return not (r.get("English") or "").strip() and r.get("ManxColumnLanguage") != "en" and re.search(r"[^\W\d_]", r["Manx"]) is not None


def problem(r, segments, seen):
    if r["segment"] not in segments:
        return f"no segment {r['segment']!r} in this recording"
    if r["segment"] in seen:
        return f"segment {r['segment']} repeated"
    if r["kind"] not in ("edit", "confirmation"):
        return f"kind {r['kind']!r} is not edit or confirmation"
    if r["kind"] == "confirmation" and (not r["text"].strip() or r["text"] != r["seen"]):
        return "a confirmation's text must be the text seen, and not empty"
    if any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for v in r.values() for c in v):
        return "control character or line break in a value"
    if r["random_check"] not in ("yes", "no"):
        return f"random_check {r['random_check']!r} is not yes or no"
    try:
        if date.fromisoformat(r["date"]).isoformat() != r["date"]:
            raise ValueError
    except ValueError:
        return f"date {r['date']!r} is not YYYY-MM-DD"


def load():
    """{work folder under OpenData: {segment: correction}}; exits with every problem found"""
    folders = {m.parent.name: m.parent for m in DATA.rglob("manifest.json.txt")}
    out, errs = {}, []
    for f in sorted(CORRECTIONS.iterdir()) if CORRECTIONS.exists() else []:
        if f.suffix != ".tsv" or f.stem not in folders:
            errs.append(f"{f.name}: not a published recording's .tsv")
            continue
        head, *lines = f.read_bytes().decode("utf-8").removesuffix("\n").split("\n")
        if head.split("\t") != COLS:
            errs.append(f"{f.name}: the header must be {' '.join(COLS)}")
            continue
        segments, rows = {r["Segment"] for r in read(folders[f.stem] / "document.csv")}, {}
        for n, line in enumerate(lines, 1):
            values = line.split("\t")
            r = dict(zip(COLS, values))
            if msg := problem(r, segments, rows) if len(values) == len(COLS) else f"{len(values)} values, not {len(COLS)}":
                errs.append(f"{f.name} row {n}: {msg}")
            else:
                rows[r["segment"]] = r
        out[folders[f.stem].relative_to(DATA)] = rows
    if errs:
        sys.exit("\n".join(errs))
    return out


def retime(text, words):
    """The new text's words, each with the time of the old word it matches (capitals and punctuation aside)"""
    def norm(w):
        return re.sub(r"[^\w]", "", w.lower())
    new = [dict(word=w, start="", end="", status="unaligned") for w in text.split()]
    sm = difflib.SequenceMatcher(None, [norm(w["word"]) for w in words], [norm(w["word"]) for w in new], autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        for i in range(n):
            new[b + i] = {**words[a + i], "word": new[b + i]["word"]}
    return new


def show_punctuated(f):
    """Put the column Punctuated in place of Manx, in the copy the site is built from"""
    doc = read(f)
    if not doc or "Punctuated" not in doc[0]:
        return
    words = read(f.with_name("words.csv"))
    new = iter([w for r in doc for w in r["Punctuated"].split()])
    for w in words:
        w["word"] = next(new)
    for r in doc:
        r["Manx"] = r.pop("Punctuated")
    write(f, list(doc[0]), doc)
    if words:  # music has none
        write(f.with_name("words.csv"), list(words[0]), words)


def newest():
    """The recordings, the last published first, one to a line as in the text corpus's newdocs.txt (D182): when, and its document.csv. Of
    those published on one day, the latest recorded first. Nothing without the repository's history (a shallow clone, or a download)"""
    def git(*args):
        r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8")
        return r.stdout if r.returncode == 0 else ""
    if git("rev-parse", "--is-shallow-repository").strip() != "false":
        return []
    added, when = {}, ""
    for line in git("log", "--no-renames", "--diff-filter=A", "--name-only", "--format=@%cd", "--date=format:%Y-%m-%d %H:%M:%S",
                    "--", ":(glob)OpenData/**/manifest.json.txt").split("\n"):
        if line.startswith("@"):
            when = line[1:]
        elif line:
            added[line.split("/")[-2]] = when  # the newest commit comes first, so a recording that moved keeps its first date
    found = [(added[m.parent.name], json.loads(m.read_text(encoding="utf-8")).get("createdCircaStart") or "", m.parent.relative_to(REPO).as_posix())
             for m in DATA.rglob("manifest.json.txt") if m.parent.name in added]
    return [f"{when} {folder}/document.csv" for when, _, folder in sorted(found, key=lambda x: (x[0][:10], *x[1:]), reverse=True)]


def apply(out):
    out = Path(out)
    corrections = load()
    translated = dict(x.split("\t")[1:] for x in TRANSLATED.read_text(encoding="utf-8").split("\n")[1:-1]) if TRANSLATED.exists() else {}
    if out.exists():
        sys.exit(f"{out} already exists: give a new folder")
    shutil.copytree(DATA, out)
    for f in out.rglob("document.csv"):
        show_punctuated(f)
    for folder, rows in corrections.items():
        doc, words = read(out / folder / "document.csv"), read(out / folder / "words.csv")
        cols = list(doc[0]) + ["Status"]
        new_doc, new_words = [], []
        for i, line in enumerate(doc):
            own = [w for w in words if w["line"] == str(i)]
            line["Status"] = "unchecked"
            if r := rows.get(line["Segment"]):
                if not r["text"].strip():
                    continue
                own = [{**w, "confidence": ""} for w in retime(r["text"], own)]
                if line.get("MachineEnglish") and r["text"] != line["Manx"]:
                    line["MachineEnglish"] = translated.get(" ".join(r["text"].split()), "")
                line.update(Manx=r["text"], Status="checked", Confidence="")
            new_words += [{**w, "line": len(new_doc), "idx": k} for k, w in enumerate(own)]
            new_doc.append(line)
        write(out / folder / "document.csv", cols, new_doc)
        write(out / folder / "words.csv", list(words[0]), new_words)
    (out / "newdocs.txt").write_text("".join(x + "\n" for x in newest()), encoding="utf-8")
    print(f"corrections: {sum(map(len, corrections.values()))} segments in {len(corrections)} recordings applied -> {out}")


def check():
    corrections = load()
    print(f"corrections: {sum(map(len, corrections.values()))} segments in {len(corrections)} recordings OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        check()
    elif len(sys.argv) == 3 and sys.argv[1] == "apply":
        apply(sys.argv[2])
    else:
        sys.exit(__doc__)
