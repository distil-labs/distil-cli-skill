# The Platform

How the platform behaves. The commands are in `execution/cli.md`.

## Entities and jobs

Five entities carry the data, and each is created either from files you supply or by running a
job over the entity before it:

```
PreparedTraces ─► Dataset ─► Dataset ─► Dataset … ─┬─► TeacherEvaluation
 (traces.jsonl)    (traces,   (one expand            ├─► SLM ─► Deployment
                   no rows)    operation each)       └─► StudentEvaluation (with or without an SLM)
```

- A **PreparedTraces** holds one `traces.jsonl` and nothing else. It is uploaded, or created
  from an inference endpoint's records. It runs no job.
- A **Dataset** holds `config.yaml`, `job_description.json`, `train.jsonl`, `test.jsonl` and
  `traces.jsonl`; any data file can be empty. It can also hold `tools.py` and the scenario
  files `test_rollout_specs.jsonl` and `train_rollout_specs.jsonl`, and the platform adds the
  turn-by-turn rows it makes from the two splits (`data-preparation/overview.md` § The Dataset
  directory lists every file). It is created in three ways, recorded in its `operation`:
  - `direct_upload`: the files on disk, any subset of the data files. No job runs. It is the
    only way to add `tools.py` or scenarios you wrote.
  - `from_prepared_traces`: a PreparedTraces plus a config and a job description. The traces
    are copied, train and test are empty. No job runs.
  - an **expand operation** on a parent Dataset, one of `relabel_traces_train`,
    `relabel_traces_test`, `generate_synthetic_data_train`, `generate_synthetic_data_test`,
    `rollout_simulation_train`, `rollout_simulation_test`. A job runs and writes a complete new
    Dataset; the parent is unchanged.
- A **TeacherEvaluation** and an **SLM** are created from any Dataset; the SLM is trained on
  its `train.jsonl` and scored on its `test.jsonl`.
- A **StudentEvaluation** is created from a Dataset and, optionally, an SLM: it scores the
  SLM's adapter, or the base student in the Dataset's config when no SLM is given. A turn-by-turn
  one scores it on the Dataset's `test.jsonl`, as training does; a rollout one plays the test
  scenarios with it and scores whether each conversation reached its goal.

A Dataset has at most one parent (`parent_prepared_traces_id` or `parent_dataset_id`), so a
project is a chain of Datasets, each one expand away from the previous. Every later command
needs the ids: record each one in the run log as it is created.

An uploaded PreparedTraces, an uploaded Dataset and a Dataset from traces run no job: they exist
only once the create has succeeded, their status is `JOB_SUCCESS` as soon as the create
returns, and their logs are empty. A Dataset made by an expand has a job behind it, and its
status says how the job is going.

## The expand operations

Each operation reads one Dataset and writes a new one with rows added to one split:

| Operation | Reads from the parent | What the new Dataset adds |
|---|---|---|
| `relabel_traces_test` | `trace_processing.num_test_relabelled` traces | relabelled rows in `test.jsonl` |
| `relabel_traces_train` | `trace_processing.num_train_relabelled` traces | relabelled rows in `train.jsonl` |
| `generate_synthetic_data_test` | the `test.jsonl` rows as examples, traces as context | `synthgen.test_generation_target` synthetic rows in `test.jsonl` |
| `generate_synthetic_data_train` | the `train.jsonl` rows as examples, traces as context | `synthgen.train_generation_target` synthetic rows in `train.jsonl` |
| `rollout_simulation_test` | `tools.py`, the `test.jsonl` rows as examples | `synthgen.test_generation_target` simulated conversations in `test.jsonl`, and their scenarios in `test_rollout_specs.jsonl` |
| `rollout_simulation_train` | `tools.py`, the `train.jsonl` rows as examples | `synthgen.train_generation_target` simulated conversations in `train.jsonl`, and their scenarios in `train_rollout_specs.jsonl` |

Every expand copies the rest of the parent to the new Dataset unchanged: the other split, the
config and the job description (unless overridden), `tools.py`, `tools_data/` and both scenario files. Rollout
simulation reads no traces and leaves them in the Dataset. Four rules apply to relabelling and
generation:

- **Each expand removes the traces it used.** A trace is used at most once along a chain, so
  test and train never come from the same trace, and the trace pool shrinks with every expand.
