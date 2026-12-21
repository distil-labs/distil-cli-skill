# Job: Student Evaluation

Scores the student, the base student or a trained SLM, on a Dataset's test set without training
anything. It writes a StudentEvaluation with the scores and the predictions; the Dataset and the
SLM are unchanged. `--evaluation-type` on `create-from-dataset` picks what the student is scored
on:

- **`turn-by-turn`, the default:** the test rows (`test.jsonl`), one assistant turn at a time,
  with the project's metrics. It is the same evaluation that training runs after it trains
  (`train-model.md` § Pull the results), so its scores compare directly with the scores training
  reports and with a turn-by-turn teacher evaluation on the same Dataset.
- **`rollouts`:** the test scenarios (`test_rollout_specs.jsonl`). The student plays the
  assistant in a simulated conversation for each scenario, with a simulated user and the
  Dataset's `tools.py`, and the judge decides whether the conversation reached its goal. It is
  the student's counterpart of a rollout teacher evaluation (`teacher-evaluation.md` § Rollout
  evaluation), and the two scores compare directly when they are run on the same Dataset with
  the same user simulator, length cap and judge (`../references/configuration.md` § rollouts).

The rollout track scores every model with `rollouts`; its phases call it a rollout student
evaluation. Always pass `--evaluation-type` explicitly, so the command does not depend on the
default. If the CLI refuses `turn-by-turn` as a value of `--evaluation-type`, run
`distil update`.

| | |
|---|---|
| **Called by** | the test-set phase, for the base student; the model-iteration phase, after every training; `../playbooks/compare-and-decide.md`, for a second evaluation of a trained model |
| **Needs** | turn-by-turn: a Dataset with test rows, refused otherwise with `A turn-by-turn student evaluation needs a Dataset with test.jsonl or turn_by_turn_test.jsonl.` Rollouts: a Dataset with `test_rollout_specs.jsonl`, refused otherwise with `A rollout student evaluation needs a Dataset with test_rollout_specs.jsonl.` |
| **Price** | the judge's tokens, charged as `teacher_eval_tokens` at the judge model's price (`../references/billing.md`): the tokens in the test set for turn-by-turn, one conversation per test scenario for rollouts. `--dry-run` shows them as `Teacher Evaluation Tokens`, with the judge model in brackets |

There is no smoke run: each run scores every test row or plays every test scenario.

## Which model is evaluated

- **With `--slm <slm-id>`:** the trained SLM's adapter. The job runs with the SLM's own config,
  so `--config` is refused; `--job-description` still replaces the Dataset's. It is refused when
  the SLM is not finished or has no LoRA adapter.
- **Without `--slm`:** the base student named in the Dataset's config (`base.student_model_name`),
  before any training. `--config` and `--job-description` both work.

A teacher evaluation does not take a student (`teacher-evaluation.md`).

The student is sampled at `synthgen.teacher_temperature` (default 0.7) with at most
`tuning.max_completion_length` tokens per turn, so two evaluations of one model differ.

## Step 1: Price it

```bash
distil student-evaluation create-from-dataset --dry-run --evaluation-type <type> --slm <slm-id> <dataset-id>
distil student-evaluation create-from-dataset --dry-run --evaluation-type <type> <dataset-id>     # base student
```

`<type>` is `turn-by-turn` or `rollouts`. The two types are priced differently, so price the type
you will submit. Add the price to the run log's spending.

## Step 2: Submit

```bash
distil student-evaluation create-from-dataset --output json --evaluation-type <type> --slm <slm-id> <dataset-id> | jq -r .id
distil student-evaluation create-from-dataset --output json --evaluation-type <type> <dataset-id> | jq -r .id   # base student
```

Record the new id in the run log's lineage, with the Dataset, the SLM and the type. To stop it
before it finishes: `../references/execution/cli.md` § Cancel a job.

## Step 3: Wait and pull

Wait with `bash poll.sh student-evaluation <student-evaluation-id>`
(`../references/execution/cli.md` § Wait for a job). Then:

```bash
distil student-evaluation metrics --output json <student-evaluation-id>
distil student-evaluation download-predictions --file-name <run-dir>/output/predictions.jsonl <student-evaluation-id>
```

`status`, `logs`, `show`, `list` and `download-metadata` work as for a teacher evaluation, under
`distil student-evaluation`. `show` and `list` print each evaluation's type.

## Step 4: Read the output of a turn-by-turn evaluation

- **The score.** `student_performance` maps each metric name to a score from 0 to 1, as
  training's `tuned_model_performance` does. A metric the run did not compute is `null`, not
  absent. Read the project's primary metric from the run log header
  (`../references/evaluation-metrics.md` § Primary metric per task), or run the project's own
  scorer on the predictions file when the metric is the user's.
- **The predictions.** One line per assistant turn of a test row, with `prompt` (the row's
  messages up to that turn), `completion` (the reference), `prediction` and that turn's score
  under each metric name, in the format of training's
  predictions. Without `--slm` they are the base student's per-row predictions, which training
  does not give.

## Step 4: Read the output of a rollout evaluation

- **The score.** `student_performance` is `{"rollout-goal-reached": <0..1>}`: the share of
  conversations in which the judge found the goal reached.
- **The predictions.** One line per judged conversation:
  - `rollout`: the scenario it was played from (`rollout.spec`), the conversation
    (`rollout.conversation_history`) and how it ended (`rollout.termination_reason`);
  - `judge-input` and `judge-output`: what the judge read and its reply. The judge replies with a
    score and no explanation; reasons are there only when the judge model is a reasoning model;
  - the conversation's `rollout-goal-reached` score. A judge reply without a readable score
    counts as 0.

  Scores per scenario group are computed from these lines: match each line to its group on the
  scenario's `rollout_specific_user_instructions`.
- **Conversations left out.** A conversation in which the user simulator failed or the tools'
  code could not run (`../references/rollout-specs.md` § What a played scenario returns) is left
  out of the score and of the predictions, since the failure is not the model's. One the model
  failed in, or that reached the length cap, is judged like any other. The number left out is the
  number of test scenarios minus the lines in the predictions. It differs a little from run to
  run; a number far above the teacher's evaluation on the same Dataset means the model sends
  calls the tools' code cannot survive, or something other than the model changed.
