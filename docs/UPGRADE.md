# Upgrade plan: a corpus people can correct

Agreed with Chris on 2026-12-29. The decisions are D41–D58 in [PLAN.md](PLAN.md). The terms are in [GLOSSARY.md](../GLOSSARY.md).

**Goal:** turn the machine transcripts into a source of truth: punctuated, with honest confidence, correctable by fluent
speakers, and translated.

This is many sessions of work. Steps run in order, and the next one starts only when Chris accepts the current one. Each
step gets its own grilling, spec and tickets, so details such as file formats are settled there and not here.

## Rules for every step
- Never overwrite the machine text, and never accept a correction automatically.
- Existing links and search keep working. The live site changes only when Chris accepts a step.
- No secrets or personal contact details in Git.
- Interface text goes in one strings file, English and Manx. Leave the Manx blank for Chris.
- Any new model output is labelled as machine-made.

## Step 1: IDs, status, corrections store, removal switch
Details are in D59–D76.
- Every segment gets a permanent ID, in `document.csv`. ASR segments keep the IDs they have (`0101829-001`), and human lines
  are numbered in order. The order and original cut are frozen: no splitting or merging. The export fails if a published ID
  would disappear or its cut change.
- Origin and status become separate fields.
- Corrections live in one file per recording, keyed by segment ID, recording whether each was an edit or a confirmation.
  `OpenData/` stays generated, and never contains a correction.
- One "apply corrections" stage puts them on top of the export when the site is built, in GitHub Actions or on Titan. It uses
  only the repo.
- A later ASR model updates `OpenData/`, but what readers see changes for unchecked segments only.
- An edit may include words from the gaps beside its segment. An empty edit hides a segment where nothing is said.
- Checked AI lines show "AI · checked", and rank with human lines.
- One command removes a recording from this repo, and every rebuild skips it.