- **Relabelling needs the traces it is asked for.** The job fails when the Dataset holds fewer
  distinct traces than `num_{split}_relabelled`. Fewer rows than traces can
  come out, because filtering and schema checks drop some; zero rows is still a success.
- **Generation uses traces as context when there are enough.** With
  `synthgen.use_traces_as_context: true` (the default) and a target of T rows, the job takes
  `T + min(T, 1000)` traces as context, or all that are left, and removes them. With fewer than
  `min(T / 4, 10)` traces it logs a warning, generates without context and leaves the traces
  alone. The split's existing rows are the examples; an empty split generates zero-shot.
- **The result is validated before it is written.** A new Dataset that breaks a dataset rule
  (`data-preparation/overview.md` § Validation rules) fails the expand.

Generation also drops new rows that duplicate rows already in the split
(`synthgen.validation_similarity_threshold`) or any row of the other split. The other split and
the config and job description are carried over with the same content. Relabelling writes
`traces.jsonl` back in `openai_messages` form without the system prompts, unless
`base.variable_system_prompt` is on (`variable-system-prompts.md`). Nothing in a row says whether it was
uploaded, relabelled or generated: to tell the new rows apart, compare
against the parent Dataset, whose download is free.

## Job status

| Status | Meaning | Terminal |
|---|---|---|
| `JOB_NOT_STARTED` | accepted, not yet scheduled | no |
| `JOB_PENDING` | scheduled, waiting for compute resources to be provisioned; logs are empty | no |
| `JOB_RUNNING` | running | no |
| `JOB_SUCCESS` | finished; outputs readable | yes |
| `JOB_FAILURE` | failed | yes |
| `JOB_STOPPED` | stopped deliberately, such as cancelled (`execution/cli.md` § Cancel a job) | yes |

There is no `JOB_FAILED`. For training, `JOB_RUNNING` covers the training and the evaluation
after it, and the metrics appear only at `JOB_SUCCESS`.

Deployments report `deployment_status` and `endpoint_status` instead of `status`.

Creating a job returns its id at once, and only the status says how the job is going. How long
a job takes depends on the size of the data and the problem.

So submit, then wait with the one polling loop (`execution/cli.md` § Wait for a job), which
stops itself after a few minutes. Run it again between other work and tell the user where the
job is, rather than blocking on one long wait.

When a job fails, its log holds the cause, but not always at the end. A crash often ends
with a second, unrelated error, so an out-of-memory failure can finish with a pickling error
thousands of characters after the `OutOfMemoryError` that caused it. Search the log for the
first error, rather than reading the last one.

A failed job produces no output, so no Dataset rows, metrics or verdict come from it. Fix the
cause and submit again: the retry is a new entity from the same parent. Config and job
description are readable on some failed entities and not others, so record what you submitted
rather than relying on reading it back.

A job submitted with the wrong inputs, or one that stays in `JOB_NOT_STARTED` or `JOB_PENDING`,
can be cancelled and submitted again from the same parent (`execution/cli.md` § Cancel a job).
Ask the user first. A job cancelled within 30 minutes of submitting it is refunded in full
(§ Billing) and a later cancel isn't, so catch a wrong submission early.

## Smoke runs

A smoke run is the job made small, with the same config otherwise:

- **Relabel traces smoke**: an override (§ Overrides) of
  `trace_processing.num_{split}_relabelled: 128` on the same parent.
- **Synthetic data generation smoke**: an override of `synthgen.{split}_generation_target: 128`
  on the same parent.
- **Rollout simulation smoke**: an override of `synthgen.{split}_generation_target` on the same
  parent, at the smoke size the project agreed for conversations.
- **Training smoke**: one epoch (`tuning.num_train_epochs: 1`) on a Dataset uploaded with the
  128 longest train rows and the 32 longest test rows of the Dataset to train on. The rows are
  chosen by length alone, not per class. The longest rows set peak memory, so the smoke checks
  that the full run fits.

A smoke is priced on its smaller input (§ Billing), a fraction of the full run, and the upload
for a training smoke is free. A smoke expand writes a Dataset of its own, a side branch of the
parent: the full run is submitted on the same parent, not on the smoke's child, so the smoke
never costs the full run any traces.

Never continue from a smoke's Dataset: its config carries the smoke values and, for training,
it holds a fraction of the rows. The full run, and every expand after it, is submitted on the
Dataset the smoke was made from, with the planned values. The one exception is rollout
simulation: its full run builds on the passing smoke's Dataset, keeping the smoke's reviewed
conversations and pricing from them (`../jobs/rollout-simulation.md` § Step 3).

