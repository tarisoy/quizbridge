# Contributing to quizbridge

Thanks for helping! The most useful contribution is a real file that breaks quizbridge. Repairs and clearer texts are welcome as pull requests. New formats, question types and options have to wait for now (see [ROADMAP.md](ROADMAP.md)); please open an issue before you write one.

## Set up

```bash
git clone https://github.com/tarisoy/quizbridge
cd quizbridge
pip install -e ".[test]"
pytest -q
```

## Pull requests

- One topic per pull request, on its own branch.
- Add a test that fails without your change; keep `pytest -q` green.
- Say in `CHANGELOG.md` under *Unreleased* what changes for users.
- Example questions must be written for this project; never add question banks you do not have the rights to share.

Coding agents: see [AGENTS.md](AGENTS.md).

The checks against the real systems run for every pull request: `tools/check_moodle_live.py` imports the sample bank and 500 random questions into an installed Moodle and answers each one there; `tools/check_moodle.py` compares 3,000 random questions with what Moodle's own importer classes read; `tools/check_canvas.py` reads about 1,900 questions that Canvas's own exporter code wrote.

## Reporting bugs

Open an issue with what you did (the command, or the steps on the web page), what you expected, what happened, and, if you can share it, a small file that shows it. Remove the names and answers of students first.
