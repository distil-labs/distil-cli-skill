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
`zai.glm-5.3-flash-low-thinking`, so always set the teacher explicitly.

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

Use open-weight teachers for distillation. Use proprietary teachers for teacher evaluation when
scoring the production model your student will replace. Confirm the GLM-5.4 license before using it
for distillation.
Choose a teacher ID from this table for a teacher evaluation (`../jobs/teacher-evaluation.md`).

| Model | Teacher model IDs | Image input | Distillation |
|---|---|---|---|
| Claude Haiku 5.5 | `anthropic.claude-haiku-5-5`, `anthropic.claude-haiku-5-5-low-thinking`, `anthropic.claude-haiku-5-5-medium-thinking`, `anthropic.claude-haiku-5-5-high-thinking` | Yes | Evaluation only |
| Claude Opus 5.5 | `anthropic.claude-opus-5-5-low-thinking`, `anthropic.claude-opus-5-5-medium-thinking`, `anthropic.claude-opus-5-5-high-thinking` | Yes | Evaluation only |
| Claude Sonnet 5.5 | `anthropic.claude-sonnet-5-5-low-thinking`, `anthropic.claude-sonnet-5-5-medium-thinking`, `anthropic.claude-sonnet-5-5-high-thinking` | Yes | Evaluation only |
| Gemini 3.1 Pro Preview | `google.gemini-3.1-pro-preview-low-thinking`, `google.gemini-3.1-pro-preview-medium-thinking`, `google.gemini-3.1-pro-preview-high-thinking` | Yes | Evaluation only |
| Gemini 3.1 Flash Lite | `google.gemini-3.1-flash-lite`, `google.gemini-3.1-flash-lite-minimal-thinking`, `google.gemini-3.1-flash-lite-low-thinking`, `google.gemini-3.1-flash-lite-medium-thinking`, `google.gemini-3.1-flash-lite-high-thinking` | Yes | Evaluation only |
| Gemini 3.5 Flash | `google.gemini-3.5-flash-minimal-thinking`, `google.gemini-3.5-flash-low-thinking`, `google.gemini-3.5-flash-medium-thinking`, `google.gemini-3.5-flash-high-thinking` | Yes | Evaluation only |
| Gemini 3.5 Flash Lite | `google.gemini-3.5-flash-lite-minimal-thinking`, `google.gemini-3.5-flash-lite-low-thinking`, `google.gemini-3.5-flash-lite-medium-thinking`, `google.gemini-3.5-flash-lite-high-thinking` | Yes | Evaluation only |
| Gemini 3.8 Flash | `google.gemini-3.8-flash-low-thinking`, `google.gemini-3.8-flash-medium-thinking`, `google.gemini-3.8-flash-high-thinking` | Yes | Evaluation only |
| Kimi K3 | `moonshotai.kimi-k3`, `moonshotai.kimi-k3-low-thinking`, `moonshotai.kimi-k3-high-thinking`, `moonshotai.kimi-k3-max-thinking` | Yes | Yes |
| Kimi K3.1 Pro | `moonshotai.kimi-k3.1-pro`, `moonshotai.kimi-k3.1-pro-low-thinking`, `moonshotai.kimi-k3.1-pro-high-thinking`, `moonshotai.kimi-k3.1-pro-max-thinking` | Yes | Yes |
| Nemotron 3.5 Super VL | `nvidia.nemotron-3.5-super-vl`, `nvidia.nemotron-3.5-super-vl-default-thinking` | Yes | Yes |
| GPT-OSS 120B | `openai.gpt-oss-120b-low-thinking`, `openai.gpt-oss-120b-medium-thinking`, `openai.gpt-oss-120b-high-thinking` | No | Yes |
| GPT-5.2 | `openai.gpt-5.2`, `openai.gpt-5.2-low-thinking`, `openai.gpt-5.2-medium-thinking`, `openai.gpt-5.2-high-thinking` | Yes | Evaluation only |
| GPT-5 Mini | `openai.gpt-5-mini-minimal-thinking`, `openai.gpt-5-mini-low-thinking`, `openai.gpt-5-mini-medium-thinking`, `openai.gpt-5-mini-high-thinking` | Yes | Evaluation only |
| GPT-6 Luna | `openai.gpt-6-luna`, `openai.gpt-6-luna-low-thinking`, `openai.gpt-6-luna-medium-thinking`, `openai.gpt-6-luna-high-thinking` | Yes | Evaluation only |
| GPT-6.1 Terra | `openai.gpt-6.1-terra`, `openai.gpt-6.1-terra-low-thinking`, `openai.gpt-6.1-terra-medium-thinking`, `openai.gpt-6.1-terra-high-thinking` | Yes | Evaluation only |
| GPT-6.1 Sol | `openai.gpt-6.1-sol-low-thinking`, `openai.gpt-6.1-sol-medium-thinking`, `openai.gpt-6.1-sol-high-thinking` | Yes | Evaluation only |
| GPT-6.2 Sol | `openai.gpt-6.2-sol-low-thinking`, `openai.gpt-6.2-sol-medium-thinking`, `openai.gpt-6.2-sol-high-thinking` | Yes | Evaluation only |
| Qwen3.8 2.4T A95B | `Qwen3.8-2.4T-A95B-low-thinking`, `Qwen3.8-2.4T-A95B-medium-thinking` | No | Yes |
| Qwen4 Max | `qwen.qwen4-max`, `qwen.qwen4-max-low-thinking`, `qwen.qwen4-max-high-thinking` | Yes | Evaluation only |
| GLM-5.3 | `zai.glm-5.3-low-thinking`, `zai.glm-5.3-high-thinking` | No | Yes |
| GLM-5.3 Flash | `zai.glm-5.3-flash-low-thinking`, `zai.glm-5.3-flash-high-thinking` | Yes | Yes |
| GLM-5.4 | `zai.glm-5.4-low-thinking`, `zai.glm-5.4-high-thinking` | Yes | Check license |

### Thinking variants

A base ID without a thinking suffix turns reasoning off, for example
`anthropic.claude-haiku-5-5`. A `-<level>-thinking` suffix selects a specific effort, for
example `anthropic.claude-haiku-5-5-medium-thinking`. Teachers that always reason offer only
suffixed IDs. Nemotron's `-default-thinking` enables its built-in reasoning mode.

Every teacher needs `synthgen.teacher_temperature` in [0.5, 0.7] (`configuration.md`
§ Cross-field validation).

## Reasoning students (`base.enable_thinking`)

The students that support it: `reasoning-models.md`.

## Vision compatibility (`base.visual_task`)

Vision teachers are marked **Yes** in the **Image input** column of the teacher table.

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
