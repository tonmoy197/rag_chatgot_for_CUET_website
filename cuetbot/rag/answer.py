from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from openai import OpenAI

from cuetbot.config import get_settings
from cuetbot.rag.retriever import RetrievalResult


@dataclass(frozen=True)
class Answer:
    answer: str
    as_of: str


SYSTEM_PROMPT = """You are a helpful assistant for CUET website questions.

Rules:
- Answer ONLY using the provided context.
- If the answer is not in the context, say you couldn't find it on the CUET website data.
- Be concise and specific.
- Include short citations by URL in the answer when relevant.
"""


def build_context(rr: RetrievalResult) -> str:
    parts: list[str] = []
    for c in rr.chunk_rows:
        parts.append(
            f"SOURCE: {c['url']}\n"
            f"FETCHED_AT: {c['fetched_at']}\n"
            f"TITLE: {c['title']}\n"
            f"CONTENT:\n{c['content_text']}\n"
        )
    return "\n\n---\n\n".join(parts)


def generate_answer(question: str, rr: RetrievalResult) -> Answer:
    s = get_settings()
    if not s.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set (set it in .env).")

    as_of = datetime.now(timezone.utc).isoformat()
    context = build_context(rr)
    if not context.strip():
        return Answer(answer="I couldn't find relevant information in the CUET website data yet.", as_of=as_of)

    client = OpenAI(api_key=s.openai_api_key)
    resp = client.chat.completions.create(
        model=s.openai_chat_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"QUESTION:\n{question}\n\nCONTEXT:\n{context}"},
        ],
        temperature=0.2,
    )
    text = (resp.choices[0].message.content or "").strip()
    if not text:
        text = "I couldn't generate an answer from the available CUET website context."
    return Answer(answer=text, as_of=as_of)

