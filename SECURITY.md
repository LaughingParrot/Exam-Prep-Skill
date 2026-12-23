# Security and privacy

## Reporting a problem

Please report a security or privacy problem **privately**, through [a security advisory](https://github.com/LaughingParrot/Exam-Prep-Skill/security/advisories/new), not in a public issue. Say what can happen and how to see it; an invented file is better than a real one. The latest release is the supported version.

## What the skill does with your files

- The scripts work on the computer, or in the assistant's sandbox, where they run. They make **no network request** and send nothing anywhere.
- The assistant itself (Claude, ChatGPT, Gemini ...) reads the files you give it, under its own terms and your account's settings.
- `build.json` and the question index record file names, hashes and page numbers. Folders are left out, so sharing them does not show how your computer is organised. **File names and the content of your papers are in them**: look before you share a kit.
- Student names and IDs on scanned papers are not needed for a study kit; the skill is told to leave them out of what it types.
- `config.py` is a Python program. Run only configs that you or your assistant wrote.

## Feedback

`scripts/feedback.py` prepares a report; it sends nothing. It masks e-mail addresses, links, folders, document names, phone numbers, ID-like numbers and the words you name, and takes only counts and warning codes from a build. Masking cannot recognise every name, so read the report before you post it. Issues are public.

## The automation of this repository

Issues are text from strangers, and one workflow gives them to an AI. How that is kept safe is described in [CONTRIBUTING.md](CONTRIBUTING.md#automatic-fixes) and enforced by `tests/test_automation.py`.
