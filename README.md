# ouou-lint

`ouou-lint` checks a git diff against guidelines that need judgement, such as "does this diff add a counter without tabular numbers?".
Each guideline is one yes/no question, and an LLM judge answers it for each changed file.

> [!TIP]
> If a check can be parsed or computed exactly, use a deterministic linter instead.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and your own API key for the judge, [Jev](https://typesafe.ai) (Typesafe AI `systemone` API).

```bash
uv tool install git+https://github.com/signalpillar/ouou-lint@main
export JEV_API_KEY=...

# Get an example rule file, then lint your changes in a React project
curl -O https://raw.githubusercontent.com/signalpillar/ouou-lint/main/examples/rules/better-typography.json
git diff main | ouou-lint lint --rules better-typography.json
```

Each finding shows the file, the rule key, the score, and the rule's `why`, `fix` and `source`:

```text
src/components/About.tsx: paragraph_text_balance (0.96)
  why: text-balance is intended only for headings and short titles; browsers ignore it past six lines and it adds layout cost to body text.
  fix: Use text-pretty on paragraphs and reserve text-balance for headings and short titles.
  source: better-typography https://raw.githubusercontent.com/jakubkrehel/skills/592aedc44d7d5b3e29740984252902f3e5402a1c/skills/better-typography/SKILL.md
```

## How it works

```mermaid
flowchart LR
    diff["git diff on stdin"] --> split["Split per file"]
    split --> match{"Does a rule's paths glob match?"}
    match -- no --> skip["File is not checked"]
    match -- yes --> ask["Jev answers each question, 0 to 1"]
    ask --> threshold{"Score at or above the threshold?"}
    threshold -- yes --> finding["Finding, exit 1"]
    threshold -- no --> clean["No finding"]
```

- Deleted files are skipped.
- A large file is sent in several requests, and the highest score for each rule counts.
- If Jev fails after 4 attempts, or gives no answer for a rule, `lint` stops with an error.
  It never reports a half-answered file as clean.

> [!IMPORTANT]
> `lint` always prints `N of M changed files matched a rule` to stderr, because a pass on 0 files proves nothing.

## Commands

| Command                                                 | Purpose                                                        |
| ------------------------------------------------------- | -------------------------------------------------------------- |
| `ouou-lint validate FILE...`                            | Check rule files. No API key needed.                           |
| `git diff main \| ouou-lint lint --rules FILE...`       | Lint a diff. Add `--require-diff` to fail on an empty diff.    |
| `ouou-lint score --rules FILE... --labels FILE`         | Score rules on labelled examples and suggest thresholds.       |
| `ouou-lint schema rules`                                | Print the JSON Schema of a file format, `rules` or `labels`.   |

### Exit codes

| Code | `validate`             | `lint`                                     |
| ---- | ---------------------- | ------------------------------------------ |
| 0    | All files are valid.   | No rule fired.                             |
| 1    | A file is not valid.   | At least one rule fired, or a file is not valid. |
| 2    | Usage error.           | Usage error, or an empty diff with `--require-diff`. |

`lint` and `score` also exit 1 when `JEV_API_KEY` is not set, or when Jev fails.
In CI, read stderr to tell a configuration error from findings.

### Environment variables

`JEV_API_KEY` is required for `lint` and `score`.
The other variables are optional:

| Variable        | Default                                  | Purpose                                     |
| --------------- | ---------------------------------------- | ------------------------------------------- |
| `JEV_ENDPOINT`  | `https://api.typesafe.ai/v1/systemone`   | Jev endpoint, for example a proxy.          |
| `JEV_MODEL`     | `jev-latest`                             | Jev model name.                             |
| `SSL_CERT_FILE` | system CA store                          | CA bundle, if a proxy intercepts TLS.       |

## Install and update

`ouou-lint` is not on PyPI, so install it from the latest `main` of this repo.

| Tool | Install                                                                | Update to the latest `main`                                                        |
| ---- | ---------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| uv   | `uv tool install git+https://github.com/signalpillar/ouou-lint@main`   | `uv tool install --reinstall git+https://github.com/signalpillar/ouou-lint@main`   |
| pipx | `pipx install git+https://github.com/signalpillar/ouou-lint@main`      | `pipx upgrade ouou-lint`                                                           |

`uv tool upgrade` does not fetch a newer commit of a git branch.

## Learn more

| Document                                                 | Content                                                         |
| -------------------------------------------------------- | --------------------------------------------------------------- |
| [Rule file format](docs/rule-files.md)                   | Write your own rules: all fields, globs and checks.             |
| [Labels and thresholds](docs/labels-and-thresholds.md)   | Label examples, read the `score` output and tune a rule.        |
| [How ouou uses it](docs/how-ouou-uses-it.md)             | Where the ouou app runs the linter: before commits and in CI.   |

## Examples

`examples/rules/` holds rule files converted from public agent skills.
Each rule names its source in `source.url`.
The `paths` globs assume a React and Vite project; change them for your layout.
`examples/labels/better-typography.json` is a synthetic labels file for `score`.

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
