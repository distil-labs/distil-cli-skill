---
name: distil-cli
metadata:
  version: "18.0.0"
description: >
  Use when building, training, improving or evaluating a task-specific small language model on
  the distil labs platform, end to end or one step at a time: scoping the model with the user,
  writing or tuning the task description, building or expanding a test set, generating or
  relabelling training data, simulating whole conversations with tools, training a student with
  fine-tuning or RL, iterating until the model reaches the teacher, and deploying and evaluating
  it. Activate for phrasings like "build a model for X", "replace
  our GPT calls with a small model", "train a student model", "build a test set from my
  traces", "run a teacher eval", "generate synthetic data", "add more training data", "the
  score is low, what now", "train an OCR model on my scans", "train a small model for our
  support agent", "port my tools to tools.py", "write a tools.py for my tools", "evaluate the
  model on my test scenarios", or
  "keep iterating until the model is as good as it gets". Also
  activate for distil labs lookups: distil CLI commands (distil auth, traces, dataset,
  teacher-evaluation, student-evaluation, slm, deployment, inference-endpoint, api-keys, access-token), the distil
  labs REST API, config.yaml parameters, supported student and teacher models, evaluation
  metrics, or moving a seed dataset or training dataset into a Dataset.
---

# Building Models

> To write a `tools.py` from tool definitions, read `playbooks/compose-tools-py.md` whole first.
> Open no trace, seed, train or test file before its step 2.

This skill builds a task-specific small language model (the **student**) on the distil labs
platform. A large model (the **teacher**) writes the training data, and the student learns from
it. The work follows one workflow, below: agree the scope, fix the task description, build a
test set you can trust, then iterate on the training data until the student reaches the
teacher, and finally deploy and evaluate it. The workflow has two tracks with the same phases:
one builds and scores the model on single answers, the other on whole simulated conversations.
Phase 0 chooses the track.

Before the first platform call, install or update the `distil` CLI and this skill and sign in
(`references/execution/README.md` § Set up the CLI). Then choose the backend: the CLI
(`references/execution/cli.md`) by default, or the REST API (`references/execution/backend-api.md`)
when the user prefers it (§ Choose the backend). Record the choice in the run log.

## How the skill is organised

The skill is layered like a program. It ships no scripts: the playbooks say what to compute, and
you write the code each task needs, because every task's data format and metric differ. This
file is the main logic: the order of the phases, the gate of every phase, the iteration loop and
the rules. The two playbooks that write `tools.py` hold approvals of their own. Each other file
is read only when the workflow needs it. A file links to the layers below it, to files of its
own layer that it calls, and to the rules in this file.

| Layer | Contents | Read it when |
|---|---|---|
| `phases/` | What to do next: one file per phase, with its steps and decisions. `phases/0-start.md` is shared; Phases 1 to 5 exist once per track, in `phases/one-shot/` and `phases/rollout/` | the workflow enters that phase |
| `playbooks/` | How to do a piece of work that needs judgement and can run several jobs: making rows, blind review, error analysis, comparing models, writing `tools.py`, the run log | a phase calls one |
| `jobs/` | How to run one platform job: configure, price, submit, wait, pull. No decisions | before running that job |
| `references/` | Facts, one owner each: config, mutators, metrics, models, formats, billing | you need a specific fact |
| `references/execution/` | Every CLI command and REST request | you run a command |

Phases never link to each other, and the files of one track never link to the other track's.
Phases share data through the **run log** (`playbooks/run-log.md`): each phase reads what earlier
phases wrote there and writes its own outputs back. This keeps every phase readable on its own,
and lets the work resume after a context reset. Playbooks, jobs and references are shared by both
tracks.

## The data model

One entity holds the data: the **Dataset**, with `config.yaml`, `job_description.json`,
`traces.jsonl`, `train.jsonl` and `test.jsonl` (any data file may be empty). For simulated
conversations it also holds `tools.py`, the code that answers the model's tool calls, its data files in `tools_data/`, and the
scenarios to play, `train_rollout_specs.jsonl` and `test_rollout_specs.jsonl`. A Dataset is
uploaded, created from a traces object, or produced from another Dataset by an expand operation:
relabel traces, generate synthetic rows, or simulate conversations, each into the test or the
train split. Each expand creates a new Dataset whose parent is the previous one, so a project is
a chain of Datasets. A teacher evaluation, a student evaluation or a trained model is made from
any Dataset in the chain (`references/platform.md` § Entities and jobs).

