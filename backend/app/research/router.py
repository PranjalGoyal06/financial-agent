from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.checkpointer import get_checkpointer_context
from app.config import settings
from app.db import AsyncSessionLocal, get_session
from app.instruments.identity import to_symbol
from app.llm.provider import gemini_run_guard
from app.models import (
    Artifact,
    ResearchRunEventModel,
    ResearchRunModel,
    ResearchScheduleModel,
    utc_now,
)
from app.portfolio.service import get_ticker_recommendation
from app.research.budget import BudgetCallback, research_budget
from app.research.graph import build_research_graph
from app.research.logger import (
    cleanup_sse_queue,
    get_new_sse_queue,
    get_run_logger,
    remove_sse_queue,
)
from app.research.scoring import (
    TickerTrackRecord,
    TrackRecordSummary,
    build_summary,
    build_ticker_record,
)
from app.watchlist.service import get_watchlist

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/research", tags=["Research"])

# Active Background Tasks Registry for Cancellation
_ACTIVE_TASKS: dict[str, asyncio.Task] = {}

# ── Background Task Runner ────────────────────────────────────────────────────


def _initial_state(run_id: str, user_id: str, watchlist_id: str | None, async_execution: bool) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "user_id": user_id,
        "watchlist_id": watchlist_id,
        "async_execution": async_execution,
        "tickers": [],
        "discovered_tickers": [],
        "sectors": [],
        "ticker_to_sector": {},
        "macro_evidence": None,
        "sector_evidence": {},
        "ticker_evidence": {},
        "portfolio_evidence": None,
        "macro_synthesis": None,
        "sector_synthesis": {},
        "ticker_synthesis": {},
        "portfolio_synthesis": None,
        "drift_reports": {},
        "errors": [],
    }


async def _mark_run(run_id: str, user_id: str, watchlist_id: str | None, resume: bool) -> bool:
    """Create the run row, or flip an existing one back to running on resume."""
    try:
        async with AsyncSessionLocal() as session:
            if resume:
                db_run = await session.get(ResearchRunModel, run_id)
                if db_run is None:
                    return False
                db_run.status = "running"
                db_run.completed_at = None
            else:
                session.add(ResearchRunModel(id=run_id, user_id=user_id, watchlist_id=watchlist_id, status="running"))
            await session.commit()
        return True
    except Exception as e:
        logger.error("Failed to record research run %s: %s", run_id, e)
        return False