Teacher evaluation, student evaluation and rollout RL have no smoke run.

## Overrides

A job's `config.yaml` and `job_description.json` can each be varied at submission, so an
iteration is the same parent submitted again, not a new upload: `smoke-1`, `smoke-2` and
`full-1` all point at one parent Dataset.

Two rules govern this, and both fail silently:

- **Each file is replaced whole, never merged.** Anything you do not send takes the *library
  default*, not the parent's value, and that covers individual fields as well as whole
  sections. Sending only the section you are changing reverts everything else without an
  error. So every override starts by reading the parent's file, editing one field, and sending
  it back entire. A Dataset you uploaded returns its config as uploaded, with only the fields
  that were set; a Dataset made by an expand returns every field. To change a field that is
  absent, such as `synthgen.mutators`, add it to the file you read.
- **An override reaches config and job description and nothing else.** Changing the rows means
  a new Dataset: download the parent, edit the files, upload the directory.

An expand that ran with an override writes the overridden files into the new Dataset, so every
Dataset after it inherits the change.

## Billing

Jobs that run a model are paid from one prepaid balance in US dollars. Everything else is free:
uploads, traces objects, Datasets from traces, model uploads, inference endpoints, API keys,
downloads and reads. A billed job is priced from its data and config when it is submitted, and
the balance is charged then. The charge is the estimate, not what the job ends up using. When a
job fails, its charge is refunded in full to the balance automatically, and the refund shows as
its own line on the billing page. Deployments are the exception: a failed deployment is not
refunded. A job cancelled within 30 minutes of submitting it is refunded in full the same way; a
job cancelled later isn't. A new account starts with $50 of signup credit, which expires 30 days
after signup: whatever is left of it then comes off the balance.

| Job | Usage event | Quantity | Priced by |
|---|---|---|---|
| Teacher evaluation | `teacher_eval_tokens` | The tokens in the test set | The teacher |
| Rollout teacher evaluation | `rollout_eval_tokens` | One conversation per test scenario, at the average tokens of a row | The teacher |
| Student evaluation | `teacher_eval_tokens` | The judge's tokens: the tokens in the test set | The judge model (`evaluation.llm_as_a_judge_model_name`) |
| Rollout student evaluation | `teacher_eval_tokens` | The judge's tokens: one conversation per test scenario, at the average tokens of a row | The judge model (`evaluation.llm_as_a_judge_model_name`) |
| Relabel traces, smoke or full | `relabel_tokens` | The relabelled traces times their average tokens, once per teacher in the committee | Each relabelling teacher |
| Synthetic data generation, smoke or full | `synth_data_tokens` | The generation target times the average tokens of a row | The teacher |
| Rollout simulation, smoke or full | `synth_data_tokens` | Two conversations per conversation in the generation target, at the average tokens of a row, for each model that takes part: the teacher (assistant and scenario writer), the user model, and the judge when `synthgen.validation_instructions` is set | Each of those models' synthetic data generation price |
| Model training, smoke or full | `sft_training_tokens`, `rl_training_tokens` | The train set's tokens times the epochs, split by `tuning.rlvr_dataset_size` | The student's tier |
| Rollout RL training | `rl_training_tokens`, `teacher_eval_tokens` | One conversation per train scenario, at the average tokens of a row, once for each event; not multiplied by `num_generations` or epochs | The student's tier; the reward judge (`rollout_rl.judge_model_name`) |
| Deployment | `deployment_created` | 1 | The student's tier |

Every teacher value has its own price, and every student is in the `low`, `medium` or `high`
tier. The teacher choice moves the price of every expand after it, and the student choice the
price of training and deployment. Prices in USD.

A thinking variant at a higher reasoning effort writes more tokens, so it costs 2 or 4 times as
much as the same model at its lowest effort. `--dry-run` shows this as the tokens counted 2 or 4
times, priced as the model behind the value: `zai.glm-5.3-high-thinking` on a 2M-token test set
is 8,000,000 tokens of `zai.glm-5.3` at $7.40, the `zai.glm-5.3-low-thinking` price.

Open-weight teachers:

| Teacher | Teacher evaluation per 1M tok | Rollout teacher evaluation per 1M tok | Relabel traces per 1M tok, per teacher | Synthetic data generation per 1M tok |
|---|---|---|---|---|
| `openai.gpt-oss-120b` | $0.63 | $2.20 | $1.50 | $1.80 |
| `openai.gpt-oss-120b-thinking` | $1.26 | $4.40 | $3.00 | $3.60 |
| `nvidia.nemotron-3.5-super-vl` | $0.95 | $3.20 | $2.20 | $2.60 |
| `nvidia.nemotron-3.5-super-vl-thinking` | $1.90 | $6.40 | $4.40 | $5.20 |
| `zai.glm-5.3-flash-low-thinking` | $0.95 | $3.20 | $2.20 | $2.60 |
| `zai.glm-5.3-flash-high-thinking` | $3.80 | $12.80 | $8.80 | $10.40 |
| `zai.glm-5.3-low-thinking` | $7.40 | $25.00 | $17.00 | $20.00 |
| `zai.glm-5.3-high-thinking` | $29.60 | $100.00 | $68.00 | $80.00 |
| `Qwen3.8-2.4T-A95B-minimal-thinking` | $12.00 | $40.00 | $28.00 | $32.00 |
| `Qwen3.8-2.4T-A95B-medium-thinking` | $24.00 | $80.00 | $56.00 | $64.00 |
| `moonshotai.kimi-k3.1-pro` | $16.00 | $56.00 | $36.00 | $48.00 |
| `moonshotai.kimi-k3.1-pro-low-thinking` | $16.00 | $56.00 | $36.00 | $48.00 |
| `moonshotai.kimi-k3.1-pro-max-thinking` | $64.00 | $224.00 | $144.00 | $192.00 |
| `moonshotai.kimi-k3` | $24.00 | $84.00 | $54.00 | $72.00 |
| `moonshotai.kimi-k3-low-thinking` | $24.00 | $84.00 | $54.00 | $72.00 |
| `moonshotai.kimi-k3-max-thinking` | $96.00 | $336.00 | $216.00 | $288.00 |

Proprietary teachers run teacher evaluation only (`model-catalog.md` § Teacher models):

| Teacher | Teacher evaluation per 1M tok | Rollout teacher evaluation per 1M tok |
|---|---|---|
| `openai.gpt-6-luna` | $0.80 | $2.80 |
| `openai.gpt-6-luna-thinking` | $3.20 | $11.20 |
| `google.gemini-3.1-flash-lite` | $2.30 | $8.00 |
| `openai.gpt-5-mini` | $2.80 | $10.00 |
| `google.gemini-3.5-flash-lite` | $3.40 | $13.00 |
| `google.gemini-3.5-flash-lite-thinking` | $13.60 | $52.00 |
| `google.gemini-3.6-flash` | $6.00 | $21.00 |
| `google.gemini-3.6-flash-thinking` | $24.00 | $84.00 |
| `google.gemini-3.7-flash` | $6.00 | $21.00 |
| `google.gemini-3.7-flash-thinking` | $24.00 | $84.00 |
| `google.gemini-3.8-flash` | $6.60 | $24.00 |
| `google.gemini-3.8-flash-thinking` | $26.40 | $96.00 |
| `openai.gpt-6.1-terra` | $8.00 | $28.00 |
| `openai.gpt-6.1-terra-thinking` | $32.00 | $112.00 |
| `google.gemini-3.5-flash` | $14.00 | $48.00 |
| `google.gemini-3.5-flash-thinking` | $56.00 | $192.00 |
| `anthropic.claude-sonnet-5-5` | $16.00 | $56.00 |
| `anthropic.claude-sonnet-5-5-thinking` | $64.00 | $224.00 |
| `openai.gpt-6.1-sol` | $16.00 | $56.00 |
| `openai.gpt-6.1-sol-medium-thinking` | $32.00 | $112.00 |
| `openai.gpt-6.1-sol-thinking` | $64.00 | $224.00 |
| `openai.gpt-6.2-sol` | $16.00 | $56.00 |
| `openai.gpt-6.2-sol-thinking` | $64.00 | $224.00 |
| `google.gemini-3.1-pro-preview-thinking` | $36.00 | $128.00 |
| `openai.gpt-5.2` | $20.00 | $70.00 |
| `openai.gpt-5.2-thinking` | $40.00 | $140.00 |
| `anthropic.claude-opus-5-5` | $32.00 | $120.00 |
| `anthropic.claude-opus-5-5-thinking` | $128.00 | $480.00 |

Students:

| Tier | SFT training per 1M tok × epochs | RLVR training per 1M tok × epochs | Deployment | Students |
|---|---|---|---|---|
| `low` | $0.10 | $0.60 | $5.00 | `Qwen3.5-0.8B`, `Llama-3.2-1B-Instruct`, `Qwen3-0.6B`, `LFM2-350M`, `LFM2.5-350M`, `functiongemma-270m-it`, `gemma-3-270m-it`, `gemma-3-1b-it`, `SmolLM2-135M-Instruct` |
| `medium` | $0.25 | $1.50 | $5.00 | `Qwen3.5-4B`, `Qwen3.5-4B-flexible-chat-template`, `Qwen3.5-2B`, `Llama-3.2-3B-Instruct`, `Qwen3-1.7B`, `Qwen3-4B-Instruct-2507`, `LFM2-1.2B`, `LFM2-2.6B`, `LFM2.5-1.2B-Instruct`, `gemma-4-E2B-it`, `gemma-3-4b-it`, `SmolLM2-1.7B-Instruct`, `LFM3-1.7B` |
| `high` | $0.50 | $3.00 | $5.00 | `Qwen3.5-9B`, `Llama-3.1-8B-Instruct`, `Qwen3-8B`, `gemma-4-E4B-it`, `Qwen3.6-35B-A3B`, `Qwen3.6-35B-A3B-flexible-chat-template`, `Qwen3.8-27B`, `Qwen3.8-27B-flexible-chat-template`, `Granite-4.2-8B`, `Nemotron-3.5-Lightning-30B-A3B`, `Qwen4-35B-A3B` |

The dry run is the source of truth: quote its price, not one worked out from these tables.

**Generation depends on the parent's rows.** Generation is priced as the target times the
average tokens of a row in the parent. A Dataset made by an expand carries the job's task
description as a system message in every row, so generating on such a parent costs much more
than generating on an uploaded Dataset with short rows. Observed: a 128-row smoke cost $0.05 on
an uploaded Dataset and $3.06 on a child of an expand, with a task description of about 25,000
characters.

**Training grows with every top-up.** Training is priced from the train set's tokens, so each
top-up raises the price of every later training run. Observed: $31, $61 and $91 for 5,000,
10,000 and 15,000 train rows.

Every submission is priced with `--dry-run` before it is submitted (`execution/cli.md`
§ Billing), and the price is compared with the balance. A dry run is free, starts nothing, and
takes the same config and job-description overrides as the real submission, so price the exact
run. Read the balance against the whole plan rather than the next submission:
a test set, a train set and a model take at least four full expand runs and a training run.
Training can only be priced once its train set exists, so before generating data, leave room
for it.

A submission the balance does not cover is refused with 402 and creates nothing:
`This job costs $12.40 and your balance doesn't cover it. Please top up to start it.` Never
submit to find out. When the price is over the balance, tell the user both numbers and ask them
to add funds on the billing page, https://app.distillabs.ai/billing. Give them the link: a
browser that `distil billing manage` opens is on the machine the agent runs on, which may not be
in front of the user.

## What each entity produces

| Entity | Metrics | Files | Config + job description |
|---|---|---|---|
| PreparedTraces | none | `traces.jsonl` | none: it holds neither |
| Dataset | train, test and traces size in bytes | every file it holds, free | free |
| TeacherEvaluation | teacher score, its predictions | none | free |
| StudentEvaluation | the student's turn-by-turn or rollout score, its predictions | none | free |
| SLM | base and tuned scores, the tuned model's predictions | model tarball | free; also the inference client |
| Deployment | none | none | none |

Metrics and files answer once that entity's own job reaches `JOB_SUCCESS`. Before that a
metrics field is null and a download names the job's state and fails. An empty split is an
empty file and reads `0` in the metrics. Config and job
description are settled at submission: a TeacherEvaluation, StudentEvaluation or SLM answers within seconds of the
create, so an override can be read back from a running job. A Dataset made by an expand
answers only once its job succeeds.

Two conditions apply on top of that table:

- **No entity scores the production model on its own.** The baseline the student must beat is
  a TeacherEvaluation on the Dataset with the production model as `base.teacher_model_name`.
- **An SLM reports both scores but only the tuned model's predictions.** The base-vs-tuned gap
  is available as numbers. A base-model failure case is not.

What the scores mean, and how to judge them: `evaluation-metrics.md`.
