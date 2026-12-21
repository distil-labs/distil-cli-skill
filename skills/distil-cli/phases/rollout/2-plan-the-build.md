# Phase 2: Plan the Build (rollout track)

| | |
|---|---|
| **Input** | the scope, the draft job description and `tools.py` (Phase 1); the user's test scenarios, if they provided any |
| **Output** | the agreement in the run log header; the agreed job description; the root Dataset that carries it and `tools.py` |
| **Gate** | the user agrees the plan, and then the job description |
| **Uses** | `references/model-catalog.md`, `references/evaluation-metrics.md`, `references/billing.md`, `references/rollout-specs.md`, `jobs/teacher-evaluation.md`, `jobs/create-dataset.md`, `jobs/rollout-rl.md` |

## Goal

Agree how the model will be built, so that Phase 4 can run without asking. Then agree the job
description with the user, after an optional sanity check with the teacher. The order is: ◆ the
user agrees the plan below, you run the sanity check with the agreed teacher, ◆ the user agrees
the job description. Present each item with your recommendation and its reason, and get the
user's answer.

## The agreement

| Item | Recommendation |
|---|---|
| **The teacher** | the catalog's default large teacher (`references/model-catalog.md` § Defaults), or the one the user names. On this track the teacher writes the scenarios and plays the assistant in the simulated conversations that become training data. Optionally a stronger **test-scenario teacher** writes the generated test scenarios. With no scenarios from the user it is required: a model that writes both the test scenarios and the training conversations is tested on its own reading of the task |
| **The user simulator** | the model that plays the user (`rollouts.user_model_name`). Use the agreed teacher, and write its name into the config: left out, the setting follows `base.teacher_model_name`, so every model evaluated as teacher would talk to a different simulated user and the scores could not be compared |
| **The length cap of a conversation** | `rollouts.max_total_turns`: the most messages one conversation may have, counting user, assistant and tool messages. The default is 16. Take the longest usual conversation from the scope, count its messages with the tool calls and results, and add a third. A conversation that reaches the cap is scored as it stands, so a cap that is too low fails good conversations |
| **The student, or a range of students** | the catalog's default student, with thinking on or off (`references/reasoning-models.md`). With a range, Phase 4 trains each student in iteration 1 and continues with the best. When RL is in the plan, do not choose a student that trains only with QLoRA (`references/model-catalog.md`): rollout RL refuses it |
| **The metric** | `rollout-goal-reached`: the share of test scenarios in which the judge finds the goal reached, from 0 to 1 (`references/evaluation-metrics.md`). The turn-by-turn scores that training reports are a second signal: they are cheap and they show a broken training run early, but they compare each turn with the teacher's turn, not with the goal. The second signal is the task's default metric on the turn-by-turn test rows (`references/evaluation-metrics.md` § Primary metric per task). The metric, the judge model, the judge instructions, the user simulator and the length cap are fixed from here on, because a change makes every earlier score incomparable |
| **RL** | whether the budget covers one rollout RL run after fine-tuning. RL starts from the best fine-tuned model and trains it on conversations it plays itself, scored by a reward judge. Plan it as an optional last step, run once, and only when fine-tuning stays below the target |
| **The budget and the time** | a budget in US dollars for everything from here on, an iteration cap, and when the user needs the model. Price what you can with dry runs (`references/billing.md`): a rollout evaluation and a rollout simulation on a Dataset that holds `tools.py` and a few scenarios (the sanity-check Dataset below, or a small upload), and a training on any Dataset with train rows. What has no Dataset yet is an estimate, and RL can be priced only once train scenarios exist: say which numbers are estimates. Training cost and time grow with the train set, so estimate the later iterations too (`jobs/train-model.md` says how to estimate training time). A rollout evaluation is priced per test scenario and runs after every training, for the teacher, the base student and each trained model, so count the evaluations as well as the data and the training. Give the wall-clock time of one iteration (simulation, training, evaluation) next to its price. Say what you will ask of the user later, and when: approving any expansion of the test scenarios and agreeing them in Phase 3, and whether to serve the model in Phase 5. Between those points the work needs nothing from them. When the budget is over the balance from Phase 0, suggest a top-up on https://app.distillabs.ai/billing. Add up the jobs' times as if they run one after another, unless the account runs several jobs at once (`references/billing.md` § Several jobs at once) |
| **The production baseline** | the production model, if there is one. It is scored on the test scenarios in Phase 3 and compared in Phase 5, and a student below it is not served |
| **The review thresholds and run sizes** | suggested starting values below; agree the actual ones |