async def _run_research_graph(
    run_id: str,
    user_id: str,
    watchlist_id: str | None = None,
    async_execution: bool = True,
    resume: bool = False,
) -> None:
    """Run (or resume) the research graph for one run, checkpointed under thread_id=run_id."""
    logger.info("Starting deep research | run_id=%s watchlist_id=%s resume=%s", run_id, watchlist_id, resume)
    if not await _mark_run(run_id, user_id, watchlist_id, resume):
        return

    run_logger = get_run_logger(run_id)
    run_logger.log_event("workflow", "node_start", f"{'Resuming' if resume else 'Starting'} deep research run {run_id}")

    final_status = "failed"
    run_errors: list[str] = []
    usage: dict[str, Any] = {}
    try:
        with (
            gemini_run_guard(),
            research_budget(settings.research_max_llm_calls, settings.research_max_minutes) as budget,
        ):
            config = {
                "configurable": {"thread_id": run_id},
                "callbacks": [BudgetCallback(budget)],
                "max_concurrency": max(1, settings.research_ticker_concurrency),
            }
            async with get_checkpointer_context() as checkpointer:
                graph = build_research_graph().compile(checkpointer=checkpointer)
                payload = None if resume else _initial_state(run_id, user_id, watchlist_id, async_execution)
                final_state = await graph.ainvoke(payload, config)
                # Checkpoints only matter for resuming an unfinished run.
                try:
                    await checkpointer.adelete_thread(run_id)
                except Exception as exc:
                    logger.warning("Could not drop checkpoints for %s: %s", run_id, exc)
            usage = budget.usage()
        run_errors = list(final_state.get("errors") or [])
        final_status = "completed"
        run_logger.log_event("workflow", "node_complete", f"Deep research run {run_id} completed", {"budget": usage})
    except asyncio.CancelledError:
        final_status = "cancelled"
        # The terminal run_cancelled event is logged in finally; no run_failed here.
        run_logger.log_event("workflow", "node_warning", f"Run {run_id} was cancelled by user")
    except Exception as exc:
        final_status = "failed"
        run_errors = [f"Run failed: {type(exc).__name__}: {exc}"]
        run_logger.log_exception("workflow", exc, f"Workflow execution failed for run_id={run_id}")
        logger.exception("Deep research run failed | run_id=%s", run_id)
    finally:
        _ACTIVE_TASKS.pop(run_id, None)
        try:
            async with AsyncSessionLocal() as session:
                db_run = await session.get(ResearchRunModel, run_id)
                if db_run:
                    db_run.status = final_status
                    db_run.errors = run_errors
                    db_run.completed_at = utc_now()
                    await session.commit()
        except Exception as e:
            logger.error("Failed to update ResearchRunModel status for %s: %s", run_id, e)

        term_event = {"completed": "run_completed", "cancelled": "run_cancelled"}.get(final_status, "run_failed")
        summary = f"Run {final_status}"
        if final_status == "completed" and run_errors:
            summary += f" with {len(run_errors)} failed section{'s' if len(run_errors) != 1 else ''}"
        run_logger.log_event("workflow", term_event, summary, {"errors": run_errors, "budget": usage})

        # Let SSE subscribers drain the terminal event before dropping the queue.
        await asyncio.sleep(5)
        cleanup_sse_queue(run_id)


# ── REST Endpoints ────────────────────────────────────────────────────────────

@router.post("/trigger", status_code=status.HTTP_202_ACCEPTED)
async def trigger_research(
    watchlist_id: str | None = Query(default=None, description="Optional ID of a specific watchlist to run against"),
    async_execution: bool = Query(default=True, description="Whether to run research steps asynchronously"),
    user_id: str = settings.default_user_id,
) -> dict[str, str]:
    """Trigger a deep research analysis workflow run in the background."""
    run_id = f"run_{uuid4().hex[:12]}"
    
    # Spawn background task
    task = asyncio.create_task(_run_research_graph(run_id, user_id, watchlist_id, async_execution))
    _ACTIVE_TASKS[run_id] = task
    
    return {
        "run_id": run_id,
        "status": "running",
    }

@router.post("/resume/{run_id}", status_code=status.HTTP_202_ACCEPTED)
async def resume_research(run_id: str, session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Resume a failed or cancelled run from its last checkpoint; finished steps are not redone."""
    run = await session.get(ResearchRunModel, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Research run ID '{run_id}' not found.")
    if run_id in _ACTIVE_TASKS or run.status == "running":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Run is still running.")
    if run.status == "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Run already completed.")
    task = asyncio.create_task(_run_research_graph(run_id, run.user_id, run.watchlist_id, resume=True))
    _ACTIVE_TASKS[run_id] = task
    return {"run_id": run_id, "status": "running"}


@router.post("/cancel/{run_id}")
async def cancel_research(run_id: str) -> dict[str, str]:
    """Cancel an active background deep research run."""
    task = _ACTIVE_TASKS.get(run_id)
    if task and not task.done():
        task.cancel()
        return {"status": "cancelled", "message": f"Run {run_id} cancellation requested."}
    return {"status": "not_running", "message": f"Run {run_id} is not currently active."}

@router.get("/status/{run_id}")
async def get_run_status(run_id: str, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Retrieve the status of a triggered deep research run, with any failed sections."""
    res = await session.execute(select(ResearchRunModel).where(ResearchRunModel.id == run_id))
    run = res.scalar_one_or_none()

    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research run ID '{run_id}' not found.",
        )
        
    return {
        "run_id": run_id,
        "status": run.status,
        "failed_sections": len(run.errors or []),
        "errors": run.errors or [],
    }

