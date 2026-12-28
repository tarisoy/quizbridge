"""Read and write question banks by file name; shared by the command line and the web page."""
import json
import math
import re
from pathlib import Path

from quizbridge.attachments import map_texts, missing
from quizbridge.canvas_qti import shuffled, write_canvas_package, write_canvas_qti
from quizbridge.canvas_read import read_canvas_qti, unread
from quizbridge.gift import answer_notes, partial_credit, read_gift, write_gift
from quizbridge.markup import protect
from quizbridge.markdown import read_markdown, write_markdown
from quizbridge.moodle_xml import read_moodle_xml, write_moodle_xml
from quizbridge.text import decode
from quizbridge.validate import question_problem, validate_bank

READS = [".json", ".gift", ".txt", ".xml", ".md", ".zip", ".imscc", ".qti"]
WRITERS = {
    ".json": lambda b: json.dumps(b, ensure_ascii=False, indent=2, allow_nan=False) + "\n", ".gift": write_gift,
    ".xml": write_moodle_xml, ".md": write_markdown, ".qti.xml": write_canvas_qti, ".zip": write_canvas_package}
SKIPPING = (read_gift, read_moodle_xml, read_canvas_qti)  # readers that can leave out single questions


# what chatbots get wrong most: the start of Python's message -> what to do
JSON_FAULTS = {
    "Invalid \\escape": "a single backslash; JSON needs two, as in \\\\(\\\\frac{1}{2}\\\\)",
    "Extra data": "a second JSON object begins here; read them one after the other",
    "Expecting property name": 'names and texts stand between straight quotes ("), without comments and without a comma after the last one',
}
SCRIPT = re.compile(r"<script\b|<[a-z][^>]*\son\w+\s*=|\bjavascript:", re.I)
STEM = re.compile("""["'“”](stem|question)["'“”]""")  # curly quotes: a chat window or a word processor changed them


def _set_aside(bank, skipped):
    """Treat a question that breaks the schema like an unsupported one, so that it does not cost the whole file."""
    if not validate_bank(bank):
        return bank
    good = []
    for q in bank["questions"]:
        problem = question_problem(q)
        if problem is None:
            good.append(q)
            continue
        message = f"question {q.get('title', q['id'])[:80]!r}: {problem}"
        if skipped is None:
            raise ValueError(message)
        skipped.append(message)
    return {**bank, "questions": good}


def extension(name):
    name = name.lower()
    return ".qti.xml" if name.endswith(".qti.xml") else name[name.rfind("."):] if "." in name else ""


def _finite(number):
    if not math.isfinite(float(number)):
        raise ValueError(f"{number} is not a number that a quiz can use")
    return float(number)


def _json(text):
    try:
        return json.loads(text, parse_constant=_finite, parse_float=_finite)
    except json.JSONDecodeError as e:
        why = ("it stops too early; if a chatbot wrote it, ask for the rest or for fewer questions" if e.pos >= len(text.rstrip())
               else next((words for start, words in JSON_FAULTS.items() if e.msg.startswith(start)), e.msg))
        raise ValueError(f"this is not valid JSON (line {e.lineno}, column {e.colno}): {why}") from None
    except RecursionError:
        raise ValueError("this JSON is nested too deeply") from None


def _reply(text):
    """The JSON in a chatbot's reply, which often has a sentence before and after it; other texts unchanged."""
    blocks = [m for m in re.finditer(r"^[ \t]*```\w*[ \t]*\n(.*?)\n[ \t]*```", text, re.S | re.M) if STEM.search(m[1])]
    if len(blocks) > 1:
        raise ValueError(f"the text has {len(blocks)} separate blocks of questions; read them one after the other")
    if blocks:
        return "\n" * text.count("\n", 0, blocks[0].start(1)) + blocks[0][1]  # the lines keep their numbers
    if re.search(r'"questions"\s*:\s*\[', text):
        start = text.find("{")
        return "\n" * text.count("\n", 0, start) + text[start:text.rfind("}") + 1]
    return text


