"""P5 export: one OpenData work per recording (D24) from the P4 alignments, human over ASR (D17).

  python scripts/export.py          writes OpenData/<source>/<collection>/<id>/{manifest.json.txt,document.csv,words.csv}:
                                    AI text from turns.py's segments and confidence.py's words
  python scripts/export.py check [REF]   data CI: schema, times monotonic and inside their line, manifest fields, and no
                                    segment of the published version (the commit REF, default HEAD) lost or recut (D61),
                                    and nothing left of a removed recording (D66)

registers/wrong_audio.tsv lists recordings whose AI segments, up to last_segment, were of another recording (D112).

document.csv: Segment, Speaker, Manx, [Punctuated], [English], [MachineEnglish], [ManxColumnLanguage], SubStart, SubEnd, Origin, Confidence, CutStart,
CutEnd (English only where a ground-truth source has it, D7: it is a translation; Confidence on ASR lines only; the cut is the
segment's original one, D76). The language of a line is en or mixed, or empty for Manx (D136): the column Manx holds what was said.
MachineEnglish comes from translate.py, after the export. Punctuated comes from turns.py for the text it cuts, and from punctuate.py, after the export, for other normalised human text.
words.csv: line, idx, word, start, end, status (times empty if unaligned), confidence (0-100, ASR words only: the calibrated
probability that the word is right, D126; none for a word of an English line or of the English recogniser, D149). A line's Confidence is the mean of
its words' (D119); it says nothing of missing words.
Normalised human text and Manx and mixed ASR text are lowercased (D6). Lines are the transcript's own lines, Loayr utterances where
the recording has Loayr English, the segments for ASR and for human text that turns.py cut again (numbered -s001 on, D134, D148), and pause-split chunks of any human line longer than MAXW words.
"""
import csv
import collections
import difflib
import functools
import io
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import corrections
from remove import DUPLICATES, PODCAST, removed, table, traces

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "OpenData"
TURNS = Path("/store/store3/data/Manx_Resources/manx_speech_corpus/turns")  # segments/: turns.py cut, confidence/: confidence.py words
SPEAKERS = TURNS.parent / "speakers"  # speakers.py; private
MUSIC_SCORES = TURNS.parent / "music"  # music.py
MUSIC = "Music"  # the Speaker of singing and jingles
PUNCTUATION = TURNS.with_name("models") / "punctuation/punctuator.json"
ENGLISH = REPO / "loayr/full_eng_translations.tsv"
ASR_MODEL = "Whisper large-v3 fine-tuned (unfreeze_top12), n-best rescored with TDNN + KenLM; spoken English by Whisper large-v3; speakers by pyannote"
MAXW = 20
YT = "https://www.youtube.com/watch?v={video_id}&t={t}s"


def wrong_audio():
    """{recording: the number of its last segment that is of another recording}"""
    return {r["id"]: int(r["last_segment"]) for r in table(REPO / "registers/wrong_audio.tsv")}


def is_wrong(segment, wrong):
    rid, _, k = segment.rpartition("-")
    return rid in wrong and k.isdigit() and int(k) <= wrong[rid]


def speakers(rid, segs):
    """The published ID of each speaker number in segs: the same for a person in every recording (speakers.py, D179)"""
    if not hasattr(speakers, "known"):
        speakers.known = {(r["recording"], int(r["voice"])): r["id"] for r in table(SPEAKERS / "voices.tsv")}
    numbers = list(dict.fromkeys(s["speaker"] for s in segs))
    if isinstance(segs[0]["words"], list):  # AI text has the voices' own numbers
        return {n: speakers.known[rid, n] for n in numbers}
    turns = [t for t in map(json.loads, open(TURNS / "turns" / f"{rid}.jsonl", encoding="utf-8")) if t["kind"] == "turn"]
    out = {}
    for n in numbers:  # a human transcript: whoever speaks during most of their lines
        heard = collections.Counter()
        for s in segs:
            for t in turns if s["speaker"] == n else ():
                heard[t["speaker"]] += max(0.0, min(s["end"], t["end"]) - max(s["start"], t["start"]))
        voice, most = heard.most_common(1)[0] if heard else (None, 0)
        # one "speaker" with several voices is a play whose text names them: no ID would be right
        out[n] = speakers.known[rid, voice] if most and (len(numbers) > 1 or most >= 0.8 * sum(heard.values())) else ""
    return out


