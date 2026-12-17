# Model Catalog

## Defaults

**Default student family: Qwen3.5.** Start with `Qwen3.5-4B`, and go smaller (`Qwen3.5-2B`,
`Qwen3.5-0.8B`) only when the deployment target demands it, or larger (`Qwen3.5-9B`) when
accuracy matters more than cost. The config default when `student_model_name` is omitted is
`Llama-3.2-1B-Instruct`, so always set the student explicitly.

**Default teachers: GLM 5.3.** `zai.glm-5.3-flash-low-thinking` is the small teacher, for simple
tasks and for cost. `zai.glm-5.3-low-thinking` is the large teacher, for everything else. Move
either to its `-high-thinking` value when teacher evaluation shows the task needs more
reasoning. The config default when `teacher_model_name` is omitted is
`nvidia.nemotron-3.5-super-vl`, so always set the teacher explicitly.

**Default vision teachers: Kimi K3.** GLM 5.3 (the large teacher) is text-only, so a visual task
(`visual-tasks.md`) needs other defaults in every teacher and judge role:
`moonshotai.kimi-k3-low-thinking` as the teacher and the judge, or
`zai.glm-5.3-flash-low-thinking` as the teacher when cost matters more. Move the teacher to
`moonshotai.kimi-k3-max-thinking` when teacher evaluation shows the task needs more reasoning,
for example answers with counts or computed values. The default student family stays Qwen3.5.

**The judge stays fixed.** `evaluation.llm_as_a_judge_model_name` scores every run, so set it
explicitly in the first config (the large teacher, `zai.glm-5.3-low-thinking`, or
`moonshotai.kimi-k3-low-thinking` for a visual task, unless the user chooses another) and never
change it: scores from two judges are not comparable. It defaults to
`base.teacher_model_name`, resolved once when the config is first expanded (every Dataset an
expand writes carries the expanded config), so a config read back for an override already
names it, and changing the teacher there leaves the judge as it was.
`trace_processing.teacher_model_name`, the relabelling model, defaults the same way: once
expanded it is set on its own, so a new teacher for relabelling is set in both fields.

## Student models (`base.student_model_name`)

| Family | Values | Tool calling |
|---|---|---|
| Qwen3.5 | `Qwen3.5-0.8B`, `Qwen3.5-2B`, `Qwen3.5-4B`, `Qwen3.5-4B-flexible-chat-template`, `Qwen3.5-9B` | Yes |
| Llama 3 | `Llama-3.2-1B-Instruct`, `Llama-3.2-3B-Instruct`, `Llama-3.1-8B-Instruct` | Yes |
| Qwen3 | `Qwen3-0.6B`, `Qwen3-1.7B`, `Qwen3-4B-Instruct-2507`, `Qwen3-8B` | Yes |
| Gemma 4 | `gemma-4-E2B-it`, `gemma-4-E4B-it` | Yes |
| Qwen3.6 | `Qwen3.6-35B-A3B`, `Qwen3.6-35B-A3B-flexible-chat-template` | Yes |
| Qwen3.8 | `Qwen3.8-27B`, `Qwen3.8-27B-flexible-chat-template` (QLoRA only) | Yes |
| Nemotron 3.5 | `Nemotron-3.5-Lightning-30B-A3B` (no QLoRA) | Yes |
| Qwen4 (experimental) | `Qwen4-35B-A3B` | Yes |
| LFM3 (experimental) | `LFM3-1.7B` | Yes |
| Granite 4.2 (experimental) | `Granite-4.2-8B` | Yes |
| LFM2 / LFM2.5 (experimental) | `LFM2-350M`, `LFM2-1.2B`, `LFM2-2.6B`, `LFM2.5-350M`, `LFM2.5-1.2B-Instruct` | Yes |
| FunctionGemma (experimental) | `functiongemma-270m-it` | Yes |
| Gemma 3 (experimental) | `gemma-3-270m-it`, `gemma-3-1b-it`, `gemma-3-4b-it` | No |
| SmolLM2 (experimental) | `SmolLM2-135M-Instruct`, `SmolLM2-1.7B-Instruct` | No |

`Qwen3.8-27B` and `Qwen3.8-27B-flexible-chat-template` can only be trained with
`tuning.use_qlora: true`. Config load does not check this, so set it in every config that
trains them. `Nemotron-3.5-Lightning-30B-A3B` cannot be trained with QLoRA: config load
rejects `tuning.use_qlora: true` for it.