def _reader(ext, text):
    """The reader for a text file. .xml and .txt are used for more than one format, so look inside."""
    start = text.lstrip()[:2000]
    if ext == ".json" or (ext == ".txt" and re.match(r"""\{\s*["'“”]|\[\s*\{""", start)):
        return _json
    if ext in (".xml", ".qti.xml", ".qti") or (ext == ".txt" and start.startswith("<?xml")):
        return read_canvas_qti if "<questestinterop" in start else read_moodle_xml
    if ext == ".md" or (ext == ".txt" and re.search(r"^[^\S\n]*(\*?[a-zA-Z]\)|\[[ *]\])\s", text, re.M)):
        return read_markdown
    return read_gift


def load(name, data, skipped=None):
    """Read a bank from the bytes of a file; raises a ValueError that says what is wrong."""
    ext = extension(name)
    if ext in (".docx", ".doc", ".odt", ".rtf", ".pdf"):
        raise ValueError(f"cannot read {ext}; copy the questions out of it as text, with a star before each right answer: *b) ...")
    if ext not in READS and ext != ".qti.xml":
        raise ValueError(f"cannot read {ext or 'files without an ending'}. From Moodle, export the questions as Moodle XML (.xml) or GIFT; "
                         f"from Canvas, export the quiz (.zip). Can be read: {', '.join(READS)}")
    title = Path(name).name[:-len(ext)] or "Quiz"  # for files that have none; those from Moodle never do
    if ext in (".zip", ".imscc"):
        return _set_aside(read_canvas_qti(data, title, skipped), skipped)
    text = decode(data)
    if ext in (".json", ".txt"):
        text = _reply(text)
    read = _reader(ext, text)
    if read is _json:
        return _json(text)
    bank = _set_aside(read(text, title, skipped), skipped) if read in SKIPPING else read(text, title)
    if read is read_gift and "@quizbridge" not in text:  # GIFT cannot say it, and Moodle shuffles these questions
        for q in bank["questions"]:
            if "choices" in q:
                q["shuffle"] = True
    return bank


def left_out(name, data):
    """What a file has and a bank has no place for, as sentences."""
    ext, text = extension(name), "" if extension(name) in (".zip", ".imscc") else decode(data)
    groups = 0
    if ext in (".zip", ".imscc") or "<questestinterop" in text[:2000]:
        groups, pairs = unread(data)
        found = {"comments on single pairs of matching questions": pairs}
    elif ext in (".gift", ".txt"):
        found = {"categories": len(re.findall(r"^[^\S\n]*\$CATEGORY:", text, re.M))}
    elif "<quiz" in text[:2000]:
        has_text = r"[^>]*>\s*<text>\s*(?!</text>|<!\[CDATA\[\s*\]\]>)\S"
        found = {"categories": text.count('type="category"'), "hints": len(re.findall("<hint" + has_text, text)),
                 "units of numerical answers": len(re.findall(r"<unit>", text)),
                 "templates for essay answers": len(re.findall("<responsetemplate" + has_text, text)),
                 "feedback texts for partly correct answers": len(re.findall("<partiallycorrectfeedback" + has_text, text))}
    else:
        found = {}
    return ([f"{what} are left out ({n} in your file)" for what, n in found.items() if n]
            + [f"question groups that show only some of their questions show all of them now ({groups} in your file)"] * bool(groups))


def dump(bank, ext, skipped=None):
    """The bytes of a file. A question that the format has no place for raises a ValueError, or is named in `skipped` and left out."""
    if ext in (".gift", ".xml"):  # Moodle's Markdown would eat the backslash of \(x\)
        bank = {**bank, "questions": [map_texts(q, protect) for q in bank["questions"]]}
    write = WRITERS[ext]
    try:
        out = write(bank)
    except ValueError:
        if skipped is None:
            raise
        good = []
        for q in bank["questions"]:
            try:
                write({**bank, "questions": [q]})
                good.append(q)
            except ValueError as e:
                skipped.append(str(e))
        if not good:
            raise
        out = write({**bank, "questions": good})
    return out if isinstance(out, bytes) else out.encode("utf-8")


