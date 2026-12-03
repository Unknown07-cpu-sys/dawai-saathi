"""The pages people see in the browser. For now: the dashboard (home page).

Since R1 the dashboard shows only the signed-in caregiver's own elders, totals and summary."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Caregiver
from app.security import require_caregiver
from app.services import caregiver, summary
from app.services.forms import LANGUAGE_LABELS
from app.templating import templates
from app.timeutil import today_ist

router = APIRouter()

# Fixed messages chosen by a short code in the address (nothing typed can appear in an address)
NOTICES = {
    "welcome": "Your account is ready. Add a fictional elder, or open the Voice phone and use the demo elder.",
    "claimed": "Your account is ready. The elders that existed before accounts were added now belong to you.",
}


@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    notice: str | None = None,
    db: Session = Depends(get_db),
    owner: Caregiver = Depends(require_caregiver),
):
    """The caregiver dashboard: totals, the list of elders and a button to add one."""
    return templates.TemplateResponse(
        request,
        "home.html",
        {
            "summary": caregiver.dashboard_summary(db, caregiver_id=owner.id),
            "rows": caregiver.elder_rows(db, caregiver_id=owner.id),
            "language_labels": LANGUAGE_LABELS,
            "daily": summary.daily_summary(db, today_ist(), caregiver_id=owner.id),
            "notice": NOTICES.get(notice or ""),
        },
    )