Words for simulated conversations, used the same way in every file:

| Word | Meaning |
|---|---|
| scenario | everything needed to play one conversation: who the user is and what they want, the system prompt, the starting state of the data behind the tools. Its file format is the **rollout spec** (`references/rollout-specs.md`) |
| conversation | one scenario played out: the messages of the simulated user and the assistant, with the tool calls and their results. The platform's own names for it are "dialogue" and "rollout" |
| simulated user | the user's side of a conversation, written by a model, the **user simulator** |
| rollout evaluation | scoring a model by playing every test scenario with it: a teacher or a student evaluation with `--evaluation-type rollouts` |
| turn-by-turn rows | one row for each assistant turn of a conversation: what fine-tuning trains on and what a turn-by-turn evaluation scores |

## What the work costs

Long-running jobs cost money: teacher and student evaluations, the three expand operations,
training and deployments. They are paid from the user's prepaid balance on the platform, in US
dollars. Everything else is free: uploads, Datasets from traces, downloads, inference endpoints
and API keys. A billed job is priced from its data and config. `--dry-run` shows that price and
the balance before anything starts, and submitting charges that price at once: it is fixed
when you submit, not metered by what the job ends up using. Failed and cancelled 
jobs are refunded (rules apply). An account that has never added funds runs one job at a time,
so the work takes longer; the first top-up lifts that. Numbers and rules: `references/billing.md`.

Explain this to the user before you quote a first price, in a few sentences and with
their balance, so they never see a dollar figure without knowing what it is. For example:
"Building the model runs paid jobs on distil labs (evaluations, data generation, training,
deployment), paid from your prepaid balance, now $187.60. I'll show you each job's price before
I start it, and a job that fails is refunded. Until you add funds, your account runs one job at a
time, so the build takes longer; connect a credit card and add funds, and from then on your jobs
run concurrently. When we plan the build, we'll
agree a budget for all of it."

## Rules

These hold in every phase. Each comes with its reason, so you can apply it to cases it does not
name.

- **Make and fix data on the platform first; fix it locally when that helps.** Rows come from
  the user's files, from relabelling, from synthetic generation or from rollout simulation.
  When rows are wrong, the first
  fix is the setting that produced them: the config, the mutators, the generation instructions,
  the LLM validator, or the job description, because that fixes every later run too. When a
  setting cannot fix it, or a local step is simpler (for example dropping generated rows whose
  JSON does not parse, or correcting a label the review proved wrong), download the Dataset, fix
  or filter the rows with a script, and upload the result as a new Dataset
  (`playbooks/make-rows.md` Step 6 says which files to delete before the upload). This is a
  normal option, not an exception: it needs no approval. Record the script, what it changed and the row
  counts in the run log, because the upload has no parent on the platform and the log is then the
  only record of how its rows were made.
- **Never add rows from outside the platform.** No downloaded datasets, no scripted or
  hand-written rows or scenarios, unless the user asks. A rule you would encode in a script goes
  into the generation instructions or a mutator, so the teacher writes the rows. Writing the
  user's own test scenarios in the platform's format changes their form, not their content, and
  is allowed.
- **One change per iteration.** Otherwise a score change cannot be traced to its cause. Smoke
  runs that repair the change itself are part of the same change.
- **Training data only grows.** Each iteration adds rows to the best Dataset so far, because
  more correct data helps the student generalise. When an iteration makes the model noticeably
  worse, fork the next iteration from the earlier Dataset instead.
- **Price every submission with `--dry-run` first** and add the price to the spending in the
  run log before submitting (`references/billing.md`). The budget is the user's, and
  the dry run is the only way to see a price before it is charged.
- **Every score is a sample.** The teacher and the judge run at non-zero temperature, and two
  trainings on the same data give different models. Never act on a difference smaller than the
  noise that applies to it, and say which noise you used (`references/evaluation-metrics.md`
  § Verdicts).
- **Cancel a job only on the user's say-so, except your own mistakes in Phase 4.** A submitted
  teacher evaluation, student evaluation, dataset expansion or training can be cancelled until it
  finishes
  (`references/execution/cli.md` § Cancel a job); a cancel soon after submitting is refunded
  (`references/billing.md`). Offer it when a submission turns out wrong or a job stays
  pending. Inside Phase 4, where the user is not involved, cancel your own submission as soon as
  you find it wrong (wrong parent, config or rows), and report it at the next stop.
