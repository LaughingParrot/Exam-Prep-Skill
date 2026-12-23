# Contributing

Ideas, bug reports and pull requests are welcome, from students and teachers as much as from programmers.

## Feedback without code

Ask the skill to *"prepare feedback for GitHub"*, or open [an issue](https://github.com/LaughingParrot/Exam-Prep-Skill/issues/new/choose). A small invented example (one question, one slide) helps more than a real paper. Don't post personal data or copyrighted material.

## Working on the code

```bash
git clone https://github.com/LaughingParrot/Exam-Prep-Skill.git
cd Exam-Prep-Skill
pip install -r requirements-dev.txt
python -m unittest discover tests     # about a minute
ruff check . && ruff format --check .
python examples/build_all.py          # when drawing or planning changed
```

Read [`references/architecture.md`](skills/exam-prep-slides/references/architecture.md) first: the layers, the data flow, the guarantees, and how to add an element, a check, a source kind or an index sheet. The rules that matter most:

- **General.** Nothing in `scripts/` knows a subject, a course or a language. A fix for one deck must be a rule that holds for every deck.
- **One definition.** Each behaviour lives in one place. Imports run only upward through the layers `core`, `reading` and `drawing`, `planning`, `output`.
- **Original slides are never altered,** and a failed build changes nothing.
- **Every bug fixed gets a test.** End-to-end cases go into `tests/test_outcomes.py`, rules into `tests/test_units.py`.
- **Every module, class and function has a docstring** that says what it takes, gives and refuses.
- **A refactoring leaves the example PDFs byte-identical.** When they should change, look at the previews.

Contributions are published under the repository's [licence](LICENSE).

## Automatic fixes

When a bug or improvement issue is opened, the workflow [`feedback-fix.yml`](.github/workflows/feedback-fix.yml) lets Claude read it, propose a change with a test, run lint and all tests on it, and open a pull request that mentions the maintainer. **It never merges.** When there is nothing to change, or the tests fail, it says so on the issue.

An issue is text from a stranger, so the work is divided into jobs, and none has more than one dangerous power:

| Job | AI key | Runs the proposed code | May write to the repository |
|---|:-:|:-:|:-:|
| propose: Claude edits a copy, without a shell or network tools | yes | no | no |
| verify: guard, lint, tests | no | yes | no |
| publish: guard, branch, pull request | no | no | yes |

The guard (`.github/scripts/check_patch.py`) refuses changes outside `skills/`, `tests/`, `README.md` and `CHANGELOG.md`, deleted tests, links, binaries, very large changes and anything that looks like a key. This lowers the risk; it does not replace reading the change before merging.

### Setup, once, by the repository's owner

1. **A key.** Settings → Secrets and variables → Actions → New repository secret: `ANTHROPIC_API_KEY` (from the Claude Console), or `CLAUDE_CODE_OAUTH_TOKEN` (printed by `claude setup-token`). Without one, the workflow does nothing. Runs are paid from that account.
2. **Permission.** Settings → Actions → General → Workflow permissions: tick *Allow GitHub Actions to create and approve pull requests*.
3. **Optional variables** on the same page as the secrets: `AUTOFIX_DAILY_LIMIT` (runs a day, 5 if not set) and `AUTOFIX_MODEL`.

To run it again for an issue, start the workflow *Feedback fix* by hand and give the issue's number.

## Releasing

Move the "Unreleased" lines of [CHANGELOG.md](CHANGELOG.md) under the new version, commit, and push a tag `vX.Y.Z`. The release workflow makes the release and attaches the zip. `./package.sh` makes the same zip locally.
