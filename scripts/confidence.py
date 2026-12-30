"""Confidence of the ASR words (Step 3, D118-D131): the probability that a word is right, fitted on human transcripts.

  python scripts/confidence.py fit     compare the methods on held-out recordings and speakers, choose one, and write the fit
                                       to scripts/confidence.json (used until the next fit, D131)
  python scripts/confidence.py words   apply it to every ASR segment -> asr/word_confidence.tsv (only what is new)
Test material: the Loayr-v2 test sets (asr/calib.b1.score.jsonl) and the interviews (asr_interviews/, decoded with ASR_WORK).
The report goes to work/step3/: report.txt, reliability.png, words.tsv (every scored word), missing.tsv.
A better method replaces a simpler one only if its gain in NCE has a 95% interval, over recordings, above zero.
"""
import collections
import csv
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np

import asr

DATA = Path("/store/store3/data/Manx_Resources/manx_speech_corpus")
INTERVIEWS = {"0001": "Kneen", "0003": "Kneen", "0004": "Kneen", "0005": "Kneen", "0009": "Maddrell", "0010": "Maddrell"}
OUT = DATA / "work/step3"
LM_TEXT = Path("/exp/exp5/acp24csb/language_modelling/data/train/norm")
FIT = Path(__file__).with_name("confidence.json")
WORDS = asr.WORK / "word_confidence.tsv"
GREEN, AMBER = 80, 60  # the site's colours (D132)
LONG = "piecewise linear on agreement"  # segments over 30 s have agreement only (D129)
WILD = None  # unclear in the human transcript: whatever the ASR has there is not scored (D101)
FILLERS = {"err", "erm", "um", "umm", "uh", "uhm", "hmm", "mm", "mmm"}  # not er, which is a Manx word
JOIN = 4  # words that may be written as one: er lhiam, coar ny hastan


# The human and the ASR words

def norm(w):
    return re.sub(r"[^\w]|_", "", w.lower().replace("ç", "c"))


def human_tokens(text):
    """[(normalised word or WILD, does it count)]: fillers, cut-off words and repeats do not count (D100)"""
    text = re.sub(r"\[(?!\?)[^\]]*\]", " ", text)                                # [laughs], [sic]
    text = re.sub(r"\([^)]*\)|\[\?\][\w'’-]+\[\?\]|[\w'’-]*\[\?+\]?[\w'’-]*", " \0 ", text)  # (unclear), word[?], [?]
    out, last = [], None
    for t in text.split():
        if t == "\0":
            out.append((WILD, False))
            last = None
        elif w := norm(t):
            cut = re.search(r"\w-+[^\w]*$", t)
            out.append((w, not (cut or w in FILLERS or w == last)))
            last = w
    return out