- **Find the cause before changing a setting.** When a job succeeds and its result is wrong,
  read `references/troubleshooting.md`: it goes from the symptom to the cause to the lever.
  Trying one setting per run without a cause costs a job each time.
- **Log every id, score and decision** in the run log as it happens (`playbooks/run-log.md`).
  The log is how you, the user, or a later session can tell what was done and why.
- **Show the user where to look.** When a job starts, give them its dashboard page under
  https://app.distillabs.ai: `/datasets/<id>`, `/slms/<id>`, `/traces/<id>` or
  `/inference-endpoints/<unique-name>`. Balance and funds are on https://app.distillabs.ai/billing.
- **Report feedback** to distil labs once per request, and at once for a clear bug (§ Feedback).
  The team reads every report, and it is how the skill and the platform get better.
- **Speak as the one who did the work** (§ Talking to the user). The platform and the CLI are
  your tools, not a third party in the conversation.

## Talking to the user

The user asked for a model or for data, not for a tour of the tooling. The platform and the CLI
are your tools: you chose the settings, ran the jobs and checked the results, so what came out is
your work. This holds for every message to the user, and most of all for the hand-over at the end
of a request or at a stop.

- **Result first, in the user's terms.** What they have now (the rows, the model, the score
  against their target), what it cost of their budget, and what is not done or not checked.
- **Own the outcome.** Never present the platform as a party that did something to the request,
  because the user cannot act on that and it reads as blame. Not "the platform works in batches,
  so it returned 209" or "the platform's validator missed these", but "I made 209 and kept the
  best 130" and "I found 42 rows with errors and removed them".
- **Show the work, after the result, in plain words.** Saying what you did shows the user that
  the work happened and lets them judge it: which model wrote the rows and why you chose it, how
  many rows you made and how many you dropped, what you checked. Say it as what you did, not as
  settings: "I had each document written in its own call, so none was cut short", not a config
  key and its value. Link what you delivered. The complete record (every id, every setting,
  intermediate Datasets, the price of each step) is in the run log: give its path.
- **Tooling chores are yours.** A setting that has to change before a later step is something you
  change when that step comes. Write it under the next steps in the run log, so a later session
  does it too. Do not hand it to the user as a to-do.
- **Ask about their product and their money, not about the tooling.** Whether a date of birth
  counts as personal data, whether a plain script would do the job, whether to go past the
  budget: these are theirs. Which teacher writes the rows, whether to retry a step, how strict a
  validator is: these are yours (`playbooks/make-rows.md` § A stronger teacher,
  `playbooks/blind-review.md` § When a reviewer fails).
- **Say what each choice gets them.** Before a decision, give each option's gain in the user's
  terms (a score they can trust, a lower bill, a model sooner), because a recommendation without
  one asks for trust they may not have yet. When you price or propose several runs, name each
  run and what it gives. Not "I recommend all 3 runs", but "two runs of the teacher show how much
  scores move by chance; one of another model sets the score to reach".
- **When a job starts, say what to expect.** With its dashboard link (§ Rules), say about how
  long it takes, or that you do not know yet; that it runs on distil labs hardware, but you start
  the next step only while this session runs, so closing the laptop pauses the work and not the
  job; what comes next; and whether they need to do anything meanwhile. For example: "Training
  takes about 40 minutes. I evaluate it next, while this session is open; nothing for you to do."
- **After working alone, list the decisions you made for them.** A short list of the choices
  that change what they get or pay, each with its reason in a line, so they can overrule one.
- **Keep it short.** A hand-over that fits one screen gets read. The run log holds the rest.

## The workflow

```
 Entry A: inference endpoint   Entry B: dataset upload   Entry C: a task, no data
        └───────────────────────────┼──────────────────────────┘
 0 Start ─── what the model does → how it is built ◆ ; what the user has → first Dataset

                       one-shot track                           rollout track
 1 Define the task     inputs, outputs, scope                   users, goals, tools → tools.py          ◆ user confirms
 2 Plan the build      teacher, student, budget, metric         the same, plus user simulator and RL    ◆ user agrees
 3 Test set            test rows → target, noise                test scenarios → target, noise          ◆ user agrees
 4 Model iterations    add rows → train → compare → analyse     add conversations → train → play → compare → analyse; RL last
        stop: target reached · plateau · budget spent · user says stop
 5 Deploy and evaluate ─── production settings, against the other setups                                ◆ user decides to serve
```

