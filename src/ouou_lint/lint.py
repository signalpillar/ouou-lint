"""Lint a unified diff against guideline rules with Jev.

Each rule is one yes/no question (a Jev `noul` question).
The diff is split per file, each file's rules are asked about its hunks,
and a rule fires when Jev's confidence reaches the rule's threshold.
Rule files are validated by the pydantic model in guidelines.py.
Rule file format and usage: README.md.
"""
import fnmatch
import json
import os
import re
from collections import namedtuple

from . import jev

DEFAULT_ENDPOINT = 'https://api.typesafe.ai/v1/systemone'
DEFAULT_MODEL = 'jev-latest'
# Longest diff text sent in one request; bigger files are sent as several chunks.
MAX_CHUNK_CHARS = 12000
READING_GUIDE = ('Unified diff of one file. Lines starting with + were added, - were removed, '
                 'other lines are context. Judge only what the change adds.')

Finding = namedtuple('Finding', 'rule path score')


def split_diff(text):
    """{path: [hunk text, ...]} for every file with added or changed content; deletions are skipped."""
    files = {}
    for section in re.split(r'(?m)^(?=diff --git )', text):
        match = re.search(r'(?m)^\+\+\+ b/(.+)$', section)
        if not match:
            continue
        hunks = re.split(r'(?m)^(?=@@ )', section)[1:]
        files[match.group(1)] = hunks
    return files


def chunk(hunks, limit=MAX_CHUNK_CHARS):
    """Group hunks into chunks of at most `limit` chars; a single oversized hunk is cut."""
    chunks, current = [], ''
    for hunk in hunks:
        hunk = hunk[:limit]
        if current and len(current) + len(hunk) > limit:
            chunks.append(current)
            current = ''
        current += hunk
    return chunks + [current] if current else chunks


def rules_for(path, rules):
    return [r for r in rules if any(fnmatch.fnmatch(path, glob) for glob in r.paths)]


def questions(rules):
    return {r.key: {'type': 'noul', 'instructions': r.question, 'criteria': r.criteria.model_dump()} for r in rules}


def coverage(diff, rules):
    """(files in the diff, files at least one rule applies to). A pass with 0 checked files proves nothing."""
    files = split_diff(diff)
    return len(files), sum(1 for path in files if rules_for(path, rules))


def lint_diff(diff, rules, ask):
    """Findings for a diff. `ask(state, questions)` returns Jev's parsed response and may raise RuntimeError."""
    findings = []
    for path, hunks in split_diff(diff).items():
        applicable = rules_for(path, rules)
        if not applicable:
            continue
        best = {}
        for text in chunk(hunks):
            state = json.dumps({'reading_guide': READING_GUIDE, 'file': path, 'diff': text}, ensure_ascii=False)
            answers = ask(state, questions(applicable))['answers']
            for rule in applicable:
                if rule.key not in answers:
                    raise RuntimeError(f'Jev gave no answer for rule {rule.key!r} on {path}')
                best[rule.key] = max(best.get(rule.key, 0), answers[rule.key]['noul'])
        findings += [Finding(r, path, best[r.key]) for r in applicable if best[r.key] >= r.threshold]
    return findings


def format_finding(f):
    return (f'{f.path}: {f.rule.key} ({f.score:.2f})\n  why: {f.rule.why}\n  fix: {f.rule.fix}\n'
            f'  source: {f.rule.source.name} {f.rule.source.url}')


def jev_asker(environ=os.environ):
    """An `ask` that sends questions to Jev; JEV_API_KEY is required, JEV_ENDPOINT and JEV_MODEL are optional."""
    key = environ.get('JEV_API_KEY')
    if not key:
        raise SystemExit('JEV_API_KEY is not set: get a key from Typesafe AI and export it')
    endpoint = environ.get('JEV_ENDPOINT', DEFAULT_ENDPOINT)
    model = environ.get('JEV_MODEL', DEFAULT_MODEL)
    context = jev.ssl_context()
    return lambda state, qs: jev.ask(endpoint, model, key, state, qs, context)
