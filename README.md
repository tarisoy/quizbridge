# quizbridge

[![CI](https://github.com/tarisoy/quizbridge/actions/workflows/ci.yml/badge.svg)](https://github.com/tarisoy/quizbridge/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/tarisoy/quizbridge/blob/main/LICENSE) ![Python 3.10–3.14](https://img.shields.io/badge/python-3.10%E2%80%933.14-blue)

**Convert quiz questions between Canvas and Moodle.** quizbridge is a free converter for Moodle XML, GIFT, Canvas QTI (`.zip`, `.imscc`), text2qti Markdown and the JSON that a chatbot writes. It names what does not fit instead of dropping it silently, and shows what gives an answer away before students see it. A teacher's questions should outlive the system they were typed into.

Three ways to use it:

- **In the browser:** the [web page](https://tarisoy.github.io/quizbridge/). There is nothing to install, and the file never leaves your computer.
- **On the command line:** see "Quick start" below.
- **From Python:** see "From Python" below.

To get your questions out of **Moodle**, open the question bank and choose *Export*, then *Moodle XML format*. Out of **Canvas**: *Settings*, *Export Course Content*, then *Quiz*.

**Why not import the Canvas course into Moodle directly?** Moodle can restore a Canvas course export, but it reads the reduced copy of each quiz that Canvas adds for other systems. In [Instructure's own test course](https://github.com/instructure/common-cartridge-viewer/tree/master/public/test-cartridges/all-question-types) that copy holds 4 of the 10 questions, and nothing says so. quizbridge reads the full copy: 6 come through, and the other 4 are listed by name.

> **Status: early development (0.3).** Of 26,932 questions in 292 files from public repositories, 87% come through intact; [most of the others](https://github.com/tarisoy/quizbridge/blob/main/docs/real-files.md) are of types that are not supported, such as cloze (a text with gaps). Every change is tried in a real Moodle, and Canvas's own import code reads what we write. **It has not been tried in a live Canvas yet**, so import into a test course first. Real files that break it are the most useful contribution; remove the names and answers of students.

## Quick start

```bash
pip install quizbridge
```

Save this as `quiz.gift`:

```
::capital::What is the capital of Australia? {=Canberra ~Sydney#The largest city, not the capital. ~Perth}

::primes::Which are prime? {~%50%2 ~%50%3 ~%0%4}
```

Then turn it into a file for Moodle's question import, or into JSON to edit and check:

```console
$ quizbridge convert quiz.gift quiz.xml
quiz.gift -> quiz.xml: 2 questions
$ quizbridge convert quiz.gift quiz.json
quiz.gift -> quiz.json: 2 questions
$ quizbridge validate quiz.json
quiz.json: ok
```

A question with two right answers where only one is allowed, a repeated id or a missing field is reported with its place in the file, and nothing is written.

## Why

Every learning system has its own file format for quiz questions. quizbridge reads each of them into one common format and writes from there, so a new reader serves all writers at once. The endings of the file names choose the formats:

| Format | Read | Write |
|---|---|---|
| Moodle XML | `.xml` | `.xml` |
| GIFT, Moodle's text format | `.gift`, `.txt` | `.gift` |
| Canvas Classic Quizzes (QTI 1.2) | quiz export `.zip`, course export `.imscc`, one file `.qti.xml` or `.qti` | `.zip`, `.qti.xml` |
| text2qti Markdown | `.md` | `.md`, without matching questions |
| JSON, the common format | `.json` | `.json` |
| QTI 2.1 / 3.0 | planned | planned |

## Question types

`single_choice`, `multiple_choice`, `true_false`, `short_answer`, `numerical`, `matching`, `essay`

The schema is in [`src/quizbridge/schema/question-bank.schema.json`](https://github.com/tarisoy/quizbridge/blob/main/src/quizbridge/schema/question-bank.schema.json); a 20-question example covering every type is in [`examples/sample-bank.json`](https://github.com/tarisoy/quizbridge/blob/main/examples/sample-bank.json).

## Usage

To try it with the example files, clone the repository:

```bash
git clone https://github.com/tarisoy/quizbridge && cd quizbridge
quizbridge validate examples/sample-bank.json
quizbridge review examples/ai-draft.json
quizbridge convert examples/sample-bank.json bank.gift   # JSON -> GIFT
quizbridge convert bank.gift bank.json                   # GIFT -> JSON
quizbridge convert bank.gift bank.xml                    # GIFT -> Moodle XML
quizbridge convert bank.xml quiz.qti.xml                 # Moodle XML -> Canvas QTI 1.2 assessment XML
quizbridge convert bank.xml quiz.zip                     # Moodle XML -> Canvas import package (Classic Quizzes)
quizbridge convert examples/ai-draft.json draft.md       # JSON -> text2qti Markdown
```

With your own files:

```bash
quizbridge convert canvas_export.zip bank.xml                # Canvas quiz export -> Moodle XML
quizbridge convert export.xml bank.zip --skip-unsupported    # leave out cloze, drag-and-drop, ...; names each one
for f in *.xml; do quizbridge convert "$f" "${f%.xml}.zip" --skip-unsupported; done   # a whole folder (Linux, macOS)
```

A file of the same name is replaced. The exit code is 1 when a file could not be converted.

### What does not come along

JSON keeps everything that was read. `convert` and the web page name what is lost in your file:

| | Moodle XML | GIFT, read by Moodle | Canvas | text2qti Markdown |
|---|---|---|---|---|
| pictures and other files | yes | no | `.zip` only | no |
| points | yes | no, every question gets 1 | yes | whole and half points |
| tags | yes | yes | no | no |
| answer weights, partial credit, minus points | yes | yes | no | no |
| feedback for one answer of a short or numerical question | yes | yes | right answers only | no |
| feedback for a right or a wrong answer | yes | true/false only | not for essays | not for essays |
| choices are shuffled | yes | always | `.zip`: all questions of the quiz or none | no, a setting of the quiz |
| a and A are different answers | yes | no | no | no |
| `*` for any text in a short answer | yes | yes | no | no |
| notes for graders | yes | no | no | no |
| Moodle's settings: penalty for a wrong try, numbering, word limits, ... | yes | no | no | no |
| Moodle's categories, hints, units, essay templates | no | no | no | no |

What GIFT and Markdown cannot say is written into a comment line (`@quizbridge`). Moodle and text2qti ignore it; quizbridge reads it again, so only pictures are lost between two quizbridge files.

In single-choice and short-answer questions, an answer that is worth only part of the points does not count as correct; its weight is kept in `metadata.partial_credit`.

Of a Canvas course export, several quizzes become one file with the title of each quiz as a tag. A question group that shows only some of its questions becomes all of them; `convert` says so. In Canvas, an imported quiz is unpublished and allows one attempt.

### From Python

```python
from quizbridge import review_bank, validate_bank
from quizbridge.files import dump, load

with open("quiz.gift", "rb") as f:
    bank = load("quiz.gift", f.read())      # the name chooses the format; ValueError says what is wrong
errors = validate_bank(bank)                # [] when valid
findings = review_bank(bank)                # [{"rule": ..., "message": ..., "questions": [...]}]
with open("quiz.xml", "wb") as f:
    f.write(dump(bank, ".xml"))
```

## Questions from an AI tool

`validate` says whether a file is well formed. `review` looks for flaws that let students guess the answer or that make the key wrong, which are common in questions written by chatbots (and by people in a hurry):

```console
$ quizbridge review examples/ai-draft.json
half: choices b and c say the same, but only one is marked correct [same-answer-right-and-wrong]
erosion: the correct choice is much longer than the others (89 against at most 11 characters) [longest-is-correct]
...
moon: asks for what is NOT true, which is easy to miss; write that word in bold or capitals [unmarked-negative]
...
price-elastic, half, erosion, compost, moon, ...: the correct answer is choice number 2 in 8 of 9 single-choice questions; turn on shuffling or reorder the choices [position-pattern]
examples/ai-draft.json: 11 thing(s) to look at in 10 questions
```

It works on every format quizbridge reads. In the first line, 1/4 and 0.25 are the same number. Patterns over the whole bank (the longest choice, the position, true or false) are reported only when chance alone would produce them less than 1% of the time. The rules are fixed and run on your computer; no AI is involved, and **it cannot tell whether an answer is right**. [From a chatbot to Moodle or Canvas](https://github.com/tarisoy/quizbridge/blob/main/docs/ai-questions.md) has a prompt to paste and the steps.

Rules that depend on words ("all of the above", "not") know English and Turkish.

## Item analysis

After a quiz, see which questions worked. Give the file with the questions and a table with the answers (CSV). Its first column is the student, then comes one column per question, with the id of the question as its name. A cell holds the id of the chosen choice (`b`, or `a;c` for several), `true` or `false`, the typed answer, or for matching and essay a score from 0 to 1; an empty cell means not answered.

```bash
quizbridge analyze examples/sample-bank.json examples/sample-responses.csv
```

```
40 students, 8 items. Mean total 4.02 (SD 1.75). Cronbach's alpha (KR-20 for 0/1 items) 0.56, standard error of measurement 1.16.
```

| Item | Type | p | r (corrected) | D (27%) | Alpha if deleted | Omitted | Flags |
|---|---|---:|---:|---:|---:|---:|---|
| `sc-capital` | single_choice | 0.70 | 0.21 | 0.45 | 0.55 | 0 |  |
| `sc-derivative` | single_choice | 0.30 | 0.15 | 0.45 | 0.57 | 1 | weak discrimination (r < 0.20) |

(two of the eight rows shown). Per item: difficulty (p), corrected item–total correlation, upper–lower 27% discrimination index, alpha if deleted, omissions and a distractor table; for the test: mean, SD, Cronbach's alpha (= KR-20 for 0/1 items) and the standard error of measurement. Items are flagged with common rules of thumb (very hard/easy, weak or negative discrimination — often a wrong answer key — and distractors nobody picks or that attract strong students). `examples/sample-responses.csv` is simulated data.

### Results from Canvas

From Canvas Classic Quizzes, download the quiz's **Student Analysis** CSV and run:

```bash
quizbridge analyze bank.json student_analysis.csv --from canvas
```

Questions are matched to the bank by their text, answers to choices by their text; each student's last attempt is used, and essay/matching scores come from the points Canvas awarded.

When a quiz draws questions at random, not every student has the same ones. Each question is then judged by the students who had it, and the totals, alpha, r and D use only the questions that all students had. The same goes for Moodle.

### Results from Moodle

Open the quiz's **Results → Responses** report (with "Question text" shown, so random questions are matched by text), download it as CSV and run:

```bash
quizbridge analyze bank.xml responses.csv --from moodle
```

The report may be in any language (columns are recognised by their order, true/false by the "Right answer" column, decimal commas are read). Matching is scored as the share of correct pairs; essays carry no score in this report and are left out (a note says so). A student's last attempt in the file is used.

## Known limits

- **It has not been tried in a live Canvas**, nor on real result files of Canvas or Moodle. The import into Canvas is checked with Canvas's own code, the result files against the source code of both systems.
- **Pictures in files that come from Canvas are left out**, whatever the target. `convert` and the web page say in how many questions.
- Cloze (a text with gaps), calculated, drag-and-drop, formula, drop-down and file upload questions are not supported, nor numerical questions with several accepted answers. `--skip-unsupported` leaves them out, names each one, and converts the rest.
- Moodle course backups (`.mbz`) and exports of Canvas New Quizzes are not read or were not checked.
- A quiz that comes from a Moodle file has the name of that file in Canvas, because Moodle's files hold no title.
- `review` was run on 278 real files without a crash. How often its findings are useful was not measured.

## Contributing

See [CONTRIBUTING.md](https://github.com/tarisoy/quizbridge/blob/main/CONTRIBUTING.md). Security issues: [SECURITY.md](https://github.com/tarisoy/quizbridge/blob/main/SECURITY.md).

## License

MIT. Example questions in this repository are written for the project; do not add question banks you do not have the rights to share.
