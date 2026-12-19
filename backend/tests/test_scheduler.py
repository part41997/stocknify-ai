"""Trading calendar, monitoring labels, alerts, and scheduler registration."""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.main import app
from app.scheduler.alerts import material_change
from app.scheduler.calendar import calendar_status, is_market_session, is_trading_day
from app.scheduler.freshness import data_label, freshness_payload
from app.scheduler.jobs import JOB_HANDLERS, run_scheduled_job
from app.scheduler.locks import acquire_job_lock, release_job_lock
from app.scheduler.runner import JOB_SPECS, recover_missed_jobs, register_jobs, scheduler
from app.scheduler.store import MonitorStore
from app.services.market_status import market_status

IST = ZoneInfo("Asia/Kolkata")
client = TestClient(app)


def test_weekend_is_not_a_trading_day() -> None:
    saturday = datetime(2026, 12, 19, 11, 0, tzinfo=IST)
    assert is_trading_day(saturday) is False
    assert is_market_session(saturday) is False
    payload = market_status(saturday)
    assert payload["status"] == "closed"
    assert payload["is_open"] is False


def test_republic_day_is_an_exchange_holiday() -> None:
    holiday = datetime(2026, 1, 26, 11, 0, tzinfo=IST)
    payload = calendar_status(holiday)
    assert is_trading_day(holiday) is False
    assert payload["status"] == "holiday"
    assert payload["holiday_name"] == "Republic Day"
    assert payload["is_open"] is False


def test_weekday_session_is_open() -> None:
    monday = datetime(2026, 12, 21, 11, 0, tzinfo=IST)
    payload = market_status(monday)
    assert payload["status"] == "open"
    assert payload["is_open"] is True
    assert payload["is_trading_day"] is True


def test_yahoo_complete_data_is_labeled_delayed() -> None:
    payload = freshness_payload(quality_status="complete", is_stale=False, available=True)
    assert payload["data_label"] == "delayed"
    assert payload["live"] is False
    assert data_label(quality_status="stale", is_stale=True) == "stale"
    assert data_label(available=False) == "unavailable"


def test_material_prediction_change_detects_direction_and_probability() -> None:
    previous = {
        "status": "ok",
        "direction": "UP",
        "up_probability": 0.62,
        "down_probability": 0.20,
        "neutral_probability": 0.18,
    }
    current = {
        "status": "ok",
        "direction": "DOWN",
        "up_probability": 0.30,
        "down_probability": 0.51,
        "neutral_probability": 0.19,
    }
    change = material_change(previous, current)
    assert change is not None
    assert "direction_changed" in change["reasons"]
    quiet = material_change(previous, {**previous, "up_probability": 0.63, "down_probability": 0.19})
    assert quiet is None


def test_scheduler_registers_unique_job_ids() -> None:
    ids = [spec["id"] for spec in JOB_SPECS]
    assert ids == list(JOB_HANDLERS)
    assert len(ids) == len(set(ids))
    if not scheduler.running:
        scheduler.configure(timezone="Asia/Kolkata")
        scheduler.start(paused=True)
    registered = register_jobs()
    register_jobs()
    live_ids = [job.id for job in scheduler.get_jobs()]
    assert registered == ids
    assert set(live_ids) == set(ids)
    assert len(live_ids) == len(ids)
    assert "heartbeat" not in live_ids


async def test_duplicate_job_lock_skips_overlap() -> None:
    lock = await acquire_job_lock("daily_report")
    assert lock is not None
    skipped = await run_scheduled_job("daily_report", now=datetime(2026, 12, 21, 16, 5, tzinfo=IST))
    release_job_lock(lock)
    assert skipped["status"] == "skipped"
    assert skipped["reason"] == "already_running"


async def test_predictions_are_skipped_on_exchange_holiday() -> None:
    holiday = datetime(2026, 1, 26, 8, 40, tzinfo=IST)
    payload = await run_scheduled_job("morning_predictions", now=holiday)
    assert payload["status"] == "skipped"
    assert payload["reason"] == "exchange_holiday"


async def test_recovery_detects_missed_morning_job(monkeypatch, tmp_path) -> None:
    store = MonitorStore()
    store.state["jobs"] = {}
    monkeypatch.setattr("app.scheduler.runner.monitor_store", store)
    monkeypatch.setattr("app.scheduler.jobs.monitor_store", store)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    calls: list[str] = []

    async def fake_run(job_key: str, *, recovered: bool = False, now=None):
        calls.append(job_key)
        payload = {
            "job_key": job_key,
            "status": "ok",
            "recovered": recovered,
            "started_at": "2026-12-21T10:00:00+05:30",
            "finished_at": "2026-12-21T10:00:01+05:30",
        }
        store.record_run(job_key, payload)
        return payload

    monkeypatch.setattr("app.scheduler.runner.run_scheduled_job", fake_run)
    recovered = await recover_missed_jobs(datetime(2026, 12, 21, 10, 0, tzinfo=IST), force=True)
    assert "historical_company_refresh" in calls
    assert "morning_predictions" in calls
    assert "start_market_monitoring" in calls
    assert recovered


def test_scheduler_status_endpoint() -> None:
    response = client.get("/api/v1/scheduler")
    assert response.status_code == 200
    payload = response.json()
    assert payload["timezone"] == "Asia/Kolkata"
    assert payload["live"] is False
    assert payload["data_label"] == "delayed"
    assert payload["job_count"] == 10
    assert payload["market_status"]["timezone"] == "Asia/Kolkata"
