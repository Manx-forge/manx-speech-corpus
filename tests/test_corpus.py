"""The corpus commands, run as a user runs them on a small made-up corpus: python -m unittest discover tests"""
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
DOC = ["Segment", "Speaker", "Manx", "SubStart", "SubEnd", "Origin", "Confidence", "CutStart", "CutEnd"]


def write_work(root, folder, origin, lines, **manifest):
    """lines: [(text, [word start or None], confidence)], each word 0.4 s long, cut 0.1 s wider than its words"""
    d = root / "OpenData" / folder
    d.mkdir(parents=True)
    rid = d.name
    (d / "manifest.json.txt").write_text(json.dumps({
        "ident": f"speech-{rid}", "name": f"Recording {rid}", "source": f"https://example.org/{rid}",
        "platform": folder.split("/")[0], "resource_id": rid, "origin": origin, "aligner": "timestamper",
        "deep_link": f"https://example.org/{rid}.mp3#t={{t}}", "alt_urls": [], "link_status": "ok",
        **({"confidence_model": "test"} if origin == "asr" else {}), **manifest}), encoding="utf-8")
    doc, words = [], []
    for i, (text, starts, conf) in enumerate(lines):
        a, b = min(s for s in starts if s is not None), max(s for s in starts if s is not None) + 0.4
        doc.append([f"{rid}-{i + 1:03d}", "", text, f"{a:.2f}", f"{b:.2f}", origin, conf, f"{a - 0.1:.2f}", f"{b + 0.1:.2f}"])
        words += [[i, k, w, "" if s is None else f"{s:.2f}", "" if s is None else f"{s + 0.4:.2f}",
                   "unaligned" if s is None else "aligned", conf] for k, (w, s) in enumerate(zip(text.split(), starts))]
    for name, head, rows in (("document.csv", DOC, doc), ("words.csv", ["line", "idx", "word", "start", "end", "status", "confidence"], words)):
        with open(d / name, "w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows([head] + rows)


def made_up_corpus(root):
    """An AI recording, a human one and the scripts, committed as the published version."""
    shutil.copytree(SCRIPTS, root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(SCRIPTS.parent / "demo", root / "demo")
    write_work(root, "youtube/demo/0001", "asr", [
        ("ta mee cummal ayns doolish", [1.0, 1.5, 2.0, 2.5, 3.0], 40),
        ("va moddey mooar echey", [6.0, 6.5, None, 7.5], 95),
        ("kiaull kiaull", [20.0, 20.5], 0)])
    write_work(root, "manx_radio/show/0002", "human", [("Yn moddey beg", [5.0, 5.5, 6.0], ""), ("Ta'n laa braew", [8.0, 8.5, 9.0], "")])
    git(root, "init", "-q")
    commit(root)


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=root, check=True, capture_output=True)


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-qm", "published")


def read(path, delimiter=","):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def rewrite(path, change):
    """change(rows) edits a table's rows in place"""
    rows = read(path)
    head = list(rows[0])
    change(rows)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def add_column(work, name, values, after="Manx"):
    """A new column in a recording's document.csv, one value a line"""
    rows = read(work / "document.csv")
    head = list(rows[0])
    head.insert(head.index(after) + 1, name)
    with open(work / "document.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, head, lineterminator="\n")
        w.writeheader()
        w.writerows({**r, name: v} for r, v in zip(rows, values))


class CorpusCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        made_up_corpus(self.root)
        self.asr = self.root / "OpenData/youtube/demo/0001"

    def run_script(self, script, *args):
        r = subprocess.run([sys.executable, "-B", f"scripts/{script}.py", *map(str, args)], cwd=self.root, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def assertRefused(self, result, *words):
        self.assertNotEqual(result[0], 0, result[1])
        self.assertNotIn("Traceback", result[1])
        for w in words:
            self.assertIn(w, result[1])


class SegmentIds(CorpusCase):
    def check(self):
        return self.run_script("export", "check")

    def test_the_published_corpus_passes(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_new_text_and_times_and_new_recordings_pass(self):
        rewrite(self.asr / "document.csv", lambda rows: rows[0].update(Manx="ta mee cummal ayns doolish nish", SubStart="0.95"))
        write_work(self.root, "youtube/demo/0003", "asr", [("moghrey mie", [1.0, 1.5], 90)])
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_a_lost_segment_fails(self):
        rewrite(self.asr / "document.csv", lambda rows: rows.pop(2))
        rewrite(self.asr / "words.csv", lambda rows: rows.__delitem__(slice(-2, None)))
        self.assertRefused(self.check(), "0001-003")

    def test_a_changed_cut_fails(self):
        rewrite(self.asr / "document.csv", lambda rows: rows[1].update(CutEnd="8.10"))
        self.assertRefused(self.check(), "0001-002")

    def test_reordered_segments_fail(self):
        rewrite(self.root / "OpenData/manx_radio/show/0002/document.csv",
                lambda rows: (rows[0].update(Segment="0002-002"), rows[1].update(Segment="0002-001")))
        self.assertRefused(self.check(), "0002")

    def test_a_repeated_id_fails(self):
        write_work(self.root, "youtube/demo/0003", "asr", [("moghrey mie", [1.0, 1.5], 90)])
        rewrite(self.root / "OpenData/youtube/demo/0003/document.csv", lambda rows: rows[0].update(Segment="0001-001"))
        self.assertRefused(self.check(), "0001-001")

    def test_a_lost_recording_fails_but_a_moved_one_passes(self):
        (self.root / "OpenData/youtube/other").mkdir()
        self.asr.rename(self.root / "OpenData/youtube/other/0001")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        shutil.rmtree(self.root / "OpenData/youtube/other")
        self.assertRefused(self.check(), "0001")


class WrongAudio(CorpusCase):
    """A recording listed as having another recording's AI text keeps its place without lines"""

    def setUp(self):
        super().setUp()
        (self.root / "registers").mkdir(exist_ok=True)
        (self.root / "registers/wrong_audio.tsv").write_text("id\tlast_segment\tfound\n0001\t3\t2026-12-29\n", encoding="utf-8")

    def empty(self, work):
        for name in ("document.csv", "words.csv"):
            f = work / name
            f.write_text(f.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")

    def test_the_wrong_text_fails_and_its_removal_passes(self):
        self.assertRefused(self.run_script("export", "check"), "0001", "text of another recording")
        self.empty(self.asr)
        code, out = self.run_script("export", "check")
        self.assertEqual(code, 0, out)

    def test_new_text_numbered_after_the_wrong_text_passes(self):
        rewrite(self.asr / "document.csv", lambda rows: [r.update(Segment=f"0001-{i:03d}") for i, r in enumerate(rows, 4)])
        code, out = self.run_script("export", "check")
        self.assertEqual(code, 0, out)

    def test_another_recording_without_lines_fails(self):
        self.empty(self.asr)
        self.empty(self.root / "OpenData/manx_radio/show/0002")
        self.assertRefused(self.run_script("export", "check"), "0002", "no lines")


class CorrectionCase(CorpusCase):
    SEEN = "ta mee cummal ayns doolish"

    def correct(self, *rows, rid="0001", head="segment\tkind\ttext\tseen\tnickname\tdate\trandom_check"):
        (self.root / "corrections").mkdir(exist_ok=True)
        (self.root / f"corrections/{rid}.tsv").write_text("".join(r + "\n" for r in (head, *rows)), encoding="utf-8")

    def row(self, segment="0001-001", kind="edit", text="Ta mee cummal, ayns Rumsaa", seen=SEEN, nickname="", date="2026-12-29", random="no"):
        return "\t".join([segment, kind, text, seen, nickname, date, random])


class Corrections(CorrectionCase):
    def apply(self, out="built"):
        code, message = self.run_script("corrections", "apply", self.root / out)
        self.assertEqual(code, 0, message)
        d = self.root / out / "youtube/demo/0001"
        return read(d / "document.csv"), read(d / "words.csv")

    def tree(self, name):
        return {f.relative_to(self.root / name): f.read_bytes() for f in (self.root / name).rglob("*") if f.is_file()}

    def test_an_edit_replaces_the_text_and_is_checked(self):
        self.correct(self.row())
        doc, words = self.apply()
        self.assertEqual((doc[0]["Manx"], doc[0]["Origin"], doc[0]["Status"], doc[0]["Confidence"]),
                         ("Ta mee cummal, ayns Rumsaa", "asr", "checked", ""))
        self.assertEqual((doc[1]["Status"], doc[1]["Confidence"]), ("unchecked", "95"))
        self.assertEqual((doc[0]["SubStart"], doc[0]["CutStart"]), ("1.00", "0.90"))
        first = [(w["word"], w["start"], w["status"]) for w in words if w["line"] == "0"]
        self.assertEqual(first, [("Ta", "1.00", "aligned"), ("mee", "1.50", "aligned"), ("cummal,", "2.00", "aligned"),
                                 ("ayns", "2.50", "aligned"), ("Rumsaa", "", "unaligned")])

    def test_a_checked_line_s_words_have_no_confidence(self):
        self.correct(self.row())
        _, words = self.apply()
        self.assertEqual({(w["line"], w["confidence"]) for w in words}, {("0", ""), ("1", "95"), ("2", "0")})

    def test_words_from_the_gap_have_no_time(self):
        self.correct(self.row(text="mish Juan " + self.SEEN))
        _, words = self.apply()
        self.assertEqual([w["start"] for w in words if w["line"] == "0"], ["", "", "1.00", "1.50", "2.00", "2.50", "3.00"])

    def test_a_confirmation_keeps_its_words_when_the_asr_text_changes(self):
        self.correct(self.row(kind="confirmation", text=self.SEEN))
        rewrite(self.asr / "document.csv", lambda rows: rows[0].update(Manx="ta mee goll dys doolish"))
        doc, _ = self.apply()
        self.assertEqual((doc[0]["Manx"], doc[0]["Status"]), (self.SEEN, "checked"))

    def test_an_empty_edit_hides_the_segment(self):
        self.correct(self.row(segment="0001-001", text="", seen=self.SEEN))
        doc, words = self.apply()
        self.assertEqual([r["Segment"] for r in doc], ["0001-002", "0001-003"])
        self.assertEqual([w["word"] for w in words if w["line"] == "0"], ["va", "moddey", "mooar", "echey"])

    def test_a_human_line_keeps_its_english(self):
        write_work(self.root, "youtube/demo/0004", "human", [("Moddey doo", [1.0, 1.5], "")])
        doc = self.root / "OpenData/youtube/demo/0004/document.csv"
        doc.write_text("Segment,Speaker,Manx,English,SubStart,SubEnd,Origin,Confidence,CutStart,CutEnd\n"
                       "0004-001,HB,Moddey doo,A black dog,1.00,1.90,human,,1.00,1.90\n", encoding="utf-8")
        self.correct(self.row(segment="0004-001", text="Moddey dhoo", seen="Moddey doo"), rid="0004")
        self.apply()
        line, = read(self.root / "built/youtube/demo/0004/document.csv")
        self.assertEqual((line["Manx"], line["English"], line["Speaker"], line["Origin"], line["Status"]),
                         ("Moddey dhoo", "A black dog", "HB", "human", "checked"))

    def test_the_generated_corpus_is_untouched_and_repeat_runs_agree(self):
        self.correct(self.row())
        before = self.tree("OpenData")
        self.apply()
        self.apply("again")
        self.assertEqual(self.tree("OpenData"), before)
        self.assertEqual(self.tree("built"), self.tree("again"))
        self.assertRefused(self.run_script("corrections", "apply", self.root / "built"), "built")

    def test_without_corrections_the_copy_is_the_corpus(self):
        self.apply()
        built = self.tree("built")
        built.pop(Path("newdocs.txt"))
        self.assertEqual(built, self.tree("OpenData"))

    def test_good_corrections_pass_the_check(self):
        self.correct(self.row(nickname="Juan", random="yes"), self.row(segment="0001-003", text="", seen="kiaull kiaull"))
        code, out = self.run_script("corrections", "check")
        self.assertEqual(code, 0, out)

    def test_bad_corrections_are_refused(self):
        good = self.row()
        for name, rows in {
            "unknown segment": [self.row(segment="0001-009")],
            "another recording's segment": [self.row(segment="0002-001")],
            "repeated segment": [good, good],
            "unknown kind": [self.row(kind="fix")],
            "invalid date": [self.row(date="29/12/2026")],
            "invalid random check": [self.row(random="maybe")],
            "altered confirmation": [self.row(kind="confirmation")],
            "empty confirmation": [self.row(kind="confirmation", text="", seen="")],
            "tab in the text": [self.row(text="ta\tmee")],
            "control character": [self.row(text="ta\x07mee")],
            "line separator": [self.row(text="ta\u2028mee")],
        }.items():
            with self.subTest(name):
                self.correct(*rows)
                self.assertRefused(self.run_script("corrections", "check"), "0001.tsv", f"row {len(rows)}")
                self.assertRefused(self.run_script("corrections", "apply", self.root / "refused"), "0001.tsv")
                self.assertFalse((self.root / "refused").exists())

    def test_an_unknown_recording_or_header_is_refused(self):
        self.correct(self.row(), rid="9999")
        self.assertRefused(self.run_script("corrections", "check"), "9999.tsv")
        (self.root / "corrections/9999.tsv").unlink()
        self.correct(self.row(), head="segment\ttext")
        self.assertRefused(self.run_script("corrections", "check"), "0001.tsv")


class SpokenEnglish(CorrectionCase):
    """Step 4's AI recordings: speakers, lines in English or both languages (D134, D136, D149), cut once more"""

    DOC = ("Segment,Speaker,Manx,Punctuated,ManxColumnLanguage,SubStart,SubEnd,Origin,Confidence,CutStart,CutEnd\n"
           "0001-s001,Speaker 1,moghrey mie,Moghrey mie.,,1.00,1.90,asr,80,1.00,1.90\n"
           "0001-s002,Speaker 2,Good morning!,Good morning!,en,2.00,2.90,asr,,2.00,2.90\n"
           "0001-s003,Speaker 1,ta shen nice,Ta shen nice.,mixed,3.00,4.40,asr,85,3.00,4.40\n")
    WORDS = ("line,idx,word,start,end,status,confidence\n0,0,moghrey,1.00,1.40,aligned,70\n0,1,mie,1.50,1.90,aligned,90\n"
             "1,0,Good,2.00,2.40,aligned,\n1,1,morning!,2.50,2.90,aligned,\n"
             "2,0,ta,3.00,3.40,aligned,90\n2,1,shen,3.50,3.90,aligned,80\n2,2,nice,,,unaligned,\n")

    def setUp(self):
        super().setUp()
        self.publish(self.DOC, self.WORDS)

    def publish(self, doc, words):
        (self.asr / "document.csv").write_text(doc, encoding="utf-8")
        (self.asr / "words.csv").write_text(words, encoding="utf-8")
        m = json.loads((self.asr / "manifest.json.txt").read_text(encoding="utf-8"))
        (self.asr / "manifest.json.txt").write_text(json.dumps({**m, "punctuation_model": "test"}), encoding="utf-8")

    def check(self):
        return self.run_script("export", "check")

    def test_lines_found_to_be_music_lose_their_text(self):
        commit(self.root)
        head, one, two, three = self.DOC.splitlines()
        words = self.WORDS.splitlines()
        music = "0001-s001,Music,,,,1.00,2.90,asr,,1.00,2.90"
        self.publish("\n".join([head, music, three]) + "\n", "\n".join([words[0], *(w.replace("2,", "1,", 1) for w in words[5:])]) + "\n")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.publish("\n".join([head, music.replace("Music", "S001"), three]) + "\n", "\n".join([words[0], *(w.replace("2,", "1,", 1) for w in words[5:])]) + "\n")
        self.assertRefused(self.check(), "0001")

    def test_ai_text_may_be_cut_anew_once_and_is_then_frozen(self):
        code, out = self.check()
        self.assertEqual(code, 0, out)
        commit(self.root)
        self.publish(self.DOC.replace("2.00,2.90\n", "2.00,2.95\n"), self.WORDS)
        self.assertRefused(self.check(), "0001-s002")

    def test_a_new_cut_that_keeps_an_old_segment_fails(self):
        self.publish(self.DOC.replace("0001-s001", "0001-001"), self.WORDS)
        self.assertRefused(self.check(), "0001-002", "lost or recut")

    def test_bad_languages_and_confidences_fail(self):
        for name, doc, words, message in (
                ("an unknown language", self.DOC.replace(",en,", ",fr,"), self.WORDS, "line 1"),
                ("the mean counts the words without one", self.DOC.replace("asr,85", "asr,57"), self.WORDS, "0001-s003"),
                ("English with a confidence", self.DOC.replace("2.90,asr,,", "2.90,asr,50,"),
                 self.WORDS.replace("2.40,aligned,", "2.40,aligned,50"), "line 1")):
            with self.subTest(name):
                self.publish(doc, words)
                self.assertRefused(self.check(), message)


class Punctuation(CorrectionCase):
    """punctuate.py with a stand-in model: a capital on every segment and a full stop after it, unless it is checked.
    0001 is a human transcript that was normalised: AI text has its punctuation from turns.py"""

    def setUp(self):
        super().setUp()
        rewrite(self.asr / "document.csv", lambda rows: [r.update(Origin="human", Confidence="") for r in rows])
        rewrite(self.asr / "words.csv", lambda rows: [r.update(confidence="") for r in rows])
        m = json.loads((self.asr / "manifest.json.txt").read_text(encoding="utf-8"))
        del m["confidence_model"]
        (self.asr / "manifest.json.txt").write_text(json.dumps({**m, "origin": "human", "transcript_form": "normalised"}), encoding="utf-8")
        self.model = self.root / "model"
        (self.model / "manx_punctuation").mkdir(parents=True)
        (self.model / "punctuator.json").write_text('{"version": "test"}', encoding="utf-8")
        (self.model / "manx_punctuation/__init__.py").write_text("""class Punctuator:
    load = classmethod(lambda cls, folder: cls())
    def punctuate(self, segments, times, checked):
        assert all(t is None or len(t) == len(s.split()) for s, t in zip(segments, times))
        return [s if i in checked else s.capitalize() + "." for i, s in enumerate(segments)]
""", encoding="utf-8")

    def punctuate(self):
        r = subprocess.run([sys.executable, "-B", "scripts/punctuate.py", self.model], cwd=self.root, capture_output=True, text=True,
                           env={**os.environ, "PUNCTUATION_CACHE": str(self.root / "cache")})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def built(self):
        code, out = self.run_script("corrections", "apply", self.root / "built")
        self.assertEqual(code, 0, out)
        return read(self.root / "built/youtube/demo/0001/document.csv"), read(self.root / "built/youtube/demo/0001/words.csv")

    def test_the_machine_text_stays_and_the_site_shows_the_punctuated_text(self):
        before, human = read(self.asr / "document.csv"), (self.root / "OpenData/manx_radio/show/0002/document.csv").read_bytes()
        self.punctuate()
        after = read(self.asr / "document.csv")
        self.assertEqual(after[0]["Punctuated"], "Ta mee cummal ayns doolish.")
        self.assertEqual([{k: v for k, v in r.items() if k != "Punctuated"} for r in after], before)
        self.assertEqual((self.root / "OpenData/manx_radio/show/0002/document.csv").read_bytes(), human)  # typed with punctuation
        code, out = self.run_script("export", "check")
        self.assertEqual(code, 0, out)
        doc, words = self.built()
        self.assertEqual(doc[0]["Manx"], "Ta mee cummal ayns doolish.")
        self.assertNotIn("Punctuated", doc[0])
        self.assertEqual([(w["word"], w["start"]) for w in words[4:6]], [("doolish.", "3.00"), ("Va", "6.00")])

    def test_a_correction_wins_and_an_empty_one_hides_the_segment(self):
        self.correct(self.row(), self.row(segment="0001-003", text="", seen="Kiaull kiaull."))
        self.punctuate()
        self.assertEqual(read(self.asr / "document.csv")[0]["Punctuated"], self.SEEN)
        doc, words = self.built()
        self.assertEqual([r["Manx"] for r in doc], ["Ta mee cummal, ayns Rumsaa", "Va moddey mooar echey."])
        self.assertEqual([w["start"] for w in words], ["1.00", "1.50", "2.00", "2.50", "", "6.00", "6.50", "", "7.50"])

    def test_a_second_run_does_only_what_changed(self):
        self.assertIn("1 of 1", self.punctuate())
        first = (self.asr / "document.csv").read_bytes()
        self.assertIn("0 of 1", self.punctuate())
        self.assertEqual((self.asr / "document.csv").read_bytes(), first)
        self.correct(self.row())
        self.assertIn("1 of 1", self.punctuate())

    def test_changed_words_or_a_recording_left_out_fail_the_check(self):
        self.punctuate()
        write_work(self.root, "youtube/demo/0003", "human", [("moghrey mie", [1.0, 1.5], "")], transcript_form="normalised")
        self.assertRefused(self.run_script("export", "check"), "0003", "punctuate.py")
        self.punctuate()
        rewrite(self.asr / "document.csv", lambda rows: rows[0].update(Punctuated="Ta mee ayns doolish."))
        self.assertRefused(self.run_script("export", "check"), "0001-001", "changed the words")


class Translation(CorrectionCase):
    """Machine English (D164-D171, D176-D178), with a made-up model that writes each line in capitals and keeps a list of what it was given."""

    def setUp(self):
        super().setUp()
        self.model = self.root / "model"
        self.model.mkdir()
        (self.model / "nllb_infer.py").write_text("""from pathlib import Path
from types import SimpleNamespace
ROOM = 10 ** 6  # the largest batch that fits in memory
class Translator:
    torch = SimpleNamespace(cuda=SimpleNamespace(empty_cache=lambda: None))
    device = "cpu"
    def translate(self, text, direction):
        if BATCH > ROOM:
            raise RuntimeError("CUDA out of memory")
        with open(Path(__file__).with_name("given.txt"), "a") as f:
            f.write(text + "\\n")
        return text.upper()
""", encoding="utf-8")
        d = self.root / "OpenData/learn_manx/talk/0004"  # AI lines in Manx, in English and in both, and a human recording with English
        write_work(self.root, "learn_manx/talk/0004", "asr", [("ta mee ayns shoh", [1.0, 1.5, 2.0, 2.5], 90), ("good morning", [4.0, 4.5], ""), ("ta fridge aym", [6.0, 6.5, 7.0], 50)])
        add_column(d, "ManxColumnLanguage", ["", "en", "mixed"])
        write_work(self.root, "learn_manx/talk/0005", "human", [("moghrey mie", [1.0, 1.5], "")])
        add_column(d.with_name("0005"), "English", ["good morning"])
        self.ai, self.human = d, d.with_name("0005")
        commit(self.root)

    def translate(self):
        os.environ["TRANSLATION_CACHE"] = str(self.root / "cache.jsonl")
        self.addCleanup(os.environ.pop, "TRANSLATION_CACHE", None)
        code, out = self.run_script("translate", self.model)
        self.assertEqual(code, 0, out)
        return out

    def given(self):
        return sorted((self.model / "given.txt").read_text().split("\n")[:-1])

    def test_manx_without_english_gets_machine_english_and_nothing_else_changes(self):
        before = {d: read(d / "document.csv") for d in (self.ai, self.human)}
        self.translate()
        after = read(self.ai / "document.csv")
        self.assertEqual([r.pop("MachineEnglish") for r in after], ["TA MEE AYNS SHOH", "", "TA FRIDGE AYM"])
        self.assertEqual(after, before[self.ai])
        self.assertEqual(read(self.human / "document.csv"), before[self.human])
        self.assertIn("translation_model", json.loads((self.ai / "manifest.json.txt").read_text()))
        self.assertNotIn("translation_model", json.loads((self.human / "manifest.json.txt").read_text()))

    def test_dictionary_notes_of_the_model_are_left_out(self):
        for gv, en, kept in (
                ("Lugh ayns yllin", "Mouse in a lamb (see Animals).", "Mouse in a lamb."),
                ("Row shiu aeg", "Were you (pl) young", "Were you young"),
                ("Tar,", "come (plural)", "come"),
                ("Shey", "six (6)", "six"),
                ("hoght.", "eight (years)", "eight"),
                ("jiu.", "today (today).", "today."),
                ("Shennal", "Old (old)", "Old"),
                # what adds to the English, or is in the Manx, or is all there is, stays
                ("ec Yn Cheshaght", "by Yn Cheshaght (The Manx Language Society)", None),
                ("ta jannoo craid.", "that makes a mock (of) me.", None),
                ("dy bleeaney", "of this year (2021)", None),
                ("Shey (6)", "six (6)", None),
                ("Lugh", "(see Animals)", None)):
            with self.subTest(en):
                out = subprocess.run([sys.executable, "-c", "import sys; sys.argv = ['t']; from translate import without_notes as w; import os; print(w(os.environ['GV'], os.environ['EN']))"],
                                     cwd=self.root / "scripts", env={**os.environ, "GV": gv, "EN": en}, capture_output=True, text=True)
                self.assertEqual(out.stdout.strip(), kept or en, out.stderr)

    def test_a_recording_that_is_now_only_music_has_no_translation_and_can_be_built(self):
        self.translate()
        rewrite(self.ai / "document.csv", lambda rows: (rows.__delitem__(slice(1, None)), rows[0].update(Speaker="Music", Manx="", Confidence="")))
        words = self.ai / "words.csv"
        words.write_text(words.read_text().split("\n")[0] + "\n", encoding="utf-8")
        add_column(self.ai, "Punctuated", [""])
        self.translate()
        self.assertNotIn("MachineEnglish", read(self.ai / "document.csv")[0])
        self.assertNotIn("translation_model", json.loads((self.ai / "manifest.json.txt").read_text()))
        code, out = self.run_script("corrections", "apply", "built")
        self.assertEqual(code, 0, out)

    def test_a_second_run_translates_only_what_changed(self):
        self.translate()
        first = self.given()
        rewrite(self.ai / "document.csv", lambda rows: rows[0].update(Manx="ta mee ayns shen"))
        self.translate()
        self.assertEqual(sorted(set(self.given()) - set(first)), ["ta mee ayns shen"])
        self.assertEqual(len(self.given()), len(first) + 1)
        self.assertEqual(read(self.ai / "document.csv")[0]["MachineEnglish"], "TA MEE AYNS SHEN")

    def test_a_stopped_run_carries_on(self):
        self.translate()
        first, cache = self.given(), self.root / "cache.jsonl"
        lines = cache.read_text().split("\n")[:-1]
        cache.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][:9])
        self.translate()
        self.assertEqual(len(self.given()), len(first) + 1)
        self.assertEqual(read(self.ai / "document.csv")[0]["MachineEnglish"], "TA MEE AYNS SHOH")

    def test_a_batch_too_big_for_the_gpu_is_halved(self):
        code = self.model / "nllb_infer.py"
        code.write_text(code.read_text().replace("10 ** 6", "20"))
        self.translate()
        self.assertEqual(read(self.ai / "document.csv")[0]["MachineEnglish"], "TA MEE AYNS SHOH")

    def test_a_corrected_line_of_spoken_english_is_not_translated(self):
        self.correct(self.row("0004-002", text="good evening", seen="good morning"), rid="0004")
        self.translate()
        self.assertNotIn("good evening", self.given())

    def test_the_check_passes_with_and_without_translations(self):
        self.assertEqual(self.run_script("export", "check")[0], 0)
        self.translate()
        code, out = self.run_script("export", "check")
        self.assertEqual(code, 0, out)

    def test_wrong_or_missing_machine_english_fails_the_check(self):
        self.translate()
        doc, manifest = self.ai / "document.csv", self.ai / "manifest.json.txt"
        for row, text, word in ((1, "GOOD MORNING", "0004-002"), (0, "", "0004-001")):
            with self.subTest(row=row, text=text):
                good = doc.read_bytes()
                rewrite(doc, lambda rows: rows[row].update(MachineEnglish=text))
                self.assertRefused(self.run_script("export", "check"), word)
                doc.write_bytes(good)
        manifest.write_text(manifest.read_text().replace("translation_model", "other"))
        self.assertRefused(self.run_script("export", "check"), "translation_model")

    def test_human_english_with_machine_english_fails_the_check(self):
        self.translate()
        add_column(self.ai, "English", ["I am here", "", ""])
        self.assertRefused(self.run_script("export", "check"), "0004-001")

    def test_a_recording_left_out_fails_the_check(self):
        self.translate()
        write_work(self.root, "learn_manx/talk/0006", "asr", [("moghrey mie", [1.0, 1.5], 90)])
        self.assertRefused(self.run_script("export", "check"), "translate.py")

    def machine(self, name):
        code, out = self.run_script("corrections", "apply", name)
        self.assertEqual(code, 0, out)
        return [r["MachineEnglish"] for r in read(self.root / name / "learn_manx/talk/0004/document.csv")]

    def test_a_corrected_line_never_shows_a_translation_of_its_old_words(self):
        self.translate()
        self.correct(self.row("0004-001", text="Ta mee ayns shen.", seen="ta mee ayns shoh"),
                     self.row("0004-003", kind="confirmation", text="ta fridge aym", seen="ta fridge aym"), rid="0004")
        self.assertEqual(self.machine("before"), ["", "", "TA FRIDGE AYM"])
        self.translate()
        self.assertEqual(self.machine("after"), ["TA MEE AYNS SHEN.", "", "TA FRIDGE AYM"])
        self.assertEqual(read(self.ai / "document.csv")[0]["MachineEnglish"], "TA MEE AYNS SHOH")


class Confidence(CorpusCase):
    """D119, D126, D131: every AI word has a confidence, and a line the mean of its words'"""

    def check(self):
        return self.run_script("export", "check")

    def test_a_line_shows_the_mean_of_its_words(self):
        def words(rows):
            for w, c in zip(rows, (10, 20, 30, 60, 80)):
                w["confidence"] = c
        rewrite(self.asr / "words.csv", words)
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_bad_confidence_fails(self):
        human = self.root / "OpenData/manx_radio/show/0002"
        for name, path, change, message in (
                ("an AI word without one", self.asr / "words.csv", lambda rows: rows[0].update(confidence=""), "0001"),
                ("out of range", self.asr / "words.csv", lambda rows: rows[5].update(confidence="101"), "0001"),
                ("not a whole number", self.asr / "words.csv", lambda rows: rows[5].update(confidence="94.5"), "0001"),
                ("a human word with one", human / "words.csv", lambda rows: rows[0].update(confidence="90"), "0002"),
                ("not the mean of the words", self.asr / "document.csv", lambda rows: rows[0].update(Confidence="45"), "0001-001")):
            with self.subTest(name):
                before = path.read_bytes()
                rewrite(path, change)
                self.assertRefused(self.check(), "confidence", message)
                path.write_bytes(before)

    def test_words_without_the_column_or_a_manifest_without_the_version_fail(self):
        words, manifest = self.asr / "words.csv", self.asr / "manifest.json.txt"
        before = words.read_text(encoding="utf-8")
        words.write_text("".join(l.rpartition(",")[0] + "\n" for l in before.splitlines()), encoding="utf-8")
        self.assertRefused(self.check(), "0001", "confidence")
        words.write_text(before, encoding="utf-8")
        m = json.loads(manifest.read_text(encoding="utf-8"))
        del m["confidence_model"]
        manifest.write_text(json.dumps(m), encoding="utf-8")
        self.assertRefused(self.check(), "0001", "confidence_model")


class SpeakerNumbers(unittest.TestCase):
    """One number for a person across recordings (D179)"""

    def test_new_voices_join_who_they_sound_like(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            tmp, axis = Path(tmp), np.eye(4)
            (tmp / "prints").mkdir()
            def recording(rid, *voices):
                np.savez(tmp / "prints" / f"{rid}.npz", E=np.array([v for v, _ in voices]), voice=np.arange(1, len(voices) + 1),
                         start=np.zeros(len(voices)), length=np.array([s for _, s in voices]))
            recording("old", (axis[0], 20.0), (axis[1], 20.0))
            recording("new", (axis[1] * 0.9 + axis[2] * 0.436, 20.0), (axis[0], 20.0), (axis[3], 20.0), (axis[2], 3.0))
            (tmp / "turns").mkdir()
            for rid, n in (("old", 2), ("new", 4), ("sps-1", 1)):
                (tmp / "turns" / f"{rid}.jsonl").write_text("".join(json.dumps({"speaker": k + 1, "kind": "turn"}) + "\n" for k in range(n)))
            (tmp / "people.tsv").write_text("person\tkind\tname\n4\t\tA Name\n9\tchild\t\n")
            (tmp / "voices.tsv").write_text("recording\tvoice\tperson\tid\nold\t1\t4\tS004\nold\t2\t9\tS010\n")
            subprocess.run([sys.executable, "-B", str(SCRIPTS / "speakers.py"), "assign"], env={**os.environ, "SPEAKERS_WORK": str(tmp), "TURNS_WORK": str(tmp)}, check=True, capture_output=True)
            self.assertEqual([tuple(v.values()) for v in read(tmp / "voices.tsv", "\t")],
                             [("old", "1", "4", "S004"), ("old", "2", "9", "S010"),
                              ("new", "1", "9", "S011"),  # a child: another ID in each recording
                              ("new", "2", "4", "S004"), ("new", "3", "12", "S012"), ("new", "4", "", "S013"),
                              ("sps-1", "1", "", "S014")])
            self.assertEqual([(p["person"], p["name"]) for p in read(tmp / "people.tsv", "\t")], [("4", "A Name"), ("9", ""), ("12", "")])


class Newest(CorpusCase):
    """newdocs.txt: the recordings published last, for the site's "Recently added" (D182)"""

    def newest(self, name, n=None):
        code, out = self.run_script("corrections", "apply", name)
        self.assertEqual(code, 0, out)
        lines = (self.root / name / "newdocs.txt").read_text().split("\n")[:-1]
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d OpenData/.+/document\.csv$")
        return [line.split("/")[-2] for line in lines]

    def test_the_last_published_come_first_and_a_move_or_an_edit_is_not_new(self):
        old = {**os.environ, "GIT_COMMITTER_DATE": "2026-01-01T12:00:00"}
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "--amend", "-qm", "first"], cwd=self.root, env=old, check=True)
        write_work(self.root, "youtube/demo/0005", "human", [("moghrey mie", [1.0, 1.5], "")], createdCircaStart="2026-12-06")
        write_work(self.root, "youtube/demo/0006", "human", [("fastyr mie", [1.0, 1.5], "")], createdCircaStart="2026-12-27")
        shutil.move(self.root / "OpenData/manx_radio/show/0002", self.root / "OpenData/manx_radio/0002")
        rewrite(self.asr / "document.csv", lambda rows: rows[0].update(Speaker="Speaker 1"))
        commit(self.root)
        self.assertEqual(self.newest("built"), ["0006", "0005", "0001", "0002"])

    def test_a_shallow_clone_has_no_list(self):
        write_work(self.root, "youtube/demo/0005", "human", [("moghrey mie", [1.0, 1.5], "")])
        commit(self.root)
        shallow = self.root / "shallow"
        git(self.root, "clone", "-q", "--depth", "1", self.root.as_uri(), shallow)
        subprocess.run([sys.executable, "-B", "scripts/corrections.py", "apply", "built"], cwd=shallow, check=True, capture_output=True)
        self.assertEqual((shallow / "built/newdocs.txt").read_text(), "")


class StaticSite(CorrectionCase):
    """speech.gaelg.im: demo.py's index, searched by the page's own code"""

    def ask(self, *paths, server=None):
        client, built, site = (self.root / d for d in ("client", "built", "site"))
        client.mkdir()
        (client / "index.html").write_text('<script type="module" src="x.js"></script>', encoding="utf-8")
        for script, *args in (("corrections", "apply", built), ("demo", site, client, "/", built, *([server] if server else []))):
            code, out = self.run_script(script, *args)
            self.assertEqual(code, 0, out)
        r = subprocess.run(["node", Path(__file__).with_name("speech_api.mjs"), site, *paths], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex((site / "speech/index.html").read_text(), r'<script src="/speech-api\.js\?v=[0-9a-f]{8}"></script>')
        return json.loads(r.stdout)

    def test_the_newest_recordings_and_the_sources_are_saved_from_the_server(self):
        class Server(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps([self.path]).encode())

            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.assertEqual(self.ask("Latest", "Contributions", server=f"http://127.0.0.1:{server.server_port}"),
                         [["/api/Speech/latest"], ["/api/Speech/contributions"]])

    def test_browse_links_open_the_saved_pages(self):
        self.assertEqual(self.ask("/Browse?corpus=speech", "/Browse?corpus=speech&collection=manx_radio%2Fabbyr_shen_reesht"),
                         ["https://speech.example/browse/", "https://speech.example/browse/manx_radio--abbyr_shen_reesht/"])

    def idents(self, result):
        return [r["ident"] for r in result["recordings"]]

    def test_uncorrected_lines_are_as_before(self):
        found, floor, human = self.ask("Search/moddey", "Search/moddey?minConfidence=96", "Search/moddey?origin=human")
        self.assertEqual(self.idents(found), ["speech-0002", "speech-0001"])  # human first
        self.assertEqual([r["hits"][0].get("confidence") for r in found["recordings"]], [None, 95])
        self.assertEqual(self.idents(floor), ["speech-0002"])
        self.assertEqual(self.idents(human), ["speech-0002"])

    def test_a_checked_line_is_found_by_its_new_words_only(self):
        self.correct(self.row(text="Ta mee cummal ayns Rumsaa"))
        new, old, work = self.ask("Search/rumsaa", "Search/doolish", "Work/speech-0001")
        hit = new["recordings"][0]["hits"][0]
        self.assertEqual((hit["manx"], hit["origin"], hit["status"], hit["time"]), ("Ta mee cummal ayns Rumsaa", "asr", "checked", 1))
        self.assertNotIn("confidence", hit)
        self.assertEqual(old["recordings"], [])
        self.assertEqual([x.get("status") for x in work["lines"]], ["checked", None, None])

    def test_a_checked_line_ranks_as_human_and_is_still_ai(self):
        write_work(self.root, "youtube/demo/0005", "asr", [("cummal cummal", [1.0, 1.5], 99)])
        self.correct(self.row(text="Ta mee cummal ayns Rumsaa"))
        found, floor, ai, human = self.ask("Search/cummal", "Search/cummal?minConfidence=100", "Search/cummal?origin=asr",
                                           "Search/cummal?origin=human")
        self.assertEqual(self.idents(found), ["speech-0001", "speech-0005"])
        self.assertEqual(self.idents(floor), ["speech-0001"])
        self.assertEqual(self.idents(ai), ["speech-0001", "speech-0005"])
        self.assertEqual(self.idents(human), [])

    def test_spoken_english_is_found_in_english_and_ranks_last(self):
        SpokenEnglish.publish(self, SpokenEnglish.DOC, SpokenEnglish.WORDS)
        write_work(self.root, "youtube/demo/0006", "asr", [("morning", [1.0], 10)])
        manx, english, floor, work = self.ask("Search/morning", "Search/good%20morning?english=true", "Search/morning?minConfidence=1", "Work/speech-0001")
        self.assertEqual(self.idents(manx), ["speech-0006", "speech-0001"])
        hit = english["recordings"][0]["hits"][0]
        self.assertEqual((hit["manx"], hit["language"], hit["manxHighlights"]), ("Good morning!", "en", [{"start": 0, "end": 13}]))
        self.assertEqual(self.idents(floor), ["speech-0006"])
        self.assertEqual([(x.get("language"), x.get("confidence"), x.get("status"), x.get("wordConfidences")) for x in work["lines"]],
                         [(None, 80, None, [70, 90]), ("en", None, None, None), ("mixed", 85, None, [90, 80, -1])])

    def test_machine_english_is_found_last_and_can_be_left_out(self):
        write_work(self.root, "youtube/demo/0006", "human", [("moghrey mie", [1.0, 1.5], "")])
        write_work(self.root, "youtube/demo/0008", "asr", [("moghrey mie ooilley", [1.0, 1.5, 2.0], 50), ("as moghrey", [4.0, 4.5], 99)])
        for rid, head, values in (("0006", "English", ["good morning"]), ("0008", "MachineEnglish", ["Good morning all", "And morning"])):
            add_column(self.root / "OpenData/youtube/demo" / rid, head, values)
        found, without, floor, work = self.ask("Search/morning?english=true", "Search/morning?english=true&machineEnglish=false",
                                               "Search/morning?english=true&minConfidence=60", "Work/speech-0008")
        self.assertEqual(self.idents(found), ["speech-0006", "speech-0008"])
        self.assertEqual((found["numberOfMatches"], found["numberOfLines"], found["numberOfRecordings"]), (3, 3, 2))
        hit = found["recordings"][1]["hits"][0]
        self.assertEqual((hit["machineEnglish"], hit["machineEnglishHighlights"], hit["time"]), ("Good morning all", [{"start": 5, "end": 12}], 0))
        self.assertNotIn("english", hit)
        self.assertEqual(self.idents(without), ["speech-0006"])
        self.assertEqual([h["manx"] for h in floor["recordings"][1]["hits"]], ["as moghrey"])
        self.assertEqual([x["machineEnglish"] for x in work["lines"]], ["Good morning all", "And morning"])

    def test_a_mixed_line_is_found_once_by_its_own_english_before_its_translation(self):
        write_work(self.root, "youtube/demo/0008", "asr", [("ta fridge aym", [1.0, 1.5, 2.0], 90)])
        d = self.root / "OpenData/youtube/demo/0008"
        add_column(d, "ManxColumnLanguage", ["mixed"])
        add_column(d, "MachineEnglish", ["I have a fridge"])
        spoken, translated = self.ask("Search/fridge?english=true", "Search/have?english=true")
        self.assertEqual((spoken["numberOfMatches"], spoken["recordings"][0]["hits"][0]["manxHighlights"]), (1, [{"start": 3, "end": 9}]))
        self.assertEqual(translated["recordings"][0]["hits"][0]["machineEnglishHighlights"], [{"start": 2, "end": 6}])

    def test_real_english_decides_a_recording_s_rank_and_is_shown_before_machine_english(self):
        d = self.root / "OpenData/youtube/demo"
        write_work(self.root, "youtube/demo/0008", "asr", [("ta shen ayn", [1.0, 1.5, 2.0], 99)] * 3 + [("ta fridge aym", [9.0, 9.5, 10.0], 61)])
        add_column(d / "0008", "ManxColumnLanguage", ["", "", "", "mixed"])
        add_column(d / "0008", "MachineEnglish", ["a fridge"] * 3 + ["I have it"])
        write_work(self.root, "youtube/demo/0009", "asr", [("as fridge", [1.0, 1.5], 62)])
        add_column(d / "0009", "ManxColumnLanguage", ["mixed"])
        found, without = self.ask("Search/fridge?english=true", "Search/fridge?english=true&machineEnglish=false")
        self.assertEqual(self.idents(found), ["speech-0009", "speech-0008"])
        self.assertEqual(self.idents(without), self.idents(found))
        self.assertEqual([h["lineNumber"] for h in found["recordings"][1]["hits"]], [5, 2, 3])
        self.assertEqual(found["recordings"][1]["count"], 4)

    def test_a_recording_names_its_translation_model(self):
        write_work(self.root, "youtube/demo/0008", "asr", [("moghrey mie", [1.0, 1.5], 50)], translation_model="gv-mt R7")
        self.assertEqual(self.ask("Work/speech-0008")[0]["translationModel"], "gv-mt R7")

    def test_a_recording_names_its_copy(self):
        f = self.root / "OpenData/youtube/demo/0001/manifest.json.txt"
        f.write_text(json.dumps({**json.loads(f.read_text()), "same_as": ["speech-0002"]}))
        copy, other = self.ask("Work/speech-0001", "Work/speech-0002")
        self.assertEqual(copy["sameAs"], [{"ident": "speech-0002", "name": "Recording 0002"}])
        self.assertEqual(other["sameAs"], [])

    def test_a_hidden_segment_is_gone(self):
        self.correct(self.row(segment="0001-003", text="", seen="kiaull kiaull"))
        found, work = self.ask("Search/kiaull", "Work/speech-0001")
        self.assertEqual(found["recordings"], [])
        self.assertEqual(len(work["lines"]), 2)


class Duplicates(CorrectionCase):
    """0003 is 0001 again, quieter and a little longer; 0004 says the same words in another recording; 0005 is an extract of 0001"""

    def setUp(self):
        super().setUp()
        import numpy as np
        import soundfile
        noise = np.random.default_rng(1).normal(0, 0.1, (2, 8 * 16000)).astype("float32")
        sounds = {"0001": noise[0], "0003": np.r_[noise[1][:8000], noise[0] * 0.5], "0004": noise[1], "0005": noise[0][:5 * 16000]}
        text = [("ta mee cummal ayns doolish", [1.0, 1.5, 2.0, 2.5, 3.0], 40)]
        for rid, x in sounds.items():
            if rid != "0001":
                write_work(self.root, f"youtube/demo/{rid}", "asr", text)
            soundfile.write(self.root / f"{rid}.wav", x, 16000)
            f = self.root / f"OpenData/youtube/demo/{rid}/manifest.json.txt"
            f.write_text(json.dumps({**json.loads(f.read_text()), "duration": len(x) / 16000}))
        (self.root / "registers").mkdir(exist_ok=True)
        (self.root / "registers/recordings.tsv").write_text("id\ttitle\turl\tdup_of\tcorpus_work\taudio\n" + "".join(
            f"{rid}\t\t\t\t\t{self.root / rid}.wav\n" for rid in sounds))
        code, self.out = self.run_script("duplicates")
        self.assertEqual(code, 0, self.out)
        commit(self.root)

    def same_as(self):
        works = (json.loads(f.read_text()) for f in (self.root / "OpenData").rglob("manifest.json.txt"))
        return {m["resource_id"]: m["same_as"] for m in works if "same_as" in m}

    def test_the_same_sound_is_linked_both_ways_and_the_same_words_are_not(self):
        self.assertEqual(self.same_as(), {"0001": ["speech-0003"], "0003": ["speech-0001"]}, self.out)
        self.assertEqual(read(self.root / "registers/duplicates.tsv", "\t"), [{"id": "0001", "same_as": "0003"}, {"id": "0003", "same_as": "0001"}])
        code, out = self.run_script("export", "check")
        self.assertEqual(code, 0, out)
        self.run_script("duplicates")
        self.assertEqual(subprocess.run(["git", "status", "--short"], cwd=self.root, capture_output=True, text=True).stdout, "")

    def test_a_link_that_is_not_returned_fails_the_check(self):
        f = self.root / "OpenData/youtube/demo/0003/manifest.json.txt"
        f.write_text(json.dumps({k: v for k, v in json.loads(f.read_text()).items() if k != "same_as"}))
        self.assertRefused(self.run_script("export", "check"), "speech-0001", "duplicates.py")

    def test_removing_a_recording_removes_its_copy(self):
        code, out = self.run_script("remove", "0003")
        self.assertEqual(code, 0, out)
        self.assertEqual({f.parent.name for f in (self.root / "OpenData").rglob("manifest.json.txt")}, {"0002", "0004", "0005"})
        self.assertEqual(read(self.root / "registers/duplicates.tsv", "\t"), [])
        code, out = self.run_script("export", "check")
        self.assertEqual(code, 0, out)


class Removal(CorrectionCase):
    """0001 (a YouTube video, corrected, in Loayr) has a copy, 0007; 09001 is a podcast episode; 0002 stays"""

    def setUp(self):
        super().setUp()
        write_work(self.root, "youtube/demo/0007", "asr", [("ta mee cummal ayns doolish", [1.0, 1.5, 2.0, 2.5, 3.0], 50)])
        write_work(self.root, "manx_radio/show/09001", "asr", [("abbyr shen reesht", [1.0, 1.5, 2.0], 90)])
        self.correct(self.row())
        self.correct(self.row(segment="0002-001", text="Yn moddey beg", seen="Yn moddey beg", kind="confirmation"), rid="0002")
        old = "automatic_transcriptions/podcasts/abbyr_shen_reesht"
        for f, text in {
            "registers/recordings.tsv": "id\ttitle\turl\tdup_of\tcorpus_work\n0001\tSecret One\thttps://y/1\t\tText-Work\n"
                "0002\tKept\thttps://y/2\t\t\n0007\tSecret Copy\thttps://y/1\t0001\t\n0008\tSame page\thttps://y/1\t\t\n"
                "09001\tSecret Episode\thttps://r/9001\t\t\n",
            "registers/titles.tsv": "id\ttitle\n0001\tSecret One\n0002\tKept\n",
            "registers/corrected_translations.tsv": "id\tmanx\tenglish\n0001\tSECRET\tSECRET\n0002\tKEPT\tKEPT\n",
            "registers/link_register.tsv": "id\tsource\turl\tissue\tstatus\tarchive_url\n0007\tyoutube\thttps://y/1\tbroken\topen\t\n",
            "registers/abbyr_shen_reesht.tsv": "id\tdate\ttitle\tsummary\tpage_url\tmedia_url\tguid\tduration_s\taudio\n"
                "09001\t2026-01-04\tSecret Episode\tSecret words\thttps://r/9001\thttps://r/9001.mp3\tguid-1\t60\t/a/guid-1.mp3\n",
            "loayr/recordings_metadata.csv": '\ufeff"recording_id","description","url/source"\n"0001","Secret One","https://y/1"\n"0002","Kept","https://y/2"\n',
            "loayr/v2/transcriptions.tsv": "\ufeffrecording_id\tutt_id\tmanx\n0001\t001\tSECRET\n0001\t002\tSECRET\n0002\t001\tKEPT\n",
            "loayr/full_eng_translations.tsv": "\ufeffAudioID\tManx\tEnglish\n0001\tSECRET\tSECRET\n0002\tKEPT\tKEPT\n",
            f"{old}/metadata.tsv": "Episode\tDate\tName\tURL\n000\t04/01/2026\tsecret\thttps://r/9001\n001\t11/01/2026\tkept\thttps://r/9002\n",
            f"{old}/transcriptions/000.txt": "SECRET", f"{old}/srt/000.srt": "SECRET",
            f"{old}/transcriptions/001.txt": "KEPT", f"{old}/srt/001.srt": "KEPT",
        }.items():
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            (self.root / f).write_bytes(text.encode("utf-8"))
        commit(self.root)

    def files(self):
        return {f.relative_to(self.root).as_posix(): f.read_text(encoding="utf-8") for f in self.root.rglob("*")
                if f.is_file() and ".git" not in f.relative_to(self.root).parts and "scripts" not in f.relative_to(self.root).parts}

    def remove(self, rid):
        code, out = self.run_script("remove", rid)
        self.assertEqual(code, 0, out)
        return out

    def test_a_recording_and_its_copy_leave_no_trace(self):
        for rid in ("0001", "0007"):  # whichever of the two is named
            with self.subTest(rid):
                self.setUp()
                before = self.files()
                out = self.remove(rid)
                after = self.files()
                gone = {f for f in before if f not in after}
                self.assertEqual({f.split("/")[-2] if "OpenData" in f else f for f in gone}, {"0001", "0007", "corrections/0001.tsv"})
                for f in ("registers/recordings.tsv", "registers/titles.tsv", "registers/corrected_translations.tsv", "loayr/recordings_metadata.csv",
                          "loayr/v2/transcriptions.tsv", "loayr/full_eng_translations.tsv"):
                    self.assertIn("0002", after[f])
                    self.assertNotIn("0001", after[f])
                self.assertNotIn("0007", after["registers/link_register.tsv"])
                rows = read(self.root / "registers/removed.tsv", "\t")
                self.assertEqual([r["id"] for r in rows], ["0001", "0007"])
                self.assertEqual(set(rows[0]), {"id", "date"})
                self.assertIn("Text-Work", out)  # the checklist: the text corpus holds it too
                self.assertIn("0008", out)  # and another recording has the same address
                code, message = self.run_script("export", "check")
                self.assertEqual(code, 0, message)

    def test_other_recordings_are_untouched(self):
        before = self.files()
        self.remove("09001")
        after = self.files()
        changed = {f for f in before if before[f] != after.get(f)}
        self.assertEqual({f for f in changed if "09001" not in f}, {
            "registers/recordings.tsv", "registers/abbyr_shen_reesht.tsv",
            *(f"automatic_transcriptions/podcasts/abbyr_shen_reesht/{x}" for x in ("metadata.tsv", "transcriptions/000.txt", "srt/000.srt"))})
        for f in changed & set(after):
            self.assertNotRegex(after[f], "Secret Episode|Secret words|r/9001")

    def test_a_removed_episode_is_not_downloaded_again(self):
        self.remove("09001")
        row, = read(self.root / "registers/abbyr_shen_reesht.tsv", "\t")
        self.assertEqual({k: v for k, v in row.items() if v}, {"id": "09001", "date": "2026-01-04", "guid": "guid-1"})
        fetch = """if 1:
            import datetime, sys; sys.path.insert(0, "scripts")
            from pathlib import Path
            import fetch_podcast as f
            f.AUDIO, f.get = Path("audio"), lambda url: b"mp3"
            ep = lambda n, day: dict(guid=f"guid-{n}", date=datetime.date(2026, 1, day), title=f"Episode {n}", summary="", media_url="https://r/x.mp3", duration_s=60)
            f.feed_episodes, f.page_url = lambda: [ep(1, 4), ep(2, 11)], lambda ep: "https://r/new"
            f.main()"""
        subprocess.run([sys.executable, "-B", "-c", fetch], cwd=self.root, check=True, capture_output=True)
        self.assertEqual([(r["id"], r["guid"], r["title"]) for r in read(self.root / "registers/abbyr_shen_reesht.tsv", "\t")],
                         [("09001", "guid-1", ""), ("09002", "guid-2", "Episode 2")])

    def test_a_removed_recording_that_comes_back_fails_the_check(self):
        self.remove("0001")
        commit(self.root)
        for bring_back in (lambda: write_work(self.root, "youtube/demo/0001", "asr", [("ta mee", [1.0, 1.5], 50)]),
                           lambda: self.correct(self.row()),
                           lambda: (self.root / "registers/titles.tsv").write_text("id\ttitle\n0001\tSecret One\n")):
            with self.subTest():
                bring_back()
                self.assertRefused(self.run_script("export", "check"), "0001", "removed")
                self.remove("0001")
        self.assertEqual(len(read(self.root / "registers/removed.tsv", "\t")), 2)

    def test_an_unknown_recording_is_refused(self):
        before = self.files()
        self.assertRefused(self.run_script("remove", "9999"), "9999")
        self.assertEqual(self.files(), before)


if __name__ == "__main__":
    unittest.main()
