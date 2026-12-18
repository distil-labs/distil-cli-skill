# Playbook: Target and Noise

Measures the reference points that every later score is read against: the evaluation noise, the
target and the production baseline. Phase 3 runs it once, on the agreed test set, and again
whenever the test set changes. What the reference points mean and how a verdict uses them:
`references/evaluation-metrics.md` § Verdicts.

## Inputs

| Input | Values |
|---|---|
| the Dataset | the agreed test-set Dataset |
| the evaluation type | `turn-by-turn` or `rollouts`, as the calling phase says (`jobs/teacher-evaluation.md`) |
| the agreed teacher | from the run log header |
| the other strong models | one to three models other than the agreed teacher and other than the model that wrote the test set's reference answers or generated test scenarios. Proprietary models are allowed for teacher evaluation (`references/model-catalog.md` § Teacher models) |
| the production model | if there is one |
| the groups | the named groups of the test set, from the run log header |

Every evaluation here is a teacher evaluation of the same Dataset with the same evaluation type,
and differs only in `base.teacher_model_name`. Price each with a dry run first. With evaluation
type `rollouts`, check before the first one that the Dataset's config names the user simulator
(`rollouts.user_model_name`): left out, it follows `base.teacher_model_name`, and each model
would talk to a different simulated user.

## Step 1: The evaluation noise

Run two evaluations with the agreed teacher. Their spread, overall and per group, is the
**evaluation noise**. Note any group whose two runs differ much more than the others: it is
unstable, and its scores need a wider margin. The training noise is not measured here; Phase 4
measures it.

## Step 2: The target

Run one evaluation with each of the other strong models. The **target** is the mean of their
scores. The agreed teacher and the model that wrote the test set are left out of the target: a
model's score on reference answers or scenarios it wrote itself is inflated.

## Step 3: The baseline

Run one evaluation with the production model, if there is one. Its score is the **baseline**, a
floor the student must clear before it is served. When the production model is not in the
catalog, there is no baseline, and the user judges the student on the absolute score.

## Output

Write into the run log header: the two teacher scores, the evaluation noise and any unstable
group, the target with each model's score, and the baseline. Add one lineage row for each
evaluation. Download the agreed teacher's predictions once and keep them: every error analysis
compares a student's failures with them. The base student's score is not measured here: on the
one-shot track the first training reports it, and on the rollout track the calling phase measures
it with a rollout student evaluation.
