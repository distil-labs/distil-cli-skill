# Rollout Specs

A rollout spec is one scenario: everything needed to play one conversation between a simulated
user and a model. A Dataset holds them in two files, one JSON object per line:

| File | What reads it |
|---|---|
| `test_rollout_specs.jsonl` | rollout teacher evaluations and rollout student evaluations: every model plays each test scenario, and the judge decides whether the conversation reached its goal |
| `train_rollout_specs.jsonl` | rollout RL: the student plays each train scenario several times |

Scenarios get into a Dataset in two ways. Rollout simulation writes them, plays them with the
teacher and adds them to the split's file (`../jobs/rollout-simulation.md`). Or you write the
file and upload it with the Dataset (`../jobs/create-dataset.md`): this is how the user's own
test scenarios get in.

## Fields

```json
{
  "user_spec": {
    "general_user_instructions": "You are role-playing the USER in a conversation with an AI assistant. ... When your goal is reached, or the conversation is over, reply with exactly ###STOP### and nothing else.",
    "task_specific_user_instructions": "You are the support agent of an online plant shop. ...",
    "rollout_specific_user_instructions": "You are Dana Okafor. Your order 1042, a monstera, arrived with a broken pot. You want a replacement, not a refund. You know the order number but not the delivery date. You are done when the assistant confirms that a replacement is on its way."
  },
  "assistant_spec": {
    "system_prompt": "You are the support agent of an online plant shop. ..."
  },
  "environment_spec": {
    "initial_state": {"orders": {"1042": {"customer": "Dana Okafor", "item": "monstera", "status": "delivered"}}}
  },
  "evaluation_spec": {
    "criteria": [
      "The assistant created a replacement for order 1042.",
      "The assistant did not issue a refund."
    ]
  },
  "metadata": {"source": "user", "group": "damaged-item"}
}
```

| Field | Required | What it is |
|---|---|---|
| `user_spec.general_user_instructions` | yes | How to play a user at all: write one message per turn, do not volunteer everything, never act as an assistant. It must also tell the user how to end the conversation: reply with exactly `###STOP###` when the goal is reached or the conversation is over. Without that sentence a conversation never ends and runs into the length cap |
| `user_spec.task_specific_user_instructions` | yes | The assistant this user talks to. Generated scenarios put the job's task description here |
| `user_spec.rollout_specific_user_instructions` | yes, not empty | This conversation: who the user is, what they want, what they know and do not know, how they behave, and when they are done |
| `assistant_spec.system_prompt` | yes, not empty | The system prompt the assistant gets. The job's task description, unless each request carries its own (`variable-system-prompts.md`) |
| `environment_spec.initial_state` | when the job has tools | The records behind the tools at the start of this conversation, as a JSON object. The Dataset's `tools.py` builds the conversation's state from it in `init_state` (`tools-py-contract.md` § State). A job without tools has no `environment_spec` |
| `evaluation_spec.criteria` | no | A list of statements that must all hold for the goal to count as reached. Only the judge reads them: the simulated user and the assistant never see them |
| `metadata` | no | Anything that helps you group scenarios: a generated scenario has its mutator values under `metadata.mutators`; a scenario you write can carry a group name |

The three parts of `user_spec` are joined into the simulated user's system prompt, in this order.
During the conversation the simulated user reads only the assistant's text, never its tool calls
or their results. `environment_spec` and `evaluation_spec` take no other fields, and a Dataset is
refused unless every scenario has an `environment_spec` exactly when the job description has
tools.

## Writing a scenario

Use this when the user gives you scenarios in their own form: an evaluation set, a list of
cases, a description of a conversation they test by hand.

