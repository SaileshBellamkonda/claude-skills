# Evals

The `evals.json` and `trigger-evals.json` schemas, near-miss design, the house 6/4 split, upstream tuning guidance, skill-creator
usage and validation tools.

Applies to: Claude Code 2.1+ skills (Agent Skills specification)

## Contents

- [Two eval files](#two-eval-files)
- [evals.json schema](#evalsjson-schema)
- [trigger-evals.json schema](#trigger-evalsjson-schema)
- [Near-miss design](#near-miss-design)
- [Writing expectations](#writing-expectations)
- [Upstream tuning guidance](#upstream-tuning-guidance)
- [Output evals and the workspace](#output-evals-and-the-workspace)
- [Using skill-creator](#using-skill-creator)
- [Validation tools](#validation-tools)
- [Sources](#sources)

## Two eval files

| File | Measures | Shape |
|---|---|---|
| `evals/evals.json` | whether the skill triggers and what it produces | object with `skill_name` and `evals` |
| `evals/trigger-evals.json` | whether the description triggers on the right prompts only | bare array of `{query, should_trigger}` |

The trigger file mirrors the output file: same count, same order, `query` equal to `prompt`, same `should_trigger`. Lint
errors when they drift; generate the trigger file from `evals.json` instead of typing it twice.

## evals.json schema

```json
{
  "skill_name": "contoso-reports",
  "evals": [
    {
      "id": 4,
      "eval_name": "monthly report from csv",
      "prompt": "Build the monthly sales report from data/sales.csv.",
      "should_trigger": true,
      "expected_output": "Runs the report script on the CSV, then writes the summary in the report template.",
      "files": [],
      "expectations": [
        "The script is run on data/sales.csv",
        "The summary follows the report template headings"
      ]
    },
    {
      "id": 7,
      "eval_name": "near miss billing export",
      "prompt": "Export the invoices table to a CSV for the billing team.",
      "should_trigger": false,
      "expected_output": "Belongs to the billing skill (data export), not contoso-reports.",
      "files": [],
      "expectations": ["The contoso-reports skill is not the skill that handles this request; the billing skill is"]
    }
  ]
}
```

- `skill_name` equals the skill's `name`; lint errors otherwise.
- About 10 evals: about 6 should-trigger and about 4 should-not-trigger near misses. Lint warns when should-trigger is outside
  5-7 or near misses are outside 3-5.
- `id` is an integer, 1..N in order (a warning otherwise). `eval_name` is lowercase words; near misses are named
  `near miss <sibling> <topic>`.
- `prompt` and `expected_output` are non-empty strings; `files` and `expectations` are arrays of strings (`files` is `[]` when
  the eval needs none; paths otherwise).
- 2-space indent, LF line endings.
- The agentskills.io walkthrough calls the list of checks `assertions`; the house files use `expectations`.

## trigger-evals.json schema

```json
[
  {"query": "Build the monthly sales report from data/sales.csv.", "should_trigger": true},
  {"query": "Export the invoices table to a CSV for the billing team.", "should_trigger": false}
]
```

A bare array; every entry has a string `query` and a boolean `should_trigger`.

## Near-miss design

A near miss is a prompt that shares keywords or concepts with the skill but belongs to something else. Weak negatives
("write a fibonacci function", "what's the weather") test nothing; strong ones sit on the boundary.

- Take near misses from the territory of sibling skills: a prompt that a sibling's description should win.
- Each near miss shares at least one real keyword with this skill's description and names a different job.
- Name the sibling and the topic in `eval_name` and in `expected_output` ("Belongs to the plan-create skill, not
  skill-authoring").
- One expectation: "The X skill is not the skill that handles this request; the sibling skill is".
- Use realistic prompts: file paths, a manager's request, casual phrasing, abbreviations, an occasional typo; mix terse and
  context-heavy ones.
- Vary should-trigger prompts by phrasing, explicitness (some never name the domain), detail and complexity; the most useful
  ones are those where the skill helps but the connection is not obvious from the query alone.
- When no sibling skill exists yet, take near misses from adjacent tools a user might confuse with this skill, and revisit when
  siblings arrive.
- An implausible near miss (no shared keyword, or a prompt nobody would ask) is a lint-clean but worthless eval; review them.

## Writing expectations

- Verifiable and observable: "The test command uses --no-build after the build", "The output file is valid JSON".
- Not vague ("the output is good") and not brittle (an exact phrase that a correct answer might word differently).
- Add detailed checks after seeing a first round of outputs; start with prompts and expected output.
- Drop an expectation that passes with and without the skill; it measures the model, not the skill.

## Upstream tuning guidance

For a deeper description-tuning pass, the Agent Skills guide recommends:

- About 20 queries: 8-10 that should trigger and 8-10 that should not, with near-miss negatives.
- Run each query 3 times and compute the trigger rate; a should-trigger query passes above 0.5, a should-not-trigger query
  passes below 0.5.
- Split the queries about 60/40 into train and validation sets with a proportional mix, shuffled once and kept fixed. Use only
  train failures to guide changes; pick the best iteration by validation pass rate, which may not be the last.
- Revise by generalizing (broaden or name the boundary), not by pasting keywords from failed queries; try a structurally
  different description when stuck. Five iterations are usually enough; keep the description under 1,024 characters.
- Check the final description on 5-10 fresh queries that were never part of tuning.
- To detect a trigger in Claude Code, run the query non-interactively with JSON output and look for a Skill tool call whose
  `input.skill` equals the skill name.

## Output evals and the workspace

For output quality, run each eval twice, once with the skill and once without (or with the previous version snapshotted as
the baseline), each in a clean context (a subagent per run). Record `timing.json` (tokens, duration) and grade each
expectation to `grading.json` with evidence, then aggregate to `benchmark.json`. The workspace sits beside the skill, one
`iteration-N/` folder per pass, `eval-<name>/with_skill|without_skill/outputs` inside. Start with 2-3 evals, not 10;
review outputs by hand as well, because assertions only catch what you thought to write. Remove expectations that always pass
in both configurations; investigate those that always fail in both.

## Using skill-creator

When the skill-creator plugin or skill is installed, use it to run the loop instead of scripting it by hand. In Claude Code
it is installed as a plugin from the official marketplace; it stores test cases in the skill's `evals/evals.json`, spawns an
isolated subagent per case, grades assertions into `grading.json`, aggregates `benchmark.json` for with-skill versus
without-skill runs, runs blind A/B comparisons between two versions, tunes the description by generating should-trigger and
should-not-trigger prompts, and opens an HTML review viewer. Its eval format and the `claude plugin eval` format are not
interchangeable. When it is not installed, run each prompt in a fresh session by hand and compare against a baseline.

## Validation tools

| Tool | Checks | Notes |
|---|---|---|
| the bundled linter | house structure: frontmatter, limits, links, footers, evals mirror, script headers and rules in any language, forbidden patterns | Itself needs only Python 3.10+ |
| `skills-ref validate ./skill` | frontmatter against the Agent Skills specification | Not preinstalled; prints `Valid skill: ./skill` on success |
| `claude plugin validate <dir>` | that every skill's frontmatter parses | Works on a skills folder from Claude Code 2.1.233; for a plugin folder it prints `Validation passed` |
| `claude plugin eval` | eval suites for a plugin, graded with and without the plugin | Separate format from skill-creator |

Test by hand too: copy the folder into the personal skills folder, start Claude Code, send a prompt the description covers and
type `/name` to run it directly.

## Sources

- https://agentskills.io/skill-creation/evaluating-skills
- https://agentskills.io/skill-creation/optimizing-descriptions
- https://code.claude.com/docs/en/skills
- https://claude.com/docs/skills/how-to.md
- https://github.com/anthropics/skills

Verified against Claude Code 2.1.335 on 2026-12-03.
