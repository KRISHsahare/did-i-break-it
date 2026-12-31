---
name: did-i-break-it
description: Use when a test fails after a code change and it is unclear whether the change caused it, when a failure passes on a second run, or before calling a test flaky, unrelated, pre-existing, a timeout, or a slow machine.
---

# Did I break it?

## Overview

"It passed when I ran it again" and "the laptop was slow" are guesses. **Run the same test on the old and
the new code in turns, and count.** Taking turns matters: whatever disturbs the computer then disturbs both.

## Steps

1. Write the failing test's own command. It should run one test, not the suite.
2. Choose the old code: `HEAD` if the change is not committed, or else `git merge-base HEAD origin/main`.
3. Stop other heavy work, then run this from the folder where the test runs. `<skill>` is the folder of
   this file:

```sh
python <skill>/scripts/turns.py --old HEAD --test "npx vitest run test/cart.test.ts"
```

| Situation | Add |
| --- | --- |
| The old copy needs packages or a build, because it has only files that git knows | `--setup "npm ci"` |
| The test itself is new or changed | `--copy test/cart.test.ts` |
| It fails rarely | `--runs 20` |
| It can hang | `--timeout 60` |

Your files are not changed. The old code is a temporary git worktree, which is removed afterwards.

## What to do with the verdict

| Verdict | Means | Next |
| --- | --- | --- |
| `YOUR CHANGE` | The new code fails more often than luck explains | Find the cause and fix it |
| `NOT NEW` | The old code fails too | Compare the two failures that are printed. If they differ, it is no answer. If not, report the test as unreliable |
| `UNCLEAR` | Only the new code failed, but too rarely | More `--runs`. Treat it as your change until then |
| `NOT SEEN` | The new code never failed here | Bring back the conditions of the failure, such as the whole suite or a busy computer. A pass alone proves little |
| `NO VERDICT` | The comparison did not work | Read the message, often a missing `--setup` |

## Report it like this

> `cart.test.ts` failed in the full run. In turns: new code 0 of 20, old code 0 of 20. Not repeated, so the
> cause is **not known**. A failure rate below about 14% would not show in 20 runs.

Always give both counts. Say "not repeated", never "fixed", when nothing was fixed.

## Common mistakes

- **Running only the new code again.** Without the old code there is nothing to compare with.
- **All old runs first, then all new ones.** A computer that slows down in between looks like a bug.
- **`NOT NEW` because the old copy could not run at all.** Missing packages fail every time. Read its output.
- **Both sides share a port, database or cache folder.** Leftovers of one run then break the next.
- **Linking `node_modules` into the old copy.** Removing the copy can delete the real folder. Use `--setup`.
