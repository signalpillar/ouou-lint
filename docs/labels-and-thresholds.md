# Labels and thresholds

`ouou-lint score` runs your rules on hand-labelled examples and suggests a threshold for each rule.

```bash
ouou-lint score --rules rules/typography.json --labels rules/labels/typography.json
```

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
