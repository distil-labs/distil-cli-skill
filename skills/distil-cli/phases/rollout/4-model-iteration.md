# Phase 4: Model Iteration (rollout track)

| | |
|---|---|
| **Input** | the best Dataset so far (the test-set Dataset in iteration 1); the best model; the findings of the last error analysis |
| **Output** | one ledger row; the best Dataset and best model updated; new findings |
| **Gate** | none: the user is not involved in the loop |
| **Uses** | `playbooks/make-rows.md`, `jobs/train-model.md`, `jobs/student-evaluation.md`, `playbooks/compare-and-decide.md`, `playbooks/error-analysis.md`, `jobs/rollout-rl.md`, `playbooks/run-log.md` |

This file is one iteration. `SKILL.md` § Phase 4 runs it again and again and owns the stop
conditions. One iteration adds simulated conversations (or, rarely, changes training), fine-tunes
the student on them, plays the test scenarios with the new model, and finds what to fix next.
Step 7, RL, runs at most once, after the iterations.

## Step 1: Scope the conversations to add

**Iteration 1, the initial train set.** Simulate the first train set (`source=rollouts`) with the
size agreed in Phase 2. Write its settings for the training data: scenarios spread over the whole
scenario inventory, every tool and every user behaviour. You may reuse lessons from the test-set
smokes (instructions that fixed unrealistic users, validator checks), but not the test set's
per-gap settings themselves: when train and test scenarios come from the same settings, the test
scenarios stop measuring anything. With traces in the Dataset, also relabel them into train rows
(`source=traces`): real conversations add the wording of real users, which simulation only
imitates. Run the two sources one after the other: the second run's parent is the Dataset the
first run made.

A run inherits its parent's config. When Phase 3 set a test-scenario teacher
(`rollouts.spec_generation_model_name`), set it back to the agreed teacher in the first train
run, so that test and train scenarios come from different writers.

