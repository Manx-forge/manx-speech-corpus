"""Which speaker turns of AI transcripts are singing or a jingle (D183): an audio tagger hears each turn, whoever speaks.

  music.py   (GPU)  scores every recording that has none yet -> SCORES/<id>.tsv: turn, speech, music, singing (0 to 1, the mean of its 10 s windows)

export.py's sung() decides from them what is music. A jingle with a spoken slogan counts as speech here: speakers.py knows it by its voice. The tagger is AST trained on AudioSet (BSD licence). Needs speechbrain's env.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from turns import DATA, SR, WORK, audio, rows

SCORES = DATA / "music"
MODEL = "MIT/ast-finetuned-audioset-10-10-0.4593"
WINDOW, SHORTEST, BATCH = 10.0, 1.0, 128  # seconds, seconds, windows


def windows(rid):
    """[(turn, 10 s of it)]; a shorter turn is repeated to fill them"""
    turns = [t for t in rows(WORK / "turns" / f"{rid}.jsonl") if t["kind"] == "turn" and t["end"] - t["start"] >= SHORTEST]
    x, size, out = audio(turns[0]["wav"]) if turns else None, int(WINDOW * SR), []
    for t in turns:
        y = np.asarray(x[int(t["start"] * SR):int(t["end"] * SR)], dtype="float32")
        for k in range(max(1, round(len(y) / size))):
            z = y[min(k * size, max(0, len(y) - size)):][:size]
            if len(z):
                out.append((t["id"], np.tile(z, -(-size // len(z)))[:size]))
    return out


def main():
    left = [f.stem for f in sorted((WORK / "segments").glob("*.jsonl")) if not (SCORES / f"{f.stem}.tsv").exists()]
    print(f"music: {len(left)} recordings to do", flush=True)
    if not left:
        return
    import torch
    from transformers import ASTFeatureExtractor, ASTForAudioClassification
    extract = ASTFeatureExtractor.from_pretrained(MODEL)
    torch.set_grad_enabled(False)
    model = ASTForAudioClassification.from_pretrained(MODEL, torch_dtype=torch.float16).cuda().eval()
    torch.set_num_threads(1)
    kinds = [model.config.label2id[k] for k in ("Speech", "Music", "Singing")]
    SCORES.mkdir(exist_ok=True)

    def features(w):
        return extract(w[1], sampling_rate=SR, return_tensors="pt").input_values

    def ready(rid):
        found = windows(rid)
        return rid, [t for t, _ in found], [features(w) for w in found]
    with ThreadPoolExecutor(10) as pool:
        for a in range(0, len(left), 20):
            for rid, turns, feats in pool.map(ready, left[a:a + 20]):
                got = [model(torch.cat(feats[i:i + BATCH]).cuda().half()).logits.float().sigmoid()[:, kinds].cpu().numpy() for i in range(0, len(feats), BATCH)]
                p, of = np.concatenate(got) if got else np.zeros((0, 3)), np.array(turns)
                tmp = SCORES / f"{rid}.tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write("turn\tspeech\tmusic\tsinging\n")
                    for t in dict.fromkeys(turns):
                        f.write("\t".join([t, *(f"{v:.3f}" for v in p[of == t].mean(0))]) + "\n")
                tmp.replace(SCORES / f"{rid}.tsv")
            print(f"  {min(a + 20, len(left))} of {len(left)}", flush=True)


if __name__ == "__main__":
    main()
