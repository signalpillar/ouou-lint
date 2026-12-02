"""Tests for `score`: the threshold suggestion and how examples are sorted into violating and clean."""
import json
import unittest

from ouou_lint import score
from test_lint import RULE, rules


def fake_ask(scores_by_text):
    """Jev stand-in: the score of rule r1 is looked up by a marker in the diff text."""
    def ask(state, questions):
        diff = json.loads(state)['diff']
        value = next((s for marker, s in scores_by_text.items() if marker in diff), 0.0)
        return {'answers': {k: {'noul': value} for k in questions}}
    return ask


class SuggestThreshold(unittest.TestCase):
    def test_midpoint_when_the_gap_is_wider_than_run_to_run_noise(self):
        self.assertEqual(score.suggest_threshold([0.9, 0.8], [0.3, 0.5]), 0.65)

    def test_no_suggestion_when_a_clean_file_scores_close_to_a_violation(self):
        self.assertIsNone(score.suggest_threshold([0.6], [0.55]))

    def test_no_suggestion_without_both_a_violating_and_a_clean_example(self):
        self.assertIsNone(score.suggest_threshold([], [0.2]))
        self.assertIsNone(score.suggest_threshold([0.9], []))


class Evaluate(unittest.TestCase):
    PATH = 'workflows/a.yaml'

    def examples(self):
        return (
            score.Example(name='bad', path=self.PATH, text='BAD', violates=('r1',)),
            score.Example(name='good', path=self.PATH, text='GOOD'),
        )

    def test_scores_are_sorted_by_the_label_not_by_the_threshold(self):
        # r1's threshold is 0.8, but a miss at 0.4 must still be reported on the violating side.
        scored = score.evaluate(self.examples(), rules(RULE), fake_ask({'BAD': 0.4, 'GOOD': 0.1}))
        self.assertEqual(scored, {'r1': {'violating': [0.4], 'clean': [0.1]}})

    def test_a_file_a_rule_does_not_apply_to_is_not_scored_for_it(self):
        other = score.Example(name='x', path='src/app.tsx', text='BAD')
        scored = score.evaluate((other,), rules(RULE), fake_ask({'BAD': 0.9}))
        self.assertEqual(scored, {'r1': {'violating': [], 'clean': []}})


class LoadLabels(unittest.TestCase):
    def test_a_label_naming_a_missing_rule_fails_instead_of_never_matching(self):
        import tempfile
        from pathlib import Path
        path = Path(tempfile.mkdtemp()) / 'labels.json'
        path.write_text(json.dumps({'examples': [{'name': 'a', 'path': 'a.md', 'violates': ['nope']}]}))
        with self.assertRaises(SystemExit):
            score.load_labels(path, rules(RULE))


if __name__ == '__main__':
    unittest.main()
