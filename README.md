# Did I break it?

A skill for Claude Code and other coding agents. When a test fails after a change, it finds out whether the
change did it, instead of guessing "flaky" or "slow computer".

It runs the failing test on the old and the new code **in turns**, counts, and works out how likely the
result is by luck.

```
$ python turns.py --old HEAD --test "python code.py"
round1 old pass
round1 new FAIL
round2 new FAIL
round2 old pass
...

YOUR CHANGE: failed 5 of 5 with the new code, 0 of 5 with the old.
Luck alone would do this in 0.4% of such comparisons.
```

Your files are not changed, and nothing has to be committed. The old code is a temporary git worktree.

## Install

Copy the folder `skills/did-i-break-it` into `~/.claude/skills/`. It needs Python 3.10 or newer and git, and
no packages. Then ask, for example: "This test fails. Did I break it?"

The script also works without an agent: `python skills/did-i-break-it/scripts/turns.py --help`

## How sure is it?

Worked out from the same rule that the script uses:

| | 5 runs each | 20 runs each |
| --- | --- | --- |
| An innocent change is blamed | at most 1.1% | at most 2.7% |
| Finds a change that makes the test always fail | 100% | 100% |
| Finds one that makes it fail half of the time | 19% | 99% |
| Finds one that makes it fail 1 time in 5 | 1% | 37% |

So 5 runs are enough for a test that always fails now, and rare failures need many more. If it is not sure,
it says so.

## Limits

- Tested on Windows only. The code for Linux and macOS has not been run.
- The script has tests. The instructions in `SKILL.md` have not been compared with agents working without them.
- The old copy has only files that git knows. Packages have to be installed there with `--setup`.
- The two sides share the computer. A test that uses a fixed port or database can disturb itself.

## Tests

```sh
python -m unittest discover tests
```

[MIT License](LICENSE)
