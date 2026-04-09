from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from cuetbot.db.migrate import init_db
from cuetbot.rag.answer import generate_answer
from cuetbot.rag.retriever import retrieve


app = FastAPI(title="CUETBot", version="0.1.0")


class ChatRequest(BaseModel):
    question: str


class SourceOut(BaseModel):
    url: str
    title: str
    page_number: int | None = None
    fetched_at: str


class ChatResponse(BaseModel):
    answer: str
    as_of: str
    sources: list[SourceOut]


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return """<!doctype html>
<html>
  <head>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1"/>
    <title>CUETBot</title>
    <style>
      body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif; margin: 0; background: #0b1220; color: #e8eefc; }
      .wrap { max-width: 880px; margin: 0 auto; padding: 24px; }
      .card { background: #121a2b; border: 1px solid #23304c; border-radius: 16px; padding: 16px; }
      .row { display: flex; gap: 10px; margin-top: 12px; }
      input { flex: 1; padding: 12px 14px; border-radius: 12px; border: 1px solid #2a3a5e; background: #0d1527; color: #e8eefc; }
      button { padding: 12px 14px; border-radius: 12px; border: 1px solid #2a3a5e; background: #2c6bed; color: white; cursor: pointer; }
      button:disabled { opacity: 0.6; cursor: not-allowed; }
      pre { white-space: pre-wrap; word-break: break-word; }
      a { color: #9cc3ff; }
      .muted { color: #a8b3cc; font-size: 13px; }
    </style>
  </head>
  <body>
    <div class="wrap">
      <h2>CUETBot (local)</h2>
      <div class="card">
        <div class="muted">Tip: run ingestion+embedding first, then ask questions. Answers will show citations.</div>
        <pre id="out">Ready.</pre>
        <div class="row">
          <input id="q" placeholder="Ask about CUET website..." />
          <button id="btn">Ask</button>
        </div>
      </div>
    </div>
    <script>
      const out = document.getElementById('out');
      const q = document.getElementById('q');
      const btn = document.getElementById('btn');
      async function ask() {
        const question = q.value.trim();
        if (!question) return;
        btn.disabled = true;
        out.textContent = "Thinking...";
        try {
          const res = await fetch("/chat", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({question})
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data?.detail || "Request failed");
          let txt = data.answer + "\\n\\n---\\nAs of: " + data.as_of + "\\n\\nSources:\\n";
          for (const s of (data.sources || [])) {
            txt += "- " + s.title + " (" + s.url + ")" + (s.page_number ? (" p." + s.page_number) : "") + "\\n";
          }
          out.textContent = txt;
        } catch (e) {
          out.textContent = "Error: " + (e?.message || e);
        } finally {
          btn.disabled = false;
        }
      }
      btn.addEventListener('click', ask);
      q.addEventListener('keydown', (e) => { if (e.key === 'Enter') ask(); });
    </script>
  </body>
</html>"""


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    init_db()
    rr = retrieve(req.question, top_k=8)
    ans = generate_answer(req.question, rr)
    return ChatResponse(
        answer=ans.answer,
        as_of=ans.as_of,
        sources=[SourceOut(url=s.url, title=s.title, page_number=s.page_number, fetched_at=s.fetched_at) for s in rr.sources],
    )

