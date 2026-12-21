# Playbook: The Run Log

The run log is the project's state. Phases do not link to each other; they read what earlier
phases wrote here and write their own outputs back. It is also how work resumes after a context
reset, and how the user sees what was done and why. Read it before every decision, and write to
it as things happen, not at the end.

## The project directory

One directory per model, named after it. Every job gets its own run directory under the
job or playbook that ran it.

```
<model-name>/
├── log.md                                  the run log (this file's format)
├── raw-inputs/                             the user's files as received (read only)
├── dataset-uploads/<name>/                 each directory uploaded as a Dataset
├── teacher-evaluation/<name>/              input/, output/, run.md
├── relabel-traces-<split>/<smoke-N|full-N>/        input/, output/, review/, run.md
├── synthetic-data-generation-<split>/<smoke-N|full-N>/   input/, output/, review/, run.md
├── rollout-simulation-<split>/<smoke-N|full-N>/     input/, output/, review/, run.md
├── tools-py/                               tools.py, its test code and output
├── model-training/<name>/                  input/, output/, run.md
├── student-evaluation/<name>/              output/, run.md
├── rollout-rl/<name>/                      input/, run.md
└── evaluate-deployment/<name>/             preds/, scores/, run.md
```

A run directory's `run.md` holds what that run needed and produced: the parent Dataset id, the
change it tests, the price from the dry run, the new entity id, and its result (review counts,
scores). `input/` holds the exact config and job description sent, `output/` what was pulled
back, `review/` the blind-review batches, labels and summary.

## log.md

Five sections, in this order.

### 1. Header

The agreement and the current reference points. Phases update it; it is the first thing every
phase reads.

```markdown
# <model name>

Entry: A (endpoint <unique-name>) | B (upload) | C (no data)   ·   Backend: CLI | API
Track: one-shot | rollout (chosen from: <the user's answers in Phase 0>)
Task type: …   ·   Teacher: …   ·   Test-row teacher: … (if different)   ·   Student(s): …
Metric: llm-as-a-judge-reference-free   ·   Judge: <model>, rubric in job_description.json
Budget: $… and … iterations   ·   Spent: $…   ·   Balance at start: $…
Review thresholds: label errors ≤ …%, undecidable ≤ …%, test-set sample … rows
Run sizes: smoke … rows, first train set … rows, top-up … rows
Scope: <scope file> (input inventory, rules, open questions) · Coverage table: <file>

Phase status: 0 done · 1 done · 2 done (job description v3) · 3 done · 4 iteration 3 · 5 -
Root Dataset: <id> (agreed job description)
Test set: <Dataset id> (<n> rows; groups: <names and counts>) · flagged rows: <file>
Target: <mean of the bar-setting models> (<model>: <score>, …) · Teacher score: <run 1>, <run 2> · Noise: evaluation ±<spread>, training ±<spread or "not measured">; unstable groups: <names> · Base student: <score>
Production model: <score or "none">
Best model: <SLM id> (<score>) · Best Dataset: <id>
```

On the rollout track the header has the same lines, with these differences:

```markdown
Task type: chat-completion   ·   Teacher: …   ·   Test-scenario teacher: … (if different)   ·   User simulator: …   ·   Student(s): …
Metric: rollout-goal-reached   ·   Second signal: <metric> on the turn-by-turn test rows | none (no test rows)   ·   Judge: <model>, instructions in job_description.json
Conversation length cap: <rollouts.max_total_turns>   ·   RL in the plan: yes | no
Review thresholds: conversations with a clear error ≤ …%, not judgeable ≤ …%, test-set sample … scenarios
Run sizes: smoke … conversations, first train set … conversations, top-up … conversations
tools.py: <path> (approved <date>; a scenario can set: <parts of the state>)
Scope: <scope file> (scenario inventory, tools, policies, goal reached, open questions) · Coverage table: <file>
Test set: <Dataset id> (<n> scenarios, <m> test rows; groups: <names and counts>) · groups file: <file> · flagged scenarios: <file>
Conversations left out per evaluation: teacher <n>, <n> · base student <n>
```

### 2. Rules

The standing rules from `SKILL.md` § Rules, plus any project-specific rule the user adds
(for example "the train data must come from the spec teacher"). Write each with its date.

### 3. Lineage

One row per platform entity, so any Dataset or model can be traced back to its inputs.

```markdown
| # | Entity | Id | Parent | What it is | Cost $ | Status |
|---|---|---|---|---|---|---|
| D0 | Dataset (upload) | … | none | raw-inputs converted, draft job description | 0 | done |
| TE1 | TeacherEvaluation | … | D0 | teacher on the user's rows, job description v1, run 1 | 2.21 | 0.91 |
| SE1 | StudentEvaluation | … | D3, SLM2 | SLM2 on the test scenarios | 1.40 | 0.83 |
```

Uploads have no parent on the platform: write what they were built from in "What it is".

### 4. Ledger

One row per trained model, one section per test-set version (scores on different test sets are
not comparable). The section header repeats the target, noise and base score it is read against.

```markdown
## Ledger, test set <id> (<n> rows)
Target … · Noise: evaluation ±…, training ±… · Base … · closed = (score − base) / (target − base)

| Iteration | Hypothesis | Change | Trained on | SLM | Score | By group | closed | vs best | Cost $ | Kept |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | initial train set | relabelled 200 traces + 5,000 generated | <Dataset id> (5,200 rows; review 99%) | … | 0.74 | real 0.64 · gen 0.95 | 0.42 | best | 36 | yes |
| 2 | … | … | … | … | 0.86 | … | 0.85 | +0.12 | 180 | yes |
```

- **Hypothesis**: the failure mode the change targets, from the error analysis.
- **Change**: the one setting changed, in a few words.
- **Trained on**: the Dataset id, its train row count, and the review result of the new rows.
- **By group**: the score on each row group of the test set (`playbooks/error-analysis.md`).
- **vs best**: the score minus the best kept score. **Kept**: `yes` when the new Dataset is
  kept (better, or within the noise), `rolled back` when it is noticeably worse.
- On the rollout track, **Score** and **By group** are `rollout-goal-reached` from the model's
  rollout student evaluation, by scenario group. Add the turn-by-turn score in **Change** when
  you ran that evaluation. Give an RL model its own row, with the SLM it continued.
- Write the row when training is submitted, with its price. Fill in the scores when the student
  evaluation finishes and record the evaluation ID and cost in the lineage.

### 5. Log

Dated entries, oldest first: what was done, why, and the outcome with absolute numbers
("0.864 → 0.903", not "+0.039"). Include every user decision and its wording when it changes
the plan, and every feedback report sent, with its sentiment and a one-line summary, so a resumed
session does not send it again.

The log is the complete record, so that a message to the user can tell the work in plain words
and point here for the rest (`SKILL.md` § Talking to the user): every id, each setting and why
it changed, the price of each step, and how a problem was found and fixed. End a session's entries with **next steps**: what a later
session must do before the next job, for example a setting to raise before training.

## Resuming

Read the header's phase status. The first phase that is not done is where the work
continues. Then check the lineage for jobs still running (`references/execution/cli.md`
§ Monitor) and the ledger for a row without scores: finish those before starting anything new.
