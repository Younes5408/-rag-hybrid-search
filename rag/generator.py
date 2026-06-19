from typing import Protocol
from rag.models import RetrievedChunk

REFUSAL = "I don't have information on that."

_SYSTEM = (
    "You are a helpful assistant answering questions about a company's internal "
    "documentation. Answer ONLY using the numbered sources provided. Cite the "
    "sources you use with bracketed numbers like [1] or [2] immediately after the "
    f'relevant statement. If the sources do not contain the answer, reply exactly: "{REFUSAL}"'
)


class Generator(Protocol):
    def generate(self, question: str, context: list[RetrievedChunk]) -> str:
        ...


def build_prompt(question: str, context: list[RetrievedChunk]) -> str:
    lines = [_SYSTEM, "", "Sources:"]
    for i, rc in enumerate(context, start=1):
        lines.append(f"[{i}] ({rc.chunk.source}) {rc.chunk.text}")
    lines += ["", f"Question: {question}", "", "Answer:"]
    return "\n".join(lines)


class GroqGenerator:
    def __init__(self, api_key: str, model: str = "llama-3.1-8b-instant"):
        from groq import Groq
        if not api_key:
            raise ValueError("GROQ_API_KEY is not set")
        self._client = Groq(api_key=api_key)
        self._model = model

    def generate(self, question: str, context: list[RetrievedChunk]) -> str:
        if not context:
            return REFUSAL
        prompt = build_prompt(question, context)
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
        )
        return resp.choices[0].message.content.strip()