def spoken(rid):
    """An AI recording's segments in turns.py's form, each of its words with a confidence ("" if it has none), and the version of the fit"""
    def rows(stage):
        return [json.loads(l) for l in open(TURNS / stage / f"{rid}.jsonl", encoding="utf-8")]
    (version, conf), used, out = json.loads((TURNS / "confidence" / f"{rid}.json").read_text()), collections.Counter(), []
    for s in rows("segments"):  # a turn's segments are in order
        k = used[s["turn"]]
        used[s["turn"]] += len(s["words"])
        own = conf[s["turn"]][k:used[s["turn"]]]
        out.append({**s, "confs": [""] * len(own) if s["lang"] == "en" else own})
        assert len(out[-1]["confs"]) == len(s["words"]), f"{s['turn']}: its words and confidences differ in number"
    assert all(len(conf[t]) == n for t, n in used.items()), f"{rid}: words without a segment"
    return sorted(out, key=lambda s: s["start"]), version


def sung(rid, segs):
    """The turns of an AI recording that are singing or a jingle, from music.py's scores (D183). Speech over music stays; so does a turn under
    4 s whose words are confident, as short replies fool the tagger. A voice that is nearly all music is music throughout"""
    turns = {t["id"]: t for t in map(json.loads, open(TURNS / "turns" / f"{rid}.jsonl", encoding="utf-8"))}
    confs, length, music, out = collections.defaultdict(list), collections.Counter(), collections.Counter(), set()
    for s in segs:
        confs[s["turn"]] += [c for c in s["confs"] if c != ""]
    for r in table(MUSIC_SCORES / f"{rid}.tsv"):
        t, speech, heard = turns[r["turn"]], float(r["speech"]), float(r["music"])
        seconds, sure = t["end"] - t["start"], confs[r["turn"]]
        length[t["speaker"]] += seconds
        if speech < 0.2 and heard > 0.3 and (seconds >= 4 or not sure or sum(sure) / len(sure) < 60) or speech < 0.05 and seconds >= 4:  # unaccompanied
            music[t["speaker"]] += seconds
            out.add(t["id"])
    return out | {i for i, t in turns.items() if music[t["speaker"]] > 0.8 * length[t["speaker"]]}


def unmarked(punctuated):
    """An AI line's words without capitals and marks; a token of nothing but marks stays, so that the words still match"""
    return " ".join(re.sub("[.,?]", "", w) or w for w in punctuated.lower().split())


def norm(w):
    return re.sub(r"[^\w]", "", w.upper())


def read_words(f):
    return [dict(word=r["text"], start=float(r["start_sec"]) if r["start_sec"] else None,
                 end=float(r["end_sec"]) if r["end_sec"] else None) for r in csv.DictReader(open(f, encoding="utf-8"))]


def english(ids):
    """Loayr ground-truth English per recording: [(Manx, English)] in utterance order. Loayr-v2 numbers the spoken
    dictionary 04…, the register 05…"""
    out = collections.defaultdict(list)
    for r in csv.DictReader(open(ENGLISH, encoding="utf-8-sig"), delimiter="\t"):
        rid = r["AudioID"] if r["AudioID"] in ids or not r["AudioID"].startswith("04") else "05" + r["AudioID"][2:]
        if r["English"].strip():
            out[rid].append((r["Manx"], r["English"].strip()))
    return out