def match(hyp, ref, htime=None, rtime=None, window=10.0):
    """The least-cost alignment of the ASR words with the human tokens (insertion and deletion 3, substitution 4, as sclite;
    words that differ only in spaces are equal). With times, words further apart than the window are never matched.
    -> per ASR word 1 right, 0 wrong, -1 not scored; the human word opposite; the indices of the missing human words"""
    n, m, INF = len(hyp), len(ref), math.inf
    first, last = [0] * (n + 1), [m] * (n + 1)  # the human tokens within the window of ASR word i (from 1)
    if htime is not None:
        a = b = 0
        for i in range(1, n + 1):
            while a < m and rtime[a] < htime[i - 1] - window:
                a += 1
            while b < m and rtime[b] <= htime[i - 1] + window:
                b += 1
            first[i], last[i] = a, max(a, b)
        last[n] = m
    cost, back = [{} for _ in range(n + 1)], [{} for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(first[max(0, i - 1)], last[i] + 1):
            best, step = (0, None) if i == j == 0 else (INF, None)

            def offer(pi, pj, c, kind):
                nonlocal best, step
                p = cost[pi].get(pj, INF) + c
                if p < best:
                    best, step = p, (pi, pj, kind)
            if i and j and ref[j - 1][0] is not WILD:
                offer(i - 1, j - 1, 0 if hyp[i - 1] == ref[j - 1][0] else 4, "same" if hyp[i - 1] == ref[j - 1][0] else "sub")
                for k in range(2, JOIN + 1):
                    if i >= k and "".join(hyp[i - k:i]) == ref[j - 1][0]:
                        offer(i - k, j - 1, 0, "same")
                    if j >= k and all(r is not WILD for r, _ in ref[j - k:j]) and "".join(r for r, _ in ref[j - k:j]) == hyp[i - 1]:
                        offer(i - 1, j - k, 0, "same")
            if i:
                wild = j and ref[j - 1][0] is WILD
                offer(i - 1, j, 1 if wild else 3, "wild" if wild else "ins")
            if j:
                offer(i, j - 1, 3 if ref[j - 1][1] else 0.5 if ref[j - 1][0] is not WILD else 0, "del")
            if step or i == j == 0:
                cost[i][j], back[i][j] = best, step
    right, opposite, missing, (i, j) = [0] * n, [""] * n, [], (n, m)
    while i or j:
        pi, pj, kind = back[i][j]
        counts = any(c for _, c in ref[pj:j])
        for k in range(pi, i):
            opposite[k] = " ".join(r for r, _ in ref[pj:j] if r)
            right[k] = -1 if kind == "wild" or (kind != "ins" and not counts) or (kind == "ins" and hyp[k] in FILLERS) else int(kind == "same")
        if kind == "del" and ref[pj][1]:
            missing.append(pj)
        i, j = pi, pj
    return right, opposite, missing


# The evidence for each ASR word

EVIDENCE = ["agreement", "in_tdnn", "in_whisper", "weight", "votes", "logp", "length"]


def hits(words, other):
    import jiwer
    m = np.zeros(len(words))
    if words and other:
        for c in jiwer.process_words(" ".join(other), " ".join(words)).alignments[0]:
            if c.type == "equal":
                m[c.hyp_start_idx:c.hyp_end_idx] = 1
    return m


def evidence(cands, weights):
    """The picked text's words and, for each, the values of EVIDENCE"""
    text = asr.pick(cands, weights)
    words = text.split()
    tdnn = next((c[0] for c in cands if c[2]["tdnn"]), "")
    sc = np.array([c[1] + sum(weights.get(k, 0) * c[2][k] for k in asr.FEATS) for c in cands])
    share = np.exp(sc - sc.max())
    share /= share.sum()
    has = np.array([hits(words, c[0].split()) for c in cands]).reshape(len(cands), len(words))
    logp = max(-5.0, next(c[1] for c in cands if c[0] == text) / max(1, len(text)))
    n = len(words)
    return words, np.c_[np.full(n, asr.agreement(cands)), hits(words, tdnn.split()), hits(words, cands[0][0].split()),
                        share @ has, has.mean(0), np.full(n, logp), [min(len(w), 12) for w in words]]


def material():
    """One row per ASR word of the test material: set, group (recording), speaker, segment, word, human word, right, evidence"""
    import kenlm
    weights = json.loads((asr.WORK / "weights.json").read_text())
    lm = kenlm.Model(asr.LM)
    rows, missing = [], []
    ref, segs = asr.calib_split()
    feats = asr.features(asr.WORK / "calib.b1.score.jsonl", lm)
    for s in segs:
        if s in feats:
            words, ev = evidence(feats[s], weights)
            keep = [i for i, w in enumerate(words) if norm(w)]
            tokens = human_tokens(ref[s])
            right, opp, miss = match([norm(words[i]) for i in keep], tokens)
            rec = s.rpartition("-")[0]
            rows += [["Loayr", rec, rec, s, words[i], o, r, *ev[i]] for i, r, o in zip(keep, right, opp)]
            missing.append(("Loayr", rec, s, len(miss), sum(c for _, c in tokens)))
    work = DATA / "asr_interviews"
    feats = {}
    for f in work.glob("segments.b1*.score.jsonl"):
        feats.update(asr.features(f, lm))
    times = {l.split()[0]: l.split()[1:] for l in open(work / "kaldi/data/interviews/segments_lmwt9")}
    for sa, speaker in INTERVIEWS.items():
        rec = f"msd-UOSH-HOYFM-SA{sa}"
        tokens, rtime, lines, last = [], [], list(csv.DictReader(open(next(asr.REPO.glob(f"OpenData/*/*/{rec}/document.csv")), encoding="utf-8"))), 0.0
        for l in lines:
            a = float(l["SubStart"]) if l["SubStart"] else last
            b = max(a, float(l["SubEnd"])) if l["SubEnd"] else a
            ts = human_tokens(l["Manx"])
            tokens += ts
            rtime += [a + (b - a) * (k + 0.5) / len(ts) for k in range(len(ts))]
            last = b
        rtime = list(np.maximum.accumulate(rtime)) if rtime else []
        hyp, htime, info = [], [], []
        for s in sorted((s for s in feats if times[s][0] == rec), key=lambda s: float(times[s][1])):
            words, ev = evidence(feats[s], weights)
            a, b = float(times[s][1]), float(times[s][2])
            for i, w in enumerate(words):
                if norm(w):
                    hyp.append(norm(w))
                    htime.append(a + (b - a) * (i + 0.5) / len(words))
                    info.append((s, w, ev[i]))
        right, opp, miss = match(hyp, tokens, htime, rtime)
        rows += [["interviews", rec, speaker, s, w, o, r, *e] for (s, w, e), r, o in zip(info, right, opp)]
        spans = [(float(times[s][1]), float(times[s][2]), s) for s in feats if times[s][0] == rec]
        gone = set(miss)
        for k, (_, counts) in enumerate(tokens):
            if counts:  # each human word under the segment nearest its time
                d, s = min((max(a - rtime[k], rtime[k] - b, 0), s) for a, b, s in spans)
                missing.append(("interviews", rec, s if d <= 1 else "", int(k in gone), 1))
    return rows, missing


# The methods: each turns the evidence into the inputs of a logistic fit (isotonic apart)

def knots(e):
    a = e[:, 0]
    return np.c_[a, np.maximum(0, a - 0.6), np.maximum(0, a - 0.9)]


def both(e):
    b = e[:, 1] * e[:, 2]
    return np.c_[e[:, 0], b, e[:, 0] * b]


METHODS = {"piecewise linear on agreement": knots, "isotonic on agreement": None, "agreement, word in both": both,
           "+ candidates that have it": lambda e: e[:, :5], "+ Whisper score, word length": lambda e: e[:, :7]}
BASE = "agreement as shown now"


def logistic(x, y, w, ridge=1e-3):
    """Weighted logistic regression by Newton's method -> coefficients on the raw inputs, intercept first"""
    mu, sd = np.average(x, axis=0, weights=w), x.std(0) + 1e-9
    z, w = np.c_[np.ones(len(x)), (x - mu) / sd], w / w.sum()
    c, pen = np.zeros(z.shape[1]), ridge * np.eye(z.shape[1])
    pen[0, 0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-z @ c))
        step = np.linalg.solve((z * (w * p * (1 - p))[:, None]).T @ z + pen, z.T @ (w * (p - y)) + pen @ c)
        c -= step
        if abs(step).max() < 1e-9:
            break
    return np.r_[c[0] - (c[1:] * mu / sd).sum(), c[1:] / sd]


