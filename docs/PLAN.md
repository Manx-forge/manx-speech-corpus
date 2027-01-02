# Manx Speech Corpus: plan

## Current state (2027-01-02)
**Done:** P0–P7, and Steps 1, 2 and 3 of the upgrade. speech.gaelg.im is live, and corpus.gaelg.im links to it (deployed 2026-10-08).
**Next:** the upgrade in [UPGRADE.md](UPGRADE.md) (D41–D76). Step 1 (CHR-159) was accepted, merged and published on 2026-12-29.
**No gold set (D113):** nobody transcribes or checks by hand. Step 3 tests confidence on the human transcripts we already have.
**Agreed on 2027-01-02:** the improvements from the audit, in [UPGRADE.md](UPGRADE.md). Not started: they need a spec and tickets.
Step 2 (punctuation) was accepted and merged on 2026-12-30 (D116, D117).
Step 3 (confidence) was accepted and merged on 2026-12-30 (D118–D133): results in `reports/confidence.md`. Still open: the Manx text
of the site's note on confidence (`confidenceText.ts` in the fork), and whether pairs such as *cabbyl*/*cabbil* are spelling variants.
Step 7 (machine translation, built before Step 5: D164–D171, D173–D178, D182; spec in `work/upgrade_step7_spec.md` in the data folder) was accepted
and published on 2027-01-02 (Chris), with the Speech page's new labels, colours, Recently added and Contributions. R7 passed its test: BLEU 56.3, TER 30.5 on
4,119 lines. The local site runs on titan at `localhost:5185`. Still open: place names translated as words (Regaby became "fridge"). Known limit: a spoken-English line corrected to Manx gets no machine English, because a correction cannot change a line's language (D185, deferred).
Step 4, better transcripts (D134–D159). The AI transcripts of all 1,541 recordings were accepted and published on 2027-01-01 (Chris),
with the site and the monthly job, which now uses `turns.py`. The 280 human transcripts of several lines without English beside them were cut again the same day (D160). Step 4 is closed: the Claude pass is dropped (D162). `turns/` in the data folder holds every stage; don't change `turns/segments/` or `turns/human/`, whose lines have published IDs.
Speakers have one ID across recordings (D179, D180): `scripts/speakers.py`, with the private list in `speakers/` in the data folder.
Step 5, the correction tool, is **deferred** (D184, Chris, 2027-01-02) on ethical grounds, and Step 6 with it. Its decisions are D185–D196; the spec and a clickable page that sends nothing are in
`work/upgrade_step5_spec.md` and `work/step5/` in the data folder. Don't build it or set up accounts until Chris restarts it. Everything live stays as it is, the monthly job included.
`scripts/punctuate.py` (for human text) and then `scripts/translate.py` must run after every export; the monthly job does both. The model is in `models/punctuation/` in the data folder.
**Waiting on the licence:** PR #3's converted corrections are in `work/step1/corrections/` in the data folder. They stay out of
Git until its author and Culture Vannin agree (D73). They use line IDs from before Step 4, so move them to the new lines first; then copy the file to `corrections/` and push.
**Leave this checkout on `main`:** the monthly job runs from it.
**Check on 1 January:** the monthly job runs at 03:00 and should add episodes 09369–09376. Its GitHub issue will not list
them as new, because the failed runs had already downloaded them.
A local site, now Step 1 with PR #3's corrections, runs on titan at `localhost:5181` (Chris views it with `ssh -N -L 5181:localhost:5181
acp24csb@titan.dcs.shef.ac.uk`).

**Site review with Chris (2026-10-05, `speech` branch up to `e075882`):**
- Speech search: one filter panel under "Advanced options" (Transcribed by, Source, AI confidence at least N%).
  "AI · n% confidence" badges. A clicked time plays in place (a popup; a docked player on recording pages). Long lines
  are cut to the match with 12 words either side.
- Browse All: a Text | Speech toggle. Speech lists 41 named collections (Skeealyn Vannin, Abbyr Shen Reesht, ...,
  "YouTube Other"), with years, source, domain, transcript and hours. Each opens its recordings. The server pages
  have the new nav.
- Titles: the media's own (YouTube oEmbed, Clilstore pages, 1000 Words pages; `inventory.py titles`,
  `registers/titles.tsv`), file names tidied (`tidy_title`), Skeealyn Vannin named and dated as the text corpus does.
- Nothing is excluded for lacking a link (Chris). Common Voice cannot be linked: Mozilla emptied its Hugging Face repos.

**Demo** (<https://speech.gaelg.im/>): the site's own client from the `speech` branch,
`demo/speech-api.js` serving its speech API from a static index, and Browse All's speech side saved from the real
server started inside `.github/workflows/demo.yml`. It redeploys on data changes; run the workflow by hand after a site
change. Rule (Chris): refine the real site on localhost first, the demo after.

**Hosting (D40):** live at <https://speech.gaelg.im/> since 2026-10-08 (the github.io address redirects there).
David's CNAME is proxied (orange cloud) and stays so: Cloudflare serves HTTPS, GitHub's "Enforce HTTPS" stays off (it
cannot issue a cert behind the proxy). The domain is verified for the Manx-forge org (TXT
`_github-pages-challenge-Manx-forge.speech`). Upstream: PR [#437](https://github.com/david-allison/manx-corpus-search/pull/437) (Speech in the nav, Home renamed
Text, a Text | Speech toggle on Browse All) merged and deployed 2026-10-08 (Chris ran `deploy-image.yml`; David's
`master` takes PRs only). Footer (David, #437): MLRG dropped and Chris credited as lead on the `speech` branch (live on
the demo); corpus.gaelg.im's footer keeps MLRG until `speech` merges (Chris: no more PRs for now). Plain `http://` is served, not
redirected (David's Cloudflare "Always Use HTTPS", optional). Chris to take on hosting long term.

**Monthly job** (`scripts/monthly.sh`, Claude's crontab, 03:00 on the 1st): first run 2026-10-05 added episode 09368
and opened issue #2. The 1 November and 1 December runs failed (issues #4, #6): the data folder had moved to
`Manx_Resources/manx_speech_corpus/`. Paths fixed 2026-12-29; episodes 09369–09376 are fetched and go through on
1 January. To fix: `asr.py tdnn` re-decodes the 12 recordings with no segments every run.

**Fix later (Chris, 2026-10-05; not blocking):**
- URLs for the 11 bad YouTube links and the open rows in `registers/link_register.tsv`.
- A listen to the 12 batch-`20261001` recordings with no segments (list in `reports/P3_asr.md`).
- 3 human recordings not aligned (`reports/P4_align.md`): one empty transcript, `04235` and `04230` too short for the
  long-audio segmenter (could go through the short-clip path).
- The master repeats two ids for different recordings: `083612` (Foillan film vs a LearnManx lesson, crossed metadata)
  and `088445`. Export takes the first row, as alignment did; needs real ids from Chris.
- 11 stale `<videoID>_*.csv` files in `align/human/msd-*/` from the first run; `qc` and `export` read only `<id>/<id>_*`.
- `~/gpu-scheduler/config` is `ALLOWED_GPUS=0,1`; both GPUs idle.


## Goal

Extend corpus.gaelg.im with a **speech** counterpart to its text corpus. It will be a searchable record of transcriptions of
Manx audio. Each hit points the user to the **original audio at its source** (a link, plus a timestamp at the matched
phrase). The site hosts no audio, because of storage and licensing.

## What already exists (surveyed 2026-10-01)

### Site (`manx-corpus-search/`, C# backend + React client, MIT)
- `DocumentLine` already carries `Speaker`, `SubStart` and `SubEnd` per line. `YouTuber.tsx` embeds a YouTube player
  that seeks to a line's start. `AudioAttestationModal.tsx` plays dictionary attestations from recordings.
- Only YouTube is supported as a player and link target. Timing is per line, not per word.
- The data is read from `manx-search-data/OpenData`. It is not a submodule; it is copied or pulled at build/reindex
  time (`OPERATIONS.md`).

### Corpus data (`external/manx-search-data/`, shallow clone)
- 821 works, about 1.0 M Manx words (recounted 2026-12-29; the earlier 2.1 M is about the Manx and English together). One folder per work holds `document.csv`, `manifest.json.txt` and `license.txt`.
- **23 works are already audio-linked** (`OpenData/Video/YouTube/...`: Skeealyn Vannin 1948, UOSH, Possan Ronsee Gaelgagh).
  Their schema is `Speaker, Manx, English, SubStart, SubEnd`, and they are timed by hand, only partly.

### Our audio (`/store/store3/data/Manx_Resources/`)
- `speech/recordings_metadata.tsv`: 5,493 recordings, **324 h** in total. Columns: id, domain, style, transcribed,
  description, duration, source, url, samplerate.

| source | transcribed h | untranscribed h | URL type |
|---|---|---|---|
| manx_radio | 0 | 154.3 | podcast episode pages (294), site root (11) |
| learn_manx | 11.0 | 93.3 | learnmanx.com (2,427), "other" (1,942, TBC) |
| youtube | 21.8 | 21.9 | video URLs (720), channel URLs (2) |
| saysomething | 0 | 15.8 | TBC |
| clilstore | 6.0 | 0 | clilstore page |
| **total** | **≈ 38.8 (12%)** | **≈ 285** | |

- Alignments, in `datasets/all_long/`:
  - `segments_supervised` + `text_supervised` give utterance segments for the transcribed audio.
  - `unsupervised_ctms/score_{5..20}_*.ctm` give word-level Kaldi CTMs for the pseudo-labelled audio. There are 16 LM
    weights, and which one is final is TBC.
  - `datasets/pseudo-labelled/` (with `srt/`, `transcriptions/`) and `speech/automatic_transcriptions/abbyr-v1` are
    also there. How these relate to each other is TBC.
- Pseudo-label text is uppercase, normalised and unpunctuated (`OOILLEY NY SHIRVEISHYN`). The corpus text is cased and
  punctuated.

### Alignment and transcript assets found (2026-10-01)
- **Pseudo-labels (TDNN):** `kaldi/egs/manx-p4-refine_asr/s5/exp/chain_nn2/tdnn_1d_sp/decode_unsupervised/`
  - `score_{5..20}/unsupervised_hires.ctm` are word-level CTMs with absolute times, made 2025-08-30.
  - `datasets/pseudo-labelled/<id>/<id>-NNN.{txt,wav}` hold the same TDNN text, segmented. There are 1,345 recordings.
  - `ctm_conf.all` has word confidences, but only for 8 recordings (a partial run).
- **Human transcripts aligned:** `kaldi/egs/manx/s5`, with per-document biased-LM decodes (`exp/tri3/doc_decodes/split_doc`,
  581 docs) and `align_best_ctm_per_doc.sh`. Also `datasets/all_long/{segments,text}_supervised`.
- **`/exp/exp5/acp24csb/timestamper/`:** the packaged Manx forced aligner (Kaldi, biased-LM segmentation, grapheme lexicon).
  It turns audio + raw transcript into word and phrase CSVs with an `aligned / interpolated / unaligned` status.
  `datasets/HOYFM/` is where it was used on the UOSH HOYFM works already in the corpus.
- **TDNN–Whisper agreement:** `datasets/all_utts/16khz/train.infer_partial.csv` (`path, transcript, hyp, cer`;
  176,156 utterances). `transcript` is the TDNN label, `hyp` an earlier Whisper output, and `cer` their disagreement.
- **Improved Whisper, trained on the agreement-filtered labels:**
  `/exp/exp3/acp24csb/whisper-ft/ASR/transformer/results/unfreeze_top12/`.
  - whisper-large-v3 (SpeechBrain), top 12 layers unfrozen, 5 epochs, trained on `train_cer0.5_verified.csv`.
  - It beats every `cer_cutoff/*` model. Test CER: lr1 8.4, lr2 15.2, lr3 25.5, lr4 20.1.
  - It is a SpeechBrain checkpoint (`save/CKPT+2026-03-21+19-13-49+00/whisper.ckpt`), not HF format.
- **Speech metadata files:** `speech/recordings_metadata.tsv` (master), `endangered_langs/Manx/metadata.csv`,
  `datasets/Loayr-v2/train.tsv`, `datasets/common_voice/cv-corpus-24.0-2025-12-05/gv/*.tsv`, `datasets/TTS/*/metadata.csv`,
  and `text/parallel/{skeealyn_vannin,learnmanx,...}/pairs.csv` (ground-truth English).

## Decisions (Chris, 2026-10-01)

| # | Topic | Decision |
|---|---|---|
| D1 | Deliverable | A working implementation of our design proposal, handed to David. Chris may own the site later. |
| D2 | Repo | Speech gets its own git repo, maintained separately from text. ~~No Linear or Symphony.~~ Reversed by D46. |
| D3 | Write-up | No paper. It will become an impact case study later. |
| D4 | Pseudo-labels shown | ASR transcripts are included by default. Every hit is flagged **human** or **AI-generated**, with a toggle to filter. ASR text is excluded from word statistics and dictionary attestations. |
| D5 | Confidence | Use TDNN vs Whisper-FT agreement as the confidence signal. WER is about 15–20% on revived Manx. |
| D6 | ASR text display | Show it as it is, lowercased. Punctuation restoration may come later. Now planned: D47. |
| D7 | English | Include English only from a ground-truth source. ~~No machine translation.~~ Reversed by D48. No English column when there is none. |
| D8 | Timing | Word-level timestamps from CTMs. |
| D9 | Offsets | Long-form files are untrimmed, so timestamps should match the source. Spot-check before relying on this. Short utterances (e.g. the spoken dictionary) were trimmed. |
| D10 | Deep links | YouTube is confirmed. Other sources get a check procedure, run by Chris. |
| D11 | Broken links | Keep a register of broken or missing links and metadata. LearnManx app dumps (the spoken dictionary) have no public URL. Others will be remediated later. Add an **automated periodic link checker**. |
| D12 | Link rot | Check periodically and keep archive.org fallbacks. |
| D13 | Rights | The corpus is a Culture Vannin resource, so there is no rights concern for transcripts. |
| D14 | Speakers | Anything already shown publicly online may be shown. There are no speaker labels and no diarisation. The second part is replaced by D139. |
| D15 | Metadata | The csv/tsv files in Manx_Resources are everything we have. |
| D16 | Scope | **Everything.** Aim for all Manx speech on the web. Anything missing from the master TSV gets added to it. |
| D17 | Existing 23 works | Integrate them into our data, UI and metadata. Human alignments take priority over ASR. |
| D18 | ASR model | Regenerate pseudo-labels with the improved Whisper `unfreeze_top12` (confirmed). Confidence is its agreement with TDNN. |
| D19 | Displayed ASR text | Whisper text, force-aligned with `timestamper` to get word times. |
| D20 | TDNN LMWT | Choose the LM weight by best dev result: **LMWT 9** (dev WER 17.81%). |
| D21 | Human transcripts | Re-align everything with `timestamper` so the whole corpus has one format and status flags. |
| D22 | No-URL sources | Keep them. Show the source name with no link, plus the human/AI flag. |
| D23 | v1 scope | v1 is the audio we have now. Automated discovery comes later. **Contribute** flow: a member checks whether we have a source; if not, they submit it with timestamps, and we point them to the timestamper on gaelgai.im. |
| D24 | Units | One work per recording. Lines are the human transcript lines; for ASR, the existing `all_utts` segments, which are also the Whisper decode units. Replaced by D135 for AI text. |
| D25 | Link target | First matched word minus about 1 s, floored to whole seconds. |
| D26 | Site | A branch of `manx-corpus-search`. Two main nav links, **Text** and **Speech**, plus a **Contribute** page. Delivered as a working version David can open in his browser. |
| D27 | Repo | Public, in the **Manx-forge** GitHub org (Chris and David are both members). |
| D28 | Duplicates | YouTube is the canonical link. Other platforms are kept as alternates. |
| D29 | Link checker | A scheduled GitHub Action. |
| D30 | Confidence display | Show every line. AI lines get a confidence % coloured green, amber or red. |
| D31 | Demo hosting | Any option, as long as it is easy and free for both Chris and David. |
| D32 | Contributions | Through a GitHub issue form on the speech repo. Timestamper: https://gaelgai.im/#timestamp |
| D33 | Search UI | Speech has its own search page, separate from text search. |
| D34 | Naming | Data repo `Manx-forge/manx-speech-corpus`. The site fork also lives in Manx-forge. |
| D35 | Existing repos | Absorb everything: `Manx-forge/automatic_transcriptions` and `Manx-forge/loayr` move into the new repo. |
| D36 | Abbyr Shen Reesht | Backfilled from the RSS feed (`scripts/fetch_podcast.py`, `registers/abbyr_shen_reesht.tsv`). A **weekly job** fetches each new Sunday episode, then runs ASR, alignment and export, and pushes. It is installed once P3–P5 exist. |
| D37 | Confidence bands | green ≥ 90% agreement, amber 60–90%, red < 60%. Calibrated on Loayr-v2 test (P3). Kept for the P3b rescored text (Chris, 2026-10-04); agreement is now fresh Whisper vs TDNN 1-best. Rescored WER: green 7.3, amber 18.9, red 33.9. Replaced by D132. |
| D38 | Red segments | ~~Show the TDNN text instead of Whisper's.~~ Superseded 2026-10-04 (Chris): rescoring (P3b) picks every segment's text. |
| D39 | Embargoed audio | `Manx_Resources/embargoed/` (e.g. the Triskelion documentary tracks) is **never** included, whatever D16 says, until Chris lifts the embargo. |
| D40 | Hosting (David + Chris, 2026-10-06) | **Now:** speech at `speech.gaelg.im` on GitHub Pages (the demo, built at the domain's root); David adds a Cloudflare CNAME to `manx-forge.github.io`. Text and speech sites link to each other. His droplet (2 GB, nearly full) takes nothing. **Not manx-ai** (Chris, 2026-10-06): it is gaelgai.im's nginx front (1 CPU, 1.9 GB, no Docker; the work runs on cassini), so the real server would have to run on cassini behind it. It could be done, but it would be built now and again after the PhD, on hardware only Chris can reach (against David's bus-factor aim). Pages costs no migration. Its limits, accepted for a first draft: phrase search only (not the site's query language), no date filters, the search logic duplicated in `demo/speech-api.js`, and Browse All a snapshot. Bring the real server forward only if full search is needed soon. **Later** (when gaelgai.im leaves university hardware at the end of Chris's PhD): Chris hosts both on one VPS (4–8 GB RAM; the corpus keeps its index in RAM), the merged `speech` branch serves text and speech at corpus.gaelg.im, and `OPERATIONS.md` passes to Chris with David as backup. Links on corpus.gaelg.im are a PR upstream plus David's `deploy-image.yml` run (Chris has read access only). |
| D41 | Upgrade order (Chris, 2026-12-29) | IDs → punctuation → confidence → correction tool → volunteer test and launch → translation. Confidence stays before corrections (Chris). See `UPGRADE.md`. Better transcripts now come before the correction tool: D134. |
| D42 | Data folder (Chris, 2026-12-29) | It stays at `Manx_Resources/manx_speech_corpus/`, because `gv-mt` and `manx_tts` read from it there. |
| D43 | Corrections store (Chris, 2026-12-29) | One file per recording in this repo, applied on top of the export by a stage that runs in GitHub Actions and on Titan. `OpenData/` stays generated, so the monthly export cannot overwrite a correction. |
| D44 | Origin and status (Chris, 2026-12-29) | Two fields: origin (`human` or `asr`) never changes; status is `unchecked` or `checked`. No `approved`, since every correction is reviewed before merging. Human lines can be corrected too. |
| D45 | Segments (Chris, 2026-12-29) | IDs and boundaries are frozen, with no splitting or merging. A later ASR model replaces the text of unchecked segments only. One exception: D134. |
| D46 | Linear and Symphony (Chris, 2026-12-29) | Used for the upgrade, one agent at a time. No release script: Chris moves tickets to Todo. Reverses part of D2. |
| D47 | Punctuation (Chris, 2026-12-29) | A model trained mainly on existing punctuated Manx, in its own public repo. Claude is a comparison only, never run over the whole corpus. Also applied to the normalised human lines. One exception: D144. |
| D48 | Machine translation (Chris, 2026-12-29) | Allowed with `gv-mt` R7, always labelled, never replacing human English. Reverses part of D7. |
| D49 | Correction service (Chris, 2026-12-29) | A Cloudflare Worker, not a university VM: it outlives the PhD and needs no VM approval. |
| D50 | Gold set (Chris, 2026-12-29) | About 400 random segments transcribed from blank, for confidence and punctuation. Needed because Whisper trained on about 70% of the ASR segments, and Loayr-v2 has no Manx Radio. |
| D51 | What counts as correct (Chris, 2026-12-29) | What was actually said, in standard spelling. Keep dialect, the speaker's grammar and English; drop fillers and false starts. |
| D52 | Agents and GPU jobs (Chris, 2026-12-29) | Agents may submit jobs named in an approved ticket, through `gpusched` only. Everything else is still launched by Chris. |
| D53 | Agent access (Chris, 2026-12-29) | A separate GitHub account without admin rights. `main` is protected, and the link checker opens a pull request. |
| D54 | Site branches (Chris, 2026-12-29) | Each step gets a branch in the site fork too. `speech` changes only when Chris accepts a step, because every data update publishes it. |
| D55 | Licence (Chris, 2026-12-29) | CC BY 4.0 for transcripts and corrections, **if Culture Vannin agrees**. Settle before merging any outside correction. |
| D56 | Ethics (Chris, 2026-12-29) | The university's answer is needed before the volunteer test, not just before launch. |
| D57 | Reviewers (Chris, 2026-12-29) | A second reviewer who can merge corrections, before launch. |
| D58 | Removal (Chris, 2026-12-29) | Takes a recording off the site, search and exports. History is rewritten only for a legal or serious personal request, and we say so plainly. |
| D59 | Where corrections are applied (Chris, 2026-12-29) | When the site is built. `OpenData/` on `main` stays generated and never contains a correction, so nothing pushes corrected files back and the original text is always kept. The README says so and gives the command that applies them. Refines D43. |
| D60 | Words outside a segment (Chris, 2026-12-29) | An edit may include words spoken in the gap up to the neighbouring segments. ID, order and original cut stay frozen; displayed times follow the words. Refines D45. |
| D61 | Segment IDs (Chris, 2026-12-29) | In `document.csv`. ASR segments keep theirs; human lines are numbered in order. IDs are plain text. The export fails if a published ID would disappear or its cut change, compared with the last published version. One exception: D134. |
| D62 | No speech (Chris, 2026-12-29) | An edit with empty text. The segment keeps its ID and counts as checked, but is hidden from the site and search. |
| D63 | Correction record (Chris, 2026-12-29) | One row per segment, the latest accepted one replacing the last; Git keeps the history. Segment ID, edit or confirmation, new text, text the contributor saw, optional nickname, date, random check or not. |
| D64 | Corrected text (Chris, 2026-12-29) | Shown exactly as typed, capitals and punctuation included. |
| D65 | Checked badge (Chris, 2026-12-29) | "AI · checked", with no percentage. Otherwise the site is unchanged in Step 1. |
| D66 | Reach of a removal (Chris, 2026-12-29) | Every current file in this repo, and the monthly job must not bring the recording back. The public list holds only ID and date. The archived repos and Titan's files are a manual checklist. Refines D58. |
| D67 | Word times after an edit (Chris, 2026-12-29) | Unchanged words keep their times; new or changed words have none until Step 5 builds realignment. |
| D68 | Checked lines in search (Chris, 2026-12-29) | A checked AI line ranks with human lines and passes any confidence filter, but still counts as AI under "Transcribed by". |
| D69 | Confirmations (Chris, 2026-12-29) | A confirmation stores the exact words confirmed, so a later ASR model cannot change them. |
| D70 | English beside corrected Manx (Chris, 2026-12-29) | Human English stays as it is. Step 1 corrections are Manx only. |
| D71 | How a removal is done (Chris, 2026-12-29) | One command, run by Chris: adds the ID to `registers/removed.tsv` and deletes the recording's text, titles and corrections from this repo, known copies included. Every rebuild skips those IDs. |
| D72 | Links to a removed recording (Chris, 2026-12-29) | The site's ordinary "not found" page. |
| D73 | Accepting Step 1 (Chris, 2026-12-29) | Does not wait for the licence. PR #3 is converted and shown on the local site; its rows are neither pushed nor merged until its author and Culture Vannin agree. |
| D74 | Credit (Chris, 2026-12-29) | Nicknames stay blank unless the contributor asks to be named. |
| D75 | Removed podcast episodes (Chris, 2026-12-29) | Their register row stays, with only ID, date and feed ID, or the monthly job would download them again under a new ID. An exception to D66. |
| D76 | Original cut (Chris, 2026-12-29) | Published as two columns in `document.csv`, separate from the displayed times, so the check in D61 compares the right thing. |
| D77 | Punctuation: training text (Chris, 2026-12-29) | Punctuated human speech lines plus 20th-century and later texts. Older texts are added only if they improve results on held-out recordings. |
| D78 | Punctuation: terms (Chris, 2026-12-29) | The published model uses only texts whose terms clearly allow it. *Carn* and the works marked TODO stay out unless permission comes. Publishing it also waits for Culture Vannin's answer; experiments do not. |
| D79 | Sentences across segments (Chris, 2026-12-29) | The tool reads the neighbouring segments, so a segment may end with no mark and the next may start in lower case. IDs and cuts are unchanged. |
| D80 | Which marks (Chris, 2026-12-29) | Full stop, comma and question mark only. Exclamation marks are learned as full stops; semicolons and colons as commas or full stops. No quotation marks, brackets or dashes. |
| D81 | Capitals (Chris, 2026-12-29) | Sentence starts and names, reported separately. |
| D82 | When the tool is unsure (Chris, 2026-12-29) | Leave the comma out. For full stops and question marks, a missing mark and a wrong one count equally. |
| D83 | Choosing between models (Chris, 2026-12-29) | On held-out speech recordings with their punctuation removed. The 100 gold segments are for one final test. |
| D84 | Type of model (Chris, 2026-12-29) | A labeller that gives each word its following mark and its capital, starting from XLM-RoBERTa base. It cannot change, add or drop a word. |
| D85 | Where it runs (Chris, 2026-12-29) | It must work on an ordinary computer without a GPU. Training uses one. |
| D86 | Pauses (Chris, 2026-12-29) | Text-only model first. Pauses are then added as an optional input, and kept only if they improve held-out speech. |
| D87 | Claude comparison (Chris, 2026-12-29) | Only on the held-out recordings, and on the 100 gold segments once our final model is fixed. Its output never goes into training or the corpus. Refines D47. |
| D88 | Punctuation repo (Chris, 2026-12-29) | `Manx-forge/manx-punctuation`: MIT for code, CC BY 4.0 for the model. Private until Culture Vannin replies and Chris says to publish. |
| D89 | Good enough to use (Chris, 2026-12-29) | It beats the pause-only baseline on held-out speech for sentence ends and for commas, and Chris finds the punctuated version easier or no worse to read in at least 45 of 50 random ASR passages. |
| D90 | Held-out recordings (Chris, 2026-12-29) | About 20% of the continuous punctuated speech, as whole recordings from each large collection. Matching passages are removed from the training texts, and recordings that share passages stay on one side. The list is fixed before training. |
| D91 | Where punctuated text goes (Chris, 2026-12-29) | A new column beside the machine text in `document.csv`; the existing text is unchanged. The site shows the new column where there is one. Search still ignores punctuation. |
| D92 | Labelling punctuation (Chris, 2026-12-29) | One line on each recording's page says that punctuation was added automatically. No badge per segment. |
| D93 | Punctuation and checked segments (Chris, 2026-12-29) | The tool never alters a checked segment, but reads it as context. A confirmation stores the punctuated text the person saw. |
| D94 | Who builds Step 2's tool (Chris, 2026-12-29) | Claude in an interactive session, from a spec Chris approves. No Linear tickets, an exception to D46. |
| D95 | Step 2 GPU jobs (Chris, 2026-12-29) | Claude may submit the training runs listed in the approved spec, through `gpusched` only, after a CPU test and a disk check. Extends D52. |
| D96 | Gold set: sample (Chris, 2026-12-29) | 400 AI segments, random within groups, with each group's true share recorded so results can stand for the whole corpus: Manx Radio 200, Learn Manx 110, YouTube 50, SaySomething 40; within each, about equal green, amber and red, half trained on by Whisper and half not. No Common Voice, and nothing over 30 s. Refines D50. (D77–D95 are Step 2's.) |
| D97 | Gold set: spread (Chris, 2026-12-29) | At most one segment per recording, two for SaySomething (29 recordings). |
| D98 | Gold set: no punctuation (Chris, 2026-12-29) | Words only. It is for confidence. Punctuation is tested on the punctuated human speech we already have (D90), and by Chris reading 50 passages (D89). Replaces the 100-segment punctuation test in D50. |
| D99 | Gold set: context (Chris, 2026-12-29) | The transcriber can play the audio either side, but writes only the segment. |
| D100 | Fillers and repeats (Chris, 2026-12-29) | Typed in brackets, "(quoi) quoi ren". They are dropped from the final text, and count as neither right nor wrong. |
| D101 | Unclear words (Chris, 2026-12-29) | Written `[?]`, and left out of the scoring with whatever the ASR put there. A word cut off at the edge is written if it can be recognised. |
| D102 | English, music, overlap (Chris, 2026-12-29) | English is typed as English, a segment without speech is marked "Nothing said", and overlapping speakers are written in the order they start. All stay in the results. |
| D103 | Standard spelling (Chris, 2026-12-29) | Phil Kelly's dictionary, then Cregeen, then the commonest form in the text corpus. Any spelling a dictionary gives counts as right. |
| D104 | Gold set: transcriber (Chris, 2026-12-29) | Chris does all 400, then repeats 40 random ones at least a week later without seeing the first answers. |
| D105 | Gold set: page (Chris, 2026-12-29) | Served from Titan through a tunnel, with audio from Titan's files; each answer is saved as it is made. Shows the title and source, never the machine text, agreement or training status. All 400 in one shuffled order, with a fair mix in every batch. |
| D106 | Gold set: typo check (Chris, 2026-12-29) | After saving, the page points out words in neither Phil Kelly's dictionary nor the text corpus. It never suggests one. |
| D107 | Write what is heard (Chris, 2026-12-29) | The form actually said (*t'eh* or *ta eh*), with the speaker's own mutations and grammar. Numbers as words. The dictionary decides how a word is spelled, not which word was said. |
| D108 | *Fockleyr Noa* (Chris, 2026-12-29) | Added to D103's list, after Phil Kelly and before Cregeen. |
| D109 | Gold set: publishing (Chris, 2026-12-29) | Out of Git until Step 3 is finished. Then the punctuation tool adds the marks, and the segments go in as corrections marked as random checks. |
| D110 | Spelling guide (Chris, 2026-12-29) | `docs/SPELLING.md`, drafted by Claude and corrected by Chris before the gold set starts. Contributors see it in Step 5. |
| D111 | Spelling guide: open points (Chris, 2026-12-29) | *Well*, *so* and similar are words, not fillers. *Gynsagh* and *gynsaghey*, *Mannin* and *Vannin*: write the one heard. *Ç* is optional. Place names not in the dictionary follow the text corpus. A mutation that is hard to hear gets the form the grammar expects. |
| D112 | Recordings with another recording's transcript (found 2026-12-29) | In 38 recordings, all or some of the 642 segments cut before October (0.4% of the ASR segments) are of a different recording: the shared dataset `all_long` has another recording under the same ID. All their AI text was taken off on 2026-12-29 (Chris), and they stay listed as having no transcript. On 2026-12-30 they were transcribed again from the right audio (batch `20261229`, 1,624 segments), and every clip was matched to its recording. New segments are numbered on from the wrong ones, which are never used again (`registers/wrong_audio.tsv`). Their alignments are in `align/asr_again`. |
| D113 | No manual transcription (Chris, 2026-12-29) | Nobody can transcribe or check a gold set now. Replaces D96–D99, D104–D106 and D109. Step 3 uses human transcripts that Whisper was not trained on: the clean Loayr-v2 sets, and untrained recordings among the human ones (to be confirmed). None is Manx Radio, so its confidence stays untested. |
| D114 | Punctuation: terms, revised (Chris, 2026-12-29) | Train on *Carn* and the other works whose terms are unclear or disagree with their date, without asking first. Works with no terms at all (TODO), verse, and copies of the speech transcripts stay out. Replaces the first part of D78. |
| D115 | Punctuation: final model (Chris, 2026-12-30) | Words plus pauses, trained on speech and texts from 1900 on, seed 2. It adds a comma whenever that is the likeliest choice, which replaces the comma rule in D82. With equal comma settings it beat the words-only model at all three settings tried (by 1.0 to 1.6 points), found after seeing the held-out results. Older texts made no difference. Held-out F1, mean of three runs: sentence ends 70.7, commas 54.1; pauses alone 36.6 and 23.8; Claude Opus 5.6 69.2 and 61.0. With no gold set (D113), Chris's reading test (D89) is the last test. |
| D116 | Punctuation tool accepted (Chris, 2026-12-30) | On 13 of the 50 passages, all easier to read; Chris was happy with all they read, so the 45 of 50 in D89 is not required. Some commas are oddly placed or missing. |
| D117 | Accepting Step 2 (Chris, 2026-12-30) | Accepted on the local site: the 5,292 AI and normalised recordings are punctuated, no word changed, and searches find the same lines as before. |
| D118 | Confidence: test material (Chris, 2026-12-30) | The Loayr-v2 test sets and six folklore interviews with native speakers (HOYFM SA0001, 0003, 0004, 0005, 0009, 0010). Reported separately, and whole speakers are held out for the interviews. Other clean recordings are left out because the language model was trained on their text. Settles the open point in D113. |
| D119 | Confidence of a segment (Chris, 2026-12-30) | The mean of its words' confidence: the share of its words expected to be right, not the chance that all of them are. |
| D120 | Confidence: what counts as right (Chris, 2026-12-30) | A difference only in spaces, hyphens, apostrophes or *ç* is right. A wrong mutation or another word is wrong. D100, D101 and D103 still apply. |
| D121 | Missing words (Chris, 2026-12-30) | Confidence cannot show them. Their rate is given in the documentation and in the site's explanation of confidence, with no mark on segments. |
| D122 | Confidence on Manx Radio (Chris, 2026-12-30) | Shown as for other sources. One sentence in the explanation says it could not be tested there. |
| D123 | Who builds Step 3 (Chris, 2026-12-30) | Claude in an interactive session, with no Linear tickets, as in D94. Claude may submit the decoding of the interviews (about an hour) through `gpusched` once the spec is approved. |
| D124 | Order with Step 2 (Chris, 2026-12-30) | Decoding and fitting go ahead now. Changes to the corpus and site wait until Step 2 is merged. |
| D125 | New colour bands (Chris, 2026-12-30) | Aim for green from 90 and red below 80, on the calibrated numbers. In the pilot: 52% green, 29% amber, 19% red, with 95%, 85% and 67% of words right. Chris signs off the final figures after the fit. Replaced by D132. |
| D126 | Confidence of each word (Chris, 2026-12-30) | A new column in `words.csv`, blank for human words. The segment's figure stays in `document.csv`. |
| D127 | Highlighting doubtful words (Chris, 2026-12-30) | Left to Step 5. Step 3 only stores the numbers. Replaced by D133. |
| D128 | Search order and filter (Chris, 2026-12-30) | Both work as before, on the new numbers. Old links with a confidence floor are not converted. |
| D129 | Segments over 30 s (Chris, 2026-12-30) | Every word gets the same confidence, from agreement alone, because there is no word evidence. |
| D130 | If the interviews and Loayr disagree (Chris, 2026-12-30) | Fit on both, each set counting equally. If the interviews are still more than 5 points out, publish the fit on Loayr alone and state the interview result as a limit. |
| D131 | Refitting (Chris, 2026-12-30) | Monthly episodes use the stored fit. It is refitted only when a recogniser changes or Step 6's random checks come in. Each manifest records the version of the fit. |
| D132 | Colour bands (Chris, 2026-12-30) | Green from 80, amber 60–79, red below 60, for lines and words. Held-out Loayr: 91%, 72% and 52% of words right. Replaces D125. Replaced by D174. |
| D133 | Each word's confidence on the site (Chris, 2026-12-30) | Shown on pointing at or tapping an AI word; amber and red words are lightly shaded. Replaces D127. |
| D134 | Better transcripts: a new Step 4 (Chris, 2026-12-30) | Speakers, English and sentences, with the method used for the Triskelion transcripts, before the correction tool. All AI segments get new cuts and IDs once, then are frozen again. No corrections are published yet, so it costs least now. PR #3's are carried over by hand. An exception to D45 and D61; changes D41's order. |
| D135 | What a segment is (Chris, 2026-12-30) | One speaker's words, cut at a sentence end or a long pause. The longer speaker turn is used only for recognition. Replaces D24 for AI text. |
| D136 | Spoken English (Chris, 2026-12-30) | Stays in the transcript, with a new language field: Manx, English or mixed. Never in the `English` column, which holds translations. English search finds it, and projects that use the corpus as Manx can skip it. |
| D137 | Unclear language (Chris, 2026-12-30) | Keep the Manx text and mark the segment mixed. Losing real Manx to invented English is worse than some English spelled as Manx. |
| D138 | Songs and noise (Chris, 2026-12-30) | Song words are kept as recognised. Segments that are only noise or repeated loops are hidden. Nothing is marked by hand. |
| D139 | Speakers (Chris, 2026-12-30) | Speaker 1, Speaker 2 and so on, within one recording only. No voice matching between recordings. A name is used only where the recording's published details give it. Replaces the second part of D14. |
| D140 | Showing speakers (Chris, 2026-12-30) | The label appears when the speaker changes, and not at all in a recording with one speaker. |
| D141 | Step 4 pilot (Chris, 2026-12-30) | The six interviews, the Loayr-v2 tests, and 5 hours of corpus audio with conversation and English in it: Manx Radio 2, Learn Manx 1.5, YouTube 1, SaySomething 0.5. |
| D142 | Judging the pilot (Chris, 2026-12-30; dropped 2026-12-31, see D152) | Chris reads about 30 passages with audio, in three unlabelled versions: today's, the new one, and the new one with Claude. |
| D143 | Pilot pass mark (Chris, 2026-12-30) | Interviews: missing words from 47% to 35% or less, and a lower word error rate. Loayr-v2: no higher word error rate, and at most 2% of segments labelled English. Chris finds the new version better or no worse in at least 25 of 30 passages. Otherwise today's transcripts stay. |
| D144 | What Claude may change (Chris, 2026-12-30) | Doubtful segments only: choose between the recognisers' versions, correct names, and fix English written as Manx or the reverse. No free rewriting. Every edit is stored beside the original. An exception to D47. |
| D145 | Keeping the Claude pass (Chris, 2026-12-30) | Only if Chris prefers it to the version without Claude in at least 20 of 30 passages, and the error rate does not rise. |
| D146 | Labelling Claude's edits (Chris, 2026-12-30) | Origin stays `asr`. The data records which segments Claude changed, and one sentence on the recording's page says so. |
| D147 | The old AI text and IDs (Chris, 2026-12-30) | They leave the site, but stay in Git history and in a copy in the data folder. A one-time exception to never overwriting the machine text. |
| D148 | Human transcripts in Step 4 (Chris, 2026-12-30) | Words never change. Those with more than one line get speakers, better lines and new IDs. Single-line ones, and those with English beside each line, keep their lines and IDs. |
| D149 | English segments in search (Chris, 2026-12-30) | Badge "AI · English" with no percentage, ranked below Manx segments that have one, and hidden when a minimum confidence is set. Mixed segments keep a figure, with a note that it is less certain. |
| D150 | Who builds Step 4 (Chris, 2026-12-30) | Claude in an interactive session, with no Linear tickets, as in D94. Claude submits only the GPU jobs listed in an approved spec. Chris approves the full run separately, after the pilot. |
| D151 | Publishing Step 4 (Chris, 2026-12-30) | Every source at once, after Chris accepts the local site. The monthly job changes method then, without the Claude pass, which Claude runs later on new episodes. The run of 1 January 2027 uses the old method, and the full run replaces its transcripts. |
| D152 | No reading test (Chris, 2026-12-31) | The error rates decide the pilot, not Chris's reading. The passage marks in D143 and D145 are dropped. The Claude pass stays only if it lowers the error rate on both the interviews and Loayr-v2. |
| D153 | What Step 4 is for (Chris, 2026-12-31) | Mainly to separate English lines, speaker turns and sentences. A sentence that mixes the languages, such as one English word among ten Manx ones, stays one line. |
| D154 | How a recording's page shows them (Chris, 2026-12-31; changes the label in D140 and the badge in D149) | The speaker is named above their lines, not in them. Language has its own column (Manx, English, Mixed), with every language written alike. An AI line's badge is "AI · 90%", with "90% confidence" on hover; an English line's is "AI", with no percentage. |
| D155 | Manx inside English speech (2026-12-31) | Where the English recogniser wrote Manx as English ("a Schachtenshaw"), the Manx recogniser's words replace it if they fit the sounds better ("y chiaghtin shoh"). |
| D156 | The full run (Chris, 2026-12-31) | Approved for all 1,529 AI-transcribed recordings (309 h). It ran on Titan and, for speed, on at most five GPUs of Stanage (Chris, 2027-01-01). Publishing is a separate yes. |
| D157 | The standard Whisper's repeats (2027-01-01) | A clip where it repeats itself is decoded again, stopping at the first finished texts (`turns.py steady`), so a correct English sentence is not lost to its own loop. Error rates are unchanged (interviews 58.0%, Loayr 17.2%). |
| D158 | Step 4 in the files (2027-01-01) | AI segments are numbered `-s001` on, and the check lets AI text be cut anew only when it moves to these. `ManxColumnLanguage` is `en` or `mixed`, or empty for Manx: the text corpus's own column. English words have no confidence, and count in no mean. AI text is punctuated before it is cut, so `punctuate.py` is for human text only. |
| D159 | Spoken English in search (2027-01-01; carries out D136 and D149) | An English search reads the English and mixed lines of AI transcripts as well as translations. A minimum confidence hides lines that have none, and they rank last. |
| D160 | Human transcripts of several lines (Chris, 2027-01-01, without sample pages; carries out D148) | `turns.py human` cuts them by speaker and sentence, and no word changes. No speaker labels in recordings under 30 s, in plays whose text names the speakers, or where the lesser of two voices has under a tenth of the words (a reader playing a part). |
| D161 | AI text not to publish (Chris, 2027-01-01) | `registers/no_transcript.tsv` lists recordings whose AI text is too wrong; the export skips them. |
| D162 | Claude pass dropped (Chris, 2027-01-01) | It lowered the error rate (interviews 58.0% to 55.3%, Loayr-v2 15.2% to 12.6%), but all 78,000 doubtful lines would take about a week of the Claude allowance. Corrections to 95 recordings are kept, unpublished, in `work/step4/claude/full/`. Ends D144–D146. |
| D164 | Unit of translation (Chris, 2027-01-01) | Each line alone, so the English belongs to its own Manx and only an edited line goes stale. |
| D165 | Judging the translations (Chris, 2027-01-01) | Scores decide, with no reading test. The full run goes ahead only at BLEU 50 or more on the 4,119 lines with human English that R7 was not trained on. |
| D166 | Machine English in the files (Chris, 2027-01-01) | Its own column, apart from `English`, which stays human only. |
| D167 | Machine English in search (Chris, 2027-01-01) | Included by default, ranked below human and spoken English, with a filter to leave it out. On both sites. |
| D168 | Translations of doubtful lines (Chris, 2027-01-01) | Shown and searchable. The English of a line under 60 is shaded, and the minimum-confidence filter hides it. |
| D169 | Label (Chris, 2027-01-01) | "Machine translation", with no percentage. Replaced by D175. |
| D170 | Monthly translation (Chris, 2027-01-01) | A stage after punctuation translates new episodes and lines whose Manx has changed. A failure stops the job. |
| D171 | Model licence (Chris, 2027-01-01) | The README names R7 and its NLLB licence (CC BY-NC 4.0) beside the new column. |
| D173 | Spoken English marked with a pill (Chris, 2027-01-02) | No language column: an English line has an "English" pill beside it, on a recording's page and in search results. Manx and mixed lines have none. Replaces the column in D154. |
| D174 | Colour bands (Chris, 2027-01-02) | Green from 90, amber 60–89, red below 60, for lines and words. The pill shows the colour only; the percentage shows on pointing at it or tapping it. Replaces D132 and the percentage in D154's badge. |
| D175 | AI labels (Chris, 2027-01-02) | Each row has one box on the right, with "AI transcription" and, under it, "AI translation" where the English is one. Its colour and percentage are the transcription's confidence; without one it is grey. Where a person transcribed the line, "AI translation" is a grey pill under "Human". Replaces the labels in D65 ("AI · checked" is now "AI transcription · checked"), D154 and D169. |
| D176 | Step 7 before Step 5 (Chris, 2027-01-01) | Machine translation is built before the correction tool. Its main use is finding Manx speech by searching in English; reading comes second. |
| D177 | Lines to translate (Chris, 2027-01-01) | All Manx and mixed lines without human English, short and low-confidence ones included. Not spoken English. |
| D178 | Dictionary notes in translations (Chris, 2027-01-02) | `translate.py` leaves out the notes the model learned from dictionaries: "(see Animals)", "(pl)", "eight (years)", "six (6)", and a word repeated in brackets. Brackets that add to the English, such as "(The Manx Language Society)", stay. The saved translations keep what the model wrote. |
| D179 | One number for a person (its look is changed by D180) (Chris, 2027-01-02; replaces D139 and the second half of D140) | `speakers.py` matches voices across recordings and gives each person one number, shown in one-speaker recordings too. Names, confirmed by Chris, stay private in `speakers/` in the data folder, because this repo is public. Children are all "Child", singing and jingles "Music", mixed or very short voices "Unknown speaker". Common Voice is left out, as its terms forbid identifying speakers; its AI transcripts use letters. A recording's title can still give a speaker away. Numbers given never change by themselves; the monthly job matches new episodes. |
| D180 | Speaker IDs (Chris, 2027-01-02) | Shown as "S027" in place of "Speaker 27", and every voice has one, those in mixed groups, very short ones and Common Voice (never matched) included. Children have one too, but another in each recording, so that nobody can follow a child. Only singing and jingles have none: "Music". |
| D181 | Music has no text (Chris, 2027-01-02) | In an AI transcript, each stretch of singing or jingle is one line with the speaker "Music" and no words, so it is neither searched nor translated. The check lets published segments inside such a line go. Lyrics in a human transcript stay, labelled "Music". |
| D182 | Recently added and All contributions (Chris, 2027-01-02) | The Speech page looks like the Text page: what was published last, a row for each collection with a link to its Browse page (which lists its newest recordings first), and a link to `/speech/contributions`, which lists where the recordings come from, by number. The date is when a recording first entered this repository's history; `corrections.py apply` writes the list to `newdocs.txt`, as for texts. Speakers are not listed there (D180). |
| D183 | Finding the music (Chris, 2027-01-02) | `music.py` is a step of its own: an audio tagger (AST, trained on AudioSet) scores every turn of the AI transcripts, and the export drops the text of those that are music (D181). Speech over music is kept, and so are short turns with confident words. The voices Chris marked as jingles and singing stay music too, since a jingle's spoken slogan sounds like speech to the tagger. |
| D184 | Step 5 deferred (Chris, 2027-01-02) | On ethical grounds. Its decisions, D185–D196, are settled but nothing is built. The spec (`work/upgrade_step5_spec.md` in the data folder) lists the ethics questions to answer first. Only Chris restarts it. Step 6 waits with it. |
| D185 | Correcting language and speaker (Chris, 2027-01-02) | Both can be corrected. A speaker is an ID already in the recording, or "someone else"; no name can be typed. A line changed to Manx gets machine English at the next monthly run. |
| D186 | Correcting music (Chris, 2027-01-02) | Both ways: "This isn't music" opens an empty box and a speaker choice, "This is music" clears the line. "Nothing said" stays separate. |
| D187 | Correcting English (Chris, 2027-01-02) | Machine English can be corrected, and is then labelled as checked by a person. Human English cannot. If only the Manx changes, the machine English is hidden until the monthly job redoes it. |
| D188 | Fillers in corrections (Chris, 2027-01-02) | Ums and false starts are left out, `[?]` marks a word nobody can make out, and punctuation is changed only where wrong. `SPELLING.md` is shortened to match when the tool is built. |
| D189 | Where the tool appears (Chris, 2027-01-02) | Only on recordings that can play on our page, about 90% of lines. |
| D190 | Where a sent correction goes (Chris, 2027-01-02) | To a private list that only reviewers see, not a public pull request. Replaces the pull requests in Step 5's first plan. |
| D191 | Who accepts corrections (Chris, 2027-01-02) | A fluent reviewer, named before launch. Never Chris, and never an automatic rule. Refines D57. |
| D192 | How accepted corrections go live (Chris, 2027-01-02) | Once a day a workflow in this repo fetches them, runs every check, commits and republishes; if a check fails, nothing changes and an issue is opened. Off until launch. No GitHub App. |
| D193 | What is public (Chris, 2027-01-02) | Accepted corrections, their date, and a nickname if given. Refused ones are deleted after 30 days. Internet addresses are not stored with corrections. |
| D194 | Wording beside Send (Chris, 2027-01-02) | The draft in the spec, CC BY 4.0, until Culture Vannin agrees (D55). The test version says that nothing sent will be published. |
| D195 | Random checks (Chris, 2027-01-02) | "Check random lines" on the Speech page: 10 AI lines at a time, with no colours or percentages. Skips are allowed and counted. |
| D196 | Cloudflare (Chris, 2027-01-02) | Chris owns a free account, with a free Cloudflare address, so gaelg.im does not change. Nothing is set up until the clickable page is approved. |

## Design

### Repositories
| Repo | Role |
|---|---|
| `Manx-forge/manx-speech-corpus` (new, public) | The speech data, the build pipeline, the link checker and the contribution issue forms. Absorbs `automatic_transcriptions` and `loayr`, whose history is imported as a subtree. |
| `Manx-forge/manx-corpus-search` (fork of `david-allison/…`) | Branch `speech`: the site changes. Handed to David as a PR to upstream. |
| `david-allison/manx-search-data` | Unchanged, except that the 23 existing audio works point to their speech-repo counterpart (D17). Proposed to David, not done unilaterally. |

The local working copy is `/exp/exp5/acp24csb/manx_speech_corpus/`. Large intermediates (decodes, alignments, wav caches) go
in `/store/store3/data/Manx_Resources/manx_speech_corpus/`, never in the git repo or `$HOME`.

### Data layout (speech repo). It mirrors `manx-search-data` so the existing loader can be extended rather than replaced.
```
OpenData/<source>/<collection>/<work>/
  manifest.json.txt   # ident, name, date/circa, source platform, url (nullable), alt_urls[], deep_link
                      #   template, origin: human|asr, asr_model, aligner + version, duration, licence,
                      #   link_status, last_checked, archive_url, resource_id (master TSV id)
  document.csv        # Speaker, Manx, [English], SubStart, SubEnd, Origin, Confidence
                      #   (no English column when there is none, D7)
  words.csv           # line, idx, word, start, end, status (aligned|interpolated|unaligned), confidence (AI words, D126)
registers/
  recordings.tsv      # master inventory = speech/recordings_metadata.tsv, reconciled and extended (D16)
  link_register.tsv   # broken, missing or redirected links, with reason and remediation status (D11)
```
- **Origin** is per line, so a work can mix human and ASR lines, with human taking priority (D17).
- **Confidence** applies to ASR words, and a line shows the mean of its words' (D119). It is the probability that the word is right,
  fitted on human transcripts (`reports/confidence.md`). The colours are D174's.
- Text normalisation for search reuses the site's `NormalizeManx`. ASR text is stored lowercased (D6).

### Site changes (`speech` branch)
1. Top nav: **Text** (the current site), **Speech** and **Contribute** (D26).
2. A Speech search page (D33). It uses its own index over `document.csv` and `words.csv`. Filters: origin (human/AI), source,
   date and confidence band. Every hit shows its source, the human/AI badge, the confidence pill (D30) and a deep link to
   the first matched word minus 1 s (D25). An embedded YouTube player is used where the source is YouTube. Elsewhere the
   hit shows "source link + timestamp mm:ss", or the source name only when there is no URL (D22).
3. ASR lines are kept out of word statistics, frequency lists and dictionary attestations (D4).
4. The Contribute page:
   - a "do we have this?" lookup by URL or title against `recordings.tsv`;
   - a link to https://gaelgai.im/#timestamp;
   - a button to a prefilled GitHub issue form on the speech repo (D32).
5. Work page: the transcript, with click-to-seek for YouTube and timestamps for everything else, plus the metadata panel.

### Ops
- **Link checker** (D29): a weekly GitHub Action that HEAD/GETs every URL. YouTube availability is checked through oEmbed.
  It writes `link_register.tsv`, opens an issue with the changes, and records a Wayback Machine snapshot URL where one
  exists (D12).
- **Data CI**: a GitHub Action validating schema, monotonic times, words inside line spans, and the manifest fields.
- **Demo** (D31): the site fork deployed from GitHub as a Docker web service on a free tier (Render free, Koyeb as fallback).
  Neither Chris nor David needs a card or a server. **Risk:** free tiers give about 512 MB of RAM, and the site holds its
  index in RAM. Phase 6 measures memory; if it doesn't fit, the demo loads the speech index plus a text subset, and this is
  stated on the demo.

## Phases
Each phase ends with a short report in `reports/` and a stop for Chris's sign-off. Under the working rules, GPU and long
CPU jobs are given to Chris as commands to run, not launched by Claude, unless Chris says otherwise.

**P0. Repos and scaffolding.** DONE 2026-10-01: both repos created, `speech` branch made, workspace and CLAUDE.md in place.
- Create `Manx-forge/manx-speech-corpus` and fork the site into Manx-forge. Both are outward-facing, so each gets a
  confirmation first.
- Add the local `CLAUDE.md`, the layout and the `/store` workspace.

**P1. Inventory (CPU).** DONE 2026-10-01: see `reports/P1_inventory.md`.
- Reconcile every audio file on disk against `recordings_metadata.tsv`. Add the missing sources: Common Voice, the Loayr
  versions, Skeealyn Vannin, HOYFM, chyndaa, TTS, `endangered_langs`, and the contents of `automatic_transcriptions` and
  `loayr`.
- Classify each URL as YouTube video, other platform, channel or root, or none. Build the first `link_register.tsv`.
- Map ground-truth English (`text/parallel/*/pairs.csv`, the 23 existing works).
- Find duplicates across platforms (D28).
- Report: hours by source × origin × link class.

**P2. Offset spot-check (D9, D10).** DONE 2026-10-01: all sources timestamp-identical, 11 bad YouTube links registered; see `reports/P2_offsets.md`.
- YouTube: for a stratified sample of about 20 recordings, fetch the online audio and cross-correlate it with the on-disk
  file. Pass if the offset is under 0.1 s and the duration difference is under 0.5 s.
- Manx Radio, LearnManx, Clilstore and saysomething: Chris follows a written manual procedure (open the link, seek to 3
  listed timestamps, confirm the listed words are heard). This also records whether each platform supports deep links.
- Any source that fails gets a per-work offset, or is flagged.

**P3. ASR and confidence (GPU).** DONE 2026-10-04: LMWT 9, bands signed off (D37/D38), Whisper + TDNN on 165,258 segments from 1,528 recordings, `asr/asr_segments.tsv` written. See `reports/P3_asr.md`.
- Pick the TDNN LMWT by best dev-lr WER (D20). Get or regenerate TDNN text per `all_utts` segment.
- Decode every non-human segment with Whisper `unfreeze_top12` (D18). A rough guess is 4–8 h on one 3090.
- Compute per-segment agreement.
- **Calibrate the colours:** on the human-transcribed test sets (lr1–4, bc), decode with both systems and relate agreement
  to true CER. Set green/amber/red so that, for example, green means true WER ≲ 15% and red means ≳ 40%. Chris signs off
  the thresholds.

**P3b. ASR post-correction (Chris, 2026-10-04).** DONE 2026-10-05: rescored text collected, signed off. See `reports/P3_asr.md`.

**P4. Alignment (CPU, long).** DONE 2026-10-05: 10,375 human + 1,528 ASR recordings aligned, signed off. See `reports/P4_align.md`.
- Run `timestamper` over every recording: human transcripts (D21), and Whisper text for ASR works (D19). For ASR, align
  per segment within its known span, which is more robust than whole-recording biased-LM search.
- QC: aligned/interpolated/unaligned rates per source. Hand-check about 10 random words per source against the audio.

**P5. Export.** DONE 2026-10-05, signed off: see `reports/P5_export.md`.
- Build `OpenData/` works and the registers. Merge human over ASR (D17). Absorb the two Manx-forge repos (D35).
- Data CI passes.

**P6. Site.** DONE 2026-10-05, signed off: see `reports/P6_site.md`.
- Implement the site changes on the `speech` branch, with tests in the repo's existing NUnit/vitest style.
- Measure memory and run locally.

**P7. Ops and demo.** Includes the weekly Abbyr Shen Reesht job (D36): a cron job on titan every Monday that runs fetch → ASR (GPU, a few minutes) → align → export → push.
- Add the link-checker and data-CI Actions, the issue form, and the free-tier deploy.
- Write `HANDOVER.md` for David: what changed, how to run it, the PR scope, and what is proposed for `manx-search-data`.

## Risks and checks
- **Whisper hallucination on silence or music** (podcast jingles). Mitigation: segment-level decoding, plus a
  repeated-n-gram and length-ratio filter. A flagged segment gets 0% confidence rather than being removed.
- **TDNN segment boundaries cutting words.** Timestamper re-aligns within padded spans.
- **Podcast dynamic ad insertion** shifting timestamps. P2 catches this.
- **YouTube `t=` takes whole seconds.** The floor and 1 s pre-roll make this safe.
- **Upstream drift.** The site is pushed often (last push 2026-09-28), so rebase the `speech` branch before handover.

## Open items
- None beyond the checklists in [UPGRADE.md](UPGRADE.md).