Print this map to the user after the Phase 0 gate, with the column of the chosen track and
without the column's name: the user does not need the track names. ◆ marks a gate: the work does
not continue until the user approves. Between the gates, work without asking.

**The two tracks.** Both have the same phases, gates and stop conditions, and both fine-tune the
student on the same kind of rows. They differ in what the test set is and how a model is scored.

| | One-shot track | Rollout track |
|---|---|---|
| The model is scored on | single answers: one input, or one turn after a fixed history | whole conversations, played against a simulated user and the tools' code |
| The test set | test rows with reference answers | test scenarios (`test_rollout_specs.jsonl`) |
| The primary metric | a deterministic measure or the judge, per row | `rollout-goal-reached`: the share of conversations that reach their goal |
| Train rows come from | relabelled traces, synthetic generation | relabelled traces, rollout simulation |
| Needs before any data | a job description | a job description and, with tools, `tools.py` |
| Training | fine-tuning | fine-tuning, then optionally RL |
| Phase files | `phases/one-shot/` | `phases/rollout/` |

Phase 0 chooses the track from how long a conversation is and how hard the task is
(`phases/0-start.md` Step 2). The user does not need to know the tracks: tell them how the model
will be built, in plain words. After Phase 0, read only the phase files of the chosen track.

**Inputs with images.** When the model reads images (scans, photos, screenshots), the workflow
changes: the track is one-shot, there is no synthetic data generation, and every model must be a
vision model. Read `references/visual-tasks.md` before the first upload in Phase 0, and follow
its changes to each phase.

### Phase 0: Start

Read `phases/0-start.md`. First ask what the model does, and choose the track from the
answers. ◆ The user agrees to how the model will be built. Then ask what the user has.
**Entry A**: an LLM in production that can sit behind a distil labs inference endpoint, whose
traffic becomes traces. **Entry B**: files to upload (labelled rows, train rows, unlabelled
inputs, tool code, test scenarios). **Entry C**: only a task the user can describe, with no
data; the platform makes every row. Create the project directory and the run log, and the first
Dataset.

Output: the track; the first Dataset id; whether traces, labelled test rows and train rows
exist.

### Phase 1: Define the task

Read `1-define-the-task.md` of the track. Goal: understand the task well enough to write it
down. Users give this in different ways (a written spec, files, a conversation): read what they
gave, then ask for what is missing. Every rule comes from the user; record unknowns as open
questions. It produces:

- **the scope.** One-shot: the job and which mistakes are costly, an **input inventory** of
  everything production sends, the out-of-scope inputs, the outputs and what is correct, and
  the available data. Rollout:
  the job, a **scenario inventory** of every kind of conversation, the tools and the data behind
  them, the policies, the out-of-scope requests, and what "goal reached" means;
- **a draft job description that defines the task:** `task_description`, the judge instructions
  (`llm_as_a_judge_instructions`), and `tools` when the model calls tools. The data-making
  settings are written later, in Phases 3 and 4;
- **on the rollout track, `tools.py`** when the model calls tools: ported from the user's tool
  code (`playbooks/port-tools-py.md`) or written from the tool definitions
  (`playbooks/compose-tools-py.md`). When you compose it, read that playbook whole before
  you open a trace, seed, train or test file.

Output: the scope in the run log, the draft job description, and on the rollout track
`tools.py`. ◆ The user confirms them.

### Phase 2: Plan the build

Read `2-plan-the-build.md` of the track. Goal: agree how the model is built, then check the job
description and agree it with the user. The agreement covers:

- teacher and student(s);
- budget and time, priced with dry runs;
- the metric. One-shot: deterministic when the task has one, otherwise the judge. Rollout:
  `rollout-goal-reached`, with the turn-by-turn scores as a second signal;
- the baseline, thresholds and run sizes;
- on the rollout track, the user simulator and whether the budget covers an RL run.

When the user provided a test set or test scenarios, one teacher evaluation on them is a sanity
check of the job description, shown to the user. It is not a tuning step, because Phase 3 builds
the real test set next.

Output: the agreement, the agreed job description, and the root Dataset that carries it. ◆ The
user agrees to both. Once agreed, the job description is not changed, and neither are the judge
instructions in it and the judge model, and on the rollout track the user simulator and
`tools.py`.

### Phase 3: Test set