| Threshold or size | Suggested |
|---|---|
| conversations with a clear error in a blind review | ≤ 5% |
| conversations a reviewer cannot judge | ≤ 5% |
| test scenarios | 100–300 |
| scenarios reviewed after a full run into the test split | all of them up to 50, otherwise a random 50 |
| traces relabelled into test rows, for the second signal | 100–200 conversations, when the user has traces |
| smoke run | 30–50 conversations |
| first train set | 500–1,000 conversations (plus relabelled traces, if any) |
| conversations added per iteration (top-up) | 100–300, aimed at one failure mode |

One conversation gives several training rows, one for each assistant turn, so these counts are
lower than on the one-shot track. The first train set has to cover the whole scenario inventory.
A top-up only has to teach the one failure mode the last error analysis found. The review
thresholds are higher than on the one-shot track because a conversation counts as an error when
any one of its assistant turns is wrong. A run that adds fewer conversations than the smoke size
needs no separate smoke: review all of it.

**Parallelism.** `base.llm_num_parallel_requests` is the number of conversations played at one
time. A higher value makes a simulation or an evaluation faster without changing what it returns.

## Sanity check of the job description (optional)

When the user has provided test scenarios:

1. Write them as rollout specs (`references/rollout-specs.md` § Writing a scenario), and run
   `init_state` of `tools.py` on each one's `initial_state` in plain Python. The platform does
   not make this check for scenarios you upload.
2. Upload a Dataset with the first Dataset's files, the draft job description, the config with
   the agreed models and length cap, `tools.py` with its `tools_data/`, and the scenarios as `test_rollout_specs.jsonl`
   (`jobs/create-dataset.md`).
3. Run one rollout teacher evaluation on it (`jobs/teacher-evaluation.md` § Rollout evaluation).

It checks three things at once, and it is not a tuning step:

- **`tools.py` runs.** A conversation in which the user simulator failed or the tools' code could
  not run is left out of the score and of the predictions file. Count the scenarios that have no
  line there. More than a few means `tools.py` or a scenario's `initial_state` is wrong: fix it
  before reading anything else.
- **The teacher and the judge read the description the way the user means it.** Show the user
  the score and a few conversations the judge failed, and say for each what you think the judge
  objected to. The judge returns a verdict without reasons, unless the judge model is a
  reasoning model.
- **The conversations look like production.** Show the user two or three whole conversations and
  ask what a real user would not say.

If a conversation shows that the task description or the judge instructions say something the
user did not mean, or leave out something they consider basic, the user corrects them and you run
the check once more. Every scenario carries the task description in two of its fields, so write
the scenarios again from the corrected description before you upload them again.
Do not rewrite the description scenario by scenario to raise this score.

Skip the check when the user has no scenarios. Phase 3 then generates the first ones, and the
same three checks happen there.

**A fixed production system prompt.** When production sends a system prompt that the user cannot
change, the model must be trained with that prompt, so `task_description` is that prompt word for
word. Rules the user adds or clarifies go into the data-making settings instead (Phases 3 and 4).

## Exit

The user agrees the job description. Once agreed, the job description is not changed, and
neither are the judge instructions in it, the judge model, the user simulator, the length cap,
the turn retries (`rollouts.max_turn_retries`) and `tools.py` with its `tools_data/`.

Create the **root Dataset** as one upload (`jobs/create-dataset.md`) that holds:

- the agreed job description;
- the agreed config, with these settings written out so that no later run changes them by
  accident: `evaluation.llm_as_a_judge_model_name`, `rollouts.user_model_name` and
  `rollouts.max_total_turns`;
- `tools.py`, and `tools_data/` when it has data files;
- the data the first Dataset held;
- the user's scenarios as `test_rollout_specs.jsonl`, written from the agreed task description,
  when the user provided any.

`tools.py`, `tools_data/` and the scenario files can be added to a Dataset only by an upload. So with Entry A,
download the Dataset that was created from the traces, add the files to its directory and upload
that. Every expand copies them to the new Dataset unchanged, and every later Dataset descends
from the root.

Record the agreement in the run log header, the job description's version history (each version's
change and where its rules came from), the sanity-check score if one was run, and the root Dataset
id. Mark Phase 2 done. From now on, a change to the job description or to `tools.py` is the
user's decision, because it changes what every later score measures.
