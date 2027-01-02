# Manx Speech Corpus

Searchable transcriptions of Manx Gaelic speech. Every result links to the **original audio at its source**, at the
timestamp where the searched phrase is spoken. This is the speech counterpart to the text corpus at
[corpus.gaelg.im](https://corpus.gaelg.im/).

No audio is hosted here. The repository holds transcripts, word-level timings, metadata and links.

- Transcripts are either **human** (professional or community) or **AI-generated** (a fine-tuned Whisper model,
  force-aligned). Every line says which, and every AI word of Manx carries a confidence:
  the probability that it is right. A line's confidence is the mean of its words'. See [reports/confidence.md](reports/confidence.md).
- Links are checked automatically. Broken or missing links are tracked in `registers/link_register.tsv`.
- Missing a recording? Check whether we have it, timestamp it with the [Manx timestamper](https://gaelgai.im/#timestamp),
  and open an issue.

Try it: <https://manx-forge.github.io/manx-speech-corpus/>. Status: [docs/PLAN.md](docs/PLAN.md).

## Corrections
`OpenData/` is generated, and never contains a correction. People's corrections are kept in `corrections/` and applied when
the site is built. To get the corrected corpus, write it to a new folder:

```
python scripts/corrections.py apply corrected/
```

AI transcripts, and human ones that came without punctuation, have a `Punctuated` column in `document.csv`: the same words as
`Manx`, with punctuation and capitals added by a machine. The corrected copy shows that text as `Manx`.

AI transcripts are cut into lines of one speaker. `Speaker` is an ID such as `S027`, the same for a person in every recording. It is matched by voice, so it
can be wrong, and who they are is not published. Children, very short voices and Common Voice have another ID in each recording.
Singing and jingles are one line with the speaker `Music` and no text. Spoken English is kept, in the same column as the
Manx. `ManxColumnLanguage` is `en` for a line in English and `mixed` for one in both languages, and empty for Manx: skip those to have Manx only.
English words have no confidence.

Manx without human English has a machine translation in the column `MachineEnglish`; `English` is always human. Each line is translated alone by
`gv-mt`'s model R7, and where the Manx is a doubtful AI transcript, the English is doubtful too. R7 is built on Meta's NLLB, which is licensed
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): non-commercial use only.

In a corrected recording, `document.csv` has a `Status` column: `checked` means a person compared the line with its audio.
The format of a correction file is at the top of `scripts/corrections.py`.

## Removing a recording
`python scripts/remove.py ID` takes a recording and its known copies out of this repository, and lists them in
`registers/removed.tsv` so that no rebuild brings them back. It also prints what has to be done by hand. The repository's
history still holds the old text.

## Layout
| Path | Contents |
|---|---|
| `OpenData/<source>/<collection>/<work>/` | `manifest.json.txt`, `document.csv`, `words.csv` per recording |
| `registers/` | master recording inventory, link register, machine English of corrected lines, fixes for lines the translation model gets wrong |
| `corrections/` | accepted corrections, one file per recording (none yet) |
| `scripts/` | build pipeline (inventory, ASR, alignment, export, link checks) |
| `reports/` | per-phase build reports |
| `demo/` | the demo's stand-in for the site's speech API (GitHub Pages: <https://manx-forge.github.io/manx-speech-corpus/>) |
| `loayr/` | the Loayr Manx speech evaluation dataset (imported from `Manx-forge/loayr`) |
| `automatic_transcriptions/` | earlier TDNN transcriptions of Abbyr Shen Reesht (imported from `Manx-forge/automatic_transcriptions`) |
