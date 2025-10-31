# app/routes/ask.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List
import os
import openai
from .search import vector_search_topk  # must return list of {"title","url","content"}
from app.prompting import SYSTEM_PROMPT, build_user_prompt

router = APIRouter()

openai.api_key = os.getenv("OPENAI_API_KEY", "")

class AskIn(BaseModel):
    q: str
    top_k: int | None = 5

class AskOut(BaseModel):
    answer: str
    matches: List[dict]

@router.post("/ask", response_model=AskOut)
def ask(payload: AskIn):
    if not payload.q.strip():
        raise HTTPException(status_code=400, detail="Empty question")

    # Soft guardrail for advice-y phrasing
    lower_q = payload.q.lower()
    if any(p in lower_q for p in ["what should i do", "should i", "can you advise", "give me advice"]):
        neutral = ("I can’t provide advice on what actions you should take. "
                   "I can explain what the law says generally if you tell me the code/state.")
        ans = f"{neutral}\n\nThis is general legal information, not legal advice."
        return AskOut(answer=ans, matches=[])

    # Retrieve context
    matches = vector_search_topk(query=payload.q, top_k=payload.top_k or 5)

    # Build prompts
    system = {"role": "system", "content": SYSTEM_PROMPT}
    user   = {"role": "user",   "content": build_user_prompt(payload.q, matches)}

    # Call OpenAI
    try:
        chat = openai.ChatCompletion.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[system, user],
            temperature=0.2,
            max_tokens=800
        )
        answer = chat.choices[0].message["content"].strip()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"LLM error: {e}")

    # Ensure disclaimer present
    if "not legal advice" not in answer.lower():
        answer += "\n\nThis is general legal information, not legal advice."

    return AskOut(answer=answer, matches=matches)
