# Job: Student Evaluation

Scores the student on a Dataset's test scenarios (`test_rollout_specs.jsonl`). The student plays
the assistant in a simulated conversation for each scenario, with a simulated user and the
Dataset's `tools.py`, and the judge decides whether the conversation reached its goal. It is the
student's counterpart of a rollout teacher evaluation (`teacher-evaluation.md` § Rollout
evaluation), and the two scores compare directly when they are run on the same Dataset with the
same user simulator, length cap and judge (`../references/configuration.md` § rollouts).

| | |
|---|---|
| **Called by** | the test-set phase, for the base student; the model-iteration phase, after every training |
| **Needs** | a Dataset with `test_rollout_specs.jsonl`. Without it the job is refused with `A student evaluation needs a Dataset with test_rollout_specs.jsonl.` |
| **Price** | the judge's tokens, one conversation per test scenario, charged as `teacher_eval_tokens` at the judge model's price (`../references/platform.md` § Billing). `--dry-run` shows them as `Teacher Evaluation Tokens`, with the judge model in brackets |

There is no smoke run: each run plays every test scenario.

## Which model is evaluated

- **With `--slm <slm-id>`:** the trained SLM's adapter. The job runs with the SLM's own config,
  so `--config` is refused; `--job-description` still replaces the Dataset's. It is refused when
  the SLM is not finished or has no LoRA adapter.
- **Without `--slm`:** the base student named in the Dataset's config (`base.student_model_name`),
  before any training. `--config` and `--job-description` both work.

`--evaluation-type` takes only `rollouts`, the default. A turn-by-turn student evaluation is not
available, and a teacher evaluation does not take a student (`teacher-evaluation.md`). The base
and the trained student's turn-by-turn scores come only from training, in `distil slm metrics`
(`train-model.md` § Pull the results).

The student is sampled at `synthgen.teacher_temperature` (default 0.7) with at most
`tuning.max_completion_length` tokens per turn, so two evaluations of one model differ.

## Step 1: Price it

```bash
distil student-evaluation create-from-dataset --dry-run --slm <slm-id> <dataset-id>
distil student-evaluation create-from-dataset --dry-run <dataset-id>     # base student
```

Add the price to the run log's spending.

## Step 2: Submit

```bash
distil student-evaluation create-from-dataset --output json --slm <slm-id> <dataset-id> | jq -r .id
distil student-evaluation create-from-dataset --output json <dataset-id> | jq -r .id   # base student
```

Record the new id in the run log's lineage, with the Dataset and the SLM. To stop it before it
finishes: `../references/execution/cli.md` § Cancel a job.

## Step 3: Wait and pull

Wait with `bash poll.sh student-evaluation <student-evaluation-id>`
(`../references/execution/cli.md` § Wait for a job). Then:

```bash
distil student-evaluation metrics --output json <student-evaluation-id>
distil student-evaluation download-predictions --file-name <run-dir>/output/predictions.jsonl <student-evaluation-id>
```

`status`, `logs`, `show`, `list` and `download-metadata` work as for a teacher evaluation, under
`distil student-evaluation`.

## Step 4: Read the output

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
