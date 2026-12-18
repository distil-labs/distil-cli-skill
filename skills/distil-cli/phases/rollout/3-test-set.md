# Phase 3: Test Set (rollout track)

| | |
|---|---|
| **Input** | the scope and its scenario inventory (Phase 1); the agreement, the agreed job description and the root Dataset (Phase 2) |
| **Output** | the agreed test-set Dataset with its test scenarios; the scenario groups; the target, the noise, the base student's score, the production baseline |
| **Gate** | the user approves any expansion, and agrees to the test scenarios |
| **Uses** | `references/rollout-specs.md`, `playbooks/make-rows.md`, `playbooks/target-and-noise.md`, `jobs/create-dataset.md`, `jobs/teacher-evaluation.md`, `jobs/student-evaluation.md` |

## Goal

A set of test scenarios that covers the scope found in Phases 1 and 2. On this track the test set is `test_rollout_specs.jsonl`: one rollout spec per
scenario, each saying who the user is and what they want, the system prompt, the starting state
of the data behind the tools, and optionally the criteria the judge checks
(`references/rollout-specs.md`). A model is scored by playing every scenario as the assistant.
Every verdict in the project is read on these scenarios, so a kind of conversation they lack
cannot be measured.

The test scenarios start from the user's own: evaluation sets, written cases, the conversations
they test by hand. Generated scenarios are added only for the gaps that the coverage check below
finds. With no scenarios from the user, follow § No scenarios from the user.

## Step 1: Take stock, and make the test rows from traces

The test-set Dataset starts as the root Dataset. With Entry B it already holds the user's
labelled rows in `test.jsonl`: they are turn-by-turn test rows, the second signal, like the
relabelled traces below. Two more things can be in it:

1. **The user's scenarios.** The root Dataset holds them as `test_rollout_specs.jsonl`, written
   from the agreed task description (`references/rollout-specs.md` § Writing a scenario): the
   user's side in the user instructions, the records the scenario needs in `initial_state`, and
   what the user said must happen in the evaluation criteria. That is a change of format, so
   they hold nothing the user did not give. Show the user a few of them next to their originals.
2. **Traces.** When the user has traces, relabel the agreed number into the test split
   (`playbooks/make-rows.md` with source `traces`, on the root Dataset as parent). Relabelled
   traces become turn-by-turn test rows. They are real conversations, so they are the second
   signal the plan names, and they show how real users write. They do not become test
   scenarios.

Every later step of this phase runs on the Dataset this step ends with: the root Dataset, or the
relabelling run's Dataset.

**No test rows.** With no rows from the user and no traces, the test split has scenarios and no
rows. The project then has no second signal: trainings report no scores, and the deployment
check of Phase 5 has no rows to run. Record it in the run log header.

## Step 2: Check the coverage against the scope

Compare the test scenarios with the scope, item by item, and count:

- **each kind of conversation in the scenario inventory**, common and rare;
- **each tool**: how many scenarios need it, and how many need each of its errors;
- **each policy**: how many scenarios put it under pressure, for example a user who asks to skip a
  confirmation;
- **each user behaviour** in the inventory: vague, changing their mind, two requests in one;
- **out-of-scope requests**: how many scenarios, and of which kinds.

A gap is an item with no scenarios, or with too few to show a difference between two models
(fewer than about 15–20). Write the coverage table into the run log, gaps included.

## Step 3: Propose the expansion to the user

Present the coverage table and the gaps, and for each gap how to fill it and roughly how many
scenarios:

- **scenarios the user writes or dictates**, when the gap is a case they know well. These can
  carry evaluation criteria;
- **generated scenarios** otherwise. A generated scenario has no criteria of its own, so the judge
  checks it against the user's goal and the judge instructions alone. A generated scenario also
  brings test rows: the conversation the teacher played on it.

Include the price. The test set should end with 100 to 300 scenarios: more narrow the noise, but
every evaluation plays each one as a whole conversation. If the user considers their own
scenarios the gold standard and does not want generated ones, keep the set as it is and record
the gaps as known blind spots.

◆ The user approves the expansion, or declines it.

## Step 4: Fill the gaps

Run `playbooks/make-rows.md` on the test split with source `rollouts`. Each gap gets its own
settings, written for that kind of conversation. Do not reuse one general set of settings across
the gaps, and later do not generate the training conversations with the same settings (Phase 4
writes its own). The run adds the new scenarios to `test_rollout_specs.jsonl`, and the
conversations the teacher played on them as test rows.

A run into the test split is reviewed for its scenarios, not for the teacher's conversations
(`playbooks/make-rows.md` § Source `rollouts`: the settings that decide quality, paragraph
"The test split"): a scenario with a goal the tools
cannot reach, or with records that contradict the user's story, fails every model and measures
nothing. The full run's review must pass before the test scenarios go to the user. If the reviews
keep failing after the settings are settled, the teacher is the limit: propose a stronger
test-scenario teacher to the user.

Scenarios a user writes for a gap are added by an upload: download the test-set Dataset, add the
scenarios to `test_rollout_specs.jsonl`, run `init_state` on each, and upload
(`jobs/create-dataset.md`).

