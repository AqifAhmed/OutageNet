from fastapi import APIRouter, BackgroundTasks

from app.api.deps import CurrentUser, Db
from app.schemas import reports as s
from app.services.reports import intake
from app.workers.tasks import queue_detection

router = APIRouter(prefix="/reports", tags=["Incident reporting"])


@router.post("", status_code=201)
def create_report(body: s.ReportIn, user: CurrentUser, db: Db, after_reply: BackgroundTasks) -> s.ReportOut:
    report = intake.record_outage(db, user, body.utility_type)
    db.commit()
    # queued after the reply is sent, so a slow or stopped queue never keeps the resident waiting
    after_reply.add_task(queue_detection, report.block_id)
    return s.ReportOut.model_validate(report)
