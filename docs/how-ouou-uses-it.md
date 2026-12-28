# How ouou uses it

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
