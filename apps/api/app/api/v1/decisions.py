from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from supabase import Client

from apps.api.app.core.database import get_db, get_neo4j_driver
from apps.api.app.core.logging import get_logger
from apps.api.app.core.security import get_current_user, require_org_admin
from packages.schemas.permissions import UserPermissionProfile

logger = get_logger("kairo.api.decisions")
router = APIRouter(prefix="/decisions", tags=["Decisions"])


def _rows(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    return []


class ReviewQueueItem(BaseModel):
    id: str
    organization_id: str
    decision_id: str
    task_key: str | None = None
    title: str
    rationale: str
    confidence: float
    source: str = "SLACK_THREAD"
    status: str = "PENDING_REVIEW"
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    created_at: str | None = None


class ReviewActionResponse(BaseModel):
    status: str
    decision_id: str
    review_status: str
    graph_synced: bool = False


@router.get("/review-queue", response_model=list[ReviewQueueItem], status_code=status.HTTP_200_OK)
async def list_decision_review_queue(
    profile: Annotated[UserPermissionProfile, Depends(get_current_user)],
    db: Annotated[Client, Depends(get_db)],
    status_filter: str = Query("PENDING_REVIEW", alias="status"),
) -> list[ReviewQueueItem]:
    """Lists low-confidence extracted decisions awaiting human review for the caller's organization."""
    try:
        query = (
            db.table("decision_review_queue")
            .select("*")
            .eq("organization_id", profile.organization_id)
        )
        if status_filter and status_filter.upper() != "ALL":
            query = query.eq("status", status_filter.upper())
        res = query.order("created_at", desc=True).limit(50).execute()
        return [
            ReviewQueueItem(
                id=str(r.get("id", "")),
                organization_id=str(r.get("organization_id", profile.organization_id)),
                decision_id=str(r.get("decision_id", "")),
                task_key=r.get("task_key"),
                title=str(r.get("title", "")),
                rationale=str(r.get("rationale", "")),
                confidence=float(r.get("confidence", 0.0)),
                source=str(r.get("source", "SLACK_THREAD")),
                status=str(r.get("status", "PENDING_REVIEW")),
                reviewed_by=r.get("reviewed_by"),
                reviewed_at=str(r["reviewed_at"]) if r.get("reviewed_at") else None,
                created_at=str(r["created_at"]) if r.get("created_at") else None,
            )
            for r in _rows(res.data)
        ]
    except Exception as exc:
        logger.warning(f"Failed to query decision_review_queue: {exc}")
        return []


@router.post("/review-queue/{decision_id}/approve", response_model=ReviewActionResponse, status_code=status.HTTP_200_OK)
async def approve_decision_review(
    decision_id: str,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
    db: Annotated[Client, Depends(get_db)],
) -> ReviewActionResponse:
    """Approves a quarantined decision and promotes it to the Neo4j temporal knowledge graph."""
    res = (
        db.table("decision_review_queue")
        .select("*")
        .eq("organization_id", profile.organization_id)
        .eq("decision_id", decision_id)
        .execute()
    )
    rows = _rows(res.data)
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Decision '{decision_id}' not found in review queue.",
        )

    item = rows[0]
    now_iso = datetime.now(UTC).isoformat()
    db.table("decision_review_queue").update({
        "status": "APPROVED",
        "reviewed_by": profile.user_id,
        "reviewed_at": now_iso,
    }).eq("organization_id", profile.organization_id).eq("decision_id", decision_id).execute()

    graph_synced = False
    try:
        driver = get_neo4j_driver()
        with driver.session() as session:
            session.run(
                """
                MERGE (d:Decision {id: $decision_id, org_id: $org_id})
                SET d.title = $title,
                    d.rationale = $rationale,
                    d.confidence = $confidence,
                    d.source = $source,
                    d.status = 'ACCEPTED',
                    d.timestamp = $ts
                """,
                decision_id=decision_id,
                org_id=profile.organization_id,
                title=str(item.get("title", "")),
                rationale=str(item.get("rationale", "")),
                confidence=float(item.get("confidence", 0.7)),
                source=str(item.get("source", "SLACK_THREAD")),
                ts=now_iso,
            )
            task_key = item.get("task_key")
            if task_key:
                session.run(
                    """
                    MERGE (t:Task {key: $task_key, org_id: $org_id})
                    WITH t
                    MATCH (d:Decision {id: $decision_id, org_id: $org_id})
                    MERGE (d)-[:JUSTIFIES]->(t)
                    """,
                    task_key=str(task_key),
                    org_id=profile.organization_id,
                    decision_id=decision_id,
                )
        graph_synced = True
    except Exception as exc:
        logger.warning(f"Neo4j sync skipped/failed during decision approval {decision_id}: {exc}")

    return ReviewActionResponse(
        status="success",
        decision_id=decision_id,
        review_status="APPROVED",
        graph_synced=graph_synced,
    )


@router.post("/review-queue/{decision_id}/reject", response_model=ReviewActionResponse, status_code=status.HTTP_200_OK)
async def reject_decision_review(
    decision_id: str,
    profile: Annotated[UserPermissionProfile, Depends(require_org_admin)],
    db: Annotated[Client, Depends(get_db)],
) -> ReviewActionResponse:
    """Rejects a quarantined decision so it is excluded from the knowledge graph."""
    res = (
        db.table("decision_review_queue")
        .select("id")
        .eq("organization_id", profile.organization_id)
        .eq("decision_id", decision_id)
        .execute()
    )
    if not _rows(res.data):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Decision '{decision_id}' not found in review queue.",
        )

    db.table("decision_review_queue").update({
        "status": "REJECTED",
        "reviewed_by": profile.user_id,
        "reviewed_at": datetime.now(UTC).isoformat(),
    }).eq("organization_id", profile.organization_id).eq("decision_id", decision_id).execute()

    return ReviewActionResponse(
        status="success",
        decision_id=decision_id,
        review_status="REJECTED",
        graph_synced=False,
    )
