"""Research orchestrator routes."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_ollama_service, get_research_service
from app.schemas.common import CapabilityStatus
from app.services.ollama_service import OllamaService
from app.services.research_service import ResearchService, run_research_job

router = APIRouter(prefix="/research", tags=["research"])


class ResearchJobRequest(BaseModel):
    query: str = Field(min_length=1, max_length=64)
    exchange: str = Field(default="NSE", pattern="^(NSE|BSE)$")


@router.get("/capability", response_model=CapabilityStatus)
async def research_capability(service: ResearchService = Depends(get_research_service)) -> CapabilityStatus:
    return service.capability()


@router.post("/jobs")
async def start_research_job(
    payload: ResearchJobRequest,
    background_tasks: BackgroundTasks,
    service: ResearchService = Depends(get_research_service),
    ollama: OllamaService = Depends(get_ollama_service),
) -> dict:
    job = service.create_job(payload.query, payload.exchange)
    background_tasks.add_task(run_research_job, job["id"], payload.query, payload.exchange, ollama)
    return job


@router.get("/reports")
async def latest_research_reports() -> dict:
    from app.research.jobs import job_store

    reports = []
    for job in job_store.list_jobs():
        report = job.get("report")
        if report and job.get("status") in {"COMPLETED", "PARTIAL"}:
            reports.append(
                {
                    "job_id": job.get("id"),
                    "symbol": report.get("symbol") or job.get("symbol"),
                    "exchange": report.get("exchange") or job.get("exchange"),
                    "status": job.get("status"),
                    "generated_at": report.get("generated_at") or job.get("finished_at"),
                    "summary": report.get("summary"),
                    "coverage": report.get("coverage"),
                }
            )
    unique = []
    seen: set[tuple[str, str]] = set()
    for report in reports:
        key = (str(report.get("symbol") or ""), str(report.get("exchange") or ""))
        if key in seen:
            continue
        seen.add(key)
        unique.append(report)
    return {"status": "ok" if unique else "empty", "items": unique}


@router.get("/jobs/{job_id}")
async def research_job_status(
    job_id: str,
    service: ResearchService = Depends(get_research_service),
) -> dict:
    job = service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Research job not found")
    return job


@router.post("/{symbol}")
async def run_research_now(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: ResearchService = Depends(get_research_service),
) -> dict:
    job = service.create_job(symbol, exchange)
    return await service.run_job(job["id"], symbol, exchange)


@router.get("/{symbol}")
async def latest_research_report(
    symbol: str,
    exchange: str = Query(default="NSE", pattern="^(NSE|BSE)$"),
    service: ResearchService = Depends(get_research_service),
) -> dict:
    report = await service.latest_report(symbol, exchange)
    if report is None:
        raise HTTPException(status_code=404, detail="No stored research report is available")
    return report