The `-flexible-chat-template` variants (`Qwen3.5-4B-flexible-chat-template`,
`Qwen3.6-35B-A3B-flexible-chat-template`, and `Qwen3.8-27B-flexible-chat-template`) keep the
exact weights of their base models and change only the chat template so it accepts system
messages after the first turn. The upstream Qwen3.5, Qwen3.6, and Qwen3.8 templates reject any
non-first system message, so config load rejects `base.flexible_conversation_structure: true`
for the base models (`data-preparation/chat-completion.md` § Flexible conversation structure).
Use a `-flexible-chat-template` variant when training with
`base.flexible_conversation_structure: true` (for example, agent conversations with
mid-conversation system reminders or multiple leading system messages); otherwise use the base
model. Vision support, tool calling, thinking mode, and training constraints (including
QLoRA-only for 27B) are unchanged.

### Experimental students

The Qwen4, LFM3, Granite 4.2, LFM2/LFM2.5, FunctionGemma, Gemma 3 and SmolLM2 students are
experimental: they train, evaluate and deploy like the other students, but are tested less, so
expect rough edges and changing defaults. Every student not marked experimental is stable.
Suggest an experimental student only when the user asks for one or no stable student fits, and
say that it is experimental. `Qwen4-35B-A3B` needs a vLLM nightly build to serve locally until
vLLM 0.36 is released (`deployment.md`).

### Size tiers

| Size range | When to choose |
|---|---|
| 135M - 350M | Extreme latency constraints, edge/on-device, very simple tasks; experimental students only |
| 0.6B - 1.2B | Cost-sensitive production, well-defined tasks |
| 1.7B - 3B | Tight latency or memory budgets |
| **4B** | **The best default: start here** |
| 8B - 9B | Accuracy-critical, complex reasoning, nuanced outputs |
| 27B dense | Highest quality from a dense model; needs a large GPU to serve |
| 30B - 35B MoE (3B active) | Highest quality; inference cost is that of a 3B model but the weights need the memory of a 35B one |

## Teacher models (`base.teacher_model_name`)

Open-weight or proprietary. Distil only from an open-weight teacher. Proprietary models are **not
suitable for distillation**: config load accepts them, but use them only in a teacher evaluation,
to score the production model the student replaces. Never pick one as the teacher for relabelling,
synthetic data generation or training. Student names are not teacher values: a teacher
evaluation of a student is refused (`../jobs/teacher-evaluation.md`).

| Family | Values | Distillation |
|---|---|---|
| GLM | `zai.glm-5.3-low-thinking`, `zai.glm-5.3-high-thinking`, `zai.glm-5.3-flash-low-thinking`, `zai.glm-5.3-flash-high-thinking` | Yes |
| Kimi | `moonshotai.kimi-k3`, `moonshotai.kimi-k3-low-thinking`, `moonshotai.kimi-k3-max-thinking`, `moonshotai.kimi-k3.1-pro`, `moonshotai.kimi-k3.1-pro-low-thinking`, `moonshotai.kimi-k3.1-pro-max-thinking` | Yes |
| Qwen3.8 | `Qwen3.8-2.4T-A95B-minimal-thinking`, `Qwen3.8-2.4T-A95B-medium-thinking` | Yes |
| Nemotron | `nvidia.nemotron-3.5-super-vl`, `nvidia.nemotron-3.5-super-vl-thinking` | Yes |
| GPT OSS | `openai.gpt-oss-120b`, `openai.gpt-oss-120b-thinking` | Yes |
| Anthropic Claude (proprietary) | `anthropic.claude-opus-5-5`, `anthropic.claude-opus-5-5-thinking`, `anthropic.claude-sonnet-5-5`, `anthropic.claude-sonnet-5-5-thinking` | No, teacher evaluation only |
| OpenAI GPT-5 / GPT-6 (proprietary) | `openai.gpt-5-mini`, `openai.gpt-5.2`, `openai.gpt-5.2-thinking`, `openai.gpt-6-luna`, `openai.gpt-6-luna-low-thinking`, `openai.gpt-6-luna-thinking`, `openai.gpt-6.1-terra`, `openai.gpt-6.1-terra-thinking`, `openai.gpt-6.1-sol`, `openai.gpt-6.1-sol-medium-thinking`, `openai.gpt-6.1-sol-thinking`, `openai.gpt-6.2-sol`, `openai.gpt-6.2-sol-thinking` | No, teacher evaluation only |
| Google Gemini (proprietary) | `google.gemini-3.1-pro-preview-thinking`, `google.gemini-3.1-flash-lite`, `google.gemini-3.8-flash`, `google.gemini-3.8-flash-thinking`, `google.gemini-3.7-flash`, `google.gemini-3.7-flash-thinking`, `google.gemini-3.6-flash`, `google.gemini-3.6-flash-thinking`, `google.gemini-3.5-flash`, `google.gemini-3.5-flash-thinking`, `google.gemini-3.5-flash-lite`, `google.gemini-3.5-flash-lite-thinking` | No, teacher evaluation only |

