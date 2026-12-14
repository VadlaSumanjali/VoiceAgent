"""Approval requests API routes for sensitive actions."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user_id, get_services
from app.schemas.modules import ApprovalDecisionRequest
from app.services.container import ServiceContainer

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("")
async def list_approvals(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.approvals.list_requests(user_id)
    return {"items": items, "total": len(items)}


@router.post("/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.approvals.decide(user_id, approval_id, payload.decision)
