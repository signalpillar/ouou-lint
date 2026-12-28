# Rule file format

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

To check a rule against labelled examples, see [Labels and thresholds](labels-and-thresholds.md).
