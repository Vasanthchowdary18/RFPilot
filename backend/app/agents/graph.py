"""LangGraph report generation graph.

Graph topology:
  START → specialists → critic ──(passed or max retries)──→ writer → END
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

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.critic import critic_node
from app.agents.nodes.specialists import run_specialists_node
from app.agents.nodes.writer import writer_node
from app.agents.state import ReportState

_MAX_CRITIC_ITERATIONS = 2


def _should_continue(state: ReportState) -> str:
    """Routing function after critic: write if passed or max retries reached."""
    if state.get("critic_passed") or state.get("critic_iterations", 0) >= _MAX_CRITIC_ITERATIONS:
        return "write"
    return "retry"


def build_graph() -> Any:
    """Build and compile the report generation StateGraph."""
    workflow: StateGraph[ReportState] = StateGraph(ReportState)

    workflow.add_node("specialists", run_specialists_node)
    workflow.add_node("critic", critic_node)
    workflow.add_node("writer", writer_node)

    # specialists → critic always
    workflow.add_edge(START, "specialists")
    workflow.add_edge("specialists", "critic")

    # critic → writer (if passed/max retries) or back to specialists (retry)
    workflow.add_conditional_edges(
        "critic",
        _should_continue,
        {"write": "writer", "retry": "specialists"},
    )

    workflow.add_edge("writer", END)

    return workflow.compile()
