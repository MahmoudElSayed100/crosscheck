"""Structured outputs for each role. These are what the models must return."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubQuestion(Strict):
    question: str
    search_query: str
    evidence_needed: str


class Plan(Strict):
    sub_questions: list[SubQuestion]


class FoundClaim(Strict):
    text: str
    source_id: str
    quote: str


class Findings(Strict):
    claims: list[FoundClaim]


class Judgement(Strict):
    reason: str
    supports: Literal["yes", "partly", "no"]
    contradiction: bool
    contradicting_quote: str


class Sentence(Strict):
    text: str
    claim_ids: list[str]


class Report(Strict):
    short_answer: list[Sentence]
    details: list[Sentence]
    disagreements: list[Sentence]


class Queries(Strict):
    queries: list[str]


class SoloClaim(Strict):
    claim_id: str
    text: str
    source_id: str
    quote: str


class SoloAnswer(Strict):
    claims: list[SoloClaim]
    report: Report
