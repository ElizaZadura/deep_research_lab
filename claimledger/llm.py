"""
LLM access layer.

Two operations cover the whole pipeline:
- structured(instructions, input, schema): one model call returning a
  validated pydantic object (OpenAI Responses API structured outputs).
- web_search(query): one search-grounded call returning the answer text
  plus REAL url citations (the Responses API web_search tool).

OpenAIBackend talks to the API. MockBackend produces deterministic canned
outputs so the entire pipeline can run and be tested offline.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol, TypeVar

from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


@dataclass
class Citation:
    url: str
    title: str
    evidence: str = ""
    start_index: int | None = None
    end_index: int | None = None


@dataclass
class SearchOutcome:
    text: str
    citations: list[Citation] = field(default_factory=list)
    consulted_urls: list[str] = field(default_factory=list)


class LLMBackend(Protocol):
    def structured(self, instructions: str, input_text: str, schema: type[M], *, heavy: bool = False) -> M: ...
    def web_search(
        self,
        query: str,
        *,
        as_of_date: date,
        search_intent: str,
    ) -> SearchOutcome: ...


def citation_local_evidence(text: str, start_index: int | None, end_index: int | None) -> str:
    """Return the paragraph/list item associated with one inline citation.

    Responses API citation offsets identify the inline citation location, not a
    complete evidence span. Search prompts ask for one source-backed finding per
    paragraph/list item, so the containing block is the narrowest reliable unit.
    """
    if not text:
        return ""
    if start_index is None or start_index < 0 or start_index > len(text):
        return text.strip()
    end_index = max(start_index, min(end_index or start_index, len(text)))

    block_start = text.rfind("\n", 0, start_index)
    block_start = 0 if block_start < 0 else block_start + 1
    block_end = text.find("\n", end_index)
    block_end = len(text) if block_end < 0 else block_end
    block = text[block_start:block_end].strip()

    # If the response used prose paragraphs rather than list items, include the
    # full paragraph but never the whole multi-source response.
    if not block:
        para_start = text.rfind("\n\n", 0, start_index)
        para_end = text.find("\n\n", end_index)
        block = text[
            0 if para_start < 0 else para_start + 2:
            len(text) if para_end < 0 else para_end
        ].strip()
    return block


# ---------------------------------------------------------------------------
# OpenAI backend
# ---------------------------------------------------------------------------

class OpenAIBackend:
    """Backed by the OpenAI Responses API.

    Models are env-overridable:
        CLAIMLEDGER_MODEL_LIGHT   (default gpt-5.6-terra) intake/planning/audit
        CLAIMLEDGER_MODEL_SEARCH  (default gpt-5.6-terra) agentic web search
        CLAIMLEDGER_MODEL_HEAVY   (default gpt-5.6-sol) extraction/evaluation/writing
    """

    def __init__(self) -> None:
        from openai import OpenAI

        self.client = OpenAI(timeout=180, max_retries=3)
        self.model_light = os.environ.get("CLAIMLEDGER_MODEL_LIGHT", "gpt-5.6-terra")
        self.model_search = os.environ.get("CLAIMLEDGER_MODEL_SEARCH", "gpt-5.6-terra")
        self.model_heavy = os.environ.get("CLAIMLEDGER_MODEL_HEAVY", "gpt-5.6-sol")

    def structured(self, instructions: str, input_text: str, schema: type[M], *, heavy: bool = False) -> M:
        response = self.client.responses.parse(
            model=self.model_heavy if heavy else self.model_light,
            reasoning={"effort": "medium" if heavy else "low"},
            instructions=instructions,
            input=input_text,
            text_format=schema,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise RuntimeError(f"Model returned no parsable {schema.__name__} (status={response.status})")
        return parsed

    def web_search(
        self,
        query: str,
        *,
        as_of_date: date,
        search_intent: str,
    ) -> SearchOutcome:
        response = self.client.responses.create(
            model=self.model_search,
            reasoning={"effort": "medium"},
            tools=[{"type": "web_search", "search_context_size": "high"}],
            tool_choice="required",
            include=["web_search_call.action.sources"],
            instructions=(
                f"Today and the inclusive research cutoff are {as_of_date.isoformat()}. "
                f"Search intent: {search_intent}. Search the live web; do not answer "
                "from model memory. Establish what was true through the cutoff, and "
                "actively check for newer releases, amendments, deprecations, status "
                "changes, or superseding evidence when the topic can change. "
                "Prefer primary research, official current documentation, registries, "
                "government data, and reputable independent reporting. Never use "
                "social media. Return one concise bullet or paragraph per source-backed "
                "finding. Put its publication or last-updated date in ISO format when "
                "the source exposes one; say 'date not exposed' otherwise. Attach the "
                "inline citation to that same bullet. Distinguish current status from "
                "historical background and cite every factual statement."
            ),
            input=query,
        )
        text_parts: list[str] = []
        citations_by_url: dict[str, Citation] = {}
        evidence_by_url: dict[str, list[str]] = {}
        consulted_urls: list[str] = []
        consulted_seen: set[str] = set()
        for item in response.output:
            item_type = getattr(item, "type", "")
            if item_type == "web_search_call":
                action = getattr(item, "action", None)
                for source in getattr(action, "sources", None) or []:
                    url = getattr(source, "url", "") or (
                        source.get("url", "") if isinstance(source, dict) else ""
                    )
                    if url and url not in consulted_seen:
                        consulted_seen.add(url)
                        consulted_urls.append(url)
                continue
            if item_type != "message":
                continue
            for content in getattr(item, "content", []) or []:
                if getattr(content, "type", "") != "output_text":
                    continue
                content_text = content.text
                text_parts.append(content_text)
                for ann in getattr(content, "annotations", []) or []:
                    if getattr(ann, "type", "") != "url_citation":
                        continue
                    url = getattr(ann, "url", "")
                    if not url:
                        continue
                    start = getattr(ann, "start_index", None)
                    end = getattr(ann, "end_index", None)
                    evidence = citation_local_evidence(content_text, start, end)
                    if evidence and evidence not in evidence_by_url.setdefault(url, []):
                        evidence_by_url[url].append(evidence)
                    citations_by_url.setdefault(
                        url,
                        Citation(
                            url=url,
                            title=getattr(ann, "title", "") or url,
                            start_index=start,
                            end_index=end,
                        ),
                    )
        citations = []
        for url, citation in citations_by_url.items():
            citation.evidence = "\n".join(evidence_by_url.get(url, []))
            citations.append(citation)
        return SearchOutcome(
            text="\n".join(text_parts),
            citations=citations,
            consulted_urls=consulted_urls,
        )


# ---------------------------------------------------------------------------
# Mock backend (offline demo + tests)
# ---------------------------------------------------------------------------

class MockBackend:
    """Deterministic canned outputs keyed on the requested schema type.

    Simulates a research run about standing desks with a deliberately mixed
    bag of sources (primary, news, vendor, blog) so the evaluator/scoring
    path produces an interesting ledger.
    """

    def structured(self, instructions: str, input_text: str, schema: type[M], *, heavy: bool = False) -> M:
        from . import mockdata

        return mockdata.respond(schema, input_text)

    def web_search(
        self,
        query: str,
        *,
        as_of_date: date,
        search_intent: str,
    ) -> SearchOutcome:
        from . import mockdata

        return mockdata.search(query)


def make_backend(mock: bool = False) -> LLMBackend:
    if mock:
        return MockBackend()
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Put it in a .env file in the project root "
            "or your environment, or run with --mock for the offline demo."
        )
    return OpenAIBackend()