**Done when:** IDs are unique and the same after two rebuilds; a correction survives a full export; the site works as
before, apart from the badge and ranking of checked lines; removal works everywhere in this repo;
[PR #3](https://github.com/Manx-forge/manx-speech-corpus/pull/3) is converted to corrections and shown on the local site
(pushed and merged once its author and Culture Vannin have agreed to the licence).

## Gold set (between Steps 1 and 2)
- About 400 random segments, roughly 35 minutes, transcribed by Chris or another fluent speaker, with punctuation.
- Spread over sources, agreement levels, and audio Whisper did and did not train on.
- Transcribed on a prototype of the Step 4 page, starting from a **blank** box. Showing the machine text would hide errors.
- The spelling and dialect rules are written first, because they define a wrong word.

**Why it is needed:** about 70% of the ASR segments (75% for Manx Radio) were in Whisper's training data with machine-made
labels, so agreement there may flatter it. The Loayr-v2 test set is clean but has no Manx Radio, which is 64% of the ASR hours.

## Step 2: Punctuation
Details are in D77–D95. The tool is designed and built alongside Step 1 (Chris, 2026-12-29). Nothing is applied to the corpus until
Step 1 is accepted and the tool passes D89.
- A reusable tool in its own public repo under Manx-forge: unpunctuated Manx in, punctuated and capitalised Manx out. Pause
  timings are optional input. It runs from the command line and as a library.
- Trained mainly on Manx that is already punctuated: 16,570 human lines here, and the text corpus (about 1.0M words, much of it before 1900). Check
  the terms of those texts before publishing a model.
- Compare a pause-based baseline, a small trained model, and Claude (as a comparison only, never over the whole corpus).
- 13 punctuated YouTube recordings are also in the text corpus almost word for word, and 8 more overlap by over 30%. Remove
  held-out passages from the training texts (D90).
- Apostrophes and hyphens inside words are spelling: leave them alone, and keep *ç*.
- Apply it to ASR segments and the 11,696 normalised human lines. Leave the other human lines as written.

**Done when:** a test shows no word changed in any file; results per punctuation mark are reported on 100 gold segments,
which are never used for training or tuning; the corpus is punctuated.

## Step 3: Confidence
- Mark each ASR word in the gold set right or wrong, with the same normalisation on both sides.
- Fit piecewise linear and isotonic mappings on agreement, then on agreement with the ASR word scores. Keep the simplest
  that does best on held-out **recordings** (there are no speaker labels, D14).
- Compare audio Whisper trained on with audio it did not.
- Report deleted words separately, since they have no score.

**Done when:** a reliability chart, expected calibration error and normalised cross entropy are reported on held-out
recordings against raw agreement; every ASR word has a confidence, with the method's version recorded; the colour bands
(D37) are reset and signed off; refitting is one command.

## Step 4: Correction tool (Manx only)
**The contributor sees** an "Improve this transcript" button on each recording. For each segment: play, slow down, repeat,
an edit box, **Save** and **This is correct**, with buttons for *ç* and *Ç*. Low-confidence words are highlighted, and
filters show low-confidence or unchecked segments. Edits stay in the browser until **Send**, with a count of those waiting.
The nickname is optional, and there is no account or email. The licence shows beside **Send**, and the spelling rules are one tap away. It
works well on a phone.

**Behind it,** a small Cloudflare Worker turns each **Send** into one branch and one pull request.
- Out-of-date items are refused one by one, and the contributor sees the newer text.
- IDs, length, item count and characters are validated. Submitted text is treated as untrusted wherever it is shown.
- The pull request shows old and new text side by side, with a link to the audio.
- It uses a GitHub App limited to this repo, with contents and pull request permissions only, its key held as a Worker secret.
- Bot check, rate limit, size limit, and browser requests from the corpus site only. Message contents are not logged.
- The service address is one config value.
- After an edit, word timings and confidence are marked stale until the monthly run realigns them.
- **Random check** mode provides the only corrections used to re-test confidence.

**Done when:** an edit made on a phone becomes a correct pull request, and merging it updates the site; stale, oversized,
malformed and script-containing submissions are refused in tests; with the service down, the corpus works and unsent edits
are kept.

## Step 5: Volunteer test, then launch
- One fluent volunteer uses a test link on their own device. The author of PR #3 is the first person to ask.
- Fix what stops or confuses them, then open the tool to everyone.
- After the first batch of random checks, re-test confidence and refit if needed.

**Needed first:** the ethics answer (before the volunteer test), the licence, and a second reviewer (before launch). Until
there is a second reviewer, a monthly issue lists the corrections waiting.

## Step 6: Translation
- Translate segments that have no human English with our own `gv-mt` model (R7), labelled as machine-made. Never replace
  human English.
- Record which version of the Manx each was made from. When the Manx changes, mark it stale and redo it.
- Flag translations of low-confidence text. Make translations searchable, and correctable in the tool.

**Done when:** no translation is shown for text it was not made from.

## Out of scope
Contributing recordings or whole transcripts, learner pages, user accounts, and moving the site off GitHub Pages.

## How the work runs
| Stage | Skill | Who |
|---|---|---|
| Settle the step's decisions | `/mattpocock-skills:grill-with-docs` | Chris and Claude |
| Spec, then tickets (same session) | `/mattpocock-skills:to-spec`, `/mattpocock-skills:to-tickets` | Claude; Chris approves |
| Build one ticket | `implement`, which runs `tdd` and `code-review` | A fresh agent per ticket |
| Step pull request | `pr` | Claude |
| Accept, then look back | `/mattpocock-skills:retro` | Chris and Claude |

- Use the installed plugin and commit no copies of the skills. Don't use `implement-spec`. Small fixes are one ticket, with no spec.
- `prototype` for the Step 1 state model and the correction page, `codebase-design` for the punctuation library's
  interface, `wizard` for the Cloudflare and GitHub App setup.
- **Linear and Symphony:** one project, one agent at a time, "blocked by" links for order. New tickets go in **Backlog**,
  because Symphony starts anything in Todo at once. Chris moves tickets to Todo when he wants them done. There is no release script.
- **Workspaces** are full clones (not `--depth 1`, which `code-review` cannot compare against) of this repo and the site fork,
  plus the punctuation repo during Step 2.
- **Branches:** `claude/step-N-name` here and in the site fork, with a branch per ticket. An agent may merge a ticket into the step
  branch once tests and review pass. Only Chris merges to `main` here or to `speech` in the fork.
- **GPU:** agents may submit jobs named in an approved ticket, through `gpusched` only, after a CPU smoke test and a disk
  estimate, then stop until the callback wakes them.
- **Stop and ask** on the ticket (move it to Backlog) when a decision is needed or after three failures of the same kind.

## Before the first unattended ticket
- [ ] Linear project created, and `/mattpocock-skills:setup-matt-pocock-skills` run
- [ ] A separate GitHub account for agents, without admin rights, used by this project's Symphony instance only
- [ ] `main` protected here and `speech` in the fork; Chris's login can bypass, so the monthly job still pushes
- [ ] The link checker opens a pull request instead of pushing to `main`
- [ ] Hooks that block pushing to `main` or `speech`, setting `CUDA_VISIBLE_DEVICES`, editing the GPU scheduler config, and
      deleting outside the workspace (`git-guardrails-claude-code` is a start, but blocks every push)
- [ ] `WORKFLOW.md` written from the Titan template. The template ends each ticket with a pull request to review; this plan
      merges tickets into the step branch
- [ ] Checked that a Symphony session can see the skills plugin
- [ ] One normal ticket and one short GPU ticket watched from start to finish

## For Chris
- [ ] Reply to PR #3
- [ ] Ask the university about ethics (`/mattpocock-skills:to-questionnaire`)
- [ ] Ask Culture Vannin about CC BY 4.0 for transcripts and corrections
- [ ] Write the spelling and dialect rules (before the gold set)
- [ ] Transcribe the gold set, or find someone to (anyone else waits for the ethics answer)
- [ ] Name a second reviewer (before launch)
