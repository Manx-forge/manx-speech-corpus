"""Step 4 (D134-D151): transcribe recordings by speaker turn, with English as English, and cut them into segments of one speaker.

  turns.py loayr                 the Loayr-v2 test clips as recordings loayr-<id>, one turn a clip (they have no whole recordings)
  turns.py segment ID...  (GPU)  who speaks when -> turns/<id>.jsonl; also the turns' short ones joined and long ones halved
  turns.py tdnn NAME ID...       TDNN 10-best of every turn, one Kaldi run called NAME -> tdnn/<id>.jsonl
  turns.py decode ID...   (GPU)  standard and fine-tuned Whisper, every candidate scored -> stock/<id>.jsonl, ft/<id>.jsonl
  turns.py steady ID...   (GPU)  the standard Whisper again where it repeats itself -> steady/<id>.jsonl
  turns.py lid ID...      (GPU)  two letter recognisers that cannot translate, English and Manx -> lid/<id>.jsonl
  turns.py text ID...            rescoring, language, noise -> text/<id>.jsonl
  turns.py align NAME ID...      word times (align.py) -> words/<id>/
  turns.py cut ID...             punctuation, then segments -> segments/<id>.jsonl
  turns.py human ID...           a human transcript of several lines cut again by speaker and sentence (D148), after `segment`; no word
                                 changes, and a normalised one gets punctuation -> human/<id>.jsonl
ID may be @file, a list of them (first column, header "id"), or `new`: every recording that has no transcript and no segments yet. Each stage skips the recordings it has done; delete a file to redo it.
Everything is under WORK. `segment` needs the whisperx env, the others speechbrain's. The method, the rescoring weights and the
thresholds are those of the Triskelion transcripts; nothing of that job's audio or text is used (D39).
"""
import collections
import csv
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
DATA = Path("/store/store3/data/Manx_Resources/manx_speech_corpus")
WORK = Path(os.environ.get("TURNS_WORK", DATA / "turns"))
SR = 16000
# turns: at most MAX_LEN s; a speaker's turns less than MERGE_GAP s apart are one; those under SHORT s are also decoded joined to a
# neighbour less than SHORT_GAP s away, and those over HALF_MIN s in two halves
MAX_LEN, MIN_SPLIT, MERGE_GAP, MIN_LEN, PAD = 28.0, 10.0, 0.5, 0.3, 0.1
SHORT, SHORT_GAP, HALF_MIN = 1.0, 0.6, 15.0
WEIGHTS = {"lm": 0.1, "tdnn": 2.5, "tdnnk": 3, "w": -8, "short2": 0.25}


def rows(path):
    return [json.loads(l) for l in open(path, encoding="utf-8")] if path.exists() else []


def save(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
    tmp.replace(path)


def todo(stage, ids):
    left = [i for i in ids if not (WORK / stage / f"{i}.jsonl").exists()]
    print(f"{stage}: {len(left)} of {len(ids)} recordings to do", flush=True)
    return left


def by_id(rid, stage):
    return {r["id"]: r for r in rows(WORK / stage / f"{rid}.jsonl")}


def register():
    return {r["id"]: r for r in csv.DictReader(open(REPO / "registers/recordings.tsv", encoding="utf-8"), delimiter="\t")}


def wav16(src, rid):
    """The recording as a 16 kHz mono wav: itself if it is one, else a copy"""
    try:
        with wave.open(src) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (SR, 1, 2):
                return src
    except wave.Error:
        pass
    out = WORK / "wav16k" / f"{rid}.wav"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le",
                        "-f", "wav", str(out) + ".tmp"], check=True)
        os.replace(str(out) + ".tmp", out)
    return str(out)


def audio(wav, start=0.0, end=None):
    with wave.open(str(wav)) as w:
        n = w.getnframes()
        a, b = max(0, int(start * SR)), n if end is None else min(n, int(end * SR))
        w.setpos(a)
        return np.frombuffer(w.readframes(b - a), dtype=np.int16).astype(np.float32) / 32768


# Turns