**Later iterations.** Take the largest finding from the last error analysis that conversations
can fix, and write the hypothesis in one sentence ("the train conversations have no user who
gives a wrong order number first and corrects it later"). Choose **one** change, usually a new
kind of scenario for the missing situation, or a corrected instruction that taught something
wrong. A top-up teaches whatever its conversations have in common, not only the behaviour you
meant, so include look-alikes: scenarios that start the same way but need the other action, so
only the deciding fact separates them. Step 5 then checks both sides. To score the targeted
group, tag it before training (`references/group-scoring.md` § 3).

**When the teacher fails the situation itself.** Simulated conversations are the teacher's own
answers. If the teacher's rollout evaluation shows it failing the kind of scenario you want to
teach, more conversations of that kind teach its mistake. Fix what the teacher is told (the
data-making instructions) or move to a stronger teacher (`playbooks/make-rows.md` § A stronger
teacher: switch when it fits the budget, ask when it does not), before adding rows.

Where new rows come from: rollout simulation, and relabelling while traces are left. Never
downloaded datasets or conversations you write (`SKILL.md` § Rules).

**A training change instead** (another student, more epochs) only when the error analysis points
at capacity: the teacher reaches the goal, the student's failures have no pattern, and the gap to
the teacher is small. It trains on the best Dataset; Steps 2 and 3 become one training run.

## Step 2: Make the conversations

Run `playbooks/make-rows.md` with split `train`, the source from Step 1, the **best Dataset** as
parent, and the size from Phase 2: the full first-train-set size in iteration 1, the top-up size
from iteration 2 on. The new Dataset holds the old train rows and the new ones, the scenarios
they were played from (`train_rollout_specs.jsonl`), and the same test scenarios.

## Step 3: Train

Fine-tune on the new Dataset (`jobs/train-model.md`) with the best model's training settings
(defaults in iteration 1). Price it first: the price grows with the train set. Training reads the
turn-by-turn rows, one for each assistant turn of each conversation.

Read the second signal the training reports for the base and the tuned student: the metric named
in the run log header, on the turn-by-turn test rows. A tuned score at or below the base score
means the training run is broken, and there is no point in playing the test scenarios with it.
Do not write these into the header's base score: on this track that is the base student's
`rollout-goal-reached` from Phase 3. When the test split has no rows (Phase 3 recorded it), the
training reports no scores: go straight to Step 4.

**A range of students** (Phase 2): in iteration 1, train each student. From iteration 2, continue
with the best one by `rollout-goal-reached`; when two are within the noise, the smaller one.

## Step 4: Play the test scenarios

Run a rollout student evaluation of the new SLM on the Dataset it was trained on
(`jobs/student-evaluation.md`). Price it first. Its score is `rollout-goal-reached`, the primary
metric. Count the scenarios with no line in the predictions, which are the conversations left
out because a simulator failed. Compare the count with the ones Phase 3 recorded: it varies a
little from run to run, and a jump means something other than the model changed.

**Noise.** Two evaluations of one SLM differ, because each plays the scenarios again with new
simulated users. The Phase 3 teacher evaluations measured that spread for the teacher. The first
time a decision is close, evaluate the same SLM a second time before you retrain anything: it is
cheaper than a training run and often settles the question. The training noise is separate
(`playbooks/compare-and-decide.md` § Noise): when the budget allows, train the first model twice
with different `random_seed` values.

## Step 5: Compare and decide

Fill the model's ledger row with `rollout-goal-reached`, overall and per scenario group, and the
turn-by-turn score. Then decide whether to keep the new Dataset with
`playbooks/compare-and-decide.md`, reading:

- the scenario group the change aimed at, and the look-alike scenarios that should keep their
  outcome;
- the user's own scenarios, which show what production will see;
- the overall score.

## Step 6: Error analysis

Run `playbooks/error-analysis.md` on the student evaluation's predictions. Read the failed
conversations, not only the counts, and for each find the first turn where the model went wrong:
a missing question, a tool call with a wrong argument, an action claimed but not made, a policy
skipped. Compare with the teacher's conversation on the same scenario. Check the targeted group
first, then the scenarios fixed and broken against the best model, and the failure modes left.
The findings scope the next iteration.

## Step 7: RL (optional, once)

Run this step when all of these hold: the plan includes RL (Phase 2), the iterations have stopped
on a plateau or on the budget for rows, and the best model is still below the target by more than
the noise.

1. Train with rollout RL on the **best Dataset**, continuing the **best SLM**
   (`jobs/rollout-rl.md`). Use the best Dataset also when it is newer than the best SLM. The
   student plays the Dataset's train scenarios itself, a reward judge scores each conversation,
   and the adapter learns from the scores. The only instructions the reward judge reads are
   `rollout_rl.llm_reward_function`, not the agreed judge instructions. Keep the built-in reward
   function when "goal reached" needs no project rules. Otherwise write your own from the agreed
   judge instructions, so that RL rewards what the test set measures, and ask in it for one
   number from 0 to 1.
2. Run a rollout student evaluation of the RL SLM (Step 4). Training reports no turn-by-turn
   scores for it; when the comparison needs the second signal, run a turn-by-turn student
   evaluation of it as well (`jobs/student-evaluation.md`).
3. Compare it with the SLM it continued (`playbooks/compare-and-decide.md`). RL can lower the
   score as well as raise it, and its runs differ more from one another than fine-tuning runs
   do. Keep the RL SLM as the best model only when it is better by more than the noise; evaluate
   both a second time when it is close.

RL is the last training step. A new fine-tuning run starts from the base student again, so
conversations added after RL do not build on the RL model. When the model is still below the
target after RL, stop and report (`SKILL.md` § Phase 4).

## Record

The ledger row, the lineage rows (the Dataset, the SLM, each student evaluation, the RL SLM), the
findings, the spending. `SKILL.md` § Phase 4 then checks the stop conditions.
