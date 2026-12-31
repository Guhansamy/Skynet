from contextlib import asynccontextmanager
from datetime import datetime
from fastapi import FastAPI
from pydantic import BaseModel
from pydantic_ai import Agent
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from shared.llm import get_model
from shared.prompts import load_prompt
from shared import watchlist
from agents.movie_graph import movie_graph

# ---------- daily job ----------
async def daily_check():
    for wid, movie, city in watchlist.all_watches():
        try:
            out = await movie_graph.ainvoke({"question": f"{movie} tickets in {city}"})
            watchlist.save_result(wid, out["answer"])
        except Exception as e:
            watchlist.save_result(wid, f"check failed: {e}")

scheduler = AsyncIOScheduler()
scheduler.add_job(daily_check, CronTrigger(hour=9, minute=0))

@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    yield
    scheduler.shutdown()

app = FastAPI(title="Skynet", lifespan=lifespan)

# ---------- request and reply models ----------
class ChatIn(BaseModel):
    message: str

class ChatOut(BaseModel):
    reply: str

# ---------- agents ----------
agent = Agent(get_model(), system_prompt=load_prompt("orchestrator"))
chat_agent = Agent(get_model("gemma3:4b"), system_prompt=load_prompt("chat"))

# ---------- tools (Qwen only) ----------
@agent.tool_plain
def get_time() -> str:
    """Return the current date and time."""
    return datetime.now().isoformat()

@agent.tool_plain
async def find_movie_tickets(request: str) -> str:
    """Find where to book movie tickets. Use for any request about movie
    tickets, seats, showtimes or booking. Pass the user's full request,
    for example '5 seats for Scene in Coimbatore this Saturday'."""
    out = await movie_graph.ainvoke({"question": request})
    return out["answer"]

@agent.tool_plain
def watch_movie_daily(movie: str, city: str) -> str:
    """Use ONLY when the user explicitly asks to check daily or keep watching a movie."""
    watchlist.add(movie, city)
    return f"Okay, I will check {movie} in {city} every day at 9 AM."

@agent.tool_plain
def get_watch_updates() -> str:
    """Show the latest saved results for the movies the user is watching daily."""
    rows = watchlist.latest()
    if not rows:
        return "You are not watching any movies."
    return "\n\n".join(
        f"{m} in {c} (checked {t or 'not yet'}):\n{r or 'no result yet'}"
        for m, c, t, r in rows
    )

@agent.tool_plain
def stop_watching(movie: str) -> str:
    """Stop the daily check for a movie."""
    watchlist.remove(movie)
    return f"Stopped watching {movie}."

# ---------- router ----------
TASK_WORDS = ("ticket", "seat", "movie", "show", "book", "price", "time",
              "track", "alert", "daily", "watch", "update", "stop", "every day")

def is_task(message: str) -> bool:
    m = message.lower()
    return any(w in m for w in TASK_WORDS)

# ---------- endpoints ----------
@app.get("/health")
def health():
    return {"status": "ok"}
    
@app.get("/watchlist", tags=["Watchlist"])
def get_watchlist():
    """Everything currently being checked daily."""
    return watchlist.list_all()

@app.delete("/watchlist/{movie}", tags=["Watchlist"])
def delete_watch(movie: str):
    """Stop watching a movie."""
    watchlist.remove(movie)
    return {"removed": movie}

@app.post("/chat", response_model=ChatOut)
async def chat(body: ChatIn):
    if is_task(body.message):
        result = await agent.run(body.message)       # Qwen + tools
    else:
        result = await chat_agent.run(body.message)  # fast model
    return ChatOut(reply=result.output)