def quietest(x, a, b, win=0.2, hop=0.05):
    """The middle of the quietest stretch of x between a and b seconds"""
    at = np.arange(int(a * SR), int(b * SR) - int(win * SR), int(hop * SR))
    return (at[int(np.argmin([np.mean(x[i:i + int(win * SR)] ** 2) for i in at]))] + int(win * SR) // 2) / SR


def with_variants(turns, x):
    """The turns, then the clips decoded besides them: short turns joined to a neighbour (`of` = its members), long ones halved"""
    turns = [{**t, "kind": "turn"} for t in turns]
    group, out = list(range(len(turns))), []
    for i, t in enumerate(turns):
        if t["end"] - t["start"] >= SHORT:
            continue
        best = None
        for j in (i - 1, i + 1):
            if 0 <= j < len(turns) and turns[j]["speaker"] == t["speaker"] and turns[j]["wav"] == t["wav"]:
                gap = turns[j]["start"] - t["end"] if j > i else t["start"] - turns[j]["end"]
                both = [k for k in range(len(turns)) if group[k] in (group[i], group[j])]
                if gap < SHORT_GAP and turns[max(both)]["end"] - turns[min(both)]["start"] <= MAX_LEN + 1 and (best is None or gap < best[0]):
                    best = gap, j
        if best:
            old, new = group[i], group[best[1]]
            group = [new if g == old else g for g in group]
    for g in sorted(set(group)):
        m = [t for t, h in zip(turns, group) if h == g]
        if len(m) > 1:
            out.append({**m[0], "id": f"{m[0]['id']}-m{len(m)}", "end": m[-1]["end"], "kind": "joined", "of": [t["id"] for t in m]})
    for t in turns:
        d = t["end"] - t["start"]
        if d > HALF_MIN:
            y = x(t["wav"])
            cut = round(quietest(y, t["start"] + d / 3, t["end"] - d / 3), 3)
            out += [{**t, "id": f"{t['id']}-{h}", "start": a, "end": b, "kind": "half", "of": [t["id"]]}
                    for h, a, b in (("a", t["start"], cut), ("b", cut, t["end"]))]
    return turns + out


def loayr():
    import asr
    ref, _ = asr.calib_split()
    recs = collections.defaultdict(list)
    for s in sorted(ref):
        rec = s.rsplit("-", 1)[0]
        p = asr.CALIB_WAVS / rec / rec / f"{s}.wav"
        if p.exists():
            recs[f"loayr-{rec}"].append({"id": s, "start": 0.0, "end": round(len(audio(p)) / SR, 3), "speaker": 1, "wav": str(p)})
    for rid, turns in recs.items():
        save(WORK / "turns" / f"{rid}.jsonl", with_variants(turns, audio))
    (WORK / "pilot").mkdir(parents=True, exist_ok=True)
    (WORK / "pilot/loayr.tsv").write_text("id\n" + "".join(f"{r}\n" for r in sorted(recs)))
    print(f"loayr: {sum(map(len, recs.values()))} clips of {len(recs)} recordings")


def segment(ids):
    left = todo("turns", ids)
    if not left:
        return
    import torch
    from pyannote.audio import Pipeline
    token = (Path(os.environ["HF_HOME"]) / "token").read_text().strip()
    pipe = Pipeline.from_pretrained("pyannote/speaker-diarization-community-1", token=token)
    pipe.to(torch.device("cuda"))
    reg = register()
    for rid in left:
        wav = wav16(reg[rid]["audio"], rid)
        x = audio(wav)
        spoken = []
        for t, _, spk in pipe({"waveform": torch.from_numpy(x.copy())[None], "sample_rate": SR}).exclusive_speaker_diarization.itertracks(yield_label=True):
            if spoken and spoken[-1][2] == spk and t.start - spoken[-1][1] < MERGE_GAP:
                spoken[-1][1] = t.end
            else:
                spoken.append([t.start, t.end, spk])
        names, turns = {}, []
        for s, e, spk in spoken:
            pieces = []
            while e - s > MAX_LEN:
                cut = quietest(x, s + MIN_SPLIT, s + MAX_LEN)
                pieces.append((s, cut))
                s = cut
            for a, b in pieces + [(s, e)]:
                if b - a >= MIN_LEN:
                    turns.append({"id": f"{rid}-t{len(turns) + 1:04d}", "start": round(max(0.0, a - PAD), 3), "end": round(min(len(x) / SR, b + PAD), 3),
                                  "speaker": names.setdefault(spk, len(names) + 1), "wav": wav})
        save(WORK / "turns" / f"{rid}.jsonl", with_variants(turns, lambda _: x))
        print(f"  {rid}: {len(turns)} turns, {len(names)} speakers, {sum(t['end'] - t['start'] for t in turns) / 60:.1f} of {len(x) / SR / 60:.1f} min", flush=True)


# Recognition

def tdnn(name, ids):
    left = todo("tdnn", ids)
    if not left:
        return
    import asr
    k = WORK / "kaldi"
    model, data, dec = k / "exp/tdnn", k / f"data/{name}", k / f"exp/tdnn/decode_{name}"
    if not model.exists():
        model.mkdir(parents=True)
        for f in ["final.mdl", "frame_subsampling_factor", "tree", "cmvn_opts", "phones.txt"]:
            (model / f).symlink_to(asr.CALIB_TDNN / f)
        for f in ["steps", "utils", "conf", "path.sh", "cmd.sh"]:
            (k / f).symlink_to(asr.K / f)
    data.mkdir(parents=True, exist_ok=True)
    turns = {r: [t for t in rows(WORK / "turns" / f"{r}.jsonl") if t["kind"] == "turn"] for r in left}
    every = sorted((t for ts in turns.values() for t in ts), key=lambda t: t["id"])
    if not every:  # nobody speaks
        for r in left:
            save(WORK / "tdnn" / f"{r}.jsonl", [])
        return
    wavs = {w: f"w{i:06d}" for i, w in enumerate(sorted({t["wav"] for t in every}))}
    (data / "wav.scp").write_text("".join(f"{n} {w}\n" for w, n in wavs.items()))
    (data / "segments").write_text("".join(f"{t['id']} {wavs[t['wav']]} {t['start']:.3f} {t['end']:.3f}\n" for t in every))
    (data / "utt2spk").write_text("".join(f"{t['id']} {t['id']}\n" for t in every))
    asr.KWORK = k
    nj, graph = min(32, len(every)), asr.CALIB_TDNN / "graph_tdnn"
    print(f"tdnn: decoding {len(every)} turns as {name} (nj={nj})", flush=True)
    if not (dec / "done").exists():
        asr.kaldi(f"utils/utt2spk_to_spk2utt.pl data/{name}/utt2spk > data/{name}/spk2utt; "
                  f"steps/make_mfcc.sh --mfcc-config conf/mfcc_hires.conf --nj {nj} --cmd \"$train_cmd\" data/{name}; "
                  f"steps/compute_cmvn_stats.sh data/{name}; "
                  f"steps/online/nnet2/extract_ivectors_online.sh --cmd \"$train_cmd\" --nj {nj} data/{name} "
                  f"{asr.K}/exp/nnet3_nn2/extractor exp/ivectors_{name}; "
                  f"steps/nnet3/decode.sh --acwt 1.0 --post-decode-acwt 10.0 --skip-scoring true --nj {nj} --cmd \"$decode_cmd\" "
                  f"--online-ivector-dir exp/ivectors_{name} {graph} data/{name} {dec}; touch {dec}/done")
    asr.kaldi(f"gunzip -c {dec}/lat.*.gz | lattice-scale --inv-acoustic-scale=9 ark:- ark:- | lattice-to-nbest --n=10 ark:- ark:- 2>/dev/null "
              f"| nbest-to-linear ark:- ark:/dev/null ark,t:- 2>/dev/null | utils/int2sym.pl -f 2- {graph}/words.txt > {dec}/nbest.txt")
    best = collections.defaultdict(dict)
    for l in open(dec / "nbest.txt", encoding="utf-8"):
        key, _, text = l.partition(" ")
        seg, rank = key.rsplit("-", 1)
        best[seg][int(rank)] = asr.lower(text)
    for r, ts in turns.items():
        save(WORK / "tdnn" / f"{r}.jsonl", [{"id": t["id"], "nbest": [best[t["id"]][n] for n in sorted(best[t["id"]])]} for t in ts])
    print(f"tdnn: {sum(any(b.values()) for b in best.values())} of {len(every)} turns have words")


CHARLOOP = re.compile(r"(.{1,4})\1{3,}")  # a word that is a loop of letters


def unloop(text):
    """Words repeated 3 or more times in a row (1 to 6 at a time) once each -> (text, was there a loop)"""
    words, changed = text.split(), False
    for n in range(1, 7):
        i = 0
        while i + 3 * n <= len(words):
            k = 1
            while words[i + k * n:i + (k + 1) * n] == words[i:i + n]:
                k += 1
            if k >= 3:
                words[i + n:i + k * n] = []
                changed = True
            i += 1
    return " ".join(words), changed


def unloop_long(text, least=6):
    """Without a longer stretch said again straight after itself, or an ending that repeats an earlier stretch"""
    w = text.split()
    for n in range(min(80, len(w) // 2), least, -1):
        i = 0
        while i + 2 * n <= len(w):
            if w[i:i + n] == w[i + n:i + 2 * n]:
                del w[i + n:i + 2 * n]
            else:
                i += 1
    for k in range(len(w) // 2, least - 1, -1):
        if any(w[j:j + k] == w[-k:] for j in range(len(w) - 2 * k + 1)):
            del w[-k:]
            break
    return " ".join(w)


def loop_free(text):
    """A looping hypothesis with each loop once, and cut off after the first copy; nothing if it does not loop"""
    words = text.split()
    if not unloop(text)[1] and not any(CHARLOOP.search(w) for w in words):
        return []
    cut = text
    for i in range(len(words)):
        n = next((n for n in range(1, 7) if len(words) >= i + 3 * n and words[i:i + n] == words[i + n:i + 2 * n] == words[i + 2 * n:i + 3 * n]), 0)
        if n or CHARLOOP.search(words[i]):
            cut = " ".join(words[:i + n])
            break
    return [t for t in (" ".join(w for w in unloop(text)[0].split() if not CHARLOOP.search(w)), cut) if t]


class SharedAudio:
    """Whisper's decoder with one copy of the audio's keys and values per clip, however many of its rows (beams, texts) are read against it.
    transformers keeps a copy for every beam and moves them all at every step; the result is the same, several times faster.
    Set `enc` (clips, frames, dim) before a decoder call whose rows are the clips' in turn, the same number for each"""

    def __init__(self, model):
        import types
        self.enc, self.kv = None, {}
        for i, layer in enumerate(model.model.decoder.layers):
            layer.encoder_attn.forward = types.MethodType(self.attend(i), layer.encoder_attn)

    def hear(self, enc):
        self.enc, self.kv = enc, {}

    def attend(self, i):
        from torch.nn.functional import scaled_dot_product_attention

        def forward(attn, hidden_states, key_value_states=None, past_key_value=None, **_):
            n, (r, length, d) = len(self.enc), hidden_states.shape

            def heads(x):
                return x.view(n, -1, attn.num_heads, attn.head_dim).transpose(1, 2)
            if i not in self.kv:
                self.kv[i] = heads(attn.k_proj(self.enc)), heads(attn.v_proj(self.enc))
            out = scaled_dot_product_attention(heads(attn.q_proj(hidden_states) * attn.scaling), *self.kv[i], scale=1.0)
            return attn.out_proj(out.transpose(1, 2).reshape(r, length, d)), None, past_key_value
        return forward


def decode(ids, beam=8, nbest=8, batch=32, group=8):
    """Both Whispers over every turn and variant, with 0.25 s of silence first and a limit on length, as asr.py's score"""
    import torch
    from transformers import GenerationMixin, WhisperFeatureExtractor, WhisperForConditionalGeneration, WhisperTokenizer
    from transformers.modeling_outputs import BaseModelOutput
    import asr
    base = next((asr.FT / "whisper_checkpoint/models--openai--whisper-large-v3/snapshots").iterdir())
    tokdir = next(Path("/store/store3/data/hf_cache/hub/models--openai--whisper-large-v3/snapshots").iterdir())
    fe, tok = WhisperFeatureExtractor.from_pretrained(base), WhisperTokenizer.from_pretrained(tokdir)
    t = tok.convert_tokens_to_ids
    sot, eot, en = t("<|startoftranscript|>"), t("<|endoftext|>"), t("<|en|>")
    langs = list(range(sot + 1, t("<|translate|>")))
    prompt = [sot, en, t("<|transcribe|>"), t("<|notimestamps|>")]

    def clean(seq):
        return seq[:seq.index(eot)] if eot in seq else seq

    for kind in ("stock", "ft"):
        left = [i for i in todo(kind, ids) if (WORK / "tdnn" / f"{i}.jsonl").exists() or kind == "stock"]
        if not left:
            continue
        model = WhisperForConditionalGeneration.from_pretrained(base)
        if kind == "ft":
            state = {k: v for k, v in torch.load(asr.FT / "CKPT+2026-03-21+19-13-49+00/whisper.ckpt", map_location="cpu").items() if k != "_mel_filters"}
            state.setdefault("proj_out.weight", state["model.decoder.embed_tokens.weight"])
            model.load_state_dict(state, strict=True)
        model.generation_config.forced_decoder_ids = None
        model = model.eval().to("cuda", torch.float16)
        shared = SharedAudio(model)

        def gen(enc, dec, beams, ret, limit):
            # GenerationMixin's own: Whisper's generate() returns `ret` copies of the best (transformers 4.53)
            shared.hear(enc)
            return GenerationMixin.generate(model, encoder_outputs=BaseModelOutput(last_hidden_state=enc), decoder_input_ids=torch.tensor(dec, device="cuda"),
                                            num_beams=beams, num_return_sequences=ret, max_new_tokens=limit).tolist()

        def score(enc, jobs):
            """[(clip, tokens)] -> the summed log-prob of each, its end included"""
            res, of = [0.0] * len(jobs), [sorted((j for j in range(len(jobs)) if jobs[j][0] == i), key=lambda j: len(jobs[j][1])) for i in range(len(enc))]
            shared.hear(enc)
            for o in range(0, max(map(len, of)), 4):  # up to 4 texts of every clip at a time; a clip with fewer has empty rows
                part = [j for js in of for j in (js[o:o + 4] + [None] * 4)[:4]]
                seqs = [prompt + (jobs[j][1] if j is not None else []) + [eot] for j in part]
                dec = torch.full((len(part), max(map(len, seqs))), eot, device="cuda")
                for a, q in enumerate(seqs):
                    dec[a, :len(q)] = torch.tensor(q)
                hidden = model.model.decoder(input_ids=dec[:, :-1], encoder_hidden_states=enc, use_cache=False).last_hidden_state
                for a, j in enumerate(part):
                    if j is not None:
                        k = len(seqs[a]) - 1
                        lp = model.proj_out(hidden[a, 3:k]).float().log_softmax(-1)
                        res[j] = lp.gather(-1, dec[a, 4:k + 1, None]).sum()
            res = [round(x, 3) for x in torch.stack(res).tolist()] if jobs else []
            return res

        for some in (left[g:g + group] for g in range(0, len(left), group)):  # clips of like length, from several recordings
            of = {rid: [c for c in rows(WORK / "turns" / f"{rid}.jsonl") if kind == "ft" or c["kind"] != "half"] for rid in some}
            clips = sorted((c for cs in of.values() for c in cs), key=lambda c: c["end"] - c["start"])
            kbest = {r["id"]: r["nbest"] for rid in some for r in rows(WORK / "tdnn" / f"{rid}.jsonl")}
            def run(part):
                dur = [c["end"] - c["start"] for c in part]
                wavs = [np.concatenate([np.zeros(SR // 4, np.float32), audio(c["wav"], c["start"], c["end"])]) for c in part]
                limit = min(220, int(16 + 10 * max(dur)))
                with torch.no_grad():
                    enc = model.model.encoder(fe(wavs, sampling_rate=SR, return_tensors="pt", device="cuda").input_features.to("cuda", torch.float16)).last_hidden_state
                    if kind == "stock":
                        shared.hear(enc)
                        p = model(encoder_outputs=(enc,), decoder_input_ids=torch.full((len(part), 1), sot, device="cuda")).logits[:, 0, langs].float().softmax(-1)
                        seqs = [clean(q[4:]) for q in gen(enc, [prompt] * len(part), 5, 1, limit)]
                        lp = score(enc, list(enumerate(seqs)))
                        return [{"id": c["id"], "p_en": round(p[i, langs.index(en)].item(), 4), "text": tok.decode(seqs[i]).strip(), "logp": lp[i],
                                 "ntok": len(seqs[i]) + 1} for i, c in enumerate(part)]
                    hyps = [clean(q[4:]) for q in gen(enc, [prompt] * len(part), beam, nbest, limit)]
                    tokens, src, first = [{} for _ in part], [collections.defaultdict(list) for _ in part], collections.defaultdict(list)

                    def add(i, text, kind_, ids_=None):
                        text = " ".join(text.lower().split())
                        tokens[i].setdefault(text, ids_ if ids_ is not None else tok.encode(" " + text, add_special_tokens=False)[:430])
                        src[i][text].append(kind_)
                        return text

                    for i, c in enumerate(part):
                        whisper = [add(i, tok.decode(q), "w", q) for q in hyps[i * nbest:(i + 1) * nbest]]
                        if c["kind"] == "half":
                            tw = []
                        elif c["kind"] == "joined":
                            text = " ".join(x for x in ((kbest.get(m) or [""])[0] for m in c["of"]) if x)
                            add(i, text, "tdnn")
                            tw = text.split()
                        else:
                            for r, text in enumerate(kbest.get(c["id"]) or [""], 1):
                                add(i, text, "tdnn" if r == 1 else f"tdnn{r}")
                            tw = (kbest.get(c["id"]) or [""])[0].split()
                        if tw:  # Whisper may drop the first word: the TDNN's put before its text, and a decode that starts with it
                            for h in dict.fromkeys(whisper[:3]):
                                hw = h.split()
                                if hw and hw[0] != tw[0]:
                                    add(i, " ".join(tw[:tw[:3].index(hw[0]) if hw[0] in tw[:3] else 1] + hw), "pre")
                            start = prompt + tok.encode(" " + tw[0], add_special_tokens=False)
                            first[len(start)].append((i, start))
                        for h in whisper:
                            for x in loop_free(h):
                                if x not in tokens[i]:
                                    add(i, x, "wl")
                    for same in first.values():
                        for (i, _), q in zip(same, gen(enc[[i for i, _ in same]], [s for _, s in same], 4, 1, limit)):
                            add(i, tok.decode(clean(q[4:])), "fp")
                    jobs = [(i, x) for i in range(len(part)) for x in tokens[i]]
                    lp = dict(zip(jobs, score(enc, [(i, tokens[i][x]) for i, x in jobs])))
                    return [{"id": c["id"], "nbest": [{"text": x, "logp": lp[i, x], "src": src[i][x]} for x in tokens[i]]} for i, c in enumerate(part)]

            out, parts = [], [clips[b:b + batch] for b in range(0, len(clips), batch)][::-1]
            while parts:
                part = parts.pop()
                try:
                    out += run(part)
                    continue
                except torch.OutOfMemoryError:  # the GPU is shared: the same clips in two halves
                    if len(part) == 1:
                        raise
                torch.cuda.empty_cache()
                parts += [part[len(part) // 2:], part[:len(part) // 2]]
            out = {r["id"]: r for r in out}
            for rid, cs in of.items():
                save(WORK / kind / f"{rid}.jsonl", [out[c["id"]] for c in cs])
                print(f"  {kind} {rid}: {len(cs)} clips", flush=True)
        del model
        torch.cuda.empty_cache()


def repeating(text):
    return unloop(text)[1] or unloop_long(text) != text


def steady(ids, beam=5, batch=32):
    """The standard Whisper's text, decoded again where it repeats itself: this time it stops at the first `beam` finished texts, so a
    sentence said once wins over the same one followed by a loop. Kept if it no longer repeats"""
    left = todo("steady", ids)
    if not left:
        return
    import torch
    from transformers import GenerationMixin, WhisperFeatureExtractor, WhisperForConditionalGeneration, WhisperTokenizer
    from transformers.modeling_outputs import BaseModelOutput
    import asr
    base = next((asr.FT / "whisper_checkpoint/models--openai--whisper-large-v3/snapshots").iterdir())
    tok = WhisperTokenizer.from_pretrained(next(Path("/store/store3/data/hf_cache/hub/models--openai--whisper-large-v3/snapshots").iterdir()))
    fe, model = WhisperFeatureExtractor.from_pretrained(base), WhisperForConditionalGeneration.from_pretrained(base)
    model.generation_config.forced_decoder_ids = None
    model = model.eval().to("cuda", torch.float16)
    shared = SharedAudio(model)
    eot = tok.convert_tokens_to_ids("<|endoftext|>")
    prompt = tok.convert_tokens_to_ids(["<|startoftranscript|>", "<|en|>", "<|transcribe|>", "<|notimestamps|>"])
    was = {rid: rows(WORK / "stock" / f"{rid}.jsonl") for rid in left}
    clip = {c["id"]: c for rid in left for c in rows(WORK / "turns" / f"{rid}.jsonl")}
    again = sorted((r for rs in was.values() for r in rs if repeating(r["text"])), key=lambda r: clip[r["id"]]["end"] - clip[r["id"]]["start"])
    new = 0
    for b in range(0, len(again), batch):
        part = again[b:b + batch]
        cs = [clip[r["id"]] for r in part]
        wavs = [np.concatenate([np.zeros(SR // 4, np.float32), audio(c["wav"], c["start"], c["end"])]) for c in cs]
        with torch.no_grad():
            enc = model.model.encoder(fe(wavs, sampling_rate=SR, return_tensors="pt", device="cuda").input_features.to("cuda", torch.float16)).last_hidden_state
            shared.hear(enc)
            out = GenerationMixin.generate(model, encoder_outputs=BaseModelOutput(last_hidden_state=enc), decoder_input_ids=torch.tensor([prompt] * len(part), device="cuda"),
                                           num_beams=beam, early_stopping=True, max_new_tokens=min(220, int(16 + 10 * max(c["end"] - c["start"] for c in cs)))).tolist()
            seqs = [q[4:q.index(eot, 4)] if eot in q[4:] else None for q in out]  # None: it never ended
            dec = torch.full((len(part), max(len(q or []) for q in seqs) + 5), eot, device="cuda")
            for i, q in enumerate(seqs):
                dec[i, :4 + len(q or [])] = torch.tensor(prompt + (q or []))
            shared.hear(enc)
            lp = model(encoder_outputs=(enc,), decoder_input_ids=dec[:, :-1]).logits.float().log_softmax(-1).gather(-1, dec[:, 1:, None])[..., 0]
        for i, (r, q) in enumerate(zip(part, seqs)):
            if q is not None and not repeating(text := tok.decode(q).strip()):
                r.update(text=text, logp=round(lp[i, 3:4 + len(q)].sum().item(), 3), ntok=len(q) + 1)
                new += 1
    for rid, rs in was.items():
        save(WORK / "steady" / f"{rid}.jsonl", rs)
    print(f"steady: {len(again)} of {sum(map(len, was.values()))} clips repeat, {new} do not any more", flush=True)


def lid(ids):
    left = todo("lid", ids)
    if not left:
        return
    import torch
    import torchaudio
    from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC
    bundle, name = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H, "Chrisbartley/wav2vec2-large-mms-1b-manx"
    english, letters_en = bundle.get_model().to("cuda").eval(), bundle.get_labels()
    manx, fe = Wav2Vec2ForCTC.from_pretrained(name).to("cuda").eval(), Wav2Vec2FeatureExtractor.from_pretrained(name)
    letters_gv = {0: " ", **{11 + i: chr(65 + i) for i in range(26)}}  # its vocabulary file is two out; 38 is the blank

    def greedy(best, letter, blank):
        return " ".join("".join(letter(i) for i, prev in zip(best, [None] + best) if i != prev and i != blank).split()).lower()

    for rid in left:
        out = []
        for c in rows(WORK / "turns" / f"{rid}.jsonl"):
            if c["kind"] == "half":
                continue
            x = audio(c["wav"], c["start"], c["end"])
            with torch.no_grad():
                e = english(torch.from_numpy(x.copy())[None].to("cuda"))[0][0].argmax(-1).tolist()
                m = manx(fe(x, sampling_rate=SR, return_tensors="pt").input_values.to("cuda")).logits[0].argmax(-1).tolist()
            out.append({"id": c["id"], "en": greedy(e, lambda i: " " if letters_en[i] == "|" else letters_en[i], 0),
                        "gv": greedy(m, lambda i: letters_gv.get(i, ""), 38)})
        save(WORK / "lid" / f"{rid}.jsonl", out)
        print(f"  lid {rid}: {len(out)} clips", flush=True)


# Text and language

EN_HI, LP_HI, EN_LO, LP_LO, OV_HI, OV_LO, LP_FLUENT, EN_LOOP = 0.6, -0.3, 0.5, -0.4, 0.6, 0.3, -0.2, 0.9
JUNK = re.compile(r"♪|♫|thank you for watching|subscribe|amara\.org|^\W*$", re.I)
HUM = re.compile(r"♪|\b(la|da|ya|na|doo|dee)([,!.]? (la|da|ya|na|doo|dee)\b){2,}|\b(la|da|ta)(-da){3,}", re.I)
NOISE, SPARSE_DUR, SPARSE_WORDS, HALF_TDNN, HALF_GAIN, DOUBT = 1.5, 3.0, 3, 10, 0.1, 0.5


def words_of(text):
    return re.sub(r"[^a-z' ]", " ", text.lower()).split()


def letters(text):
    return " ".join(re.sub(r"[^a-z ]", "", text.lower().replace("ç", "c").replace("-", " ")).split())


def repeats(words):
    grams = [tuple(words[i:i + 4]) for i in range(len(words) - 3)]
    return len(grams) != len(set(grams))


def sounds_english(st, w1):
    """What the standard Whisper's text says: "en", "mixed" or "gv", from its P(English), its log-prob and the share of the
    fine-tuned model's words that are in it (that model writes English words when it hears them)"""
    text, loop = unloop(st["text"])
    if not text or loop or JUNK.search(text):
        return "gv"
    w, e, p, lp = words_of(w1), words_of(text), st["p_en"], st["logp"] / max(1, st["ntok"])
    share = sum(x in set(e) for x in w) / len(w) if len(w) >= 3 else 0.0
    if (st["ntok"] >= 8 and lp >= LP_FLUENT and not repeats(e)) or (unloop(w1)[1] and p >= EN_LOOP) or share >= OV_HI or (p >= EN_HI and lp >= LP_HI):
        return "en"
    return "mixed" if share >= OV_LO or (p >= EN_LO and lp >= LP_LO) else "gv"


def candidates(r, dur, lm):
    """As asr.features, for asr.pick: the first is the fine-tuned Whisper's best"""
    import math
    out = []
    for c in r["nbest"]:
        src, n = set(c["src"]), len(c["text"].split())
        out.append((c["text"], c["logp"], {"lm": lm.score(c["text"].upper()) * math.log(10), "tdnn": "tdnn" in src, "w": "w" in src,
                                           "tdnnk": "tdnn" not in src and any(k.startswith("tdnn") for k in src), "short2": -max(0, 2 * dur - n)}))
    return out


def rescore(r, dur, lm):
    """The candidates by combined score, with their share of it"""
    cs = candidates(r, dur, lm)
    sc = np.array([c[1] + sum(v * c[2][k] for k, v in WEIGHTS.items()) for c in cs])
    p = np.exp(sc - sc.max())
    order = np.argsort(-sc, kind="stable")
    return {"text": cs[order[0]][0], "share": float(p[order[0]] / p.sum()), "alts": [cs[i][0] for i in order[1:4]], "w1": cs[0][0],
            "tdnn": next((c[0] for c in cs if c[2]["tdnn"]), "")}


def merge(manx, english, heard, lean, vocab, sure):
    """A turn of both languages: the English recogniser's words, with each run of the Manx one's Manx words that fits the letters
    better in the place of what the English one wrote there, which it does most readily for a non-word ("a Schachtenshaw").
    -> [(word, is it Manx)], and the edits to the letters. `sure`: the turn is English, so only non-words give way"""
    from rapidfuzz.distance import Levenshtein
    squash = lambda y: letters(y).replace(" ", "")  # noqa: E731
    key = lambda w: re.sub(r"[^\w']", "", w.lower().replace("’", "'")).strip("'")  # noqa: E731
    odd = lambda w: key(w) not in vocab and key(w).removesuffix("'s") not in vocab  # noqa: E731
    refs = [squash(heard["gv"]), squash(heard["en"])]
    cost = lambda ws: sum(Levenshtein.distance(squash(" ".join(w for w, _ in ws)), r) for r in refs)  # noqa: E731
    a = manx.split()
    is_manx = [bool(x := lean(w)) and x[0] < -1 for w in a]
    out = [(w, False) for w in (w.strip("\"“”‘") for w in english.split()) if key(w)]
    now, used = cost(out), [False] * len(a)
    while True:
        best = None
        for i in range(len(a)):
            for j in range(i + 1, min(len(a), i + 9) + 1):
                if not is_manx[i]:
                    break
                if not is_manx[j - 1] or sum(is_manx[i:j]) < 0.7 * (j - i) or len(squash(" ".join(a[i:j]))) < 5:
                    continue
                new = [(w, True) for w in a[i:j]]
                for k in range(len(out) + 1):
                    for m in range(k, min(len(out), k + j - i + 2) + 1):
                        if m > k and out[m - 1][1]:
                            break
                        gone = [w for w, _ in out[k:m]]
                        strange = sum(map(odd, gone))
                        if any(used[i:j]) and strange < max(1, len(gone)):  # said twice, written once: only for non-words
                            continue
                        if any(re.search(r"[.?!]$", w) for w in gone[:-1]):
                            break
                        real = sum(len(key(w)) > 1 and not odd(w) for w in gone)
                        if real > 3 * strange and (sure and gone or strange):
                            continue
                        gain = now - cost(out[:k] + new + out[m:])
                        value = gain + (j - i) + (3 - 0.7 * real if strange else -1.5 * real)
                        if gain >= (0 if strange else 8 if sure else 5) and value >= (3 if strange else 6) and (best is None or value > best[0]):
                            best = value, i, j, k, m, gain
        if best is None:
            return out, now, cost([(w, True) for w in a])
        _, i, j, k, m, gain = best
        new = [(w, True) for w in a[i:j]]
        if m > k and (end := re.search(r"[.?!,]+$", out[m - 1][0])):  # the sentence still ends there
            new[-1] = (new[-1][0] + end[0], True)
        out, now = out[:k] + new + out[m:], now - gain
        used[i:j] = [True] * (j - i)


def text(ids):
    left = todo("text", ids)
    if not left:
        return
    import jiwer
    import kenlm
    import asr
    lm = kenlm.Model(asr.LM)
    cer = lambda ref, hyp: jiwer.cer(letters(ref), letters(hyp)) if letters(ref) else 9.9  # noqa: E731
    n = collections.Counter()
    lean, vocab = leaning(set(ids)), set((DATA / "models/english_words.txt").read_text().split())
    for rid in left:
        clips, stock, ft, ctc = (by_id(rid, s) for s in ("turns", "steady", "ft", "lid"))
        best = {i: rescore(r, clips[i]["end"] - clips[i]["start"], lm) for i, r in ft.items()}

        def build(c):
            r, st, dur = best[c["id"]], stock[c["id"]], c["end"] - c["start"]
            a, b = best.get(f"{c['id']}-a"), best.get(f"{c['id']}-b")
            if a and b and len(r["tdnn"].split()) >= HALF_TDNN:  # the whole clip's text skips a stretch
                both = f"{a['text']} {b['text']}".strip()
                if jiwer.wer(r["tdnn"], both or "-") <= jiwer.wer(r["tdnn"], r["text"] or "-") - HALF_GAIN:
                    r = {**r, "alts": [r["text"]] + r["alts"], "text": both, "share": min(a["share"], b["share"])}
                    n["from halves"] += 1
            manx, loop = unloop(r["text"])
            english, (stext, sloop) = unloop_long(unloop(st["text"])[0]), unloop(st["text"])
            says, sw = sounds_english(st, r["w1"]), words_of(stext)
            hum, x = False, ctc[c["id"]]
            if says != "en" and dur >= SPARSE_DUR and len(manx.split()) <= SPARSE_WORDS:  # next to no Manx in a long clip
                hum = bool(HUM.search(st["text"]))
                if not hum and not sloop and not JUNK.search(stext) and len(sw) >= 6 and not repeats(sw):
                    says = "en"
            skipped, heard, size = False, letters(x["gv"]), lambda y: len(letters(y).replace(" ", ""))
            if says != "en" and size(heard) >= 25 and size(manx) < 0.8 * size(heard):  # the best-scored version skips speech
                fuller = min((unloop(y)[0] for y in [r["w1"], r["tdnn"], *r["alts"]]), key=lambda y: cer(y, x["gv"]))
                if size(fuller) > size(manx) and cer(fuller, x["gv"]) <= min(0.6, cer(manx, x["gv"]) - 0.1):
                    manx, skipped = fuller, True
                    n["fuller version"] += 1
            hears = cer(english, x["en"]) < cer(manx, x["gv"]) and not JUNK.search(english)  # the English letters fit better
            lang = "en" if says == "en" and hears else "mixed" if says != "gv" or hears else "gv"
            # a loop or a lone word is noise only if the letter recogniser hears next to nothing: the standard Whisper loops on short Manx
            noise = not re.search(r"\w", manx if lang != "en" else english) or hum or (lang != "en" and len(letters(x["gv"])) < 2 and (
                dur < NOISE and (unloop(r["w1"])[1] or sloop) or len(manx.split()) <= 1 and not manx == r["w1"] == r["tdnn"]))
            near = min([r["text"], r["w1"], *r["alts"]], key=lambda t: cer(t, x["gv"]))
            doubt = [k for k, v in {"unsure": r["share"] < DOUBT, "mixed": lang == "mixed", "loop": loop and lang != "en", "skipped": skipped,
                                    "letters": lang != "en" and len(near.split()) >= 3 and cer(near, x["gv"]) <= min(0.6, cer(manx, x["gv"]) - 0.1)}.items() if v]
            whole, is_manx = english if lang == "en" else manx, None
            talk = lang == "en" and size(x["gv"]) < 0.35 * size(x["en"])  # the Manx letters hear next to nothing: English talk, no Manx in it
            if lang != "gv" and says != "gv" and not talk and not noise and english and not JUNK.search(english):
                mixed, fit, manx_fit = merge(manx, english, x, lean, vocab, lang == "en")
                left = [re.sub(r"[^\w']", "", w.lower().replace("’", "'")).strip("'") for w, q in mixed if not q]
                # a doubtful turn is part English only if that fits the letters well and is made of English words
                real = fit < 0.9 * manx_fit and fit <= 0.35 * size(x["gv"] + x["en"]) and sum(w not in vocab for w in left) <= len(left) / 3
                if (lang == "en" or real) and (says == "en" and lang == "mixed" or any(q for _, q in mixed)):
                    whole, is_manx = " ".join(w for w, _ in mixed), [q for _, q in mixed]
                    lang = "gv" if all(is_manx) else "mixed"
                    n["merged"] += 1
            return {**{k: c[k] for k in ("id", "start", "end", "speaker", "wav")}, "lang": lang, "text": "" if noise else whole, "is_manx": is_manx,
                    "manx": manx, "english": english, "alts": [t for t in dict.fromkeys([r["w1"], r["tdnn"], *r["alts"]]) if t and t != manx],
                    "letters": x, "says": says, "hears": bool(hears), "share": round(r["share"], 3), "doubt": [] if noise else doubt}

        done = {c["id"]: build(c) for c in clips.values() if c["kind"] == "turn"}
        for c in clips.values():  # short turns read better joined to their neighbour, English ones on their own
            if c["kind"] == "joined" and all(done[m]["lang"] != "en" for m in c["of"]):
                done[c["of"][0]] = build(c)
                for m in c["of"][1:]:
                    del done[m]
        for t in done.values():
            n[t["lang"] if t["text"] else "noise"] += 1
        save(WORK / "text" / f"{rid}.jsonl", done.values())
    print(f"text: {dict(n)}")


# Word times and segments

def align(name, ids):
    out = WORK / "words"
    left = [i for i in ids if not (out / i / f"{i}_words.csv").exists()]
    print(f"align: {len(left)} of {len(ids)} recordings to do", flush=True)
    if not left:
        return
    import align as aligner
    units = [(rid, t["id"], t["wav"], max(0.0, t["start"] - 0.15), t["end"] + 0.15 - max(0.0, t["start"] - 0.15), t["text"])
             for rid in left for t in rows(WORK / "text" / f"{rid}.jsonl") if t["text"]]
    aligner.spans(units, name, out, whole=True)


MAX_DUR, PAUSE = 10.0, 1.0  # a longer sentence is cut at its best comma or pause; a pause of this length always cuts
SENT_END = re.compile(r"[.?!…][\"'”’)\]]*$")


def leaning(skip):
    """How far each word leans to English (+) or Manx (-), from the corpus's human transcripts and their translations, `skip` left out"""
    import asr
    count = {"Manx": collections.Counter(), "English": collections.Counter()}
    for d in asr.REPO.glob("OpenData/**/document.csv"):
        if d.parent.name not in skip:
            for r in csv.DictReader(open(d, encoding="utf-8")):
                if r["Origin"] == "human":
                    for k in count:
                        count[k].update(words_of(r.get(k) or ""))
    gv, en = count["Manx"], count["English"]
    n, m = sum(gv.values()), sum(en.values())
    return lambda text: [max(-4.0, min(4.0, float(np.log((en[w] + 0.5) / (m + 1)) - np.log((gv[w] + 0.5) / (n + 1))))) for w in words_of(text)]


def line_lang(text, turn, lean, is_manx=None):
    """A line's own language; a line of one or two words keeps its turn's, unless that is mixed. Of a merged turn it is known word by word"""
    if is_manx:
        share = sum(is_manx) / len(is_manx)
        return "en" if share < 0.2 else "gv" if share > 0.8 else "mixed"
    x = lean(text)
    if not x or (len(x) < 3 and turn != "mixed"):
        return turn
    x = sum(x) / len(x)
    return "en" if x > (1.5 if turn == "gv" else 0.7) else "gv" if x < -0.7 else "mixed"


def cut_words(tw):
    """One turn's (word, start, end) as segments: cut at sentence ends and pauses; one or two words rejoin a neighbour"""
    def length(l):
        return l[-1][2] - l[0][1]

    def halve(l):
        if len(l) < 2 or length(l) <= MAX_DUR:
            return [l]
        def score(k):
            comma = 0.4 if l[k - 1][0][-1] in ",;:" else 0
            return min(l[k][1] - l[k - 1][2], 1.0) + comma - abs(2 * k - len(l)) / len(l) - (min(k, len(l) - k) < 3)
        k = max(range(1, len(l)), key=score)
        return halve(l[:k]) + halve(l[k:])

    lines = [[tw[0]]]
    for w in tw[1:]:
        if SENT_END.search(lines[-1][-1][0]) or w[1] - lines[-1][-1][2] > PAUSE:
            lines.append([])
        lines[-1].append(w)
    lines = [x for l in lines for x in halve(l)]
    i = 0
    while i < len(lines):
        l = lines[i]
        if len(l) <= 2 and not SENT_END.search(l[-1][0]):  # a fragment left by a pause, with the rest of its sentence
            nxt, prev = lines[i + 1] if i + 1 < len(lines) else None, lines[i - 1] if i else None
            if nxt and nxt[0][1] - l[-1][2] <= 3 and length(l + nxt) <= MAX_DUR:
                lines[i:i + 2] = [l + nxt]
                continue
            if prev and not SENT_END.search(prev[-1][0]) and l[0][1] - prev[-1][2] <= 3 and length(prev + l) <= MAX_DUR:
                lines[i - 1:i + 1] = [prev + l]
                continue
        i += 1
    return lines


def timed(toks, start, end):
    """(word, start, end) with the words that have no time spread between their neighbours"""
    out, i = [list(t) for t in toks], 0
    while i < len(out):
        if out[i][1] is not None:
            i += 1
            continue
        j = i
        while j < len(out) and out[j][1] is None:
            j += 1
        b = out[j][1] if j < len(out) else end
        a = out[i - 1][2] if i else min(start, b)  # the words may begin just before their turn
        b = max(a, b)
        for k in range(i, j):
            out[k][1:] = a + (k - i) * (b - a) / (j - i), a + (k - i + 1) * (b - a) / (j - i)
        i = j
    return out


def cut(ids):
    left = todo("segments", ids)
    if not left:
        return
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    sys.path.insert(0, str(DATA / "models/punctuation"))
    from manx_punctuation import Punctuator
    model = Punctuator.load(DATA / "models/punctuation")
    lean = leaning(set(ids))
    for rid in left:
        turns = [t for t in rows(WORK / "text" / f"{rid}.jsonl") if t["text"]]
        times = list(csv.DictReader(open(WORK / "words" / rid / f"{rid}_words.csv", encoding="utf-8"))) if turns else []
        i = 0
        for t in sorted(turns, key=lambda t: max(0.0, t["start"] - 0.15)):  # the order align.py writes them in
            toks = t["text"].split()
            got, i = times[i:i + len(toks)], i + len(toks)
            assert [w["text"] for w in got] == toks, f"{t['id']}: the aligned words are not the turn's"
            t["times"] = [(float(w["start_sec"]), float(w["end_sec"])) if w["status"] == "aligned" else None for w in got]
        assert i == len(times), f"{rid}: {len(times)} aligned words, {i} in the turns"
        plain = [re.sub(r"[.?!,]+(?= |$)", "", t["text"]).lower() if t.get("is_manx") else t["text"] for t in turns]
        marked = model.punctuate(plain, [t["times"] for t in turns], [k for k, t in enumerate(turns) if t["lang"] == "en"])
        for k, t in enumerate(turns):  # of a merged turn, the English recogniser's own words keep its capitals and marks
            if t.get("is_manx"):
                marked[k] = " ".join(p if q and w[-1] not in ".?!," else p.rstrip(".?!,") + w[-1] if q else w
                                     for p, w, q in zip(marked[k].split(), t["text"].split(), t["is_manx"], strict=True))
        said = sorted(range(len(turns)), key=lambda k: turns[k]["start"])
        for k, after in zip(said, said[1:]):  # a new speaker starts a new sentence
            if turns[k]["speaker"] != turns[after]["speaker"]:
                marked[k] = re.sub(r",$", ".", marked[k])
                marked[after] = marked[after][0].upper() + marked[after][1:]
        out = []
        for t, p in zip(turns, marked):
            assert len(p.split()) == len(t["times"])
            tw = timed([(w, *(x or (None, None))) for w, x in zip(p.split(), t["times"])], t["start"], t["end"])
            i = 0
            for l in cut_words(tw):
                own, real, i = (t.get("is_manx") or [])[i:i + len(l)], t["times"][i:i + len(l)], i + len(l)
                said = " ".join(w for w, *_ in l)
                out.append({"turn": t["id"], "speaker": t["speaker"], "lang": line_lang(said, t["lang"], lean, own), "start": round(l[0][1], 2),
                            "end": round(l[-1][2], 2), "text": said,  # a word that could not be aligned has no time
                            "words": [[w, round(a, 2), round(b, 2)] if r else [w, None, None] for (w, a, b), r in zip(l, real)]})
        save(WORK / "segments" / f"{rid}.jsonl", out)
        print(f"  {rid}: {len(out)} segments from {len(turns)} turns", flush=True)


# Human transcripts

def voices(words, turns, least=5):
    """The speaker of each timed word of a human transcript, from who speaks when. Someone with next to nothing to say, or a lone word inside
    another's speech, is a mistake, and the lesser of two voices with under a tenth of the words is a reader playing a part; a change of speaker moves up to two words to the end of a sentence or a pause"""
    def at(a, b):
        m = (a + b) / 2
        return min(turns, key=lambda t: max(t["start"] - m, m - t["end"], 0))["speaker"]
    who = [at(a, b) for _, a, b in words]
    count = collections.Counter(who)
    main = count.most_common(1)[0][0]
    if len(count) == 2 and min(count.values()) < 0.1 * len(who):
        return [main] * len(who)
    who = [w if count[w] >= max(least, 0.02 * len(who)) else None for w in who]
    for i, w in enumerate(who):
        who[i] = w if w is not None else who[i - 1] if i else next((x for x in who if x is not None), main)
    for i in range(1, len(who) - 1):
        if who[i - 1] == who[i + 1] != who[i]:
            who[i] = who[i - 1]
    for i in [i for i in range(1, len(who)) if who[i] != who[i - 1]]:
        def fit(k):
            return bool(SENT_END.search(words[k - 1][0])) + min(1.0, max(0.0, words[k][1] - words[k - 1][2])) - 0.15 * abs(k - i)
        k = max((k for k in range(max(1, i - 2), min(len(who), i + 3)) if all(who[j] in (who[i], who[i - 1]) for j in range(min(i, k), max(i, k)))), key=fit)
        who[min(i, k):max(i, k)] = [who[i - 1] if k > i else who[i]] * abs(k - i)
    return who


def human(ids):
    left = todo("human", ids)
    if not left:
        return
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    sys.path.insert(0, str(DATA / "models/punctuation"))
    from manx_punctuation import Punctuator
    from align import ALIGN, recordings, transcript
    from export import pause_split, read_words
    model, reg = Punctuator.load(DATA / "models/punctuation"), {}
    for r in recordings():
        reg.setdefault(r["id"], r)  # as export.py
    for rid in left:
        r, got = reg[rid], read_words(ALIGN / "human" / rid / f"{rid}_words.csv")
        text, normalised = transcript(r), r["transcript_form"] == "normalised"
        toks = text.lower().split() if normalised else text.split()
        assert [w["word"] for w in got] == text.split(), f"{rid}: the aligned words are not the transcript's"
        words = [tuple(w) for w in timed([(t, w["start"], w["end"]) for t, w in zip(toks, got)], 0.0, float(r["duration_s"] or 0))]
        named, i = [], 0  # where a play's "Juan: " starts a line
        for line in text.split("\n"):
            if re.match(r"\s*[A-Z][\w'’]+( [A-Z][\w'’]+)?:(\s|$)", line):
                named.append(i)
            i += len(line.split())
        turns = [t for t in rows(WORK / "turns" / f"{rid}.jsonl") if t["kind"] == "turn"]
        named = named if len(named) >= 3 else []
        who = [1] * len(words) if named or not turns or float(r["duration_s"] or 0) < 30 else voices(words, turns)  # too short to tell voices apart
        starts = sorted({0, *named, *(i for i in range(1, len(who)) if who[i] != who[i - 1])})
        blocks = [list(range(a, b)) for a, b in zip(starts, starts[1:] + [len(words)])]
        if normalised:
            parts = [p for b in blocks for p in pause_split(b, got)]
            marked = model.punctuate([" ".join(toks[i] for i in p) for p in parts],
                                     [[(got[i]["start"], got[i]["end"]) if got[i]["start"] is not None else None for i in p] for p in parts], [])
            toks = " ".join(marked).split()
            assert len(toks) == len(words), rid
            for b, after in zip(blocks, blocks[1:]):  # a new speaker starts a new sentence
                toks[b[-1]], toks[after[0]] = re.sub(r",$", ".", toks[b[-1]]), toks[after[0]][0].upper() + toks[after[0]][1:]

        def shape(i):
            """A word as cut_words should see it: dots that trail off or shorten a name do not end a sentence, a mark on its own belongs to its word"""
            w = toks[i]
            if re.search(r"(\.\s?){2,}$|…$", w) or not re.search(r"\w", w) and "." in w and "." in (toks[i - 1] if i else "")[-1:] + (toks[i + 1] if i + 1 < len(toks) else "")[:1]:
                return "x,"
            if re.fullmatch(r"\W*(\w|Mr|Mrs|Dr|St|Nr)\.", w) or i + 1 < len(toks) and not re.search(r"\w", toks[i + 1]):
                return "x"
            return w
        names = {s: k for k, s in enumerate(dict.fromkeys(who), 1)}
        out = []
        for b in blocks:
            for l in cut_words([(shape(i), *words[i][1:], i) for i in b]):
                for idx in pause_split([w[3] for w in l], got) if len(l) > 40 else [[w[3] for w in l]]:
                    out.append({"speaker": names[who[idx[0]]], "start": round(min(words[i][1] for i in idx), 2), "end": round(max(words[i][2] for i in idx), 2),
                                "words": len(idx), "text": " ".join(toks[i] for i in idx)})
        save(WORK / "human" / f"{rid}.jsonl", out)
        print(f"  {rid}: {len(out)} segments, {len(names)} speakers", flush=True)


def new():
    return sorted(r["id"] for r in register().values() if r["audio"] and not r["transcript"] and not (WORK / "segments" / f"{r['id']}.jsonl").exists())


def listed(args):
    if args == ["new"]:
        return new()
    return [i for a in args for i in ([l.split("\t")[0].strip() for l in open(a[1:])][1:] if a.startswith("@") else [a])]


if __name__ == "__main__":
    stage, *args = sys.argv[1:]
    if stage == "loayr":
        loayr()
    elif stage in ("tdnn", "align"):
        {"tdnn": tdnn, "align": align}[stage](args[0], listed(args[1:]))
    else:
        {"segment": segment, "decode": decode, "steady": steady, "lid": lid, "text": text, "cut": cut, "human": human}[stage](listed(args))
