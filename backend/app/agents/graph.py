"""LangGraph report generation graph.

Graph topology:
  START → plan → specialists → critic ──(passed or max retries)──→ writer → END
                            └──(failed, iterations < 2)──→ specialists

The critic can send the graph back to specialists at most once (max 2 total
specialist runs). This prevents runaway LLM costs while still allowing
one quality-improvement loop.

Usage:
  graph = build_graph()
  result = await graph.ainvoke(
      {"doc_id": "...", "user_id": "...", "critic_iterations": 0,
       "critic_passed": False, "critic_feedback": ""},
      config={"configurable": {"db": db}},
  )
  report_md = result["report_md"]
"""

import json
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.agents.nodes.critic import critic_node
from app.agents.nodes.specialists import run_specialists_node
from app.agents.nodes.writer import writer_node
from app.agents.state import ReportState
from app.db.repositories.profile_repo import ProfileRepository

_MAX_CRITIC_ITERATIONS = 2


def _should_continue(state: ReportState) -> str:
    """Routing function after critic: write if passed or max retries reached."""
    if state.get("critic_passed") or state.get("critic_iterations", 0) >= _MAX_CRITIC_ITERATIONS:
        return "write"
    return "retry"


async def plan(state: ReportState, config: RunnableConfig) -> dict[str, str]:
    profile = await ProfileRepository(config["configurable"]["db"]).find_by_user(state["user_id"])
    if profile:
        profile.pop("user_id", None)
    return {"company": json.dumps(profile)[:4000] if profile else ""}


async def review(state: ReportState, config: RunnableConfig) -> dict[str, Any]:
    """Give the critic source text from this report's document, bounded per passage."""
    db = config["configurable"]["db"]
    rows = (
        await db["chunks"]
        .find(
            {
                "user_id": state["user_id"],
                "doc_id": state["doc_id"],
                "chunk_id": {"$in": state["citations"]},
                "is_parent": True,
            },
            {"text": 1, "page_start": 1, "page_end": 1},
        )
        .to_list(length=20)
    )
    evidence = "\n".join(
        f"Pages {row['page_start']}-{row['page_end']}: {row['text'][:650]}" for row in rows
    )
    return await critic_node({**state, "evidence": evidence})


def build_graph(start: str = "plan") -> Any:
    """Build and compile the report generation StateGraph."""
    workflow: StateGraph[ReportState] = StateGraph(ReportState)

    workflow.add_node("plan", plan)
    workflow.add_node("specialists", run_specialists_node)
    workflow.add_node("critic", review)
    workflow.add_node("writer", writer_node)

    # specialists → critic always
    workflow.add_edge(START, start)
    workflow.add_edge("plan", "specialists")
    workflow.add_edge("specialists", "critic")

    # critic → writer (if passed/max retries) or back to specialists (retry)
    workflow.add_conditional_edges(
        "critic",
        _should_continue,
        {"write": "writer", "retry": "specialists"},
    )

    workflow.add_edge("writer", END)

    return workflow.compile()
