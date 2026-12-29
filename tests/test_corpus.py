"""The corpus commands, run as a user runs them on a small made-up corpus: python -m unittest discover tests"""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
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
        "deep_link": f"https://example.org/{rid}.mp3#t={{t}}", "alt_urls": [], "link_status": "ok", **manifest}), encoding="utf-8")
    doc, words = [], []
    for i, (text, starts, conf) in enumerate(lines):
        a, b = min(s for s in starts if s is not None), max(s for s in starts if s is not None) + 0.4
        doc.append([f"{rid}-{i + 1:03d}", "", text, f"{a:.2f}", f"{b:.2f}", origin, conf, f"{a - 0.1:.2f}", f"{b + 0.1:.2f}"])
        words += [[i, k, w, "" if s is None else f"{s:.2f}", "" if s is None else f"{s + 0.4:.2f}",
                   "unaligned" if s is None else "aligned"] for k, (w, s) in enumerate(zip(text.split(), starts))]
    for name, head, rows in (("document.csv", DOC, doc), ("words.csv", ["line", "idx", "word", "start", "end", "status"], words)):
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
        self.assertEqual(self.tree("built"), self.tree("OpenData"))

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


class StaticSite(CorrectionCase):
    """speech.gaelg.im: demo.py's index, searched by the page's own code"""

    def ask(self, *paths):
        client, built, site = (self.root / d for d in ("client", "built", "site"))
        client.mkdir()
        (client / "index.html").write_text('<script type="module" src="x.js"></script>', encoding="utf-8")
        for script, *args in (("corrections", "apply", built), ("demo", site, client, "/", built)):
            code, out = self.run_script(script, *args)
            self.assertEqual(code, 0, out)
        r = subprocess.run(["node", Path(__file__).with_name("speech_api.mjs"), site, *paths], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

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

    def test_a_hidden_segment_is_gone(self):
        self.correct(self.row(segment="0001-003", text="", seen="kiaull kiaull"))
        found, work = self.ask("Search/kiaull", "Work/speech-0001")
        self.assertEqual(found["recordings"], [])
        self.assertEqual(len(work["lines"]), 2)


if __name__ == "__main__":
    unittest.main()
