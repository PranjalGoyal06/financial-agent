from __future__ import annotations

from app.agents.reactive.evidence import build_evidence_pack, execute_retrieval
from app.agents.reactive.classify import classify_intent
from app.agents.reactive.reasoning import final_reasoning
from app.agents.reactive.state import ReactiveState

# ── Node name constants ───────────────────────────────────────────────────────

CLASSIFY_INTENT = "classify_intent"
EXECUTE_RETRIEVAL = "execute_retrieval"
BUILD_EVIDENCE_PACK = "build_evidence_pack"
FINAL_REASONING = "final_reasoning"


# ── Routing ───────────────────────────────────────────────────────────────────


def _route_after_classify(state: ReactiveState) -> str:
    """Skip evidence nodes entirely for generic intent."""
    if state.get("intent") == "generic":
        return FINAL_REASONING
    return EXECUTE_RETRIEVAL


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_reactive_graph():
    """Build and compile the reactive reasoning graph.

    Node order:
      classify_intent → [execute_retrieval → build_evidence_pack] → final_reasoning

    The bracket is conditional: generic intent skips directly to final_reasoning.

    Returns:
        A compiled LangGraph CompiledStateGraph. Invoke with:
            graph.invoke({
                "session_id": "...",
                "graph_run_id": "...",
                "user_query": "...",
                "portfolio_context": "...",
            })
    """
    try:
        from langgraph.graph import END, StateGraph
    except ImportError as exc:
        raise ImportError(
            "LangGraph is required. Install it with: pip install langgraph"
        ) from exc

    graph: StateGraph = StateGraph(ReactiveState)

    graph.add_node(CLASSIFY_INTENT, classify_intent)
    graph.add_node(EXECUTE_RETRIEVAL, execute_retrieval)
    graph.add_node(BUILD_EVIDENCE_PACK, build_evidence_pack)
    graph.add_node(FINAL_REASONING, final_reasoning)

    graph.set_entry_point(CLASSIFY_INTENT)

    graph.add_conditional_edges(
        CLASSIFY_INTENT,
        _route_after_classify,
        {
            EXECUTE_RETRIEVAL: EXECUTE_RETRIEVAL,
            FINAL_REASONING: FINAL_REASONING,
        },
    )

    graph.add_edge(EXECUTE_RETRIEVAL, BUILD_EVIDENCE_PACK)
    graph.add_edge(BUILD_EVIDENCE_PACK, FINAL_REASONING)
    graph.add_edge(FINAL_REASONING, END)

    return graph.compile()


# Convenience alias
build_graph = build_reactive_graph
