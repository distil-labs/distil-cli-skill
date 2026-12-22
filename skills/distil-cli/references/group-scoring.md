# Group Scoring

Group scoring splits the test set into named groups of rows and scores each group on its own.
The platform reports one score for the whole test set, and one score can hide where a model
improved and where it broke.

Phase 3 records the test set's groups, and every error analysis scores them
(`../playbooks/error-analysis.md` Step 1): the user's rows track production better than
generated rows, so they are read apart. This file describes how. Tagging a slice (§ 3) is
optional: use it when an iteration aims at one kind of input, to see whether the change helped
that kind.

## 1. Groups

A group is a named set of test rows: the user's rows, the relabelled rows, the rows of each gap
Phase 3 filled, a slice an iteration aims at. A row can be in several groups.

On the rollout track a group is a named set of test scenarios, and everything below applies to
scenarios in place of rows.

## 2. The groups file

The groups live in a file in the project directory, not in the Dataset: the platform drops any
key a row does not need, and a predictions file carries only the row's messages. Never upload
this file. Name it in the run log header.

- **One-shot track:** `test-groups.jsonl`, the rows of `test.jsonl` as they are, each with a
  `groups` list added: `{"messages": [...], "groups": ["user-rows", "gap-refund-dates"]}`. Give the
  flagged rows the group `flagged`.
- **Rollout track:** a file that maps each scenario's
  `user_spec.rollout_specific_user_instructions` to its list of groups.

When the test set changes (a new version), write a new groups file for it.

## 3. Tagging a slice

When an iteration's hypothesis names a kind of input that is not yet a group, tag it before
training:

1. Find every test row of that kind, by reading them or by a rule you write down, and add them
   to a new group. Take the rows the best model gets right too, not only its errors: a group of
   errors alone starts at 0 and can only go up.
2. Score the best model on the group now (§ 4). This is the slice's score before the change.

After training, score the new model on the same group. Rows the change broke outside the slice
show in the error analysis's count of rows broken against the best model
(`../playbooks/error-analysis.md` Step 2). Tagging changes the groups file, not the test set.

## 4. Scoring

A predictions file has one line per assistant turn of a test row, so a row with three assistant
turns gives three lines. To find a line's row, compare the line's `prompt` with the row's
messages, leaving out system messages: the prompt is the start of its row. Compare each
message's role and text. With `base.variable_system_prompt` on, keep the system message in the
comparison (`variable-system-prompts.md`).

Copy `references/scripts/score_by_group.py` into the project directory once, and run that copy for every
model. Run it on the new model, the best model and the teacher together, so their groups line
up:

```bash
# python score_by_group.py <groups-file> <metric> <predictions-file>...
python score_by_group.py test-groups.jsonl llm-as-a-judge new.jsonl best.jsonl teacher.jsonl
new.jsonl (unmatched: 0)
  all: 0.812 (n=412)
  already-on: 0.720 (n=30)
  gap-refund-dates: 0.740 (n=50)
  user-rows: 0.860 (n=120)
best.jsonl (unmatched: 0)
  …
```

`unmatched` must be 0. When it is not, the groups file does not fit the test set the model was
scored on: build it again from that Dataset's `test.jsonl`.

Change the copy where the task needs it:

- **A metric over the whole set** (an F1 over spans or classes): compute it per group from the
  predictions, not as a mean of line scores.
- **The user's own scorer:** call it in place of reading `prediction[metric]`.
- **Rollout evaluations:** take the key from
  `rollout.spec.user_spec.rollout_specific_user_instructions`, the groups from the groups file,
  and the score from `rollout-goal-reached`. Compare only the scenarios that every file holds
  (`../jobs/student-evaluation.md` § Conversations left out).

## 5. Reading the scores

A group's score is only as precise as the group is large:

- One line moves a group of n lines by 1/n: 0.025 in a group of 40, 0.1 in a group of 10.
- Two models trained on the same Dataset with different seeds often differ by about a point
  overall, and by a few lines in every group (`evaluation-metrics.md` § Verdicts).

So read a group's change against the training noise plus a line or two. Give a small group
(fewer than about 20 lines) as counts, 12/15 → 14/15, not only as a share. When a decision rests
on a small group's change, retrain once with another seed first
(`../playbooks/compare-and-decide.md` § Noise).

## 6. Reporting

- **Ledger, By group:** every group's score with its size, the targeted slice first with its
  score before the change: `already-on 0.55 → 0.72 (30) · user-rows 0.81 (120)`.
- **Iteration log entry:** the slice's score before and after.
- **To the user, at each stop and in Phase 5:** the same per-group table, with sizes.