Record the scenario groups: the user's scenarios, and one group per filled gap. Keep a file in
the project directory that gives the group of every scenario, keyed by the scenario's
`rollout_specific_user_instructions`: every evaluation returns each conversation with its
scenario, so scores per group are computed with this file. Scores are reported per group, because
the user's scenarios usually track production best, and a group every model passes measures
nothing. List the scenarios the review flagged as debatable in the flagged-rows file.

## Step 5: Agreement, target and noise

Before the gate, run `init_state` of `tools.py` on every scenario's `initial_state` in plain
Python, and repair or remove the ones it fails on. The platform makes this check only for the
scenarios it generates.

Present to the user: the final coverage table, the scenario groups with their sizes, the known
blind spots, and a sample of the generated scenarios of each gap with the conversation played on
each.

◆ The user agrees to the test scenarios. Once agreed, they are not changed, and neither are the
test rows, except as § Changing the test set later describes. Then, on the agreed test-set
Dataset, run `playbooks/target-and-noise.md` with rollout evaluations
(`jobs/teacher-evaluation.md` § Rollout evaluation):

- two evaluations with the agreed teacher. Their spread, overall and per scenario group, is the
  **evaluation noise**. A scenario is played again in every evaluation, with a new simulated user
  each time, so expect more noise than on the one-shot track;
- one evaluation with each of one to three other strong models. The **target** is their mean;
- one evaluation with the production model, if there is one. That is the **baseline**, a floor
  the student must clear before it is served.

Then run one rollout student evaluation without an SLM (`jobs/student-evaluation.md`), once
for each student in the plan. That is the **base student's score**: what the student does before any
training. Training does not report it on this track, so it is measured here.

For each evaluation, count the scenarios that have no line in the predictions: those
conversations were left out because the user simulator failed or the tools' code could not run.
Record the count: later evaluations are compared with it. More than a few means a scenario's
`initial_state` or `tools.py` is wrong. Both are agreed, so bring the problem to the user, change
what they agree to, and run this step again.

Present the target, the evaluation noise (and any unstable group), the baseline and the base
student's score to the user.

## No scenarios from the user

When the user brought no scenarios, every item of the scope is a gap, and Steps 2 to 4 fill them
all with generated scenarios. Four things keep such a test set a measure:

- **A different teacher from training.** Write the test scenarios with a test-scenario teacher
  other than the agreed teacher, which later writes the training scenarios
  (`rollouts.spec_generation_model_name`). Otherwise the train and test scenarios come from one
  writer and resemble each other more than production resembles either. Record which teacher
  wrote them.
- **The user checks a sample.** Before the agreement in Step 5, show the user about 20 generated scenarios with
  the conversations played on them, spread over the scenario inventory. Ask which users
  production would never see and which goals make no sense. When several share a cause, fix the
  settings that made them and generate again. The scenarios the user checked are their own
  group. Where later phases read the user's own scenarios, read this group.
- **Start small.** The first round is a smoke run: a few scenarios per kind, enough for the
  user's sample. Expect the first rounds to find errors. Grow the test set to its full size only
  when a round passes.
- **Keep the first train set small too.** Iteration 1 trains on the low end of the agreed size.
  A first model trained quickly shows its errors early, and the error analysis often finds kinds
  of conversation the user's description left out.

Record in the run log that the test scenarios are generated, as a known limitation, and say so
with every score you report. Ask the user for a handful of their own scenarios whenever they can
give them: even ten change what the scores are worth.

## Changing the test set later

New gaps can show up later: in an error analysis (Phase 4), in the final evaluation (Phase 5), or
when the user describes conversations that were not in the inventory. Add the new kinds to the
scope, run Steps 2–4 again for them, and ask the user before you change the test scenarios. A
new test set makes every earlier score incomparable, so it is the user's decision.

When the user agrees, build the new version on a Dataset that carries the current train rows and
train scenarios: expand the best Dataset, or download it, change `test_rollout_specs.jsonl` and
upload it. Then re-run Step 5. Score the best model on the new set with a rollout student
evaluation (`jobs/student-evaluation.md`), which needs no retraining, and start a new ledger section.

**A changed judging rule.** When the user reads a conversation and disagrees with the judge's
verdict, the judge instructions leave something open. Write the rule into the job description
first (`llm_as_a_judge_instructions`, and `task_description` when the assistant's behaviour is
affected), as a new version recorded in the run log, and agree it with the user as above. When
the disagreement is about one scenario alone, add an evaluation criterion to that scenario
instead. A scenario carries its own copy of the task description, and every evaluation and rollout RL
run plays that copy. So after a change to `task_description`, write
`assistant_spec.system_prompt` and `task_specific_user_instructions` again in every test and
train scenario and upload the files (`references/rollout-specs.md` § Writing a scenario). Either
change makes earlier scores incomparable: re-run Step 5, score the best model again, and start a
new ledger section. Train conversations made under the old rule still teach it, and their
turn-by-turn rows keep the old system prompt. When the rule changes what the assistant should
do, the next iteration first drops the train conversations the rule applies to, with their
scenarios and turn-by-turn rows (`playbooks/make-rows.md`), then adds conversations made under
the new `task_description`.

## Record

The test-set Dataset id, the coverage table, the scenario groups and the file that maps scenarios
to them, the flagged-rows file, the target, the noise, the base student's score, the
baseline, the number of conversations each evaluation left out, and whether the test split has
rows. Mark Phase 3 done.
