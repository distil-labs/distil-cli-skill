# Replaying traces against a tools.py

A replay runs the tool calls of one recorded conversation against your `tools.py`, in order, and compares each result with the recorded result. Steps 6 and 8 of `playbooks/compose-tools-py.md` use it: step 6 to find what to fix, step 8 to score the held-out traces. A recorded conversation is a trace or a seed conversation, a row of the Dataset with tool calls.

You write the replay script yourself, in plain Python with the standard library only. Keep it in `<model-name>/tools-py/` with `tools.py`. Run it with `python3 -S`. This leaves out site-packages as the worker does, so an import outside the standard library fails here too.

## Replay a conversation

Write one initial state per conversation, and save it as a JSON file next to the script. Take it from the records that the conversation's tool results return. Use each record as it was before the first call that changed it. Fill the rest from the defaults of `init_state`. Do not copy a record into the initial state that the conversation does not show.

Write one script that takes the path of a conversation and the path of its initial state. It does this:

1. It imports `tools.py` from its path, for example with `importlib.util.spec_from_file_location`.
2. It builds the state with `init_state` from the initial state.
3. It walks the messages in order. For each tool call of an assistant message, it finds the tool message with the same `tool_call_id`. The arguments can be a JSON string or an object. If they are a string, it parses them.
4. It calls the tool as the worker does, `tool(state, **arguments)`, on a deep copy of the state. It keeps the copy only when the tool returns. When the tool raises, the result is `Error: <exception type>: <message>`. The state then stays as it was before the call.
5. It makes sure that `json.dumps(state)` works after `init_state` and after every call. It also makes sure that every result is within `max_result_chars` (`tools-py-contract.md` § Limits).
6. It prints one line per call. The line holds the number of the call, the tool, the arguments and `MATCH` or `DIFF`. It also holds the recorded result and the result of `tools.py`.

Copy `check_state`, `check_result` and `run_call`, with the helpers that they use, from `playbooks/port-tools-py.md` § Step 7. `run_call` does step 4, and `check_state` does a stricter step 5 than `json.dumps`.

Compare two results this way:

- If both sides are JSON, compare the parsed values. If both are text, compare the text.
- A side failed when its result is an error in the error style of the tool. A raised exception is a failure (`tools-py-writing-rules.md` § Report each failure the way the traces show it).
- If both sides failed, remove the leading `Error:` and an exception type such as `ValueError:`. Then compare the messages. The recorded `Error: Order not found` matches the raised `ValueError("Order not found")`.
- If only one side failed, print `DIFF` with `ONLY RECORDED FAILED` or `ONLY TOOLS.PY FAILED`. These calls show a wrong rule or a wrong error style, so read them first.

Two rules of the contract do not show in a plain call, so the script tests them directly:

- When a tool raises, the platform throws away the state changes of that call. A tool must not rely on a change that it made before it raised. For each tool that can fail, run a call that fails after a call that succeeds. Make sure that the next call sees the state from before the failed call.
- No call can change data outside `_state`, for example a module-level list or dict. On the platform such a change ends the conversation. `run_call` raises `PortBreak` when a call changes the module globals. Stop the replay of the conversation there, and fix the tool.

## Score the held-out traces

Open `held-out.jsonl` only now, after approval 2. Write the initial state of each held-out conversation as in § Replay a conversation, from that conversation alone. Do not change `tools.py` while you score.

Run the same script on every held-out conversation. Count the calls that match, in total and per tool:

- A call matches when its line is `MATCH`.
- If `init_state` raises on a conversation, count every call of that conversation as a call that differs.
- If a call changes the module globals, count it as a call that differs. Count every later call of that conversation the same way. Every `PortBreak` follows this rule, also one from a call over the time limits.

Write the result to `held-out-score.txt` in `<model-name>/tools-py/`. Give the total as `<matched>/<total> calls`, then one line per tool in the same form. Then list every call that differs. Give the conversation, the number of the call, the tool and the arguments. Give the recorded result and the result of `tools.py`.
