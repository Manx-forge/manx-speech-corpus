# Manx Speech Corpus

Searchable transcripts of recorded Manx, which people can check against the original audio and correct.

## Language

### Transcripts

**Recording**:
One piece of audio at one source, with one ID. Each recording has one transcript.
_Avoid_: Work, file, episode

**Segment**:
A stretch of one recording with a permanent ID, place in the order, and **original cut** (the start and end it was first given). None of these change, except once, in Step 4 of the upgrade. It is the smallest thing a person can check. The times shown to readers follow its words, so they can differ from the original cut.
_Avoid_: Line, utterance, clip

**Speaker turn**:
A stretch of a recording in which one person speaks. From Step 4 of the upgrade it is cut into segments, each with one speaker.
_Avoid_: Paragraph, speaker segment

**Speaker**:
One person, with the same ID in every recording, as "S027". Who they are is kept private. Children, voices too short to match and Common Voice have another ID in each recording. Singing and jingles are "Music".

**Language**:
What is spoken in a segment: Manx, English or mixed. Spoken English is part of the transcript, not a translation.

**Kind of Manx**:
Whose Manx a recording holds: `native speaker`, `revived` or `not known`. It never says who the speaker is.
_Avoid_: Dialect, traditional Manx

**Machine text**:
The words the speech recogniser produced for a segment. It is kept even when a person has corrected the segment.
_Avoid_: Raw text, pseudo-label, hypothesis

**Punctuated text**:
A segment's words with punctuation and capitals added by a machine. The words are the same as in the text it was made from, which is kept.
_Avoid_: Restored text, clean text

**Origin**:
Who first wrote a segment's words: `human` or `asr`. It never changes, whatever happens to the segment later.
_Avoid_: Source (that is where the audio comes from), type

### Checking

**Status**:
Whether a segment has been checked: `unchecked` or `checked`. It is separate from origin, so a human segment can be unchecked.
_Avoid_: Approved, corrected, verified, trusted

**Checked**:
A person compared the segment with its audio, and a reviewer accepted the result.
_Avoid_: Approved, corrected

**Correction**:
A contributor's submission for one segment: either an **edit** (new words) or a **confirmation** (the words are already right). An edit may add words spoken in the gap between the segment and its neighbours, and an empty edit means nothing is said there. It has no effect until a reviewer accepts it.
_Avoid_: Contribution (that is offering a new recording), fix

**Correct**:
Matching what was actually said, in standard Manx spelling. Dialect words, the speaker's own grammar and any English are kept. Fillers and false starts are left out.

**Contributor**:
Anyone who submits a correction. They need no account.
_Avoid_: User, volunteer

**Reviewer**:
Someone trusted to accept or refuse corrections.
_Avoid_: Approver, moderator

**Removal**:
Taking a recording off the site, out of search and out of every export. The repository's history still holds the old text.
_Avoid_: Deletion

### Confidence

**Agreement**:
How closely the two speech recognisers match on a segment. It is evidence about correctness, not a probability.
_Avoid_: Confidence

**Confidence**:
The probability that a word is correct, calibrated against human transcripts. A segment's confidence is the mean of its words': the share of them expected to be correct. It says nothing about missing words.
_Avoid_: Score, certainty

**Random check**:
Checking randomly chosen segments in full, with nothing highlighted, so the results are a fair measure of confidence.

### Test data

**Held-out recordings**:
Punctuated human recordings kept out of training, used to choose between punctuation models.
_Avoid_: Test set, dev data