1. **Write the shared fields as the platform writes them**, so that the user's scenarios are
   played the same way as generated ones. `task_specific_user_instructions` and `system_prompt`
   are the agreed `task_description` (with `base.variable_system_prompt`, the system prompt is
   the one this scenario's request would carry). `general_user_instructions` is the text in
   § The default user instructions, or the project's own
   `rollouts.general_user_simulator_instructions` when the config sets it, followed by the stop
   sentence. When the task description changes, write these fields again in every scenario.
2. **Write `rollout_specific_user_instructions` from the user's side of the scenario.** Keep the
   user's wording. State what the user wants, the facts they know (names, numbers, dates) and
   the ones they have to be asked for, how they behave, and when they are done. Write it to the
   user ("You are ...", "You want ..."). Leave out what the assistant should do: the simulated
   user would say it aloud.
3. **Write `initial_state` with the records the scenario needs**, in the shape `init_state`
   expects. Every record the user's story mentions has to exist, and with the values the story
   says. When the user's scenario names no other records, ask them whether the data should hold
   more than the scenario needs, so that the assistant has to pick the right record: do not
   invent them yourself. Then run `init_state` on the `initial_state` in plain Python. The
   platform makes this check only for scenarios it generates: an uploaded scenario that
   `init_state` fails on is played, fails at the start, and is left out of every score without
   an error.
4. **Write what the user said must happen as `criteria`.** One checkable statement each, about
   what the assistant did or said, with the concrete record or value in it.
5. **Name the group in `metadata`**, so scores can be reported per group.

A converted scenario changes the form of what the user gave, not its content. Show the user a
few of them next to their originals before they are used.

### The default user instructions

The platform's default for `general_user_instructions`, with the stop sentence it adds at the
end:

```text
You are role-playing the USER in a conversation with an AI assistant. Below is the description of who you are, what you want, what you already know, and how the conversation should go. Stay in character and follow it.

Rules:
- Write only the user's next message, in the first person, as the user would type it. No narration, no speaker labels, no quotes around it.
- One message per turn. Answer what the assistant asked; do not volunteer everything at once.
- Lines in square brackets are not the assistant's words. They tell you what happened in the conversation, for example that the assistant sent an empty message. React to them as the user would. Never write such lines yourself.
- You are a person typing, not an assistant: you have no tools and never call any.

When your goal is reached, or the conversation is over, reply with exactly ###STOP### and nothing else.
```

A conversation ends when a user message contains `###STOP###`. The platform adds the stop
sentence only to scenarios it generates, so a scenario you write must carry it.

## Evaluation criteria

Without `evaluation_spec`, the judge checks the conversation against the user's goal, as
`rollout_specific_user_instructions` states it, and the project's `llm_as_a_judge_instructions`.
With it, every criterion must also hold.

- Use criteria for what one scenario needs and the general judge instructions cannot say: the
  record that must change, the value that must be quoted, the action that must not happen.
- Put rules that hold for every conversation into `llm_as_a_judge_instructions`, not into each
  scenario.
- Generated scenarios have no criteria: the judge checks them against the user's goal and the
  judge instructions alone. Adding criteria to a scenario of the agreed test set changes the
  test set, which is the user's decision.

## What a played scenario returns

A rollout evaluation's predictions file has one line per judged conversation: `rollout` (the
scenario under `spec`, the conversation with its tool calls and results under
`conversation_history`, and how it ended under `termination_reason`), `judge-input`,
`judge-output` (the judge's reply: a score, without reasons unless the judge model is a
reasoning model) and the `rollout-goal-reached` score. A conversation ends in one of these ways:

| `termination_reason` | Meaning | In the score |
|---|---|---|
| `complete` | the simulated user replied `###STOP###` | judged |
| `max_turns` | the conversation reached `base.max_assistant_turns` assistant messages. The check follows each assistant turn, so a turn of several model calls can end above it. With a value of `1` the conversation ends as `complete` after the model's one answer | judged |
| `assistant_failure` | the model returned no usable turn after the retries | judged |
| `user_sim_error` | the user simulator returned no usable message after the retries | left out: the failure is not the model's |
| `tool_error` | the tools' code could not run: `init_state` failed or returned a state that is not plain JSON, a call changed data outside the state, or too many calls were lost to a timeout or a crash | left out, for the same reason |

A tool that raises an error, gets wrong arguments or leaves a state that is not plain JSON is
not a `tool_error` ending: the assistant
sees the error as the tool's result, and the conversation goes on. Conversations that are left
out have no line in the predictions file. The platform has a sixth value, `assistant_ended`,
which the default harness never produces.
