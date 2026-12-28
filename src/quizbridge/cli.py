import argparse
import json
import sys
from pathlib import Path

from quizbridge.canvas_qti import CanvasQTIError
from quizbridge.files import WRITERS, BrokenQuestionError, dump, extension, left_out, load, losses
from quizbridge.gift import GiftError
from quizbridge.item_analysis import ItemAnalysisError, analyse, read_responses, report_dict, report_markdown
from quizbridge.lms_results import read_canvas_student_analysis, read_moodle_responses
from quizbridge.moodle_xml import MoodleXMLError
from quizbridge.review import review_bank
from quizbridge.validate import validate_bank


def _fault(name, error):
    return f"{error.filename}: {error.strerror}" if isinstance(error, OSError) else f"{name}: {error}"  # without Python's [Errno 2]


def _validate(files):
    failed = False
    for path in files:
        try:
            errors = [f"{path}: {msg}" for msg in validate_bank(load(path, Path(path).read_bytes()))]
        except (OSError, ValueError) as e:
            errors = [_fault(path, e)]
        if errors:
            failed = True
            print("\n".join(errors), file=sys.stderr)
        else:
            print(f"{path}: ok")
    return 1 if failed else 0


def _skipping_helps(src):
    try:
        return bool(load(src, Path(src).read_bytes(), [])["questions"])
    except ValueError:
        return False


def _convert(src, dst, skip_unsupported=False):
    out_ext = extension(dst)
    if out_ext not in WRITERS:
        print(f"{dst}: cannot write {out_ext or 'files without an ending'}; the new file must end in one of {', '.join(WRITERS)}", file=sys.stderr)
        return 1
    skipped = [] if skip_unsupported else None
    try:
        bank = load(src, Path(src).read_bytes(), skipped)
    except (OSError, ValueError) as e:  # the errors of all readers are ValueErrors
        hint = " (--skip-unsupported converts the rest)" if skipped is None and isinstance(e, (GiftError, MoodleXMLError, CanvasQTIError, BrokenQuestionError)) and _skipping_helps(src) else ""
        print(_fault(src, e) + hint, file=sys.stderr)
        return 1
    for msg in skipped or []:
        print(f"{src}: skipped: {msg}", file=sys.stderr)
    errors = validate_bank(bank)
    if errors:
        for msg in errors:
            print(f"{src}: {msg}", file=sys.stderr)
        return 1
    try:
        Path(dst).write_bytes(dump(bank, out_ext))
    except (OSError, ValueError) as e:
        print(_fault(dst, e), file=sys.stderr)
        return 1
    for note in left_out(src, Path(src).read_bytes()) + losses(bank, out_ext):
        print(f"{dst}: note: {note}", file=sys.stderr)
    n = len(bank["questions"])
    print(f"{src} -> {dst}: {n} question{'s' * (n != 1)}" + (f", {len(skipped)} skipped" if skipped else ""))
    return 0


def _review(args):
    skipped = []
    try:
        bank = load(args.bank, Path(args.bank).read_bytes(), skipped)
    except (OSError, ValueError) as e:
        print(_fault(args.bank, e), file=sys.stderr)
        return 1
    for msg in skipped:
        print(f"{args.bank}: not reviewed: {msg}", file=sys.stderr)
    errors = validate_bank(bank)
    if errors:
        for msg in errors:
            print(f"{args.bank}: {msg}", file=sys.stderr)
        return 1
    findings = review_bank(bank)
    if args.format == "json":
        print(json.dumps(findings, ensure_ascii=False, indent=2))
        return 0
    for f in findings:
        ids = ", ".join(f["questions"][:5]) + (", ..." if len(f["questions"]) > 5 else "")
        print(f"{ids}: {f['message']} [{f['rule']}]")
    asked = len(bank["questions"])
    print(f"{args.bank}: {len(findings)} thing(s) to look at in {asked} questions" if findings
          else f"{args.bank}: nothing found in {asked} questions (whether the answers are right is not checked)")
    return 0


def _analyze(args):
    path = Path(args.bank)
    try:
        bank = load(args.bank, path.read_bytes())
        notes = validate_bank(bank)
        if notes:
            raise ItemAnalysisError(f"{path} is not a valid bank: {notes[0]}")
        if args.source == "canvas":
            columns, rows, notes = read_canvas_student_analysis(args.responses, bank)
        elif args.source == "moodle":
            columns, rows, notes = read_moodle_responses(args.responses, bank)
        else:
            columns, rows = read_responses(args.responses)
        for note in notes:
            print(f"note: {note}", file=sys.stderr)
        stats = analyse(bank, columns, rows)
    except (OSError, ValueError) as e:
        print(_fault("error", e), file=sys.stderr)
        return 1
    print(json.dumps(report_dict(stats), indent=2) + "\n" if args.format == "json" else report_markdown(stats), end="")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="quizbridge", description="Move quiz questions between Moodle, Canvas and text files, and check them. "
                                     "The same in the browser: https://tarisoy.github.io/quizbridge/")
    sub = parser.add_subparsers(dest="command", required=True)
    val = sub.add_parser("validate", help="check files: is every question complete, is the right answer marked?")
    val.add_argument("files", nargs="+", help="question files in any format that can be read")
    conv = sub.add_parser("convert", help="turn one file into another format",
                          description="The endings of the two file names choose the formats: .xml Moodle XML, .gift GIFT, .zip Canvas quiz package, "
                                      ".qti.xml the quiz file of such a package alone, .md text2qti Markdown, .json quizbridge's own format. "
                                      "Only read: .txt (GIFT as Moodle saves it), .imscc (Canvas course export), .qti.")
    conv.add_argument("src", help="the file you have")
    conv.add_argument("dst", help="the file to write; a file of this name is replaced")
    conv.add_argument("--skip-unsupported", action="store_true",
                      help="leave out the questions that cannot be converted, name each one, and convert the rest")
    rev = sub.add_parser("review", help="point out questions with writing flaws, e.g. from an AI tool: repeated choices, "
                                        "answers that give themselves away, patterns in the key")
    rev.add_argument("bank", help="question file in any format that can be read")
    rev.add_argument("--format", choices=["text", "json"], default="text", help="how the result is printed")
    ana = sub.add_parser("analyze", help="see from the answers of students which questions worked (item analysis)")
    ana.add_argument("bank", help="question file in any format that can be read")
    ana.add_argument("responses", help="CSV: student id, then one column per question id. A cell holds the id of the chosen choice (b, or a;c for several), "
                                       "true or false, the typed answer, or for matching and essay a score from 0 to 1; empty: not answered")
    ana.add_argument("--format", choices=["md", "json"], default="md", help="how the result is printed")
    ana.add_argument("--from", dest="source", choices=["csv", "canvas", "moodle"], default="csv",
                     help="csv: our response table; canvas: Canvas Classic Quizzes Student Analysis export; "
                          "moodle: Moodle quiz Responses report (CSV download)")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows gives a redirected output an encoding without ✓ and many letters
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        if args.command == "validate":
            return _validate(args.files)
        if args.command == "review":
            return _review(args)
        if args.command == "analyze":
            return _analyze(args)
        return _convert(args.src, args.dst, args.skip_unsupported)
    except (ArithmeticError, AttributeError, LookupError, RecursionError, TypeError, ValueError) as e:
        print(f"quizbridge: the file is damaged, or something in it was changed that quizbridge needs ({type(e).__name__}: {e}). "
              "If you did not change it, please report it: https://github.com/tarisoy/quizbridge/issues", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
