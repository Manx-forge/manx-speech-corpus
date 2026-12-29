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


if __name__ == "__main__":
    unittest.main()