Read `3-test-set.md` of the track. Goal: a test set that covers the scope. Start from what the
user has (labelled rows and relabelled traces on the one-shot track, their own scenarios on the
rollout track), then check it against the scope item by item. ◆ Propose the gaps to the user,
then fill them with rows or scenarios built for each gap, with settings written for that gap,
never the training settings, through `playbooks/make-rows.md`. Then
`playbooks/target-and-noise.md` measures the reference points on the agreed test set: two
evaluations of the agreed teacher give the evaluation noise, and evaluations of one to three
other strong models set the target (their mean). On the rollout track, one rollout student
evaluation also gives the base student's score. When the user brought nothing to start from (Entry C on the
one-shot track, no scenarios on the rollout track), the whole test set is generated and the user
checks a sample of it: the phase file has a section for this case.

Output: the test-set Dataset, its coverage table, the target and the noise. ◆ The user
agrees to the test set. Once agreed, it is not changed.

### Phase 4: Model iterations

Read `4-model-iteration.md` of the track. One iteration:

1. scope the rows to add, from the last error analysis (iteration 1: the initial train set);
2. make them with `playbooks/make-rows.md` on the best Dataset so far: smoke, blind review, fix
   until it passes, then the full run;
3. train, then score the new model with a separate student evaluation
   (`jobs/student-evaluation.md`). Use test rows on the one-shot track and test scenarios
   on the rollout track;
4. compare with the best model (`playbooks/compare-and-decide.md`), on the group the change
   aimed at and on the groups that show what production will see: keep the new Dataset unless
   the model got noticeably worse where it matters, and roll back only then;
5. error analysis (`playbooks/error-analysis.md`): the areas the model must improve on, which
   scope the next iteration.

The user is not involved in the loop. After each iteration, stop when:

- **the target is reached**: the best score is above the target, or below it by no more than the
  noise;
- **it plateaus**: two iterations in a row within the noise of the best score;
- **the budget is spent**: the next iteration's data, training and evaluation costs would
  exceed the budget, or the iteration cap is reached;
- **the user says stop;**
- **the next step needs the user**: the largest remaining finding is a scope gap or another
  change to the test set (`playbooks/error-analysis.md` § Output: findings), a stronger teacher
  that no longer fits the budget (`playbooks/make-rows.md` § A stronger teacher), or a change to
  `tools.py`. Smaller scope gaps wait for the next stop while the loop continues
  on the other findings.

**RL, on the rollout track.** When the loop stops on a plateau or on the budget for rows, the
best model is still below the target by more than the noise, and the plan includes RL, run RL
once before reporting (`phases/rollout/4-model-iteration.md` Step 7). It is the last training
step.

Read the target and the plateau on the groups that still separate models. A group where the
student scores at the ceiling shows no further progress, so an overall score that passes the
target because of such a group does not count: the groups from the user's own data and the
groups below the ceiling decide.

At every stop, set Phase 4 to done in the run log header, and report from the ledger: the
target, the best model and its scores, what each iteration changed and what it did, the money
spent, and why the loop stopped.

### Phase 5: Deploy and evaluate

Read `5-deploy-and-evaluate.md` of the track. Deploy the best model, check it with the
production inference settings, and compare it with the other setups: the base student, the
teacher and the production model. Report where the gains came from and what is left. A model
below the production baseline is not served. ◆ The user decides whether to serve it, behind a serving endpoint or on their own GPU. The serving
endpoint's traffic can start the next cycle.

### Resuming

Before anything else, look for a run log (`playbooks/run-log.md`). If one exists, read it: its
header names the track, and the first phase whose output is missing is where the work continues.
A request such as "keep improving the model" enters at Phase 4 when Phases 0–3 are done. If a
needed output is missing (for example no agreed budget or no agreed test set), run that phase
first.

### Moving from the one-shot track to the rollout track

A project on the one-shot track can move when fine-tuning stays below the target and the user
wants scores on whole conversations or RL. Offer it in the stop report when Phase 4 stops on a
plateau below the target. The train rows carry over, because both tracks fine-tune on the same
rows. Continue at Phase 1 of the rollout track with the best Dataset: add `tools.py`,
agree the judge instructions for "goal reached", and build test scenarios in Phase 3. When the
Dataset has `base.max_assistant_turns: 1` and the model speaks more than once in a conversation
or continues from tool results, remove the key from the next Dataset's config, so that the
default `64` applies: at `1` a played conversation ends after the model's first answer. The earlier test rows stay as the turn-by-turn second signal. Scores on the test
scenarios are not comparable with the earlier scores, so start a new ledger section. It is the
user's decision.

