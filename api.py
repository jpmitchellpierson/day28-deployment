import os
import json
from datetime import datetime
from anthropic import Anthropic
from tavily import TavilyClient
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="SaveSmart Agent API", version="1.0.0")

# Allow frontend to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

claude = Anthropic()
tavily = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))

CURRENT_DATE = datetime.now().strftime("%B %d, %Y")


# --- Request/Response models ---
class PlanRequest(BaseModel):
    goal: str
    context: str = ""


class ExecuteRequest(BaseModel):
    goal: str
    action: dict
    previous_results: str = ""


class SynthesizeRequest(BaseModel):
    goal: str
    completed_actions: list


# --- ENDPOINTS ---

@app.get("/")
def root():
    return {
        "name": "SaveSmart Agent API",
        "version": "1.0.0",
        "status": "running",
        "date": CURRENT_DATE
    }


@app.get("/health")
def health():
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.post("/plan")
def plan_actions(request: PlanRequest):
    try:
        response = claude.messages.create(
            model="claude-opus-4-7",
            max_tokens=1024,
            system=f"""You are an AI assistant that plans actions carefully.
Today is {CURRENT_DATE}.

Break the goal into 3-5 specific actions.
Classify each action's risk:
- low: reversible, no external impact
- medium: some external impact
- high: irreversible or significant impact

Return JSON array:
[
  {{
    "action_id": 1,
    "description": "what you will do",
    "reason": "why needed",
    "risk_level": "low|medium|high",
    "requires_approval": true|false
  }}
]

Mark requires_approval true for medium/high risk.
Return only valid JSON.""",
            messages=[{
                "role": "user",
                "content": f"Goal: {request.goal}\nContext: {request.context}\n\nPlan the actions."
            }]
        )

        text = response.content[0].text
        text = text.replace("```json", "").replace("```", "").strip()
        actions = json.loads(text)
        return {"actions": actions, "goal": request.goal}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/execute")
def execute_action(request: ExecuteRequest):
    try:
        action = request.action
        risk = action.get("risk_level", "low")

        if risk == "low":
            if "search" in action.get("description", "").lower():
                results = tavily.search(query=request.goal, max_results=3)
                content = "\n".join([r["content"][:300] for r in results["results"]])

                response = claude.messages.create(
                    model="claude-opus-4-7",
                    max_tokens=512,
                    system="Complete this research task concisely.",
                    messages=[{
                        "role": "user",
                        "content": f"Goal: {request.goal}\nSearch results: {content}\n\nSummarize findings."
                    }]
                )
                return {"result": response.content[0].text, "auto_executed": True}

            else:
                response = claude.messages.create(
                    model="claude-opus-4-7",
                    max_tokens=512,
                    system=f"Complete this action: {action.get('description')}. Today is {CURRENT_DATE}.",
                    messages=[{
                        "role": "user",
                        "content": f"Goal: {request.goal}\nPrevious: {request.previous_results}\n\nComplete the action."
                    }]
                )
                return {"result": response.content[0].text, "auto_executed": True}

        else:
            response = claude.messages.create(
                model="claude-opus-4-7",
                max_tokens=512,
                system=f"Draft exactly what you would do for human review. Today is {CURRENT_DATE}.",
                messages=[{
                    "role": "user",
                    "content": f"Goal: {request.goal}\nAction: {action.get('description')}\nPrevious: {request.previous_results}\n\nDraft the specific output for approval."
                }]
            )
            return {"result": response.content[0].text, "auto_executed": False, "requires_approval": True}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/synthesize")
def synthesize(request: SynthesizeRequest):
    try:
        results_text = "\n\n".join([
            f"Step {i+1}: {a.get('action', {}).get('description', 'Unknown')}\nResult: {a.get('result', '')}"
            for i, a in enumerate(request.completed_actions)
        ])

        response = claude.messages.create(
            model="claude-opus-4-7",
            max_tokens=1024,
            system="Synthesize the results of completed actions into a clear, concise summary.",
            messages=[{
                "role": "user",
                "content": f"Goal: {request.goal}\n\nCompleted actions:\n{results_text}\n\nProvide a final summary."
            }]
        )
        return {"summary": response.content[0].text}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))