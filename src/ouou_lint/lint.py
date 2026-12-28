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


# The new name of a changed file. git quotes a name with special characters,
# and ends the line with a tab when the name contains a space. /dev/null (a deletion) has no b/ prefix.
NEW_NAME = re.compile(r'(?m)^\+\+\+ (?:"b/(?P<quoted>.+)"|b/(?P<plain>.+?))\t?$')
C_ESCAPE = re.compile(rb'\\([0-7]{3}|.)')
C_ESCAPES = {b'a': b'\a', b'b': b'\b', b't': b'\t', b'n': b'\n', b'v': b'\v', b'f': b'\f', b'r': b'\r'}


def unquote(name):
    """The real name for the inside of a C-style quoted git name; bytes that are not UTF-8 stay as \\xNN."""
    def byte(match):
        code = match.group(1)
        return bytes([int(code, 8)]) if len(code) == 3 else C_ESCAPES.get(code, code)
    return C_ESCAPE.sub(byte, name.encode()).decode(errors='backslashreplace')


def split_diff(text):
    """{path: [hunk text, ...]} for every file with added or changed content; deletions are skipped."""
    files = {}
    for section in re.split(r'(?m)^(?=diff --git )', text):
        match = NEW_NAME.search(section)
        if not match:
            continue
        hunks = re.split(r'(?m)^(?=@@ )', section)[1:]
        files[match['plain'] or unquote(match['quoted'])] = hunks
    return files


def split_line(line, limit):
    """Parts of a diff line of at most `limit` chars; each part starts with the line's +, - or space."""
    if len(line) <= limit:
        return [line]
    mark, body = line[0], line[1:].removesuffix('\n')
    size = limit - 2  # room for the mark and the line end
    return [f'{mark}{body[i:i + size]}\n' for i in range(0, len(body), size)]


def split_hunk(hunk, limit):
    """Pieces of a hunk of at most `limit` chars, split at line ends; each piece starts with the hunk's @@ line."""
    if len(hunk) <= limit:
        return [hunk]
    header, *lines = re.findall(r'[^\n]*\n|[^\n]+', hunk)  # str.splitlines also splits at \f, U+2028 and others
    room = limit - len(header)
    if room < 3:  # a mark, one character and the line end
        raise RuntimeError(f'the limit of {limit} chars leaves no room after the hunk header {header[:80]!r}')
    pieces, current = [], header
    for line in lines:
        for part in split_line(line, room):
            if len(current) + len(part) > limit:
                pieces.append(current)
                current = header
            current += part
    return pieces + [current]


def chunk(hunks, limit=MAX_CHUNK_CHARS):
    """Group hunks into chunks of at most `limit` chars.

    A hunk longer than `limit` is split at line ends into pieces that each repeat its @@ line, so all of it is judged.
    A line too long for one piece is split into parts that each repeat its first character (+, - or space).
    """
    chunks, current = [], ''
    for hunk in (piece for hunk in hunks for piece in split_hunk(hunk, limit)):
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
                    raise RuntimeError(f'Jev gave no answer for rule {rule.key!r} on {printable(path)}')
                best[rule.key] = max(best.get(rule.key, 0), answers[rule.key]['noul'])
        findings += [Finding(r, path, best[r.key]) for r in applicable if best[r.key] >= r.threshold]
    return findings


def printable(path):
    """The path with control characters escaped, so a file name cannot forge lines in a terminal or a CI log."""
    return ''.join(c if c.isprintable() else c.encode('unicode_escape').decode() for c in path)


def format_finding(f):
    return (f'{printable(f.path)}: {f.rule.key} ({f.score:.2f})\n  why: {f.rule.why}\n  fix: {f.rule.fix}\n'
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