A plain value and its `-thinking` twin point at the same model: the `-thinking` value turns the
reasoning mode on, the plain value turns it off. Some families name the effort instead:
`-low-thinking` / `-high-thinking` (GLM 5.3), `-minimal-thinking` / `-medium-thinking`
(Qwen3.8), `-low-thinking` / `-max-thinking` (Kimi K3, Kimi K3.1 Pro). Kimi K3 and Kimi K3.1 Pro
turn reasoning off with their plain value; Qwen3.8 and
GLM 5.3 always reason and have none. GPT-6 Luna turns reasoning off with its plain value, and runs at low effort with `-low-thinking` and at high effort with `-thinking`. Claude Opus 5.5 and Sonnet 5.5, GPT-6.1 Sol, GPT-6.2 Sol,
Gemini 3.5 to 3.8 Flash and Gemini 3.5 Flash Lite always reason too: their plain value runs at
the lowest effort the model accepts and their `-thinking` value at high. GPT-6.1 Sol also has
`-medium-thinking`, which runs at medium effort.

`openai.gpt-oss-120b` runs at `low` reasoning effort, `openai.gpt-oss-120b-thinking` at
`medium`.

Every teacher needs `synthgen.teacher_temperature` in [0.5, 0.7] (`configuration.md`
§ Cross-field validation).

## Reasoning students (`base.enable_thinking`)

The students that support it: `reasoning-models.md`.

## Vision compatibility (`base.visual_task`)

Vision teachers: `moonshotai.kimi-k3`, `moonshotai.kimi-k3-low-thinking`,
`moonshotai.kimi-k3-max-thinking`, `moonshotai.kimi-k3.1-pro`,
`moonshotai.kimi-k3.1-pro-low-thinking`, `moonshotai.kimi-k3.1-pro-max-thinking`,
`zai.glm-5.3-flash-low-thinking`, `zai.glm-5.3-flash-high-thinking`,
`nvidia.nemotron-3.5-super-vl`, `nvidia.nemotron-3.5-super-vl-thinking`. Every proprietary
teacher is also vision-capable, for teacher evaluation only. `zai.glm-5.3-low-thinking`,
`zai.glm-5.3-high-thinking`, Qwen3.8 and GPT OSS are text-only.

`visual_task: true` requires one of these in every teacher and judge role:
`base.teacher_model_name`, `trace_processing.teacher_model_name`,
`evaluation.llm_as_a_judge_model_name`, and each entry of
`trace_processing.relabelling_committee_models`. One non-vision model in any role fails config
load. Vision students: `Qwen3.5-0.8B`, `Qwen3.5-2B`, `Qwen3.5-4B`,
`Qwen3.5-4B-flexible-chat-template`, `Qwen3.5-9B`, `Qwen3.8-27B`,
`Qwen3.8-27B-flexible-chat-template`, `Qwen3.6-35B-A3B`,
`Qwen3.6-35B-A3B-flexible-chat-template`, `gemma-4-E2B-it`, `gemma-4-E4B-it`.

## Tool-calling compatibility

Applies to chat completion whenever the job description declares tools. A tool-free `chat-completion` job has no model restriction.

- **Students**: only Llama 3, Qwen3, Qwen3.5, Qwen3.6, Qwen3.8, Gemma 4, Nemotron 3.5, and the
  experimental Qwen4, LFM3, Granite 4.2, LFM2/LFM2.5 and FunctionGemma.
- **Teachers**: every teacher.
