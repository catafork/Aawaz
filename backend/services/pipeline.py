"""Async AI refinement pipeline."""

from __future__ import annotations

import asyncio

from .ai import llm_configured, refine_with_llm
from .reports import apply_llm_analysis, claim_for_refinement, get_refinement_input, mark_ai_failed

_in_flight: dict[str, asyncio.Task[None]] = {}


def trigger_refinement(report_id: str) -> asyncio.Task[None] | None:
    if not llm_configured():
        return None
    existing = _in_flight.get(report_id)
    if existing and not existing.done():
        return existing

    async def _run() -> None:
        if not claim_for_refinement(report_id):
            return
        try:
            inp = get_refinement_input(report_id)
            if not inp:
                mark_ai_failed(report_id)
                return
            output = await refine_with_llm(inp)
            apply_llm_analysis(report_id, output)
        except Exception as err:
            print(f"[ai] refinement failed for {report_id}: {err}")
            mark_ai_failed(report_id)
        finally:
            _in_flight.pop(report_id, None)

    task = asyncio.create_task(_run())
    _in_flight[report_id] = task
    return task


async def refinement_idle() -> None:
    tasks = list(_in_flight.values())
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