def losses(bank, ext):
    """What the written file does not contain, or what will not work as before; as sentences."""
    out, questions = [], bank["questions"]
    canvas = ext in (".zip", ".qti.xml", ".md")  # text2qti writes for Canvas too
    system = "Moodle" if ext == ".gift" else "Canvas"

    def note(concerns, sentence):
        n = sum(bool(concerns(q)) for q in questions)
        if n:
            out.append(sentence.replace("#", f"{n} question{'s' * (n > 1)}"))

    if ext not in (".json", ".xml", ".zip"):
        note(lambda q: "files" in q, f"the pictures and other files of # are left out; {ext} has no place for them")
    note(missing, "in # a picture or another file is missing: it is not in your file")
    note(lambda q: "IMS-CC-FILEBASE" in json.dumps(q), "the pictures and other files of # are left out; they cannot be read from Canvas files yet")
    note(lambda q: SCRIPT.search("\n".join(_texts(q))), "# holds a script, which can run when somebody opens the question; look at it before you use the file")
    if ext in (".gift", ".xml"):
        note(_dollars, "Moodle will show the formulas of # as plain text; it needs \\( ... \\) instead of $ ... $")
    if ext == ".md":
        note(lambda q: q["type"] == "numerical" and abs(q["answer"]) < 1e-4, "text2qti refuses # with an answer near 0")
        note(_judged_essay, "text2qti refuses the feedback for right or wrong answers of # (essay)")
    elif canvas:
        note(_judged_essay, "the feedback for right or wrong answers of # (essay) is left out; Canvas has no place for it")
    if ext == ".gift":
        note(lambda q: q.get("metadata", {}).get("moodle"), "Moodle's settings of # do not reach Moodle, such as the penalty for a wrong try; GIFT has no place for them")
        note(lambda q: q.get("points", 1) != 1, "Moodle gives 1 point for each question of a GIFT file, also for # with other points")
        note(lambda q: q["type"] != "true_false" and {"correct", "incorrect"} & q.get("feedback", {}).keys(),
             "the feedback for right or wrong answers of # does not reach Moodle; GIFT has it for true/false only")
        note(lambda q: q.get("shuffle") is False, "Moodle will shuffle the choices of #, although your file says no")
    if canvas:
        note(lambda q: q.get("tags"), "the tags of # are left out; Canvas has no place for them")
        note(partial_credit, "the partial credit or answer weights of # are left out; Canvas has no place for them")
        note(lambda q: any(answer_notes(q)), f"the feedback for single answers of # is left out; {ext} has no place for it")
        note(lambda q: any("*" in a for a in q.get("answers", [])),
             "in # a * stands for any text in Moodle; Canvas takes it for a real *, so write out the answers you accept")
        if ext == ".zip" and shuffled(bank):
            note(lambda q: "choices" in q and not q.get("shuffle"), "the choices of # are shuffled now; Canvas shuffles all questions of a quiz or none")
        else:
            note(lambda q: q.get("shuffle"), 'the choices of # are not shuffled; turn on "Shuffle Answers" in the settings of the quiz in Canvas')
    if canvas or ext == ".gift":
        note(lambda q: q.get("case_sensitive"), f"in # a and A are different answers; {system} will take them for the same")
        note(lambda q: q.get("grader_info"), f"the notes for graders of # do not reach {system}")
    return out


def _judged_essay(q):
    return q["type"] == "essay" and {"correct", "incorrect"} & q.get("feedback", {}).keys()


def _texts(q):
    texts = []
    map_texts(q, texts.append)
    return texts


def _dollars(q):  # one text per line, so that a $ in one choice and a $ in the next are not a formula
    return re.search(r"(?<!\$)\$(?=[^\s$/])[^$\n\\^_]*[\\^_][^$\n]*(?<!\s)\$(?![\d$])", "\n".join(_texts(q)))
