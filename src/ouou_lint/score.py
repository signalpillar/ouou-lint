"""Score guideline rules against hand-labelled examples and suggest thresholds.

An example is a file (real, read from git at a ref, or synthetic, given as `text`)
plus the rule keys it truly violates. Each rule is scored at threshold 0, so a
miss is visible, then compared: the lowest violating score against the highest
clean score. Procedure: README.md ("Tuning thresholds").
"""
import json
import subprocess
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict, ValidationError

from . import lint

# A threshold is only suggested when the gap is wider than Jev's run to run noise.
MARGIN = 0.1
EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'


class Example(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    name: str
    path: str
    # Synthetic content; without it the file is read from git at the ref.
    text: Optional[str] = None
    violates: tuple[str, ...] = ()


class Labels(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    examples: tuple[Example, ...]


def load_labels(path, rules):
    """Labels from a JSON file; a rule key that does not exist fails instead of silently never matching."""
    try:
        labels = Labels.model_validate(json.loads(Path(path).read_text()))
    except (OSError, ValueError, ValidationError) as error:
        raise SystemExit(f'{path}: {error}')
    known = {r.key for r in rules}
    unknown = sorted({k for e in labels.examples for k in e.violates} - known)
    if unknown:
        raise SystemExit(f'{path}: labels name unknown rules: {", ".join(unknown)}')
    return labels.examples


def synthetic_diff(path, text):
    lines = text.splitlines()
    body = ''.join(f'+{line}\n' for line in lines)
    return f'diff --git a/{path} b/{path}\n--- /dev/null\n+++ b/{path}\n@@ -0,0 +1,{len(lines)} @@\n{body}'


def example_diff(example, ref):
    """The example as a diff; a real file's path is relative to the root of the git repo the command runs in."""
    if example.text is not None:
        return synthetic_diff(example.path, example.text)
    return subprocess.check_output(['git', 'diff', EMPTY_TREE, ref, '--', f':(top){example.path}'], text=True)


def suggest_threshold(violating, clean):
    """Midpoint of the gap, or None when a side is empty or the sides are closer than MARGIN."""
    if not violating or not clean:
        return None
    low, high = min(violating), max(clean)
    return round((low + high) / 2, 2) if low - high >= MARGIN else None


def evaluate(examples, rules, ask, ref='HEAD'):
    """{rule key: {'violating': [scores], 'clean': [scores]}}, with every rule asked at threshold 0."""
    open_rules = [r.model_copy(update={'threshold': 0.0}) for r in rules]
    scored = {r.key: {'violating': [], 'clean': []} for r in rules}
    for example in examples:
        findings = lint.lint_diff(example_diff(example, ref), open_rules, ask)
        for finding in findings:
            side = 'violating' if finding.rule.key in example.violates else 'clean'
            scored[finding.rule.key][side].append(finding.score)
    return scored


def format_report(scored, rules):
    current = {r.key: r.threshold for r in rules}
    rows = ['rule'.ljust(32) + 'viol(min)  clean(max)  threshold  suggested']
    for key, sides in scored.items():
        low = f'{min(sides["violating"]):.2f}' if sides['violating'] else '-'
        high = f'{max(sides["clean"]):.2f}' if sides['clean'] else '-'
        suggestion = suggest_threshold(sides['violating'], sides['clean'])
        verdict = 'no violating example' if not sides['violating'] else 'overlap or gap < 0.1' if suggestion is None else f'{suggestion:.2f}'
        rows.append(f'{key.ljust(32)}{low.ljust(11)}{high.ljust(12)}{current[key]:<11.2f}{verdict}')
    return '\n'.join(rows)
