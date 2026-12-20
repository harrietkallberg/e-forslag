## Agent skills

### Issue tracker

Issues live in GitHub Issues for `harrietkallberg/e-forslag`. Use `gh issue` to read and update them.

### Triage labels

- `needs-triage`: a maintainer needs to evaluate the issue.
- `needs-info`: waiting on the reporter for more information.
- `ready-for-agent`: fully specified, ready for an agent to take.
- `ready-for-human`: requires a human to implement.
- `wontfix`: will not be worked on.

The repo also uses `effort:*` labels (trivial, minor, medium, major) and `low priority`.

### Domain docs

There is one context. Read it before changing code or text:

- `CONTEXT.md` is the glossary. Use its terms, and its _Code_ names in code.
- `docs/adr/` holds the decisions. A change that goes against one needs a new ADR.
- `docs/pcr/` holds the project conventions: plain HTML with no build step (PCR-0001), and English code with Swedish values (PCR-0002).
- `docs/research/` holds our readings and the notebooks behind the statistics page.

## Commits and PRs

Commit messages and PR descriptions MUST NOT carry attribution to an agent: no `Co-Authored-By` lines for Claude, Cursor or any other tool, and no "Generated with" footer.

## Data

The fetched Förslag MUST NOT be committed: `data/` lives in a private Hugging Face dataset (ADR-0014). Download it with `python fetch/hf_datasets.py download`, which needs `HF_TOKEN`. Run the fetch tests from `fetch/` with `python -m pytest`.
