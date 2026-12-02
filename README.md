# ouou-lint

`ouou-lint` checks a unified diff against guideline rules.
Each rule is one yes/no question about a changed file.
An LLM judge answers each question with a confidence from 0 to 1.
A rule fires when the confidence reaches the rule's threshold.

Use it for guidelines that need judgement, such as "does this diff add a counter without tabular numbers?".
If a check can be parsed or computed exactly, use a deterministic linter instead.

The judge is [Jev](https://typesafe.ai) (Typesafe AI `systemone` API).
You need your own Jev API key.

## Install

`ouou-lint` is not on PyPI.
Install it from the latest `main` of this repo.
To update to the latest `main`, run `uv tool install --reinstall git+https://github.com/signalpillar/ouou-lint@main` or `pipx reinstall ouou-lint`.
`uv tool upgrade` and `pipx upgrade` do not fetch a newer commit of a git branch.

```bash
uv tool install git+https://github.com/signalpillar/ouou-lint@main
# or: pipx install git+https://github.com/signalpillar/ouou-lint@main
export JEV_API_KEY=...        # required for lint and score
```

Optional settings:

| Variable        | Default                                  | Purpose                                     |
| --------------- | ---------------------------------------- | ------------------------------------------- |
| `JEV_ENDPOINT`  | `https://api.typesafe.ai/v1/systemone`   | Jev endpoint, for example a proxy.          |
| `JEV_MODEL`     | `jev-latest`                             | Jev model name.                             |
| `SSL_CERT_FILE` | system CA store                          | CA bundle, if a proxy intercepts TLS.       |

## Usage

```bash
ouou-lint validate rules/*.json
git diff main | ouou-lint lint --rules rules/*.json
git diff main | ouou-lint lint --rules rules/*.json --require-diff
ouou-lint score --rules rules/typography.json --labels rules/labels/typography.json
ouou-lint schema rules > rules.schema.json
```

`lint` reads the diff on stdin.
It sends each changed file only the rules whose `paths` globs match that file.
Deleted files are skipped.
It always prints `N of M changed files matched a rule` to stderr, because a pass on 0 files proves nothing.

Each finding shows the file, the rule key, the score, and the rule's `why`, `fix` and `source`:

```text
src/components/About.tsx: paragraph_text_balance (0.96)
  why: text-balance is intended only for headings and short titles; browsers ignore it past six lines and it adds layout cost to body text.
  fix: Use text-pretty on paragraphs and reserve text-balance for headings and short titles.
  source: better-typography https://raw.githubusercontent.com/jakubkrehel/skills/592aedc44d7d5b3e29740984252902f3e5402a1c/skills/better-typography/SKILL.md
```

### Exit codes

| Code | `validate`             | `lint`                                     |
| ---- | ---------------------- | ------------------------------------------ |
| 0    | All files are valid.   | No rule fired.                             |
| 1    | A file is not valid.   | At least one rule fired, or a file is not valid. |
| 2    | Usage error.           | Usage error, or an empty diff with `--require-diff`. |

`lint` and `score` also exit 1 when `JEV_API_KEY` is not set, or when Jev fails.
In CI, read stderr to tell a configuration error from findings.
If Jev fails after 4 attempts, or gives no answer for a rule, `lint` stops with an error.
It never reports a half-answered file as clean.

## Rule file format

A rule file is JSON with one `rules` array.
`lint` and `score` merge all files you give them.
A rule key that occurs twice, in one file or across files, is an error.

```json
{
  "rules": [
    {
      "key": "missing_tabular_nums_on_counter",
      "paths": ["src/**/*.tsx"],
      "question": "Does this diff add a changing number element without the tabular-nums class?",
      "criteria": {
        "true": "An added UI element displays a changing number without tabular-nums.",
        "false": "The element includes tabular-nums, or the number is static."
      },
      "threshold": 0.8,
      "why": "Proportional numbers shift horizontally when digits change.",
      "fix": "Add the tabular-nums class to the element.",
      "source": { "name": "better-typography", "url": "https://...", "section": "Tabular numbers" }
    }
  ]
}
```

| Field            | Required | Rule                                                                 |
| ---------------- | -------- | -------------------------------------------------------------------- |
| `key`            | yes      | `snake_case`, unique across all rule files.                          |
| `question`       | yes      | One yes/no question, ends with `?`. "Yes" means the guideline is violated. |
| `criteria.true`  | yes      | What a violation looks like.                                         |
| `criteria.false` | yes      | What a clean change looks like, including known exceptions.          |
| `why`            | yes      | Why the guideline matters.                                           |
| `fix`            | yes      | What to do when the rule fires. An agent reads this.                 |
| `source.name`    | yes      | The guide or skill the rule comes from.                              |
| `source.url`     | yes      | Pinned URL (a commit sha, not a branch) or a repo path.              |
| `source.section` | no       | The heading in the source.                                           |
| `paths`          | no       | Globs of changed files the rule applies to. Default `["*"]`.         |
| `threshold`      | no       | Confidence from 0 to 1 at which the rule fires. Default `0.8`.       |

Unknown fields are errors, so a typo such as `treshold` cannot silently keep the default.

The pydantic model in `src/ouou_lint/guidelines.py` is the authority.
`schema/rules.schema.json` is generated from it for editors.
The schema cannot express two checks: unique keys and the `?` at the end of a question.
`validate` checks both.

## Labels file format

A labels file holds hand-labelled examples for `score`.

```json
{
  "examples": [
    { "name": "real: timer", "path": "src/components/Timer.tsx", "violates": ["missing_tabular_nums_on_counter"] },
    { "name": "synthetic: clean timer", "path": "src/components/Timer.tsx", "text": "...", "violates": [] }
  ]
}
```

- `path` is relative to the root of the git repo.
- Without `text`, `score` reads the real file from git at `--ref` (default `HEAD`).
- With `text`, the example is synthetic and git is not used.
- `violates` lists the rule keys the example truly violates. An unknown key is an error.

Keep labels in a `labels/` folder next to the rules, outside the glob you pass to `lint`.
The schema is in `schema/labels.schema.json`.

## Tuning thresholds

`lint` prints only findings at or above the threshold, so a miss looks the same as a clean file.
`score` asks every rule at threshold 0 and prints the raw scores.
This is the output for the example labels:

```text
rule                            viol(min)  clean(max)  threshold  suggested
missing_tabular_nums_on_counter 0.52       0.03        0.80       0.28
paragraph_text_balance          0.96       0.03        0.80       0.49
```

The example labels hold one synthetic example per side, so these numbers show the output format only.
They do not calibrate a threshold.

1. Read the flagged or missed lines before you change anything.
2. If a known exception fires, add it to `criteria.false`.
3. If a variant is missed, name it in `question` and `criteria.true`.
4. If both happen, split the rule, because it asks two things.
5. Fix the wording first and the threshold last.
6. Run `score` again on every example, because a sharper `false` case can cost recall.
7. Set the threshold in the gap between the lowest violating score and the highest clean score.

`score` suggests a threshold only when the gap is at least 0.1, because Jev scores move a little between runs.
If the scores overlap, the wording is not done.
Do not copy an example's own text into a question: the rule then scores that file high because it was told the answer.

## Examples

`examples/rules/` holds rule files converted from public agent skills.
Each rule names its source in `source.url`.
The `paths` globs assume a React and Vite project; change them for your layout.
`examples/labels/better-typography.json` is a synthetic labels file for `score`.

## How ouou uses it

`ouou-lint` started inside [ouou](https://ouou.app), an offline-first flashcard app with optional cloud sync.
Coding agents write much of ouou's code and content.
ouou turns each guideline that needs judgement into a rule, so agents get the same review on every change.
If a check can be parsed or computed exactly, ouou writes a deterministic check instead.

ouou uses rules in three places:

- **Before each commit.** An agent runs the linter on its own diff and applies the `fix` of each finding.
- **In CI.** Every pull request that changes a landing-site article is linted against the article rules:

  ```bash
  git diff "origin/$BASE...HEAD" -- apps/landing-site/src/content \
    | ouou-lint lint --rules lint-rules/article-guidelines.json
  ```

- **On focused diffs.** Some rule sets apply only to one part of the app, so ouou runs them on the matching paths.
  Examples: the review screen layout budget, the deck template guides, and the browser QA workflows.

ouou's rule sets come from two kinds of sources:

- Public agent skills, converted into rules. The files in `examples/rules/` come from these.
- ouou's own design and writing guides. Those rule files stay in the ouou repo.

The article rules have a labels file of real articles that a person labelled, and `score` checks their thresholds.
The other rule sets still use the provisional threshold of 0.8.

Today ouou runs its in-repo copy of this code through its own CLI, `bin/ouou qa lint`.
The switch to this package is planned.

## Development

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and git.

```bash
git clone https://github.com/signalpillar/ouou-lint && cd ouou-lint
uv venv && uv pip install -e .
cd tests && ../.venv/bin/python -m unittest
```

If you change a model, regenerate the schemas, because a test compares them:

```bash
.venv/bin/ouou-lint schema rules > schema/rules.schema.json
.venv/bin/ouou-lint schema labels > schema/labels.schema.json
```

Use `.venv/bin/ouou-lint`, not an installed `ouou-lint`, so the schema comes from your edited code.

## License

MIT.
The example rules paraphrase third-party guidelines; see each rule's `source.url` for the original and its license.
