# Playbook: Compare and Decide

Decides what to do with a newly trained model and the Dataset it was trained on: keep them, or
roll back. Phase 4 runs it once per iteration, after the new model has been scored. When only the
training changed (another student, other settings, RL), the Dataset is the same and the decision
is about the model alone. In iteration 1 there is no best model yet: compare with the base
student's score.

## Inputs

- the new model's scores on the primary metric, overall and per group of the test set
  (`playbooks/error-analysis.md` Step 1), already in its ledger row;
- the best model's scores, from the run log's best ledger row;
- the group the change aimed at, and the rows or scenarios like it that should keep their
  outcome;
- the groups that show what production will see: the user's own rows or scenarios, and
  relabelled traces;
- the noise, from the run log header.

## Noise

Use the noise that fits the comparison (`references/evaluation-metrics.md` § Verdicts):

- **Two trained models** differ by the training noise, which the teacher evaluations of Phase 3
  do not measure. When the budget allows, train the first model twice with different
  `random_seed` values in iteration 1. Otherwise, retrain once with another seed the first time a
  decision is close.
- **Two evaluations of one model** differ by the evaluation noise. On rollout evaluations only
  (`jobs/student-evaluation.md`), a trained model can be evaluated a second time without
  training: do that before you retrain anything, because it is cheaper. Scores on test rows come
  from the training run itself, so there the only second measurement is a retraining with
  another seed.
- **A small or unstable group** needs a wider margin.

## Decide

Weigh three things:

- the group the change aimed at: did it clearly improve? And the rows or scenarios like it that
  should keep their outcome: did they hold?
- the groups that show what production will see: did anything get worse by more than the noise?
- the overall score.

These are guidelines, not a formula, so use judgement and write down your reasoning:

- **Keep** the new Dataset when the targeted group clearly improved and nothing that matters got
  worse beyond the noise; more correct data helps the student generalise. The model becomes the
  best model when it is better overall, or as good overall and better on the groups that matter.
- **Roll back** when the change made the model noticeably worse where it matters. The best
  Dataset and best model stay as they were, and the next iteration forks from the best Dataset.
  Record the rolled-back Dataset in the lineage.
- **A change that moved nothing**, neither the targeted group nor anything else beyond the
  noise: keep the Dataset (the rows are correct, and more correct data helps), keep the best
  model as it is, and record that the hypothesis did not hold.
- **When it is close**, for example the targeted group improved but another group lost a few
  cases, look at which cases moved. The same borderline cases flipping between models is noise.
  Measure it (§ Noise) before you roll back a change that fixed what it aimed at.

## Output

The decision and its reasoning in the model's ledger row, which noise estimate it used, and the
best Dataset and best model in the run log header.