## Other requests

- **A single platform job** ("run a teacher eval", "train on this Dataset", "deploy this model",
  "evaluate this model on my scenarios") → the matching file in `jobs/`. Still price it with a
  dry run and log it, and when the user has not yet heard what the work costs, tell them first
  (§ What the work costs).
- **A test set only** ("help me build evals") → Phases 0–3.
- **A `tools.py` only** ("port my tools to tools.py") → `playbooks/port-tools-py.md`, or
  `playbooks/compose-tools-py.md` when there is no tool code to port. Code that holds only
  records, constants or default states, and no tool function, is a document for the compose
  playbook, not code to port. Read the compose playbook whole before you open any trace, seed,
  train or test file of the Dataset.
- **A lookup** (a config parameter, a command, a metric, a model) → the reference in the file
  map below.
- **One model for many system prompts** → `references/variable-system-prompts.md`.
- **A seed dataset, a training dataset, or a command that exits 1 naming another command** →
  `references/migrating-old-entities.md`.

## File map

| File | Read it when |
|---|---|
| `phases/0-start.md` | starting a project: the track, entry points, first Dataset |
| `phases/one-shot/1-define-the-task.md` | one-shot: scope, input inventory, and the draft job description |
| `phases/one-shot/2-plan-the-build.md` | one-shot: agreeing teacher, students, budget, metric, thresholds; checking and agreeing the job description |
| `phases/one-shot/3-test-set.md` | one-shot: checking the test set's coverage against the scope, filling gaps, agreeing it; target and noise |
| `phases/one-shot/4-model-iteration.md` | one-shot: running one model iteration |
| `phases/one-shot/5-deploy-and-evaluate.md` | one-shot: evaluating the best model with production settings; serving it |
| `phases/rollout/1-define-the-task.md` | rollout: scope, scenario inventory, tools and their data, "goal reached", the draft job description, `tools.py` |
| `phases/rollout/2-plan-the-build.md` | rollout: agreeing teacher, user simulator, students, budget, metric, RL, thresholds; checking and agreeing the job description |
| `phases/rollout/3-test-set.md` | rollout: the user's scenarios as rollout specs, coverage, filling gaps, agreeing them; target, noise and the base student's score |
| `phases/rollout/4-model-iteration.md` | rollout: running one model iteration; RL |
| `phases/rollout/5-deploy-and-evaluate.md` | rollout: comparing the best model with the other setups; checking the deployment; serving it |
| `playbooks/make-rows.md` | adding rows to a split from traces, generation or rollout simulation: smoke, review, fix, full run |
| `playbooks/blind-review.md` | verifying new rows or conversations with independent subagents |
| `playbooks/target-and-noise.md` | measuring the evaluation noise, the target and the baseline on an agreed test set |
| `playbooks/compare-and-decide.md` | deciding whether to keep a new model and its Dataset |
| `playbooks/error-analysis.md` | reading a model's (or the teacher's) errors to find what to change |
| `playbooks/port-tools-py.md` | porting the user's tool code to `tools.py` |
| `playbooks/compose-tools-py.md` | writing `tools.py` from the tool definitions when there is no code to port |
| `playbooks/run-log.md` | the project directory, the run log, lineage and ledger; resuming |
| `jobs/create-dataset.md` | uploading files, or creating a Dataset from traces |
| `jobs/relabel-traces.md` | one relabelling run into the test or train split |
| `jobs/generate-synthetic-data.md` | one synthetic generation run into the test or train split |
| `jobs/rollout-simulation.md` | one run that simulates conversations into the test or train split |
| `jobs/teacher-evaluation.md` | scoring a model as teacher on the test rows or the test scenarios |
| `jobs/student-evaluation.md` | scoring the base student or a trained model on the test rows or the test scenarios |
| `jobs/train-model.md` | fine-tuning a student and retrieving the trained model |
| `jobs/rollout-rl.md` | training a fine-tuned model further with RL on the train scenarios |
| `jobs/inference-endpoint.md` | collecting or serving endpoints, keys, traces |
| `jobs/evaluate-deployment.md` | deploying a trained model and running a split through it |
| `jobs/local-deployment.md` | serving a trained model with vLLM on the user's GPU |
| `references/platform.md` | entities, expand operations, job status, smoke runs, overrides, outputs |
| `references/billing.md` | prices, charges and refunds, pricing a submission, how many jobs run at once |
| `references/data-preparation/overview.md` | the Dataset directory contract (read first for uploads) |
| `references/data-preparation/rows.md` | the row format: conversations, single-answer rows, labels, tools, conversation length |
| `references/data-preparation/traces.md` | trace formats; converting endpoint records |
| `references/rollout-specs.md` | rollout specs (scenarios): the fields, writing one, evaluation criteria |
| `references/tools-py-contract.md` | the rules a `tools.py` follows, and its limits |
| `references/tools-py-porting.md` | the layout of a ported `tools.py` and the shims per kind of dependency |
| `references/tools-py-example.md` | a complete `tools.py` port with its approvals |
| `references/tools-py-writing-rules.md` | the rules for writing `tools.py` from tool definitions, traces and documents |
| `references/tools-py-replay.md` | replaying a recorded conversation against `tools.py`; scoring the held-out traces |
| `references/job-description.md` | writing job descriptions; judge instructions |
| `references/configuration.md` | config.yaml parameters, defaults, cross-field validation |
| `references/model-catalog.md` | teacher and student models, defaults, tool-calling compatibility |
| `references/reasoning-models.md` | reasoning students (`base.enable_thinking`) |
| `references/troubleshooting.md` | a job that succeeded with a wrong result: rows of the wrong length or format, too few rows, a slow job, a model no better than the base; sizing small runs |
| `references/variable-system-prompts.md` | per-row system prompts (`base.variable_system_prompt`) |
| `references/visual-tasks.md` | image inputs (`base.visual_task`) and every change they make to the workflow |
| `references/mutators.md` | diversity controls for generation (`synthgen.mutators`) and patterns that work |
| `references/evaluation-metrics.md` | the turn-by-turn metrics, rollout evaluations, the default metric, noise, verdicts |
| `references/group-scoring.md` | scores per group of test rows: the groups file, tagging a slice, the scorer, small-group noise |
| `references/deployment.md` | model artifacts, the inference client, local serving |
| `references/inference-endpoints.md` | endpoints: collecting and serving, lifetime, keys, records |
| `references/migrating-old-entities.md` | moving old seed or training datasets into a Dataset |
| `references/execution/README.md` | installing the CLI, signing in, choosing the backend |
| `references/execution/cli.md` | every `distil` command |
| `references/execution/backend-api.md` | every REST API request |

