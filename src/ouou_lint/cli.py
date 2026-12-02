"""ouou-lint: check rule files, lint a diff against them, and tune their thresholds.

    ouou-lint validate FILE...                        check rule files against the model
    ouou-lint lint --rules FILE... < DIFF             lint a unified diff on stdin with Jev
    ouou-lint score --rules FILE... --labels FILE     score rules on labelled examples, suggest thresholds
    ouou-lint schema {rules,labels}                   print the JSON Schema of a file format

Exit codes: 0 clean, 1 findings or invalid files, 2 usage error or an empty diff with --require-diff.
"""
import argparse
import json
import signal
import sys

from . import guidelines, lint, schema, score


def cmd_validate(args):
    results = guidelines.validate(args.files)
    for result in results:
        print(f'ok {result["path"]} ({len(result["rules"])} rules)' if result['ok'] else guidelines.format_issues(result))
    return 0 if all(r['ok'] for r in results) else 1


def cmd_lint(args):
    rules = guidelines.load_rules(args.rules)
    diff = sys.stdin.read()
    seen, checked = lint.coverage(diff, rules)
    print(f'ouou-lint: {checked} of {seen} changed files matched a rule', file=sys.stderr)
    if args.require_diff and not seen:
        print('ouou-lint: the diff on stdin has no changed files, so nothing was checked (--require-diff)', file=sys.stderr)
        return 2
    findings = lint.lint_diff(diff, rules, lint.jev_asker())
    for finding in findings:
        print(lint.format_finding(finding))
    return 1 if findings else 0


def cmd_score(args):
    rules = guidelines.load_rules(args.rules)
    examples = score.load_labels(args.labels, rules)
    scored = score.evaluate(examples, rules, lint.jev_asker(), args.ref)
    print(score.format_report(scored, rules))
    return 0


def cmd_schema(args):
    print(json.dumps(schema.SCHEMAS[args.format](), indent=2))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog='ouou-lint', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='command', required=True)
    v = sub.add_parser('validate', help='check rule files against the model')
    v.add_argument('files', nargs='+', metavar='FILE')
    v.set_defaults(func=cmd_validate)
    li = sub.add_parser('lint', help='lint a unified diff (stdin) against rules with Jev')
    li.add_argument('--rules', nargs='+', required=True, metavar='FILE', help='rule files (JSON), merged')
    li.add_argument('--require-diff', action='store_true', help='exit 2 when stdin has no changed files (an empty diff is a mistake, not a pass)')
    li.set_defaults(func=cmd_lint)
    s = sub.add_parser('score', help='score rules on hand-labelled examples and suggest thresholds')
    s.add_argument('--rules', nargs='+', required=True, metavar='FILE', help='rule files (JSON), merged')
    s.add_argument('--labels', required=True, metavar='FILE', help='labelled examples (JSON)')
    s.add_argument('--ref', default='HEAD', help='git ref real example files are read at (default HEAD)')
    s.set_defaults(func=cmd_score)
    sc = sub.add_parser('schema', help='print the JSON Schema of a file format')
    sc.add_argument('format', choices=sorted(schema.SCHEMAS))
    sc.set_defaults(func=cmd_schema)
    return p


def main(argv=None):
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # quiet exit when piped into head
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == '__main__':
    sys.exit(main())