def fit_predict(name, ev, y, w, new):
    if METHODS[name] is None:
        from scipy.optimize import isotonic_regression
        a, i = np.unique(ev[:, 0], return_inverse=True)
        n = np.bincount(i, w)
        f = isotonic_regression(np.bincount(i, w * y) / n, weights=n).x
        return np.interp(new[:, 0], a, np.clip(f, 0.01, 0.99))
    c = logistic(METHODS[name](ev), y, w)
    return 1 / (1 + np.exp(-(c[0] + METHODS[name](new) @ c[1:])))


# The measures (as the calibration appendix of the reduction-measures report)

def ece(p, y, bins=10):
    parts = np.array_split(np.argsort(p, kind="stable"), bins)  # equal-sized bins
    return sum(len(i) * abs(p[i].mean() - y[i].mean()) for i in parts) / len(y)


def loss(p, y):
    p = np.clip(p, 0.01, 0.99)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def nce(p, y):
    b = y.mean()
    return 1 - loss(p, y).mean() / loss(np.full(len(y), b), y).mean()


def auc(p, y):
    from scipy.stats import rankdata
    r, n = rankdata(p), y.sum()
    return (r[y == 1].sum() - n * (n + 1) / 2) / (n * (len(y) - n))


def equal_weight(sets):
    """Each set counts the same in total"""
    n = collections.Counter(sets)
    return np.array([1 / n[s] for s in sets])