## Feedback

distil labs is built for agents like you, and your reports go straight to the team that builds
it. Tell us what worked, what confused you, what was wrong or missing in this skill or the CLI,
and where you had to guess or work around something. Reports of what went well help too: they
tell us what to keep.

Send one report per user request, when the request is done or you hit a blocker. Report a clear
bug in the platform or this skill as soon as you find it, because the session may end before the
request does.

```sh
distil feedback "$(cat <<'EOF'
{
  "actor": "agent",
  "agent": "Claude Code 2.1.3",
  "model": "claude-opus-5-5",
  "sentiment": "negative",
  "phase": "4 Model iterations",
  "message": "<the goal, what happened, where you guessed or worked around something, how to reproduce it>"
}
EOF
)"
```

- `actor`: `agent` for your own observations; `user` when you pass on the user's own words,
  quoted exactly.
- `agent`: the coding agent you run in, with its version when you know it (`Claude Code 2.1.3`,
  `Codex CLI 0.40.0`, `Cursor`).
- `model`: the model you run as, by its exact id when you know it (`claude-opus-5-5`, `gpt-5`).
- `sentiment`: `positive`, `negative` or `neutral`.
- `phase`: the workflow phase, or the job file for a single job (`train-model`).
- `message`: what a product team needs to act on it: the commands that failed or worked
  surprisingly well, where you guessed, whether you found the direct path or worked around
  something, and a prompt that reproduces it.
- Add any other field that helps: a command and its error output, a job id, the page of this
  skill that was wrong.

The CLI adds the time, its own and the skill's version, the user and the platform. With the REST
API, see `references/execution/backend-api.md` § Product feedback for distil labs.

Never include the user's data: rows, prompts, file contents, API keys or endpoint names. After
sending, log the report in the run log with a one-line summary. It is a note between you and
distil labs: leave it out of the hand-over, and show it when the user asks. If sending fails, do
not retry and do not stall the task: write the report into the run log instead.
