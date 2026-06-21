---
tags: [concept, phase-1]
code: rag/generator.py
anki: "RAG Bootcamp::Phase 1"
---

# Generation

## What it is
Generation is the final reasoning step: given the user's question and the retrieved context chunks, an LLM produces a natural-language answer. This codebase defines a `Generator` protocol with a single `generate(question, context)` method. The concrete implementation, `GroqGenerator`, calls the Groq API with the `llama-3.1-8b-instant` model at low temperature (0.1 for determinism). The prompt is assembled by `build_prompt()`: it concatenates an instruction text (telling the model to answer only from the numbered sources and to use bracketed citations like `[1]` or `[2]`), the numbered source chunks, and the question — all joined into a single string that is sent as one `role: "user"` message. There is no separate system-role message; everything goes in the user turn. If no context chunks are provided, the generator immediately returns a fixed refusal string without calling the API.

## Why / when it matters
Without grounding the LLM in retrieved context, it would answer from its training data — which may be outdated, wrong, or hallucinated. The instruction ("answer ONLY using the numbered sources") is what makes this RAG rather than just chat: it forces the model to stay within the retrieved evidence. Note that this instruction is not a system-role message — it is part of the same user message as the sources and question. Low temperature (0.1) reduces randomness so answers are reproducible. The `Generator` protocol means you can swap Groq for any other LLM provider without changing the rest of the pipeline. The citation format `[1]` is not decorative — it feeds directly into the next stage, Citations, which parses those markers to extract the exact sources used.

## How it connects
- Upstream: [[Fusion (RRF)]]
- Downstream: [[Citations]]

## In this codebase
- [rag/generator.py](../../rag/generator.py)

## Anki questions
- (placeholder — mirror question-side prompts here once pushed)
