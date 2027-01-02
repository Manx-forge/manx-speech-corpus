"""Remove a recording and its known copies from this repository (D58, D66, D71). Chris runs it.

  python scripts/remove.py ID

Lists them in registers/removed.tsv (id, date), which the inventory and every rebuild obey, and deletes their OpenData
folders, corrections, register rows and entries in loayr/ and automatic_transcriptions/. A podcast episode's register row
keeps its id, date and guid, or fetch_podcast.py would download it again (D75). Then prints what is left to do by hand.
To reverse a removal, revert its commit.
"""
import csv
import shutil
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REMOVED = REPO / "registers/removed.tsv"
RECORDINGS = REPO / "registers/recordings.tsv"
DUPLICATES = REPO / "registers/duplicates.tsv"  # duplicates.py: id, same_as
PODCAST = REPO / "registers/abbyr_shen_reesht.tsv"
OLD = REPO / "automatic_transcriptions/podcasts/abbyr_shen_reesht"
LOAYR = REPO / "loayr/recordings_metadata.csv"
TABLES = [RECORDINGS, REPO / "registers/titles.tsv", REPO / "registers/link_register.tsv", REPO / "registers/corrected_translations.tsv", DUPLICATES, LOAYR,
          REPO / "loayr/v2/transcriptions.tsv", REPO / "loayr/full_eng_translations.tsv"]  # the first column is the id


def table(f):
    if not f.exists():
        return []
    with open(f, encoding="utf-8-sig", newline="") as h:
        return list(csv.DictReader(h, delimiter="," if f.suffix == ".csv" else "\t"))


def removed():
    return {r["id"] for r in table(REMOVED)}


def first(line, f):
    return line.lstrip("\ufeff").split("," if f.suffix == ".csv" else "\t")[0].strip('"\n')


def aliases(ids):
    """Loayr's English numbers the spoken dictionary 04… where the register has 05… (export.py)"""
    known = {r["id"] for r in table(RECORDINGS)}
    return ids | {"04" + i[2:] for i in ids if i.startswith("05") and "04" + i[2:] not in known}


def traces(ids):
    """What the repository still holds of these recordings: (folders and files, [(table, its rows' ids)], podcast rows)"""
    paths = [m.parent for m in (REPO / "OpenData").rglob("manifest.json.txt") if m.parent.name in ids]
    paths += [f for f in (REPO / "corrections" / f"{i}.tsv" for i in sorted(ids)) if f.exists()]
    tables = []
    for f in TABLES:
        own = aliases(ids) if f.name == "full_eng_translations.tsv" else ids
        if f.exists() and (found := [i for line in open(f, encoding="utf-8", newline="\n") if (i := first(line, f)) in own]):
            tables.append((f, found))
    return paths, tables, [r["id"] for r in table(PODCAST) if r["id"] in ids and (r["title"] or r["summary"])]


def keep_lines(f, keep):
    with open(f, encoding="utf-8", newline="\n") as h:
        head, *lines = h
    with open(f, "w", encoding="utf-8", newline="\n") as h:
        h.writelines([head] + [line for line in lines if keep(line)])


def main(rid):
    rows, loayr = table(RECORDINGS), table(LOAYR)
    if rid not in {r["id"] for r in rows} | {r["recording_id"] for r in loayr} | removed() and not traces({rid})[0]:
        sys.exit(f"{rid}: no such recording")
    ids = {rid}
    same = {r["id"]: {r["id"], *r["same_as"].split()} for r in table(DUPLICATES)}
    while more := ({x for i in ids for x in same.get(i, ())} | {x for r in rows if r["dup_of"] and {r["id"], r["dup_of"]} & ids for x in (r["id"], r["dup_of"])
                   if not x.startswith("disk:")}) - ids:
        ids |= more
    urls = {r["url"] for r in rows if r["id"] in ids and r["url"].startswith("http")}
    same_url = sorted({r["id"] for r in rows if r["url"] in urls} | {r["recording_id"] for r in loayr if r["url/source"] in urls})
    works = sorted({r["corpus_work"] for r in rows if r["id"] in ids and r["corpus_work"]})
    paths, tables, episodes = traces(ids)

    listed = {r["id"]: r["date"] for r in table(REMOVED)}
    listed.update({i: date.today().isoformat() for i in ids if i not in listed})
    REMOVED.write_text("id\tdate\n" + "".join(f"{i}\t{d}\n" for i, d in sorted(listed.items())), encoding="utf-8")
    old = [r["Episode"] for r in table(OLD / "metadata.tsv") if r["URL"] in urls]
    paths += [f for e in old for f in (OLD / f"transcriptions/{e}.txt", OLD / f"srt/{e}.srt") if f.exists()]
    if old:
        keep_lines(OLD / "metadata.tsv", lambda line: first(line, OLD / "metadata.tsv") not in old)
    english = aliases(ids)
    for f, _ in tables:
        own = english if f.name == "full_eng_translations.tsv" else ids
        keep_lines(f, lambda line: first(line, f) not in own)
    if episodes:
        podcast = table(PODCAST)
        with open(PODCAST, "w", encoding="utf-8", newline="") as h:
            w = csv.DictWriter(h, list(podcast[0]), delimiter="\t", lineterminator="\n", restval="")
            w.writeheader()
            w.writerows({k: r[k] for k in ("id", "date", "guid")} if r["id"] in ids else r for r in podcast)
    for p in paths:
        shutil.rmtree(p) if p.is_dir() else p.unlink()

    print(f"Removed {', '.join(sorted(ids))}: {len(paths)} folders and files, "
          f"{sum(len(found) for _, found in tables) + len(old) + len(episodes)} table rows.\n\nStill to do by hand:")
    todo = [f"another recording has the same address, so check whether it is a copy: {i}" for i in same_url if i not in ids]
    todo += [f"the text corpus holds it too, as {w}: ask David" for w in works]
    todo += ["the archived public repositories, Manx-forge/loayr and Manx-forge/automatic_transcriptions",
             "Titan's working files (asr/, align/, audio/ and translated/ in Manx_Resources/manx_speech_corpus) and the source audio",
             "projects that read those files: manx_tts, gv-mt",
             "look over `git diff`, then commit and push. The repository's history still holds the old text"]
    print("\n".join(f"- {t}" for t in todo))


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) == 2 else sys.exit(__doc__)
