"""Tests for `lint`: which rules reach Jev and when a finding is reported.

A diff must never be judged by rules that do not apply to its files,
and a half-answered request must fail rather than pass as clean.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from ouou_lint import guidelines, lint

RULE = {'key': 'r1', 'question': 'Q1?', 'criteria': {'true': 'y', 'false': 'n'}, 'why': 'w', 'fix': 'f',
        'paths': ['workflows/*.yaml'], 'source': {'name': 'src', 'url': 'https://example.com/SKILL.md'}}

DIFF = '''diff --git a/workflows/a.yaml b/workflows/a.yaml
--- a/workflows/a.yaml
+++ b/workflows/a.yaml
@@ -1,2 +1,3 @@
 steps:
+  - selector: "button:has-text('Open')"
diff --git a/src/app.tsx b/src/app.tsx
--- a/src/app.tsx
+++ b/src/app.tsx
@@ -1 +1,2 @@
+const x = 1;
diff --git a/old.yaml b/old.yaml
--- a/old.yaml
+++ /dev/null
@@ -1 +0,0 @@
-gone
'''


def write_rules(*entries, name='rules.json'):
    path = Path(tempfile.mkdtemp()) / name
    path.write_text(json.dumps({'rules': list(entries)}))
    return str(path)


def rules(*entries):
    return guidelines.load_rules([write_rules(*entries)])


def git_diff(before, after):
    """Real `git diff` output between two {name: text} trees, without the user's git config."""
    env = {**os.environ, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
    with tempfile.TemporaryDirectory() as repo:
        def git(*args):
            return subprocess.run(['git', *args], cwd=repo, env=env, check=True, capture_output=True).stdout.decode()
        git('init', '-q')
        for name, text in before.items():
            (Path(repo) / name).write_text(text)
        git('add', '-A')
        tree = git('write-tree').strip()
        for name in before:
            (Path(repo) / name).unlink()
        for name, text in after.items():
            (Path(repo) / name).write_text(text)
        git('add', '-A')
        return git('diff', '--cached', tree)


class LoadRules(unittest.TestCase):
    def test_rule_files_are_merged(self):
        merged = guidelines.load_rules([write_rules(RULE), write_rules({**RULE, 'key': 'r2'})])
        self.assertEqual([r.key for r in merged], ['r1', 'r2'])

    def test_duplicate_key_across_files_fails_instead_of_one_silently_winning(self):
        with self.assertRaises(SystemExit):
            guidelines.load_rules([write_rules(RULE), write_rules(RULE)])

    def test_duplicate_key_inside_one_file_fails(self):
        with self.assertRaises(SystemExit):
            rules(RULE, RULE)

    def test_a_misspelled_field_fails_instead_of_silently_losing_the_threshold(self):
        # A typo like "treshold" would otherwise leave the default threshold in force.
        with self.assertRaises(SystemExit) as raised:
            rules({**RULE, 'treshold': 0.5})
        self.assertIn('treshold', str(raised.exception))

    def test_defaults_come_from_the_model_not_from_python(self):
        rule = rules({k: v for k, v in RULE.items() if k != 'paths'})[0]
        self.assertEqual((rule.threshold, rule.paths), (0.8, ['*']))

    def test_threshold_outside_zero_to_one_is_rejected(self):
        with self.assertRaises(SystemExit):
            rules({**RULE, 'threshold': 1.5})

    def test_rule_without_a_fix_is_rejected_so_findings_always_say_what_to_do(self):
        with self.assertRaises(SystemExit):
            rules({k: v for k, v in RULE.items() if k != 'fix'})

    def test_rule_must_name_its_source_so_a_finding_can_be_traced_to_the_skill_it_came_from(self):
        with self.assertRaises(SystemExit):
            rules({**RULE, 'source': {'name': 'src'}})

    def test_criteria_must_define_both_answers(self):
        with self.assertRaises(SystemExit):
            rules({**RULE, 'criteria': {'true': 'y'}})


class Validate(unittest.TestCase):
    def test_every_invalid_file_is_reported_with_the_field_path(self):
        good, bad = write_rules(RULE), write_rules({**RULE, 'key': 'Bad Key'})
        results = guidelines.validate([good, bad])
        self.assertEqual([r['ok'] for r in results], [True, False])
        self.assertIn('rules.0.key', guidelines.format_issues(results[1]))

    def test_unreadable_json_is_reported_not_raised(self):
        path = Path(tempfile.mkdtemp()) / 'broken.json'
        path.write_text('{')
        self.assertFalse(guidelines.validate([path])[0]['ok'])

    def test_committed_rule_files_validate(self):
        files = sorted((Path(__file__).resolve().parents[1] / 'examples' / 'rules').glob('*.json'))
        self.assertTrue(files)
        self.assertTrue(all(r['ok'] for r in guidelines.validate(files)))


class FormatFinding(unittest.TestCase):
    def test_finding_shows_fix_and_source(self):
        finding = lint.Finding(rules(RULE)[0], 'a.yaml', 0.9)
        text = lint.format_finding(finding)
        self.assertIn('fix: f', text)
        self.assertIn('source: src https://example.com/SKILL.md', text)


class SplitDiff(unittest.TestCase):
    def test_deleted_files_are_skipped_because_there_is_nothing_to_judge(self):
        self.assertEqual(list(lint.split_diff(DIFF)), ['workflows/a.yaml', 'src/app.tsx'])

    def test_names_git_quotes_or_ends_with_a_tab_are_read_as_the_real_names(self):
        names = ['my file.yaml', 'café.yaml', 'café menu.yaml', 'say "hi".yaml', 'back\\slash.yaml', 'tab\there.yaml']
        diff = git_diff({}, {name: 'a: 1\n' for name in names})
        # Guard: git still writes the three forms this test is about.
        self.assertIn('+++ b/my file.yaml\t\n', diff)
        self.assertIn('+++ "b/caf\\303\\251.yaml"\n', diff)
        self.assertIn('+++ "b/caf\\303\\251 menu.yaml"\t\n', diff)
        files = lint.split_diff(diff)
        self.assertEqual(sorted(files), sorted(names))
        self.assertTrue(all(hunks == ['@@ -0,0 +1 @@\n+a: 1\n'] for hunks in files.values()))

    def test_deleted_files_with_special_names_stay_skipped(self):
        diff = git_diff({'my file.yaml': 'a: 1\n', 'café.yaml': 'a: 1\n'}, {'kept.yaml': 'b: 2\n'})
        self.assertEqual(list(lint.split_diff(diff)), ['kept.yaml'])

    def test_a_name_that_is_not_utf8_stays_printable_and_distinct(self):
        diff = ''.join(f'diff --git "a/{n}" "b/{n}"\n--- "a/{n}"\n+++ "b/{n}"\n@@ -1 +1 @@\n+x\n'
                       for n in (r'\377.yaml', r'\376.yaml'))
        self.assertEqual(list(lint.split_diff(diff)), [r'\xff.yaml', r'\xfe.yaml'])

    def test_oversized_hunks_are_chunked_under_the_limit(self):
        chunks = lint.chunk(['@@ a\n' + 'x' * 60, '@@ b\n' + 'y' * 60], limit=100)
        self.assertEqual(len(chunks), 2)
        self.assertTrue(all(len(c) <= 100 for c in chunks))


class Coverage(unittest.TestCase):
    def test_an_empty_diff_reports_zero_files_so_a_silent_pass_is_visible(self):
        self.assertEqual(lint.coverage('', rules(RULE)), (0, 0))

    def test_files_no_rule_applies_to_are_counted_as_seen_but_not_checked(self):
        self.assertEqual(lint.coverage(DIFF, rules(RULE)), (2, 1))


class LintDiff(unittest.TestCase):
    def ask_with(self, score):
        calls = []

        def ask(state, questions):
            calls.append((json.loads(state)['file'], list(questions)))
            return {'answers': {k: {'noul': score} for k in questions}}
        return ask, calls

    def test_rules_are_asked_only_about_files_their_paths_match(self):
        ask, calls = self.ask_with(0.0)
        lint.lint_diff(DIFF, rules(RULE), ask)
        self.assertEqual(calls, [('workflows/a.yaml', ['r1'])])

    def test_findings_show_the_real_name_of_a_file_whose_name_git_quotes(self):
        names = ['café.yaml', 'my file.yaml']
        findings = lint.lint_diff(git_diff({}, {name: 'a: 1\n' for name in names}),
                                  rules({**RULE, 'paths': ['*.yaml']}), self.ask_with(0.9)[0])
        self.assertEqual(sorted(f.path for f in findings), names)

    def test_finding_is_reported_at_the_threshold_and_not_below(self):
        at = self.ask_with(0.8)[0]
        below = self.ask_with(0.79)[0]
        self.assertEqual([f.path for f in lint.lint_diff(DIFF, rules(RULE), at)], ['workflows/a.yaml'])
        self.assertEqual(lint.lint_diff(DIFF, rules(RULE), below), [])

    def test_missing_answer_fails_loudly_instead_of_passing_as_clean(self):
        with self.assertRaises(RuntimeError):
            lint.lint_diff(DIFF, rules(RULE), lambda state, qs: {'answers': {}})


if __name__ == '__main__':
    unittest.main()
