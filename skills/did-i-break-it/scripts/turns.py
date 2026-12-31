"""Runs one test on the old and the new code in turns, and says whether the change broke it.

The new code is the current folder, with everything that is not committed. The old code is a temporary
copy of a commit (git worktree). Taking turns matters: a computer that gets slower or busier then
disturbs both alike.

Exit code: 1 the change did it, 0 it did not, 2 not clear, 3 the comparison did not work.
"""
import argparse
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

SURE = 0.05
WINDOWS = os.name == 'nt'
EXIT = {'YOUR CHANGE': 1, 'NOT NEW': 0, 'UNCLEAR': 2, 'NOT SEEN': 2}


class Problem(Exception):
    """The comparison itself did not work, so there is no verdict."""


def chance(new, old, runs):
    """How often luck alone gives the new code at least this many of the failures (Fisher's exact test)."""
    failed = new + old
    ways = sum(math.comb(runs, k) * math.comb(runs, failed - k) for k in range(new, min(runs, failed) + 1))
    return ways / math.comb(2 * runs, failed)


def verdict(new, old, runs):
    luck = chance(new, old, runs)
    if new == 0:
        missed = math.ceil(100 * (1 - SURE ** (1 / runs)) - 0.5)
        return 'NOT SEEN', (f'The new code never failed here. In {runs} runs, a test that fails up to '
                            f'{missed}% of the time can still pass every time. Use more --runs, or the '
                            'conditions in which it failed.')
    if luck < SURE:
        return 'YOUR CHANGE', (f'Luck alone would do this in {luck:.1%} of such comparisons.'
                               + (' The old code fails too, but less often.' if old else ''))
    if old:
        return 'NOT NEW', ('The old code fails as well. Check below that it is the same failure. '
                           'The test still has a problem, and it is worth reporting.')
    return 'UNCLEAR', (f'Only the new code failed, but luck alone would do this in {luck:.0%} of such '
                       'comparisons. Use more --runs. Do not call it flaky yet.')


def git(*words, cwd=None):
    done = subprocess.run(['git', *words], cwd=cwd, capture_output=True, text=True, encoding='utf8',
                          errors='replace')
    if done.returncode:
        raise Problem(f'git {words[0]}: {done.stderr.strip()}')
    return done.stdout.strip()


def stop(process):
    """With everything it started, or a server of the test would disturb the next run."""
    if WINDOWS:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def run(command, folder, seconds):
    """Returns None if it passed, or else the end of what it said."""
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(command, cwd=folder, shell=True, stdin=subprocess.DEVNULL, stdout=output,
                                   stderr=subprocess.STDOUT, start_new_session=not WINDOWS)
        end = ''
        try:
            process.wait(seconds)
        except subprocess.TimeoutExpired:
            stop(process)
            end = f'\n(stopped after {seconds:g} seconds)'
        except BaseException:
            stop(process)
            raise
        output.seek(0)
        text = output.read().decode('utf8', 'replace').strip()
    if process.returncode in (126, 127, 9009) or 'is not recognized as an internal or external' in text:
        raise Problem(f'The command could not be started: {text}')
    if process.returncode == 0 and not end:
        return None
    return '\n'.join(text.splitlines()[-15:]) + end


def compare(options):
    top = Path(git('rev-parse', '--show-toplevel'))
    here = Path.cwd().resolve()
    inside = here.relative_to(top.resolve())
    commit = git('rev-parse', '--verify', f'{options.old}^{{commit}}')
    temporary = Path(tempfile.mkdtemp(prefix='did-i-break-it-'))
    copy = temporary / 'old'
    try:
        git('worktree', 'add', '--detach', str(copy), commit)
        there = copy / inside
        if not there.is_dir():
            raise Problem(f'{inside} does not exist in {options.old}')
        for name in options.copy:
            (there / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(here / name, there / name)
        if options.setup:
            print('setting up the old copy', flush=True)
            said = run(options.setup, there, None)
            if said is not None:
                raise Problem(f'The setup failed:\n{said}')
        folders = {'old': there, 'new': here}
        failures = {'old': [], 'new': []}
        for number in range(1, options.runs + 1):
            for side in ('old', 'new') if number % 2 else ('new', 'old'):
                said = run(options.test, folders[side], options.timeout)
                if said is not None:
                    failures[side].append(said)
                print(f'round{number} {side} {"pass" if said is None else "FAIL"}', flush=True)
    finally:
        # Not "prune", which could also forget other copies, such as one on a drive that is not connected.
        remove = ['git', 'worktree', 'remove', '--force', str(copy)]
        failed = subprocess.run(remove, cwd=top, capture_output=True).returncode
        shutil.rmtree(temporary, ignore_errors=True)
        if failed:
            subprocess.run(remove, cwd=top, capture_output=True)
        if temporary.exists():
            print(f'Could not delete {temporary}', file=sys.stderr)
    return failures


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(3, f'NO VERDICT: {message}\n')  # Its own code, 2, would mean "not clear".


def main():
    parser = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--old', required=True, help='commit before the change, such as HEAD or origin/main')
    parser.add_argument('--test', required=True, help='command that runs only the failing test')
    parser.add_argument('--runs', type=int, default=5, help='for each side, at least 4 (default 5)')
    parser.add_argument('--timeout', type=float, default=300, help='seconds for one run (default 300)')
    parser.add_argument('--setup', help='runs once in the old copy, such as "npm ci"')
    parser.add_argument('--copy', action='append', default=[], metavar='FILE',
                        help='also put this file into the old copy, for a test that is new')
    options = parser.parse_args()
    if options.runs < 4:
        parser.error('fewer than 4 runs can never tell a failure from luck')
    try:
        failures = compare(options)
    except (Problem, OSError, ValueError) as problem:
        print(f'NO VERDICT: {problem}', file=sys.stderr)
        return 3
    new, old = len(failures['new']), len(failures['old'])
    word, why = verdict(new, old, options.runs)
    print(f'\n{word}: failed {new} of {options.runs} with the new code, {old} of {options.runs} with the '
          f'old.\n{why}')
    for side, all_said in failures.items():
        if all_said:
            print(f'\n--- first failure, {side} code\n{all_said[0]}')
    return EXIT[word]


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf8', errors='replace')
    sys.exit(main())
