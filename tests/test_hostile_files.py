"""Files that are damaged, hostile or edited by hand: a message in words, nothing hidden, no endless work."""
import io
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest

from quizbridge.cli import main
from quizbridge.files import dump, load, losses


def bank(**q):
    return {"schema_version": "0.1", "title": "t", "questions": [{"id": "a", "type": "essay", "stem": "What?", **q}]}


SECOND = "-\uffff-><question type='essay'><questiontext><text>hidden</text></questiontext></question>"
CHOICES = [{"id": "A", "text": "yes", "correct": True}, {"id": "B", "text": "no", "correct": False}]


@pytest.mark.parametrize("b", [{**bank(), "language": "en" + SECOND}, bank(metadata={SECOND: 1}), bank(stem="a[b[0]]\x00> 1"), bank(stem="\ue0005\ue001")],
                         ids=["language", "metadata", "cdata", "marks"])
def test_nothing_gets_out_of_its_place_in_moodle_xml(b):
    assert len(list(ET.fromstring(dump(b, ".xml")).iter("question"))) == 1


@pytest.mark.parametrize("word", ["1E+999999999", "NaN", "Infinity"])
def test_numbers_that_no_quiz_can_use(word):
    xml = dump(bank(type="numerical", answer=5, points=2), ".qti.xml").decode()
    points, answer = xml.replace(">2</fieldentry>", f">{word}</fieldentry>"), xml.replace(">5</varequal>", f">{word}</varequal>")
    assert xml not in (points, answer)
    assert "points" not in load("a.qti.xml", points.encode())["questions"][0]
    with pytest.raises(ValueError, match="not a number"):
        load("a.qti.xml", answer.encode())


def test_json_never_holds_infinity():
    with pytest.raises(ValueError):
        dump(load("a.gift", b"How many? {#1e999}"), ".json")


@pytest.mark.parametrize("ext, old, new", [
    (".md", "b)  no", "b)  no\nc)  perhaps"), (".gift", "~no", "~no ~perhaps"),
    (".xml", "</question>", '<answer fraction="0"><text>perhaps</text></answer></question>')])
def test_a_choice_added_by_hand(ext, old, new):
    text = dump(bank(type="single_choice", choices=CHOICES), ext).decode()
    assert old in text
    question, = load("x" + ext, text.replace(old, new).encode())["questions"]
    assert [c["id"] for c in question["choices"]] == ["A", "B", "c"]


def test_true_or_false_without_a_star():
    text = dump(bank(type="true_false", answer=True), ".md").decode().replace("*a)", "a)")
    with pytest.raises(ValueError, match="no correct answer"):
        load("x.md", text.encode())


def test_a_comment_with_the_wrong_things_in_it(tmp_path, capsys):
    (tmp_path / "a.gift").write_text('// @quizbridge {"id": ["a"]}\nWhat? {T}\n')
    assert main(["convert", str(tmp_path / "a.gift"), str(tmp_path / "b.json")]) == 1
    assert "damaged" in capsys.readouterr().err


@pytest.mark.parametrize("stem, formula", [
    ("Bir gömlek $20, bir ayakkabı 35$ ise?", False), ("A shirt is $20.\nA hat is 35$.", False), ("Solve $x_1 + 2$", True), ("$\\frac{1}{2}$", True)])
def test_two_prices_are_no_formula(stem, formula):
    assert bool(losses(bank(stem=stem), ".xml")) == formula


def test_a_damaged_quiz_in_a_package_is_named():
    one, two = (dump(bank(id=i), ".qti.xml") for i in ("one", "two"))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, xml in (("a.xml", one), ("b.xml", two.replace(b"</section>", b"")), ("web_resources/c.xml", b'<?xml version="1.0" encoding="GB2312"?><r/>')):
            z.writestr(name, xml)
    skipped = []
    assert [q["id"] for q in load("a.zip", data.getvalue(), skipped)["questions"]] == ["one"]
    assert len(skipped) == 1 and "b.xml" in skipped[0]
    with pytest.raises(ValueError, match="b.xml"):
        load("a.zip", data.getvalue())
    with pytest.raises(ValueError, match="incomplete"):  # a download that was cut off
        load("a.zip", data.getvalue()[:300])


@pytest.mark.parametrize("table, source, says", [
    ('student,a\nana,"' + "x" * 140_000 + '"\nben,1\n', "csv", "quotation mark"), (",,\n,,\n", "csv", "header row"),
    ("Last name,First name,Email address,Response 1\nA,B,a@x.org,Text\nC,D,c@x.org,Text\n", "moodle", "no question that can be analysed")])
def test_tables_that_cannot_be_analysed(table, source, says, tmp_path, capsys):
    (tmp_path / "b.json").write_text(json.dumps(bank()))
    (tmp_path / "r.csv").write_text(table)
    assert main(["analyze", str(tmp_path / "b.json"), str(tmp_path / "r.csv"), "--from", source]) == 1
    assert says in capsys.readouterr().err
