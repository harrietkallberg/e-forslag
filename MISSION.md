# Mission: The Mitt Förslag backend, as it now stands

## Why

Agents wrote most of the Neon migration — 151 files, +17,014 lines, across six phases and
seven merged PRs. Harriet directed every decision but typed almost none of the code. The
goal is to genuinely own the result: to debug it at 2am without a transcript, to judge
whether the next agent's work is any good, and to not be dependent on an AI to explain
her own system back to her.

## Success looks like

- Given "a visitor says this Förslag vanished", she can name the four possible causes and
  which query settles it, without looking anything up.
- She can read `0001_initial_schema.sql` and say which columns the sync may write, which
  it must never touch, and why the distinction exists.
- She can look at a PR against this backend and spot the class of mistake the phase
  reviews kept catching — a stored value that should be derived, a split write, a test
  that pins a defect.
- She can explain to another developer why Status is computed on read, and what that
  bought.

## Constraints

- The code is the primary text. Lessons should send her into the real repo, not into
  toy examples.
- She already knows this domain better than anyone — CONTEXT.md is hers. Teach the
  machinery, never the Swedish municipal vocabulary.
- Short lessons. This is being learned alongside shipping, not instead of it.

## Out of scope

- Neon/Postgres administration as a general subject.
- The frontend redesign.
- Python and JavaScript as languages.