@router.get("/logs/{run_id}")
async def get_run_logs(run_id: str, node: str | None = None):
    """Retrieve Tier-2 granular JSONL logs for a run."""
    import asyncio
    import os
    
    log_dir = "logs/runs"
    filepath = os.path.join(log_dir, f"{run_id}.jsonl")
    
    if not os.path.exists(filepath):
        return []
        
    logs = []
    try:
        def read_logs():
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        entry = json.loads(line)
                        if node and entry.get("node") != node:
                            continue
                        logs.append(entry)
                    except json.JSONDecodeError:
                        continue
        
        await asyncio.to_thread(read_logs)
    except Exception as e:
        logger.error(f"Failed to read logs for run {run_id}: {e}")
        
    return logs

@router.get("/stream/{run_id}")
async def stream_run_events(run_id: str, session: AsyncSession = Depends(get_session)):
    """SSE endpoint for live-streaming run events, replays backlog first."""
    
    # Check if run exists
    stmt = select(ResearchRunModel).where(ResearchRunModel.id == run_id)
    res = await session.execute(stmt)
    db_run = res.scalar_one_or_none()
    
    if not db_run:
        raise HTTPException(status_code=404, detail="Run not found")
        
    async def event_generator():
        # 1. Subscribe to SSE live events FIRST to prevent race condition
        queue = get_new_sse_queue(run_id)
        
        seen_events = set()

        try:
            # 2. Backlog Replay
            async with AsyncSessionLocal() as replay_session:
                backlog_stmt = select(ResearchRunEventModel).where(ResearchRunEventModel.run_id == run_id).order_by(ResearchRunEventModel.created_at.asc())
                backlog_res = await replay_session.execute(backlog_stmt)
                for ev in backlog_res.scalars():
                    data = {
                        "timestamp": ev.created_at.isoformat(),
                        "run_id": ev.run_id,
                        "node": ev.node,
                        "target": ev.target,
                        "level": ev.level,
                        "event_type": ev.event_type,
                        "summary": ev.summary,
                        "payload": ev.payload_json,
                    }
                    event_hash = f"{data['timestamp']}-{data['node']}-{data['event_type']}"
                    seen_events.add(event_hash)
                    yield f"event: node_event\ndata: {json.dumps(data)}\n\n"
        
            # Check if run is already completed before entering live subscription
            async with AsyncSessionLocal() as check_session:
                check_res = await check_session.execute(select(ResearchRunModel.status).where(ResearchRunModel.id == run_id))
                status_val = check_res.scalar_one_or_none()
                if status_val in ("completed", "failed", "cancelled"):
                    yield f"event: node_event\ndata: {json.dumps({'event_type': 'run_' + status_val, 'run_id': run_id, 'timestamp': utc_now().isoformat()})}\n\n"
                    return
                elif status_val == "running" and run_id not in _ACTIVE_TASKS:
                    yield f"event: node_event\ndata: {json.dumps({'event_type': 'run_failed', 'run_id': run_id, 'timestamp': utc_now().isoformat(), 'summary': 'Run interrupted (process restarted)'})}\n\n"
                    return
                    
            # 3. Live Subscription
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=2.0)
                    event_hash = f"{event['timestamp']}-{event['node']}-{event['event_type']}"
                    if event_hash not in seen_events:
                        seen_events.add(event_hash)
                        yield f"event: node_event\ndata: {json.dumps(event)}\n\n"
                    
                    queue.task_done()
                    if event.get("event_type") in ("run_completed", "run_failed", "run_cancelled"):
                        break
                except asyncio.TimeoutError:
                    # Keep-alive or check run status
                    async with AsyncSessionLocal() as check_session:
                        check_res = await check_session.execute(select(ResearchRunModel.status).where(ResearchRunModel.id == run_id))
                        if check_res.scalar_one_or_none() in ("completed", "failed", "cancelled"):
                            break
        finally:
            remove_sse_queue(run_id, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/events/{run_id}")
async def get_run_events(
    run_id: str,
    after: str | None = Query(default=None, description="ISO timestamp cursor"),
    session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Polling fallback for clients dropping SSE."""
    stmt = select(ResearchRunEventModel).where(ResearchRunEventModel.run_id == run_id)
    if after:
        try:
            after_dt = datetime.fromisoformat(after.replace("Z", "+00:00"))
            stmt = stmt.where(ResearchRunEventModel.created_at > after_dt)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid ISO timestamp format for 'after' parameter")
            
    stmt = stmt.order_by(ResearchRunEventModel.created_at.asc())
    res = await session.execute(stmt)
    events = res.scalars().all()
    
    return {
        "run_id": run_id,
        "events": [
            {
                "timestamp": ev.created_at.isoformat(),
                "node": ev.node,
                "target": ev.target,
                "event_type": ev.event_type,
                "level": ev.level,
                "summary": ev.summary,
                "payload": ev.payload_json,
            }
            for ev in events
        ]
    }

@router.get("/runs")
async def list_runs(
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session)
) -> dict[str, list[dict]]:
    """List historical research runs."""
    stmt = select(ResearchRunModel).where(ResearchRunModel.user_id == user_id).order_by(desc(ResearchRunModel.started_at)).limit(50)
    res = await session.execute(stmt)
    runs = res.scalars().all()
    
    return {
        "runs": [
            {
                "id": r.id,
                "title": r.title,
                "status": r.status,
                "started_at": r.started_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in runs
        ]
    }

class RenameRunRequest(BaseModel):
    title: str

@router.patch("/runs/{run_id}")
async def rename_run(
    run_id: str,
    payload: RenameRunRequest,
    session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Rename a historical research run."""
    stmt = select(ResearchRunModel).where(ResearchRunModel.id == run_id)
    res = await session.execute(stmt)
    db_run = res.scalar_one_or_none()
    if not db_run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    db_run.title = payload.title
    await session.commit()
    return {"status": "renamed"}

@router.delete("/runs/{run_id}")
async def delete_run(
    run_id: str,
    session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Delete a historical research run."""
    stmt = delete(ResearchRunModel).where(ResearchRunModel.id == run_id)
    res = await session.execute(stmt)
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Run not found")
    
    await session.commit()
    return {"status": "deleted"}

@router.post("/schedule")
async def create_schedule(
    cron_expression: str,
    watchlist_id: str | None = None,
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Create a scheduled run. The worker picks it up within a minute."""
    from app.research.scheduler import parse_cron

    try:
        parse_cron(cron_expression)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Invalid cron expression: {exc}") from exc
    db_sched = ResearchScheduleModel(
        user_id=user_id,
        cron_expression=cron_expression,
        watchlist_id=watchlist_id
    )
    session.add(db_sched)
    await session.commit()
    await session.refresh(db_sched)
    
    return {
        "id": db_sched.id,
        "cron_expression": db_sched.cron_expression,
        "watchlist_id": db_sched.watchlist_id,
        "is_active": db_sched.is_active,
        "created_at": db_sched.created_at.isoformat() if db_sched.created_at else None,
    }

@router.get("/schedules")
async def list_schedules(
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session)
) -> dict[str, list[dict]]:
    """List active scheduled runs with Next Run Time & Watchlist metadata."""
    from app.models import WatchlistModel
    from app.research.scheduler import next_fire_time

    stmt = select(ResearchScheduleModel).where(ResearchScheduleModel.user_id == user_id)
    res = await session.execute(stmt)
    schedules = res.scalars().all()
    
    # Load watchlists for name mapping
    wl_stmt = select(WatchlistModel)
    wl_res = await session.execute(wl_stmt)
    watchlists = {w.id: w.name for w in wl_res.scalars().all()}
    
    result = []
    for s in schedules:
        nxt = next_fire_time(s.cron_expression) if s.is_active else None
        next_run_time = nxt.isoformat() if nxt else None
        
        result.append({
            "id": s.id,
            "cron_expression": s.cron_expression,
            "watchlist_id": s.watchlist_id,
            "watchlist_name": watchlists.get(s.watchlist_id) if s.watchlist_id else "Default (All Holdings)",
            "is_active": s.is_active,
            "next_run_time": next_run_time,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        })
        
    return {"schedules": result}

@router.delete("/schedules/{schedule_id}")
async def delete_schedule(
    schedule_id: str,
    session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Delete a scheduled run."""
    stmt = delete(ResearchScheduleModel).where(ResearchScheduleModel.id == schedule_id)
    await session.execute(stmt)
    await session.commit()
    return {"status": "deleted"}


@router.get("/recommendations")
async def get_all_recommendations(
    user_id: str = settings.default_user_id,
    session: AsyncSession = Depends(get_session),
) -> dict[str, list[dict]]:
    """Retrieve the latest recommendations for all tickers in the user watchlist."""
    watchlist = await get_watchlist(session, user_id)
    
    if not watchlist:
        return {"recommendations": []}

    recs = []
    for ticker in watchlist:
        rec_data = await get_ticker_recommendation(session, ticker)
        if rec_data:
            recs.append(rec_data)
            
    return {"recommendations": recs}


@router.get("/track-record", response_model=TrackRecordSummary)
async def get_track_record(session: AsyncSession = Depends(get_session)) -> TrackRecordSummary:
    """How past research verdicts did against the Nifty 50 at 1, 3 and 6 months."""
    return await build_summary(session)


@router.get("/track-record/{ticker}", response_model=TickerTrackRecord)
async def get_ticker_track_record(ticker: str, session: AsyncSession = Depends(get_session)) -> TickerTrackRecord:
    """Every logged verdict on one ticker, each scored at the horizons that have elapsed."""
    try:
        symbol = to_symbol(ticker)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record = await build_ticker_record(session, symbol)
    if record is None:
        raise HTTPException(status_code=404, detail=f"No logged verdicts for {symbol}")
    return record


@router.get("/artifact/{run_id}/{artifact_type}")
async def get_research_artifact(
    run_id: str,
    artifact_type: Literal["macro", "sector", "ticker", "portfolio"],
    target: str | None = Query(default=None, description="Ticker or sector name (optional)"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Retrieve the markdown report and evidence pack for a specific research product."""
    stmt = select(Artifact).where(Artifact.source_ref_id == run_id)
    res = await session.execute(stmt)
    artifacts = res.scalars().all()
    
    target_upper = target.upper() if target else None
    
    found_artifact = None
    metadata = {}
    for a in artifacts:
        meta = a.meta
        if meta.get("artifact_type") == artifact_type and meta.get("target") == target_upper:
            found_artifact = a
            metadata = meta
            break

    if not found_artifact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                f"No artifact found for run_id='{run_id}', "
                f"type='{artifact_type}' and target='{target}'."
            ),
        )

    evidence_pack = []
    try:
        ep_json = metadata.get("evidence_pack_json")
        if ep_json:
            evidence_pack = ep_json if isinstance(ep_json, list) else json.loads(ep_json)
    except Exception:
        pass

    return {
        "run_id": found_artifact.source_ref_id,
        "artifact_type": metadata.get("artifact_type"),
        "target": metadata.get("target"),
        "content_markdown": found_artifact.content_markdown,
        "evidence_pack": evidence_pack,
        "recommendation": metadata.get("recommendation"),
        "confidence_score": metadata.get("confidence_score"),
        "created_at": found_artifact.created_at.isoformat(),
    }
