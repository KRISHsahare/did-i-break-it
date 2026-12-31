"""Run from the repository: python -m unittest discover tests"""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / 'skills' / 'did-i-break-it' / 'scripts' / 'turns.py'
sys.path.insert(0, str(SCRIPT.parent))
from turns import chance, verdict  # noqa: E402

PYTHON = f'"{sys.executable}"'


class Numbers(unittest.TestCase):
    def test_chance_is_the_one_of_fishers_exact_test(self):
        self.assertAlmostEqual(chance(4, 0, 4), 1 / 70)
        self.assertAlmostEqual(chance(3, 0, 3), 1 / 20)
        self.assertAlmostEqual(chance(2, 2, 5), 155 / 210)
        self.assertEqual(chance(0, 0, 5), 1)

    def test_verdicts(self):
        self.assertEqual(verdict(5, 0, 5)[0], 'YOUR CHANGE')
        self.assertEqual(verdict(5, 5, 5)[0], 'NOT NEW')
        self.assertEqual(verdict(1, 2, 5)[0], 'NOT NEW')
        self.assertEqual(verdict(1, 0, 5)[0], 'UNCLEAR')
        self.assertEqual(verdict(0, 0, 5)[0], 'NOT SEEN')
        self.assertEqual(verdict(0, 3, 5)[0], 'NOT SEEN')
        # Failed before too, but much less often.
        self.assertEqual(verdict(20, 2, 20)[0], 'YOUR CHANGE')

    def test_passing_says_what_it_could_have_missed(self):
        self.assertIn('45%', verdict(0, 0, 5)[1])


class Runs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name) / 'repo'
        (self.repo / 'sub').mkdir(parents=True)
        self.git('init', '-q')
        self.write('code.py', 'print("fine")')
        self.write('sub/keep.txt', '')
        self.git('add', '.')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-qm', 'old')

    def git(self, *words):
        done = subprocess.run(['git', *words], cwd=self.repo, capture_output=True, text=True, check=True)
        return done.stdout

    def write(self, name, text):
        (self.repo / name).write_text(text, encoding='utf8')

    def turns(self, test, *more, cwd=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), '--old', 'HEAD', '--test', test, '--runs', '4', *more],
            cwd=cwd or self.repo, capture_output=True, text=True, encoding='utf8')

    def assert_clean(self):
        self.assertEqual(len(self.git('worktree', 'list').splitlines()), 1)

    def test_finds_a_change_that_is_not_committed(self):
        self.write('code.py', 'raise SystemExit("broken now")')
        done = self.turns(f'{PYTHON} code.py')
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('YOUR CHANGE', done.stdout)
        self.assertIn('broken now', done.stdout)
        self.assertIn('raise', (self.repo / 'code.py').read_text(encoding='utf8'))
        self.assert_clean()

    def test_old_failures_are_not_blamed_on_the_change(self):
        self.write('new.txt', 'something else')
        done = self.turns(f'{PYTHON} -c "raise SystemExit(3)"')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('NOT NEW', done.stdout)

    def test_leaves_other_worktrees_alone(self):
        other = self.repo.parent / 'other'
        self.git('worktree', 'add', '--detach', str(other))
        moved = other.rename(self.repo.parent / 'away')
        self.turns(f'{PYTHON} code.py')
        moved.rename(other)
        self.assertEqual(len(self.git('worktree', 'list').splitlines()), 2)

    def test_takes_turns_and_swaps_who_is_first(self):
        done = self.turns(f'{PYTHON} code.py')
        order = [line.split()[1] for line in done.stdout.splitlines() if line.startswith('round')]
        self.assertEqual(order, ['old', 'new', 'new', 'old', 'old', 'new', 'new', 'old'])
        self.assertEqual(done.returncode, 2)

    def test_a_new_test_can_be_copied_and_a_setup_runs_once(self):
        self.write('sub/check.py', 'open("made.txt").read()')
        done = self.turns(f'{PYTHON} check.py', '--copy', 'check.py', '--setup',
                          f'{PYTHON} -c "open(\'made.txt\', \'x\')"', cwd=self.repo / 'sub')
        # The setup is only for the old copy. Here its file is missing, so the new one fails.
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assert_clean()

    def test_a_test_that_hangs_is_stopped_with_its_children(self):
        self.write('code.py', 'import subprocess, sys\n'
                   'subprocess.run([sys.executable, "-c", "import time; time.sleep(60)"])')
        start = time.monotonic()
        done = self.turns(f'{PYTHON} code.py', '--timeout', '2')
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('stopped after 2 seconds', done.stdout)
        self.assertLess(time.monotonic() - start, 40)
        self.assert_clean()

    def test_mistakes_give_no_verdict(self):
        for done in (self.turns('no-such-program-anywhere'),
                     self.turns(f'{PYTHON} code.py', '--old', 'no-such-commit'),
                     self.turns(f'{PYTHON} code.py', '--runs', '3'),
                     self.turns(f'{PYTHON} code.py', 'a stray word'),
                     self.turns(f'{PYTHON} code.py', '--setup', f'{PYTHON} -c "raise SystemExit(1)"')):
            self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
            self.assert_clean()


if __name__ == '__main__':
    unittest.main()
