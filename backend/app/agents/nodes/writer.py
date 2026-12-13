"""Writer node — formats the final bid analysis report.

Takes the four specialist sections (after critic approval) and produces
a well-structured markdown report suitable for a presales team.
"""

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.state import ReportState
from app.llm.gateway import get_report_llm

_WRITER_SYSTEM = (
    "You are a bid manager writing a bid analysis report for an IT presales team.\n"
    "Combine the four specialist analyses into a markdown report using this structure:\n"
    "# RFP Bid Analysis Report\n"
    "## Executive Summary\n"
    "(2-3 sentences: what the RFP is for, who issued it, opportunity size)\n"
    "## Eligibility Assessment\n"
    "(Can we bid? List criteria we meet and which are uncertain)\n"
    "## Technical Requirements\n"
    "(Key deliverables and SLA commitments)\n"
    "## Key Dates & Required Documents\n"
    "(List or table)\n"
    "## Risk Assessment\n"
    "(Each risk with rating: HIGH / MEDIUM / LOW)\n"
    "## Recommendation\n"
    "(Bid / No-Bid with 2-3 sentence reasoning)\n"
    "Only use information from the specialist sections provided."
)


async def writer_node(state: ReportState) -> dict[str, Any]:
    """Combine all specialist sections into the final markdown report."""
    llm = get_report_llm()

    user_msg = (
        f"ELIGIBILITY ANALYSIS:\n{state['eligibility_section']}\n\n"
        f"TECHNICAL REQUIREMENTS:\n{state['technical_section']}\n\n"
        f"DATES & DOCUMENTS:\n{state['dates_section']}\n\n"
        f"RISK ASSESSMENT:\n{state['risk_section']}"
    )

    messages = [SystemMessage(content=_WRITER_SYSTEM), HumanMessage(content=user_msg)]
    response = await llm.ainvoke(messages)

    return {"report_md": str(response.content).strip()}
