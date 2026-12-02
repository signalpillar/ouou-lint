"""The rule file model: the single definition of what `ouou-lint lint` accepts.

`validate` and `lint` both load files through `validate`, so a file that
validates is a file the linter can use. Format and fields: README.md.
"""
import json
from pathlib import Path
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator, model_validator

DEFAULT_THRESHOLD = 0.8


def _text(max_length):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


class _Strict(BaseModel):
    """Unknown fields fail, so a typo like `treshold` cannot silently keep the default."""
    model_config = ConfigDict(extra='forbid', frozen=True)


class Source(_Strict):
    name: _text(120)
    # Pinned URL of the source skill, or a repo path for in-repo guides.
    url: _text(500)
    section: Optional[_text(200)] = None


class Criteria(_Strict):
    true: _text(600)
    false: _text(600)


class GuidelineRule(_Strict):
    key: Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9]*(_[a-z0-9]+)*$')]
    # Asked about a file's diff; "true" means the guideline is violated.
    question: _text(600)
    criteria: Criteria
    # Globs of the changed files the rule applies to.
    paths: Annotated[list[_text(200)], Field(min_length=1)] = ['*']
    # Confidence at which a finding is sent to the agent.
    threshold: Annotated[float, Field(ge=0, le=1)] = DEFAULT_THRESHOLD
    why: _text(400)
    # What the agent is told to do when the rule fires.
    fix: _text(1000)
    source: Source

    @field_validator('question')
    @classmethod
    def _is_a_question(cls, question):
        if not question.endswith('?'):
            raise ValueError('a question ends with "?"')
        return question


class GuidelinesFile(_Strict):
    rules: Annotated[list[GuidelineRule], Field(min_length=1)]

    @model_validator(mode='after')
    def _unique_keys(self):
        keys = [r.key for r in self.rules]
        repeated = sorted({k for k in keys if keys.count(k) > 1})
        if repeated:
            raise ValueError(f'duplicate rule keys: {", ".join(repeated)}')
        return self


def _issues(error):
    return [{'path': '.'.join(map(str, e['loc'])), 'message': e['msg'].removeprefix('Value error, ')}
            for e in error.errors()]


def _validate_file(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        return {'path': str(path), 'ok': False, 'issues': [{'path': '', 'message': str(e)}], 'rules': []}
    try:
        return {'path': str(path), 'ok': True, 'issues': [], 'rules': GuidelinesFile.model_validate(data).rules}
    except ValidationError as e:
        return {'path': str(path), 'ok': False, 'issues': _issues(e), 'rules': []}


def validate(paths):
    """One {path, ok, issues, rules} per file; a key repeated across files fails the later file."""
    owner, results = {}, []
    for path in map(str, paths):
        result = _validate_file(path)
        repeated = [r.key for r in result['rules'] if owner.get(r.key, path) != path]
        if repeated:
            result = {'path': path, 'ok': False, 'rules': [], 'issues': [
                {'path': 'rules', 'message': f'duplicate rule key {k!r}, first defined in {owner[k]}'}
                for k in repeated]}
        for rule in result['rules']:
            owner.setdefault(rule.key, path)
        results.append(result)
    return results


def format_issues(result):
    return '\n'.join(f'{result["path"]}: {i["path"] or "(file)"}: {i["message"]}' for i in result['issues'])


def load_rules(paths):
    """Rules of every file, validated by the model; any invalid file stops the run."""
    results = validate(paths)
    invalid = [r for r in results if not r['ok']]
    if invalid:
        raise SystemExit('\n'.join(map(format_issues, invalid)))
    return [rule for result in results for rule in result['rules']]