def by_utterance(tokens, utts):
    """Assign each transcript token to a Loayr utterance by aligning the two token sequences."""
    flat = [(k, norm(w)) for k, (m, _) in enumerate(utts) for w in m.split()]
    sm = difflib.SequenceMatcher(None, [norm(t) for t in tokens], [w for _, w in flat], autojunk=False)
    owner = [None] * len(tokens)
    for a, b, n in sm.get_matching_blocks():
        for i in range(n):
            owner[a + i] = flat[b + i][0]
    first = next((o for o in owner if o is not None), 0)
    for i, o in enumerate(owner):  # unmatched tokens join the utterance before them
        owner[i] = o if o is not None else (owner[i - 1] if i else first)
    return owner


def pause_split(idx, words):
    """Split a long run of word indices at its widest pause until no chunk exceeds MAXW words."""
    if len(idx) <= MAXW:
        return [idx]
    gaps = [(words[b]["start"] - words[a]["end"], i) for i, (a, b) in enumerate(zip(idx, idx[1:]), 1)
            if MAXW // 4 <= i <= len(idx) - MAXW // 4 and words[a]["end"] is not None and words[b]["start"] is not None]
    cut = max(gaps)[1] if gaps else len(idx) // 2
    return pause_split(idx[:cut], words) + pause_split(idx[cut:], words)


def human_lines(r, text, words, eng):
    """[(speaker, english, [word indices])] for a human transcript; words match its text.split() one to one."""
    t = r["transcript"]
    if t.endswith("document.csv"):
        src = [(x.get("Speaker") or "", (x.get("English") or "").strip(), x["Manx"] or "") for x in csv.DictReader(open(t, encoding="utf-8-sig"))]
    else:
        src = [("", "", line) for line in text.split("\n")]
    lines, i = [], 0
    for spk, en, manx in src:
        n = len(manx.split())
        if n:
            lines.append((spk, en, list(range(i, i + n))))
        i += n
    assert i == len(words), f"{r['id']}: {i} transcript tokens, {len(words)} aligned words"
    if eng and not any(en for _, en, _ in lines):
        owner = by_utterance([w["word"] for w in words], eng)
        lines = [("", eng[k][1], [i for _, i in g]) for k, g in
                 ((k, list(g)) for k, g in itertools.groupby(zip(owner, range(len(words))), key=lambda x: x[0]))]
    return [(spk, en, chunk) for spk, en, idx in lines for chunk in (pause_split(idx, words) if not en else [idx])]


def span(idx, words):
    ts = [(words[i]["start"], words[i]["end"]) for i in idx if words[i]["start"] is not None]
    return (min(s for s, _ in ts), max(e for _, e in ts)) if ts else (None, None)


def fill(spans, lo, hi):
    """Spread lines with no aligned word evenly between their neighbours."""
    spans = [list(s) for s in spans]
    i = 0
    while i < len(spans):
        if spans[i][0] is not None:
            i += 1
            continue
        j = i
        while j < len(spans) and spans[j][0] is None:
            j += 1
        a = spans[i - 1][1] if i else lo
        b = max(a, spans[j][0] if j < len(spans) else hi)
        for k in range(i, j):
            spans[k] = [a + (k - i) * (b - a) / (j - i), a + (k - i + 1) * (b - a) / (j - i)]
        i = j
    return spans


def deep_link(r):
    if r["video_id"]:
        return YT.replace("{video_id}", r["video_id"])
    media = r["media_url"] or (r["url"] if re.search(r"\.(mp3|m4a)$", r["url"], re.I) else "")
    return f"{media}#t={{t}}" if media and r["source"] != "clilstore" else None  # clilstore cannot seek (P2)


def collection(r):
    parts = [p for p in r["collection"].split("/") if p not in ("transcribed", "untranscribed", r["source"])]
    return "/".join(parts) or "misc"


@functools.cache
def corpus_manifests():
    return {d["ident"]: d for d in (json.loads(m.read_text(encoding="utf-8-sig"))
                                    for m in (REPO / "external/manx-search-data/OpenData").rglob("manifest.json.txt"))}


def export():
    sys.path.insert(0, str(REPO / "scripts"))
    from align import ALIGN, recordings, transcript  # timestamper's modules: titan only, unlike check()
    recs = {}
    for r in recordings():
        recs.setdefault(r["id"], r)  # the master repeats two ids; alignment used the first row too
    same = {r["id"]: [f"speech-{x}" for x in r["same_as"].split()] for r in table(DUPLICATES)}
    alt = collections.defaultdict(list)
    for r in recs.values():
        if r["dup_of"] and not r["dup_of"].startswith("disk:") and r["url"]:
            alt[r["dup_of"]].append(r["url"])
    register = [r for r in csv.DictReader(open(REPO / "registers/link_register.tsv", encoding="utf-8"), delimiter="\t")
                if r["status"] != "fixed"]
    issues = {r["id"]: r["issue"] for r in register}
    archived = {r["id"]: r["archive_url"] for r in register if r["archive_url"]}  # D12: check_links.py
    marks = "manx-punctuation " + json.loads(PUNCTUATION.read_text())["version"]
    eng = english({r["id"] for r in recs.values()})
    unfit = {r["id"] for r in table(REPO / "registers/no_transcript.tsv")}  # the AI text is too wrong to publish
    n = collections.Counter()
    for rid, r in recs.items():
        if (ALIGN / "human" / rid / f"{rid}_words.csv").exists():
            origin, words = "human", read_words(ALIGN / "human" / rid / f"{rid}_words.csv")
            confs = [""] * len(words)
            lines = [(spk, en, idx, "human", "", "", "") for spk, en, idx in human_lines(r, transcript(r), words, eng.get(rid))]
            lo, hi = 0.0, float(r["duration_s"] or 0) or max((w["end"] or 0) for w in words)
            spans = fill([span(idx, words) for _, _, idx, *_ in lines], lo, hi)
            cuts = [(f"{rid}-{k:03d}", a, b) for k, (a, b) in enumerate(spans, 1)]
            if (again := TURNS / "human" / f"{rid}.jsonl").exists():  # cut again by speaker and sentence (D148)
                segs, lines, spans, cuts, i = [json.loads(l) for l in open(again, encoding="utf-8")], [], [], [], 0
                who = speakers(rid, segs)
                for k, s in enumerate(segs, 1):
                    lines.append((who[s["speaker"]], "", list(range(i, i + s["words"])), "human", "", s["text"], ""))
                    spans.append((s["start"], s["end"]))
                    cuts.append((f"{rid}-s{k:03d}", s["start"], s["end"]))
                    i += s["words"]
                assert i == len(words), f"{rid}: {len(words)} words, {i} in its segments"
        elif (TURNS / "segments" / f"{rid}.jsonl").exists() and rid not in unfit:
            origin, (segs, conf_model) = "asr", spoken(rid)
            words, confs, lines, spans, cuts, who, songs = [], [], [], [], [], speakers(rid, segs), sung(rid, segs)
            for k, s in enumerate(segs, 1):
                if who[s["speaker"]] == MUSIC or s["turn"] in songs:  # no text: one empty line for all of it, until someone speaks (D181)
                    if lines and lines[-1][0] == MUSIC:
                        spans[-1], cuts[-1] = (spans[-1][0], max(spans[-1][1], s["end"])), (*cuts[-1][:2], max(cuts[-1][2], s["end"]))
                    else:
                        lines.append((MUSIC, "", [], "asr", "", "", ""))
                        spans.append((s["start"], s["end"]))
                        cuts.append((f"{rid}-s{k:03d}", s["start"], s["end"]))
                    continue
                said = s["text"] if s["lang"] == "en" else unmarked(s["text"])
                lines.append((who[s["speaker"]], "", list(range(len(words), len(words) + len(s["words"]))), "asr",
                              mean(s["confs"]), s["text"], "" if s["lang"] == "gv" else s["lang"]))
                words += [dict(word=w, start=a, end=b) for w, (_, a, b) in zip(said.split(), s["words"], strict=True)]
                confs += s["confs"]
                spans.append((s["start"], s["end"]))
                cuts.append((f"{rid}-s{k:03d}", s["start"], s["end"]))
        else:
            continue
        if not lines:  # an empty transcript
            continue
        lower = origin == "human" and r["transcript_form"] == "normalised"
        has_en, has_marks, has_lang = any(en for _, en, *_ in lines), origin == "asr" or lower and any(marked for *_, marked, _ in lines), any(lang for *_, lang in lines) or origin == "asr" and "" in confs
        d = OUT / r["source"] / collection(r) / rid
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "document.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["Segment", "Speaker", "Manx"] + ["Punctuated"] * has_marks + ["English"] * has_en + ["ManxColumnLanguage"] * has_lang
                       + ["SubStart", "SubEnd", "Origin", "Confidence", "CutStart", "CutEnd"])
            for (spk, en, idx, org, conf, marked, lang), (a, b), (seg, cut_a, cut_b) in zip(lines, spans, cuts):
                manx = " ".join(words[i]["word"] for i in idx)
                w.writerow([seg, spk, manx.lower() if lower else manx] + [marked] * has_marks + [" ".join(en.lower().split() if en.isupper() else en.split())] * has_en + [lang] * has_lang
                           + [f"{a:.2f}", f"{b:.2f}", org, conf, f"{cut_a:.2f}", f"{cut_b:.2f}"])
        with open(d / "words.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["line", "idx", "word", "start", "end", "status", "confidence"])
            for li, (_, _, idx, *_) in enumerate(lines):
                for k, i in enumerate(idx):
                    x = words[i]
                    al = x["start"] is not None
                    w.writerow([li, k, x["word"].lower() if lower else x["word"], f"{x['start']:.2f}" if al else "",
                                f"{x['end']:.2f}" if al else "", "aligned" if al else "unaligned", confs[i]])
        cw = corpus_manifests().get(r["corpus_work"], {})
        opening = " ".join(" ".join(words[i]["word"] for i in next((l[2] for l in lines if l[2]), [])).split()[:6])  # untitled: its first words
        m = {"ident": f"speech-{rid}", "name": cw.get("name") or unquote(r["title"]).strip()
             or f"{f'“{opening}…”' if opening else MUSIC} ({'Learn Manx app' if r['source'] == 'learn_manx' else r['source']})",
             **{k: cw[k] for k in ("createdCircaStart", "createdCircaEnd", "author", "notes", "translated") if k in cw},
             **({"createdCircaStart": r["date"], "createdCircaEnd": r["date"]} if len(r["date"]) > 4  # a day
                else {"createdCircaStart": f"{r['date']}-01-01", "createdCircaEnd": f"{r['date']}-12-31"} if r["date"] else {}),
             "source": r["url"] if r["link_class"] in ("youtube_video", "web_page") else None,
             "platform": r["source"], **{k: r[k] for k in ("domain", "style") if r[k]}, "resource_id": rid, "origin": origin,
             **({"asr_model": ASR_MODEL, "confidence_model": conf_model, "punctuation_model": marks} if origin == "asr" else {"transcript_form": r["transcript_form"], **({"punctuation_model": marks} if has_marks else {})}),
             "aligner": "timestamper", "duration": float(r["duration_s"] or 0) or None,
             "deep_link": deep_link(r) if rid not in issues else None, "alt_urls": alt.get(rid, []),
             "link_status": issues.get(rid, "ok"), **({"archive_url": archived[rid]} if rid in archived else {}),
             **({"corpus_work": r["corpus_work"]} if r["corpus_work"] else {}),
             **({"same_as": same[rid]} if rid in same else {})}
        (d / "manifest.json.txt").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        n[origin] += 1
        n["lines"] += len(lines)
        n["words"] += len(words)
    print(f"export: {n['human']} human + {n['asr']} asr works, {n['lines']} lines, {n['words']} words -> {OUT}")


def mean(confidences):
    """A line's confidence from its words' (D119), of those that have one"""
    own = [c for c in confidences if c != ""]
    return round(sum(own) / len(own)) if own else ""


def published(ref):
    """{recording: [(segment, cut start, cut end)]} at commit REF, for the recordings whose document.csv has changed since"""
    def git(*args, **kw):
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8", check=True, **kw).stdout
    out = {}
    for f in git("-c", "core.quotepath=off", "diff", "--name-only", "--no-renames", "--diff-filter=MD", ref, "--", "OpenData").splitlines():
        if f.endswith("/document.csv"):
            rows = list(csv.DictReader(io.StringIO(git("show", f"{ref}:{f}"))))
            if rows and "Segment" in rows[0]:
                out[Path(f).parent.name] = [(r["Segment"], r["CutStart"], r["CutEnd"]) for r in rows]
    return out


def check(ref="HEAD"):
    """Data CI over OpenData: fails (exit 1) on the first 20 problems."""
    errs = []
    before, segments, wrong = published(ref), set(), wrong_audio()
    if gone := removed():
        paths, tables, episodes = traces(gone)
        errs += [f"{p.relative_to(REPO)}: of a removed recording" for p in paths]
        errs += [f"{f.relative_to(REPO)}: rows of removed recordings: {', '.join(sorted(set(found))[:5])}" for f, found in tables]
        errs += [f"registers/{PODCAST.name}: {rid} was removed but has its title or summary" for rid in episodes]
    need = {"ident", "name", "source", "platform", "resource_id", "origin", "aligner", "deep_link", "alt_urls", "link_status"}
    idents, punctuated, bare, translated, untranslated, same_as = set(), [], [], [], [], {}
    works = sorted(OUT.rglob("manifest.json.txt"))
    for mf in works:
        d = mf.parent
        m = json.loads(mf.read_text(encoding="utf-8"))
        bad = lambda msg: errs.append(f"{d.relative_to(REPO)}: {msg}")  # noqa: E731
        if need - m.keys():
            bad(f"manifest lacks {sorted(need - m.keys())}")
        if m.get("ident") in idents:
            bad("duplicate ident")
        idents.add(m.get("ident"))
        same_as[m.get("ident")] = m.get("same_as", [])
        reader = csv.DictReader(open(d / "document.csv", encoding="utf-8"))
        doc, cols = list(reader), reader.fieldnames or []
        if not doc and m["resource_id"] not in wrong:
            bad("no lines")
        if m["origin"] == "asr" and any(is_wrong(l["Segment"], wrong) for l in doc):
            bad("has the AI text of another recording (registers/wrong_audio.tsv)")
        if ("Punctuated" in cols) != ("punctuation_model" in m):
            bad("the column Punctuated and the manifest's punctuation_model go together")
        if "Punctuated" in cols:
            for l in doc:
                if re.sub("[.,?]", "", l["Punctuated"]).lower() != re.sub("[.,?]", "", l["Manx"]).lower():
                    bad(f"{l['Segment']}: punctuation changed the words")
        if doc and (m["origin"] == "asr" or m.get("transcript_form") == "normalised"):
            (punctuated if "Punctuated" in cols else bare).append(d)
        if ("MachineEnglish" in cols) != ("translation_model" in m):
            bad("the column MachineEnglish and the manifest's translation_model go together")
        if "MachineEnglish" in cols:
            for l in doc:
                if bool(l["MachineEnglish"]) != corrections.needs_english(l):
                    bad(f"{l['Segment']}: machine English where it does not belong, or none where it does")
        if any(map(corrections.needs_english, doc)):
            (translated if "MachineEnglish" in cols else untranslated).append(d)
        if [c for c in cols if c not in ("English", "MachineEnglish", "Punctuated", "ManxColumnLanguage")] != ["Segment", "Speaker", "Manx", "SubStart", "SubEnd", "Origin", "Confidence", "CutStart", "CutEnd"]:
            bad(f"document.csv columns {cols}")
            continue
        for i, l in enumerate(doc):
            a, b = float(l["SubStart"]), float(l["SubEnd"])
            if not 0 <= a <= b or (not l["Manx"]) != (l["Speaker"] == MUSIC and l["Origin"] == "asr") or l["Origin"] not in ("human", "asr") \
                    or (l["Confidence"] != "" if l["Origin"] == "human" else not 0 <= int(l["Confidence"] or 0) <= 100) \
                    or l.get("ManxColumnLanguage", "") not in ("", "en", "mixed") or l.get("ManxColumnLanguage") == "en" and l["Confidence"]:
                bad(f"line {i}: {l}")
            if not l["Segment"] or l["Segment"] in segments:
                bad(f"line {i}: missing or repeated segment ID {l['Segment']!r}")
            segments.add(l["Segment"])
        old = before.pop(m["resource_id"], [])
        ids = {s for s, *_ in old}
        now = [(l["Segment"], l["CutStart"], l["CutEnd"]) for l in doc if l["Segment"] in ids]
        old = [o for o in old if m["origin"] != "asr" or not is_wrong(o[0], wrong)]
        if doc and all(re.search(r"-s\d+$", l["Segment"]) for l in doc):  # the one time a recording was cut anew (D134, D148)
            old = [o for o in old if re.search(r"-s\d+$", o[0])]
        music = [(float(l["CutStart"]), float(l["CutEnd"])) for l in doc if not l["Manx"]]
        quiet = {o[0] for o in old if any(a <= float(o[1]) and float(o[2]) <= b for a, b in music)}  # found to be music since (D181)
        old, now = [o for o in old if o[0] not in quiet], [n for n in now if n[0] not in quiet]
        if now != old:
            changed = [o[0] for o in old if o not in now]
            bad(f"published segments lost or recut: {', '.join(changed[:5])}" if changed else "published segments reordered")
        if ("confidence_model" in m) != (m["origin"] == "asr"):
            bad("an AI recording's manifest has confidence_model, and no other's")
        prev, own = -1.0, collections.defaultdict(list)
        for x in csv.DictReader(open(d / "words.csv", encoding="utf-8")):
            li = int(x["line"])
            conf = x.get("confidence")
            if conf != "" if m["origin"] == "human" else not (conf == "" or re.fullmatch(r"\d+", conf or "") and int(conf) <= 100):
                bad(f"word confidence {x}")
            elif m["origin"] == "asr":
                own[li].append(int(conf) if conf else "")
            if not 0 <= li < len(doc) or (x["status"] == "aligned") != (x["start"] != ""):
                bad(f"word {x}")
            elif x["start"]:
                s, e = float(x["start"]), float(x["end"])
                if not (s <= e and float(doc[li]["SubStart"]) - 0.01 <= s and e <= float(doc[li]["SubEnd"]) + 0.01):
                    bad(f"word outside its line or reversed: {x}")
                if m["origin"] == "human" and s < prev - 0.01:
                    bad(f"word times go backwards: {x}")
                prev = s
        for li, confs in own.items():
            if "" in confs and "ManxColumnLanguage" not in cols:  # only the English recogniser's words have none
                bad(f"line {li}: a word has no confidence")
            if li < len(doc) and doc[li]["Confidence"] != str(mean(confs)):
                bad(f"{doc[li]['Segment']}: its confidence is not the mean of its words'")
        if len(errs) >= 20:
            break
    else:
        errs += [f"{rid}: published recording lost" for rid in before if rid not in gone]
        for ident, others in same_as.items():
            if ident in others or any(ident not in same_as.get(x, []) for x in others):
                errs.append(f"{ident}: same_as must name other recordings of the corpus that name it back: run scripts/duplicates.py")
        if punctuated and bare:
            errs.append(f"{len(bare)} recordings lack punctuation, such as {bare[0].name}: run scripts/punctuate.py")
        if translated and untranslated:
            errs.append(f"{len(untranslated)} recordings lack machine English, such as {untranslated[0].name}: run scripts/translate.py")
    print("\n".join(errs) or f"check: {len(works)} works OK")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    check(*sys.argv[2:]) if sys.argv[1:2] == ["check"] else export()