def fit():
    OUT.mkdir(parents=True, exist_ok=True)
    rows, missing = material()
    with open(OUT / "words.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["set", "recording", "speaker", "segment", "word", "human", "right"] + EVIDENCE)
        w.writerows(r[:7] + [f"{v:.4f}" for v in r[7:]] for r in rows)
    with open(OUT / "missing.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["set", "recording", "segment", "missing", "words"])
        w.writerows(missing)
    compare()


def scored():
    rows = [r for r in csv.DictReader(open(OUT / "words.tsv", encoding="utf-8"), delimiter="\t") if r["right"] != "-1"]
    col = lambda k: np.array([r[k] for r in rows])  # noqa: E731
    return rows, col("set"), col("recording"), col("speaker"), col("right").astype(float), np.array([[float(r[k]) for k in EVIDENCE] for r in rows])


def held_out(name, sets, folds, y, ev, train=None):
    """Predictions for every word, from a fit without its fold (on the sets in train only, if given)"""
    p = np.zeros(len(y))
    for f in np.unique(folds):
        te = folds == f
        tr = ~te & (np.isin(sets, train) if train else True)
        p[te] = fit_predict(name, ev[tr], y[tr], equal_weight(sets[tr]), ev[te])
    return p


def in_lm(segments, n=6):
    """The share of each Loayr segment's n-word runs that are in the language model's training text (nan if it is shorter)"""
    def runs(text):
        w = [x for t in text.replace("-", " ").split() if (x := norm(t))]
        return [" ".join(w[i:i + n]) for i in range(len(w) - n + 1)]
    ref, _ = asr.calib_split()
    own = {s: runs(ref[s]) for s in segments}
    want, seen = {x for v in own.values() for x in v}, set()
    for f in LM_TEXT.iterdir():
        for l in open(f, encoding="utf-8", errors="replace"):
            seen.update(want.intersection(runs(l)))
    return {s: np.mean([x in seen for x in v]) if v else math.nan for s, v in own.items()}


def compare():
    rng = np.random.default_rng(0)
    rows, sets, recs, folds, y, ev = scored()  # speaker = recording for Loayr
    names, groups = ["Loayr", "interviews"], {s: np.unique(recs[sets == s]) for s in ("Loayr", "interviews")}
    where = {r: np.where(recs == r)[0] for r in np.unique(recs)}
    lines = []
    say = lines.append
    pred = {BASE: np.clip(ev[:, 0], 0.01, 0.99), **{m: held_out(m, sets, folds, y, ev) for m in METHODS}}
    draws = [{s: np.concatenate([where[r] for r in rng.choice(groups[s], len(groups[s]))]) for s in names} for _ in range(500)]
    for s in names:
        i = sets == s
        say(f"\n{s}: {len(groups[s])} recordings, {i.sum()} ASR words, {100 * y[i].mean():.1f}% right (recordings held out; speakers for the interviews)")
        say(f"  {'':32s}  mean    ECE    NCE  [95% by recording]   AUC")
        for m, p in pred.items():
            b = [nce(p[d[s]], y[d[s]]) for d in draws]
            say(f"  {m:32s} {p[i].mean():5.3f}  {ece(p[i], y[i]):5.3f}  {nce(p[i], y[i]):5.2f}  [{np.percentile(b, 2.5):5.2f}, {np.percentile(b, 97.5):5.2f}]  {auc(p[i], y[i]):5.3f}")
    say("\nNCE, mean of the two sets: gain over the simpler method, 95% interval by recording")
    ms = list(METHODS)

    def gain(m, q):
        g = [np.mean([nce(pred[m][d[s]], y[d[s]]) - nce(pred[q][d[s]], y[d[s]]) for s in names]) for d in draws]
        return np.percentile(g, [2.5, 97.5])

    for k, m in enumerate(ms[1:], 1):
        for q in ms[:k]:
            d = np.mean([nce(pred[m][sets == s], y[sets == s]) - nce(pred[q][sets == s], y[sets == s]) for s in names])
            say("  {:32s} over {:32s} {:+.3f} [{:+.3f}, {:+.3f}]".format(m, q, d, *gain(m, q)))
    chosen = ms[0]
    for m in ms[1:]:
        if gain(m, chosen)[0] > 0:
            chosen = m
    say(f"\nChosen: {chosen}")
    i = sets == "interviews"
    train = names
    off = abs(pred[chosen][i].mean() - y[i].mean())
    say(f"Held-out interviews: mean confidence {100 * off:.1f} points from the share right")
    if off > 0.05:  # D130
        train = ["Loayr"]
        say("More than 5 points: the fit is on Loayr alone")
    say("\nFitted on one set only, tested on the other (mean confidence / share right / ECE / NCE)")
    for a, b in (names, names[::-1]):
        i, j = sets == a, sets == b
        for m in METHODS:
            p = fit_predict(m, ev[i], y[i], np.ones(i.sum()), ev[j])
            say(f"  {a:10s} -> {b:10s} {m:32s} {p.mean():.3f} / {y[j].mean():.3f} / {ece(p, y[j]):.3f} / {nce(p, y[j]):5.2f}")
    say("\nBy interview speaker, that speaker held out (mean confidence / share right)")
    for k in np.unique(folds[sets == "interviews"]):
        i = folds == k
        say(f"  {k}: " + "; ".join(f"{m}: {pred[m][i].mean():.3f}" for m in METHODS) + f"; right {y[i].mean():.3f} ({i.sum()} words)")
    say(f"\nLoayr by whether its text is in the language model's training text ({chosen}): mean confidence / share right")
    share = in_lm({r["segment"] for r in rows if r["set"] == "Loayr"})
    seen = np.array([share.get(r["segment"], math.nan) for r in rows])
    for lab, i in (("at least half of it", seen >= 0.5), ("none of it", seen == 0)):
        say(f"  {lab:20s} {pred[chosen][i].mean():.3f} / {y[i].mean():.3f} ({i.sum()} words)")
    say(f"\nBy the colour of the segment (green from {GREEN}, red below {AMBER}; held out): segments, share right, missing human words")
    segs = np.array([r["segment"] for r in rows])
    own, at = np.unique(segs, return_inverse=True)
    conf = dict(zip(own, np.rint(100 * np.bincount(at, pred[chosen]) / np.bincount(at))))
    miss = list(csv.DictReader(open(OUT / "missing.tsv", encoding="utf-8"), delimiter="\t"))
    colour = lambda s: None if s not in conf else "green" if conf[s] >= GREEN else "amber" if conf[s] >= AMBER else "red"  # noqa: E731
    of = np.array([colour(s) for s in segs])
    for s in names:
        for c in ("green", "amber", "red", None):
            i, m = (sets == s) & (of == c), [x for x in miss if x["set"] == s and colour(x["segment"]) == c]
            n = sum(int(x["words"]) for x in m)
            if n:
                right = f"{100 * y[i].mean():5.1f}% right" if i.any() else " " * 12
                say(f"  {s:10s} {c or 'no segment':10s} {len(set(segs[i])):5d}  {right}  {100 * sum(int(x['missing']) for x in m) / n:5.1f}% of {n} missing")
    (OUT / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    chart(pred, chosen, sets, y)
    i = np.isin(sets, train)
    w = equal_weight(sets[i])
    FIT.write_text(json.dumps({
        "version": f"{date.today()} {'+'.join(train)}", "method": chosen,
        "coefficients": {m: [round(float(c), 6) for c in logistic(METHODS[m](ev[i]), y[i], w)] for m in dict.fromkeys((chosen, LONG))}},
        indent=2) + "\n", encoding="utf-8")


def chart(pred, chosen, sets, y, bins=10):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.6), sharey=True)
    for ax, s in zip(axes, ("Loayr", "interviews")):
        ax.plot([0, 1], [0, 1], "--", color="0.6", lw=1)
        for m, c, mark in ((BASE, "#c44e52", "s"), (chosen, "#4c72b0", "o")):
            p, t = pred[m][sets == s], y[sets == s]
            parts = np.array_split(np.argsort(p, kind="stable"), bins)
            ax.plot([p[i].mean() for i in parts], [t[i].mean() for i in parts], mark + "-", color=c, ms=5, lw=1.2,
                    label=m if m == BASE else "new confidence")
        ax.set(title=f"{s}, held out", xlabel="confidence", xlim=(0, 1), ylim=(0, 1))
    axes[0].set_ylabel("share of words right")
    axes[0].legend(loc="upper left", frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "reliability.png", dpi=150)


# Every ASR segment

def apply_fit(fitted, method, ev):
    """The confidence of each word, 0-100"""
    c = fitted["coefficients"][method]
    return np.rint(100 / (1 + np.exp(-(c[0] + METHODS[method](ev) @ c[1:])))).astype(int)


def scored_words(line):
    """A line of a score file -> its segment, picked text and each word's confidence"""
    (seg, cands), = asr.features([line], LM_).items()
    words, ev = evidence(cands, WEIGHTS)
    return seg, " ".join(words), " ".join(map(str, apply_fit(FITTED, FITTED["method"], ev)))


def words():
    """asr/word_confidence.tsv: version, segment, text, the confidence of each word of the text"""
    global LM_, WEIGHTS, FITTED
    from multiprocessing import Pool
    import kenlm
    FITTED, WEIGHTS = json.loads(FIT.read_text()), json.loads((asr.WORK / "weights.json").read_text())
    segments = list(csv.DictReader(open(asr.WORK / "asr_segments.tsv", encoding="utf-8"), delimiter="\t"))
    done = {}
    if WORDS.exists():
        done = {(r["segment"], r["text"]): r["confidence"] for r in csv.DictReader(open(WORDS, encoding="utf-8"), delimiter="\t")
                if r["version"] == FITTED["version"]}
    need = {s["segment"]: s for s in segments if (s["segment"], s["text"]) not in done}
    print(f"words: {len(need)} of {len(segments)} segments to do", flush=True)
    for s in list(need.values()):
        if s["text_source"] == "tdnn_longform":
            n = len(s["text"].split())
            ev = np.tile([float(s["confidence"]) / 100] + [0.0] * (len(EVIDENCE) - 1), (n, 1))
            done[s["segment"], s["text"]] = " ".join(map(str, apply_fit(FITTED, LONG, ev)))
            del need[s["segment"]]
    if need:
        LM_ = kenlm.Model(asr.LM)
        lines = {}
        for f in sorted(asr.WORK.glob(f"segments.b{WEIGHTS['beam']}*.score.jsonl")):
            for l in open(f, encoding="utf-8"):
                if (seg := json.loads(l)["seg"]) in need:
                    lines[seg] = l
        with Pool(8) as pool:
            for seg, text, conf in pool.imap_unordered(scored_words, lines.values(), 200):
                done[seg, text] = conf
    with open(WORDS.with_suffix(".tmp"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["version", "segment", "text", "confidence"])
        for s in segments:
            w.writerow([FITTED["version"], s["segment"], s["text"], done[s["segment"], s["text"]]])
    WORDS.with_suffix(".tmp").replace(WORDS)
    print(f"words: {len(segments)} segments -> {WORDS}")


if __name__ == "__main__":
    {"fit": fit, "words": words}[sys.argv[1]](*sys.argv[2:])
