# Phase 5: Deploy and Evaluate (rollout track)

| | |
|---|---|
| **Input** | the best model (Phase 4); the test scenarios and any turn-by-turn test rows; the production inference settings |
| **Output** | the comparison of the best model with the other setups; a check of the deployed model with production settings; a serving endpoint or a local deployment, if the user decides to serve |
| **Gate** | the user decides whether to serve |
| **Uses** | `jobs/evaluate-deployment.md`, `jobs/inference-endpoint.md`, `jobs/local-deployment.md` |

The scores on the test scenarios come from the platform, which plays each scenario against the
model's adapter. Production calls the deployed model with the application's system prompt,
sampling and token limit. This phase reports the first and checks the second.

## Step 1: Compare with the other setups

Put the `rollout-goal-reached` scores in one table, overall and per scenario group: the best
model, the fine-tuned model it continued when the best model came from RL, the base student, the
teacher, and the production model, with the earlier iterations for reference. All of them were
measured in Phases 3 and 4 on the same test scenarios. Report what the gains came from (the
scenario groups that improved, from the ledger) and what is left (the largest failure modes of
the last error analysis). Use absolute scores for every setup, and give the noise next to them.

## Step 2: Check the deployed model with production settings

Start from the model's `model_client.py`: it is a standard OpenAI client and the reference for
how to call the model (system prompt, thinking, tools). Then ask the user how the application
will call it: the system prompt it sends, temperature, the maximum number of new tokens. Deploy
the best model and run the turn-by-turn test rows through it with those settings
(`jobs/evaluate-deployment.md`). The split file to run is the Dataset's
`turn_by_turn_test.jsonl`: each row is a conversation up to one assistant turn, so one request
per row asks the model for that turn.

Check the endpoint records to confirm that the deployed model answered each call.

**Optional parity check.** To compare the deployed model's answers with its offline predictions
on the same rows, reuse the SLM's turn-by-turn student evaluation. If you need this comparison
and have no matching predictions, price and run a separate evaluation
(`jobs/student-evaluation.md`). This works for an SLM trained with rollout RL as well. Use an
endpoint to serve rollout RL models while model downloads are unavailable.

**When the test split has no rows** (Phase 3 recorded it), send the opening of a few test
scenarios by hand instead, and check the source of each answer.

A rollout student evaluation plays the scenarios against a trained model, not against a deployment. When
the user has their own test harness for whole conversations, point it at the endpoint and add
its result to the table.

## Step 3: Serve

◆ The user decides whether to serve the model. A model below the production baseline on the
test scenarios is not served: say so, with both scores.

- **Serving endpoint** (`jobs/inference-endpoint.md`): the student as primary, the production
  model (or the fallback chosen for the check) as fallback. Every request must carry the system
  prompt and the tool definitions the model was trained with. The check's deployment has usually
  timed out by now, which is normal: serving starts a new deployment, at its usual price.
- **The user's GPU** (`jobs/local-deployment.md`).

## The next cycle

A serving endpoint's records are new traces: real conversations with the trained model. To
improve the model on them, create a Dataset with the new traces and the best Dataset's other
files (upload, so the train rows, the scenarios and `tools.py` carry over), and continue in
Phase 4: the first iteration relabels the new traces into train rows. If production shows
conversations the test scenarios do not have, extending the test scenarios changes the agreed
test set, which is the user's decision.
