# Job: Rollout RL

Trains a student with reinforcement learning on a Dataset's train scenarios
(`train_rollout_specs.jsonl`). The student plays the assistant itself, several conversations per
scenario, a reward judge scores each conversation, and the adapter learns from the scores. It
usually continues the adapter of an SLM that was fine-tuned on the same Dataset
(`train-model.md`). The conversations run under the same `rollouts` settings as an evaluation
(`../references/configuration.md` § rollouts).

| | |
|---|---|
| **Called by** | the model-iteration phase, once, after fine-tuning |
| **Needs** | a Dataset with `train_rollout_specs.jsonl`, and `tools.py` when the job description has tools |
| **Price** | `rl_training_tokens` at the student's tier, and `teacher_eval_tokens` for the reward judge, both for one conversation per train scenario (`../references/platform.md` § Billing) |

The job is refused before it is charged when the Dataset has no `train_rollout_specs.jsonl`, has
tools without `tools.py`, is a vision task, or sets `tuning.use_qlora: true`; and when the
`--continue-from` SLM is not finished, has no LoRA adapter, or was trained from another student.
So a student that trains only with QLoRA (`../references/model-catalog.md`) cannot be trained
with RL.

## Settings that control the output

The `rollout_rl` section of `config.yaml` (`../references/configuration.md` § rollout_rl):

| Setting | What it changes |
|---|---|
| `rollout_rl.llm_reward_function` | What earns which reward, as instructions to the reward judge. The default scores from 0 to 1: what the assistant did against the scenario's starting state and its evaluation criteria. Instructions of your own replace it whole. Write them from the project's judge instructions, so that RL rewards what the test scenarios measure |
| `rollout_rl.judge_model_name` | The reward judge. Choose a model that reasons. It reads the conversation and how it ended, the scenario's user description (`rollout_specific_user_instructions`), its starting state, its evaluation criteria when it has any, and `rollout_rl.llm_reward_function`. It does not read the tool definitions or the job description's `llm_as_a_judge_instructions` |
| `rollout_rl.num_generations` | Conversations the student plays per scenario; their rewards are compared with each other. A scenario on which every conversation gets the same reward teaches nothing, and conversations in which a simulator or the assistant failed are not trained on |
| `rollout_rl.learning_rate`, `rollout_rl.num_train_epochs` | How far one run moves the adapter |

## Step 1: Price it

```bash
distil slm create-from-dataset --dry-run --training-type rollout-rl \
  --continue-from <fine-tuned-slm-id> <dataset-id>
```

Add `--config <file>` when the `rollout_rl` settings differ from the Dataset's config. Add the
price to the run log's spending.

## Step 2: Submit

```bash
distil slm create-from-dataset --output json --training-type rollout-rl \
  --continue-from <fine-tuned-slm-id> <dataset-id> | jq -r .id
```

`--continue-from` is refused without `--training-type rollout-rl`. Without `--continue-from`, RL
starts from the base student. With it, training keeps the LoRA rank, alpha and target modules of
the adapter it continues, whatever `tuning` says. Record the new SLM id in the run log's lineage, with the Dataset
and the SLM it continued.

## Step 3: Wait

Wait with `bash poll.sh slm <slm-id>` (`../references/execution/cli.md` § Wait for a job).
`distil slm show` prints `Training Type` for the SLM. The job fails when it cannot train for a
long time: 50 conversations in a row that cannot be trained on, or 60 minutes without a training
step. Read the log for the first error (`../references/platform.md` § Job status).

## Step 4: Read the output

The SLM has no metrics of its own, and `distil slm download` has no model for it yet. Score it
with a rollout student evaluation (`student-evaluation.md`, `--evaluation-type rollouts
--slm <slm-id>`) and compare the result with the SLM it continued.
