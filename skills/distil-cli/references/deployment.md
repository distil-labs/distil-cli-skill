# Deployment

Trained-model artifacts, the inference client, and serving, on your own GPU or hosted behind
an inference endpoint (`inference-endpoints.md`). Fetching the files: `execution/cli.md`
§ Fetch model artifacts.
The vLLM commands in § Serving locally are the one set of commands kept outside
`execution/cli.md`.

## Artifacts

| Artifact | What it is |
|---|---|
| `model-adapter/` | The LoRA adapter (`adapter_config.json` and the adapter weights). This is the trained model. Also holds LICENSE / TEACHER_LICENSE / STUDENT_LICENSE |
| `model_client.py` | Generated inference client; the canonical way to query the model |
| `README.md` | Serving instructions (vLLM) |
| `model.tar` | Tarball of the above |

The adapter is served on the student's base model from HuggingFace, so the tarball holds no
base weights. Which models can be deployed: `inference-endpoints.md` § Lifetime.

Each model has its own `model_client.py`, generated at training time for the prompt shape it
was trained with; it can be fetched without the tarball (`execution/cli.md` § The inference
client on its own).

## Why model_client.py instead of raw requests

A small model degrades sharply outside its training-time setup, and the client reproduces that
setup:

- The system prompt comes from the caller's conversation, which must start with it: the client
  adds none, sends the conversation as it is, and raises `ValueError` without one.
  `DEFAULT_CONVERSATION` shows the system prompt from the training data.
- The sampling settings the student was evaluated with (the vendor's recommended ones; none,
  so the server defaults, for a student without a recommendation), and the thinking setting of
  training sent as `chat_template_kwargs` (`reasoning-models.md` § Deployment).
- For a task with JSON answers (`synthgen.output_is_json`), JSON mode:
  `response_format={"type": "json_object"}`, as in the platform's own evaluation. Without it
  the model sometimes writes malformed JSON (a repeated key, a broken string) that a parser
  rejects.
- Chat completion models with tools call with `tools=TOOLS, tool_choice="auto"`, so the model
  decides whether to call. `invoke` returns the whole assistant message, content and tool calls
  included.
- The client sends one request per call and does not run the agentic loop: for
  a chat completion model trained on tool results, the caller executes the calls, appends the assistant message plus
  one `{"role": "tool", "tool_call_id": ..., "content": ...}` per call, and invokes again.

`model_client.py` is a reference, not a fixed tool: it is a standard OpenAI client in a few lines
of Python. Adapt it, or write your own caller from it, when a use needs something else, for
example temperature 0 and a token limit for an evaluation, a different system prompt, or batching.
What to keep from it are the request settings above (the system prompt, thinking, JSON mode,
tools), because they reproduce the setup the model was trained and evaluated with.

A hand-built chat completions request that drops those settings does not fail: the server
answers `200`, reasoning text appears in the answer of a model trained without thinking, JSON
answers come back malformed, and the score falls below the evaluation metrics. So every new
caller starts from the client's request settings, and every deployment is smoke-tested on a few
test-set rows.

The model must run with a system prompt in every request: the `task_description` it was
trained with, or, with `variable_system_prompt` on, the system prompt the application chooses
for that request (`variable-system-prompts.md`). An application that calls the endpoint with its
own requests must send that system prompt, with the sampling settings and thinking setting in
`model_client.py`.
With the flag off, when the application's production prompt differs from `task_description`,
change the application's system prompt to it.

When quality is worse than expected, check the prompt format first, then that the request
names the adapter (`model`), not the base model (`base`).

## The client's interface

```python
DistilLabsLLM(model_name: str, base_url: str, api_key: str = "EMPTY")
```

`base_url` is required: a local server (`http://127.0.0.1:8000/v1`) or an inference endpoint
(`https://inference.distillabs.ai/v1`). A deployment is never called directly. `invoke()` takes
a list of chat messages and returns the answer:

```python
from model_client import DistilLabsLLM

client = DistilLabsLLM(model_name="model", base_url="http://127.0.0.1:8000/v1")
print(client.invoke([{"role": "system", "content": "<system prompt>"}, {"role": "user", "content": "..."}]))
```

As a command it takes `--base-url` (default `http://127.0.0.1:8000/v1`), `--api-key`,
`--model`, and `--conversation`. Without `--conversation` it sends an example from the
test data that the client contains:

```bash
python model_client.py --conversation '[{"role": "system", "content": "<system prompt>"}, {"role": "user", "content": "..."}]'
```

## Serving locally

vLLM is the supported server (no Ollama). It loads the base model from HuggingFace and applies
the adapter on top of it, the same way the hosted deployment serves it. Extract the tarball,
then start the server:

```bash
tar -xf model.tar
vllm serve <huggingface-base-model> \
  --served-model-name base \
  --enable-lora \
  --lora-modules model=./model-adapter \
  --max-lora-rank <tuning.lora_r> \
  --api-key EMPTY \
  <family flags>                          # port 8000

python model_client.py --conversation '[{"role": "system", "content": "<system prompt>"}, {"role": "user", "content": "..."}]'
```

- `--lora-modules model=./model-adapter` serves the adapter under the name `model`, which is the
  name `model_client.py` sends. The base model answers under `base`, so a request for `model`
  reaches the trained model and a request for `base` the untrained one.
- `--max-lora-rank` must be at least `tuning.lora_r` from the model's `config.yaml` (default 64).
- `<huggingface-base-model>` follows from `base.student_model_name` in the model's
  `config.yaml`:

  | `student_model_name` | HuggingFace base model |
  |---|---|
  | `Llama-3.2-1B-Instruct`, `Llama-3.2-3B-Instruct`, `Llama-3.1-8B-Instruct` | `meta-llama/<name>` |
  | `Qwen3-0.6B`, `Qwen3-1.7B`, `Qwen3-4B-Instruct-2507`, `Qwen3-8B` | `Qwen/<name>` |
  | `Qwen3.5-0.8B`, `Qwen3.5-2B`, `Qwen3.5-4B`, `Qwen3.5-9B`, `Qwen3.6-35B-A3B`, `Qwen3.8-27B`, `Qwen4-35B-A3B` | `Qwen/<name>` |
  | `Qwen3.5-4B-flexible-chat-template`, `Qwen3.6-35B-A3B-flexible-chat-template`, `Qwen3.8-27B-flexible-chat-template` | `distil-labs/<name>` |
  | `LFM2-350M`, `LFM2-1.2B`, `LFM2-2.6B`, `LFM2.5-350M`, `LFM2.5-1.2B-Instruct`, `LFM3-1.7B` | `LiquidAI/<name>` |
  | `gemma-3-270m-it`, `gemma-3-1b-it`, `gemma-3-4b-it`, `gemma-4-E2B-it`, `gemma-4-E4B-it`, `functiongemma-270m-it` | `google/<name>` |
  | `SmolLM2-135M-Instruct`, `SmolLM2-1.7B-Instruct` | `HuggingFaceTB/<name>` |

  The Llama and Gemma base models are gated on HuggingFace: accept the license on the model
  page and export `HF_TOKEN` before `vllm serve`.
- `<family flags>` are the tool-call and reasoning parser flags of the student's family. The
  hosted deployment passes the same flags:

  | Student family | Flags |
  |---|---|
  | Qwen3 | `--enable-auto-tool-choice --tool-call-parser hermes --reasoning-parser qwen3` |
  | Qwen3.5, Qwen3.6, Qwen3.8 | `--enable-auto-tool-choice --tool-call-parser qwen3_xml --reasoning-parser qwen3` |
  | Llama 3 | `--enable-auto-tool-choice --tool-call-parser llama3_json` |
  | LFM2, LFM2.5 | `--enable-auto-tool-choice --tool-call-parser lfm2` |
  | LFM3 | `--enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3` |
  | Qwen4 | `--enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4` |
  | Gemma 4 | `--enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4` |
  | FunctionGemma | `--enable-auto-tool-choice --tool-call-parser functiongemma` |
  | Gemma 3, SmolLM2 | none |

- `Qwen4-35B-A3B` needs vLLM 0.36 or newer, the first release with Qwen4. Until it is
  released, install a vLLM nightly build.

- A vision student (`base.visual_task: true` in the model's `config.yaml`) also needs
  `--enable-tower-connector-lora`: its adapter carries LoRA on the vision tower and the
  connector, which vLLM applies only with this flag, and without it the served model is not the
  one that was evaluated. Requests then carry the images as content parts
  (`visual-tasks.md` § Deployment).

Both `model-adapter/` and the model's `config.yaml` are needed: the config is not inside the
tarball, and it names the base model and `lora_r`.

## Serving hosted

The platform serves the model behind an inference endpoint with the deployment as primary
(`inference-endpoints.md`). Point the same client at the endpoint, with the unique endpoint name
as the model and an inference API key linked to it:

```python
client = DistilLabsLLM(
    model_name="<unique-endpoint-name>",
    base_url="https://inference.distillabs.ai/v1",
    api_key="<endpoint-api-key>",
)
```

A request the deployment cannot serve is answered by the fallback, so check `metadata.source`
in the endpoint's records to confirm the student answered. How long the deployment runs and
when to delete it: `inference-endpoints.md` § Lifetime.
