"""
GhostCopilot RAG package.

Public API (IC-04):
    load_context(resume_text, jd_text) -> str
    retrieve_relevant(context_id, query, top_k=3) -> list[str]
    get_system_prompt(context_id, query="") -> str
"""

from .store import load_context, retrieve_relevant, get_system_prompt

__all__ = ["load_context", "retrieve_relevant", "get_system_prompt"]
