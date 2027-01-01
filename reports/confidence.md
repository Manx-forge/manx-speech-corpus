# Confidence of the AI words (Step 3 of the upgrade, 2026-12-30)

Decisions D118–D133. Every AI word has a confidence: the probability that it is right, fitted on human transcripts. A segment
shows the mean of its words. Before this, a segment showed how closely the two recognisers agreed.

**Refitted on 2027-01-01** for the new AI transcripts of Step 4 (`scripts/confidence.py fit`), with the same test material and method; the
tables below are the first fit's. Words of the English recogniser have no confidence. Held out:

| | AI words scored | Right | Mean confidence | ECE | AUC |
|---|---|---|---|---|---|
| Loayr-v2 test sets | 9,543 | 87.2% | 86.1% | 0.013 | 0.859 |
| Folklore interviews | 18,978 | 61.5% | 64.6% | 0.041 | 0.748 |

## Test material
| Set | Recordings | ASR words scored | Right |
|---|---|---|---|
| Loayr-v2 test sets | 57 | 9,561 | 87.1% |
| Folklore interviews (HOYFM SA0001, 0003, 0004, 0005, 0009, 0010) | 6, two main speakers | 13,770 | 64.8% |

Whisper was trained on neither. Words are right if they differ only in spaces, hyphens, apostrophes or *ç* (D120). Fillers, repeats and
unclear passages are not scored. An interview word can match a human word up to 10 s away, because the human times are rough. Against
transcripts shifted by 90 s, 14% of words match by luck, so the interviews' share right may be up to about 6 points too high.

## Results on held-out recordings (held-out speakers for the interviews)
ECE is the calibration error (0 is best). NCE is 1 at best, and below 0 is worse than always giving the average. AUC is how well right words
are ranked above wrong ones.

| Method | Loayr ECE | NCE | AUC | Interviews ECE | NCE | AUC |
|---|---|---|---|---|---|---|
| Agreement, as shown before | 0.128 | -0.50 | 0.71 | 0.436 | -1.81 | 0.62 |
| Piecewise linear on agreement | 0.018 | 0.07 | 0.70 | 0.097 | 0.00 | 0.57 |
| Isotonic on agreement | 0.023 | 0.07 | 0.69 | 0.089 | 0.00 | 0.59 |
| Agreement, and whether both recognisers have the word | 0.011 | 0.20 | 0.80 | 0.085 | 0.06 | 0.63 |
| The same, and which candidate transcripts have it | 0.014 | 0.24 | 0.84 | 0.037 | 0.11 | 0.72 |
| **The same, with Whisper's score and the word's length (chosen)** | 0.011 | 0.25 | 0.84 | 0.030 | 0.11 | 0.73 |

![Share of words right against confidence, held out](confidence_reliability.png)

- **Choice.** Isotonic is no better than piecewise linear. Each later method was kept because its gain in NCE over every simpler one has a 95% interval, over recordings, above zero. The last gain is small: 0.007 [0.004, 0.009].
- **Another kind of speech.** Fitted on Loayr alone, it gives the interviews 66.2% on average, and 64.8% are right.
- **By speaker it is less even.** Held out, John Kneen's interviews get 67.5% where 59.9% are right, and Ned Maddrell's 67.6% where 71.8%
  are. Over both, the gap is 2.8 points, within the 5 points of D130, so the fit uses both sets.
- **The language model** was trained on the text of part of Loayr. It makes no difference to calibration: 87.4% given and 88.0% right
  where it saw at least half the text, 88.0% and 88.5% where it saw none.

## Colours (D132), held out
| | Loayr: right | missing words | Interviews: right | missing words |
|---|---|---|---|---|
| Green, from 80 | 90.9% | 2.4% | 83.1% | 40.4% |
| Amber, 60–79 | 72.4% | 3.9% | 64.5% | 42.8% |
| Red, below 60 | 52.4% | 6.5% | 51.7% | 50.9% |

Over the corpus's 165,607 AI lines, 83% are green, 12% amber and 5% red. Manx Radio, which is untested, has the most green: 89%.
The words divide in the same way: 83%, 11% and 6%. The site shows each word's confidence on pointing at it (D133).

**Missing words are the main limit.** In the interviews nearly half of what was said is not in the ASR text at all, whatever the colour.

## Limits
- No Manx Radio, which is 64% of the ASR hours, has a human transcript (D113).
- There are only two main speakers in the interviews, so their intervals are rough.
- Any dictionary spelling should count as right (D103), but we have no list of variants. Of 6,089 wrong words, 388 are close to the human
  word and themselves known words; most of the commonest are other mutations, which are wrong (D120).
- Whisper was trained on 70% of the AI segments. Those just inside its training cutoff agree with the TDNN no more than those just
  outside (3 points less; Manx Radio 1 to 3 more). This is agreement, not correctness.

## Running it
```
python scripts/confidence.py fit      # compares the methods and writes scripts/confidence.json
python scripts/confidence.py words    # every ASR segment -> asr/word_confidence.tsv; then export.py and punctuate.py
```
The monthly job runs `words` with the stored fit. Refit only when a recogniser changes or the random checks of Step 6 come in (D131).
The interviews' decodes are in `asr_interviews/` in the data folder, apart from the corpus's (`ASR_WORK`, see `scripts/asr.py`).
