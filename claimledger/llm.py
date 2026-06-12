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
from typing import Protocol, TypeVar

from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


@dataclass
class Citation:
    url: str
    title: str


@dataclass
class SearchOutcome:
    text: str
    citations: list[Citation] = field(default_factory=list)


class LLMBackend(Protocol):
    def structured(self, instructions: str, input_text: str, schema: type[M], *, heavy: bool = False) -> M: ...
    def web_search(self, query: str) -> SearchOutcome: ...


# ---------------------------------------------------------------------------
# OpenAI backend
# ---------------------------------------------------------------------------

class OpenAIBackend:
    """Backed by the OpenAI Responses API.

    Models are env-overridable:
        CLAIMLEDGER_MODEL_LIGHT  (default gpt-4o-mini)  intake/planner/search
        CLAIMLEDGER_MODEL_HEAVY  (default gpt-4o)       extractor/evaluator/writer
    """

    def __init__(self) -> None:
        from openai import OpenAI

        self.client = OpenAI(timeout=180, max_retries=3)
        self.model_light = os.environ.get("CLAIMLEDGER_MODEL_LIGHT", "gpt-4o-mini")
        self.model_heavy = os.environ.get("CLAIMLEDGER_MODEL_HEAVY", "gpt-4o")

    def structured(self, instructions: str, input_text: str, schema: type[M], *, heavy: bool = False) -> M:
        response = self.client.responses.parse(
            model=self.model_heavy if heavy else self.model_light,
            instructions=instructions,
            input=input_text,
            text_format=schema,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise RuntimeError(f"Model returned no parsable {schema.__name__} (status={response.status})")
        return parsed

    def web_search(self, query: str) -> SearchOutcome:
        response = self.client.responses.create(
            model=self.model_light,
            tools=[{"type": "web_search"}],
            instructions=(
                "Search the web for the query and summarize what the sources say. "
                "Cite every source you draw on. Prefer primary sources (papers, "
                "official documents, government data) and reputable news over "
                "blogs and vendor marketing. Never use social media."
            ),
            input=query,
        )
        text_parts: list[str] = []
        citations: list[Citation] = []
        seen: set[str] = set()
        for item in response.output:
            if getattr(item, "type", "") != "message":
                continue
            for content in getattr(item, "content", []) or []:
                if getattr(content, "type", "") != "output_text":
                    continue
                text_parts.append(content.text)
                for ann in getattr(content, "annotations", []) or []:
                    if getattr(ann, "type", "") != "url_citation":
                        continue
                    url = getattr(ann, "url", "")
                    if url and url not in seen:
                        seen.add(url)
                        citations.append(Citation(url=url, title=getattr(ann, "title", "") or url))
        return SearchOutcome(text="\n".join(text_parts), citations=citations)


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

    def web_search(self, query: str) -> SearchOutcome:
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
