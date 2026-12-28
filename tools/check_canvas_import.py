"""Import our Canvas packages with Canvas's own importer code and compare what it makes of them.

Usage: python tools/check_canvas_import.py CANVAS_CHECKOUT QTIMIGRATIONTOOL_CHECKOUT
(needs lxml, and ruby 3.1 or newer with the gems activesupport, nokogiri and sanitize)

The sample bank and 1000 random questions go into a package. instructure/QTIMigrationTool and Canvas's quiz importer
read it (see canvas_import.rb), and the result is compared as a student and the grade see it. Exits 1 on any difference.
This covers the questions, not the settings of the quiz, and not what Canvas does with a question later.
"""
import io
import json
import random
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from quizbridge.canvas_qti import TYPES  # noqa: E402
from quizbridge.files import dump  # noqa: E402
from quizbridge.gift import answer_notes  # noqa: E402
from quizbridge.markup import _words, plain  # noqa: E402
from test_round_trip_random import question, with_the_rest  # noqa: E402

# ids that say something to Canvas, if we let it see them
IDS = ["q7-", "7.2.", "correct", "wrong_answer_", "general_"]


def bank():
    rnd = random.Random(2026)
    questions = json.loads((ROOT / "examples" / "sample-bank.json").read_text("utf-8"))["questions"]
    for i in range(1000):
        q = with_the_rest(rnd, question(rnd, i))
        # random texts can be nothing but markup, and a tolerance next to 10^21 is lost in Canvas's own arithmetic
        if plain(q["stem"]) and not (q.get("answer") == 10**21 and "tolerance" in q):
            questions.append({**q, "id": f"{rnd.choice(IDS)}{i}"})
    return {"schema_version": "0.1", "title": "Check", "questions": questions}


def meant(q):
    """A question as a student should see it, without spaces: the programs put them in different places around blocks."""
    def text(s):
        return "".join(plain(s).split())
    fb, out = q.get("feedback", {}), {"type": TYPES[q["type"]], "stem": text(q["stem"]), "points": float(q.get("points", 1))}
    out["feedback"] = {k: text(fb[k]) for k in ("correct", "incorrect", "general") if text(fb.get(k, "")) and (k == "general" or q["type"] != "essay")}
    notes = answer_notes(q)[0]
    if "choices" in q:
        out["answers"] = [(text(c["text"]), c["correct"], text(c.get("feedback", ""))) for c in q["choices"]]
    elif q["type"] == "true_false":
        out["answers"] = [("True", q["answer"], ""), ("False", not q["answer"], "")]
    elif q["type"] == "short_answer":
        out["answers"] = [("".join(a.split()), True, text(notes.get(a, ""))) for a in q["answers"]]
    elif q["type"] == "numerical":
        out["answers"] = [(round(q["answer"], 9), round(q.get("tolerance", 0), 9), text(next(iter(notes.values()), "")))]
    elif q["type"] == "matching":
        out["answers"] = [(text(p["prompt"]), "".join(p["match"].split())) for p in q["pairs"]]
        out["others"] = sorted({"".join(d.split()) for d in q.get("distractors", [])} - {right for _, right in out["answers"]})
    return out


def imported(c):
    """The same from what Canvas made of it."""
    def text(record, name):  # without tags it is still HTML: "a &amp; b"
        return "".join(_words(record.get(f"{name}_html") or record.get(name) or "").split())
    out = {"type": c["question_type"], "stem": "".join(_words(c["question_text"]).split()), "points": float(c["points_possible"])}
    names = {"correct": "correct_comments", "incorrect": "incorrect_comments", "general": "neutral_comments"}
    out["feedback"] = {k: text(c, name) for k, name in names.items() if text(c, name)}
    if c["question_type"] == "numerical_question":
        out["answers"] = [(round(a["exact"], 9), round(a.get("margin", 0), 9), text(a, "comments")) if "exact" in a else a for a in c["answers"]]
    elif c["question_type"] == "matching_question":
        out["answers"] = [(text(a, "left"), "".join((a.get("right") or "").split())) for a in c["answers"]]
        out["others"] = sorted({"".join(m["text"].split()) for m in c["matches"]} - {right for _, right in out["answers"]})
    elif c["answers"]:
        out["answers"] = [("".join((_words(a["html"]) if a.get("html") else a["text"]).split()), a["weight"] > 0, text(a, "comments")) for a in c["answers"]]
    return out


def main(canvas, tool):
    questions = bank()
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(io.BytesIO(dump(questions, ".zip"))).extractall(f"{tmp}/package")
        subprocess.run([sys.executable, Path(tool).resolve() / "migrate.py", "--ucvars", "--nogui", "--overwrite",
                        f"--cpout={tmp}/converted", f"{tmp}/package"], check=True, stdout=subprocess.DEVNULL)
        out = subprocess.run(["ruby", ROOT / "tools" / "canvas_import.rb", canvas, f"{tmp}/converted"], check=True, stdout=subprocess.PIPE).stdout
    differ = 0
    for flavor, found in zip(("quiz package", "course package"), json.loads(out)):
        by_id = {c["migration_id"].replace("_", ".") if c.get("migration_id") else None: c for c in found}
        assert len(found) == len(questions["questions"]), f"{flavor}: {len(found)} questions"
        for q in questions["questions"]:
            c = by_id.get(f"qb_{q['id']}".replace("_", "."))
            want, got = meant(q), imported(c) if c else "missing"
            if want != got:
                differ += 1
                if differ <= 20:
                    print(f"{flavor}, {q['id']}:\n  meant    {want}\n  imported {got}")
    print(f"{len(questions['questions'])} questions, imported twice by Canvas's own code, {differ} differ")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
