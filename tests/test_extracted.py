"""Tests for what changed when the linter left its first repo.

The tool now runs from any directory of any repo, reads its key only from the
environment, and publishes its file formats as JSON Schema.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from ouou_lint import cli, lint, schema, score

ROOT = Path(__file__).resolve().parents[1]


class JevAsker(unittest.TestCase):
    def test_no_key_fails_before_any_request_instead_of_sending_an_anonymous_one(self):
        with self.assertRaises(SystemExit) as raised:
            lint.jev_asker({})
        self.assertIn('JEV_API_KEY', str(raised.exception))

    def test_endpoint_and_model_come_from_the_environment_when_set(self):
        with mock.patch.object(lint.jev, 'ask', return_value={'answers': {}}) as ask:
            lint.jev_asker({'JEV_API_KEY': 'k', 'JEV_ENDPOINT': 'https://proxy/x', 'JEV_MODEL': 'm'})('state', {})
        self.assertEqual(ask.call_args.args[:3], ('https://proxy/x', 'm', 'k'))

    def test_defaults_point_at_typesafe_ai(self):
        with mock.patch.object(lint.jev, 'ask', return_value={'answers': {}}) as ask:
            lint.jev_asker({'JEV_API_KEY': 'k'})('state', {})
        self.assertEqual(ask.call_args.args[:2], (lint.DEFAULT_ENDPOINT, lint.DEFAULT_MODEL))


class CommittedSchemas(unittest.TestCase):
    def test_committed_schemas_match_the_models_so_editors_never_accept_a_file_validate_rejects(self):
        for name, build in schema.SCHEMAS.items():
            committed = json.loads((ROOT / 'schema' / f'{name}.schema.json').read_text())
            self.assertEqual(committed, build(), f'regenerate: ouou-lint schema {name} > schema/{name}.schema.json')


class RealExamples(unittest.TestCase):
    def test_a_real_example_path_is_read_from_the_repo_root_even_when_run_from_a_subdirectory(self):
        repo = Path(tempfile.mkdtemp())
        git = lambda *a: subprocess.run(['git', *a], cwd=repo, check=True, capture_output=True)
        git('init', '-q')
        (repo / 'docs').mkdir()
        (repo / 'docs' / 'a.md').write_text('MARKER\n')
        git('add', '.')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x')
        cwd = os.getcwd()
        try:
            os.chdir(repo / 'docs')
            diff = score.example_diff(score.Example(name='a', path='docs/a.md'), 'HEAD')
        finally:
            os.chdir(cwd)
        self.assertIn('+MARKER', diff)


class LintCommand(unittest.TestCase):
    def test_an_empty_diff_with_require_diff_exits_2_without_asking_jev(self):
        rules = str(ROOT / 'examples' / 'rules' / 'better-typography.json')
        with mock.patch.object(sys, 'stdin', io.StringIO('')), redirect_stderr(io.StringIO()), \
                mock.patch.object(lint, 'jev_asker', side_effect=AssertionError('asked Jev')):
            self.assertEqual(cli.main(['lint', '--rules', rules, '--require-diff']), 2)


if __name__ == '__main__':
    unittest.main()
