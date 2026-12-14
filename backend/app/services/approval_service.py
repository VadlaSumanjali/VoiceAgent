"""Backend-enforced approval workflow for sensitive assistant actions."""

from dataclasses import asdict
from typing import Any, Dict, List
from fastapi import HTTPException

from app.models import ApprovalRequest, utc_now
from app.repositories.interfaces import ApprovalRepository


class ApprovalService:
    def __init__(self, repo: ApprovalRepository) -> None:
        self._repo = repo

    def create_request(
        self,
        user_id: str,
        *,
        action_type: str,
        target_service: str,
        summary: str,
        payload: Dict[str, Any],
    ) -> dict:
        req = ApprovalRequest(
            user_id=user_id,
            action_type=action_type,
            target_service=target_service,
            summary=summary,
            payload=payload,
            status="pending",
        )
        return asdict(self._repo.save_approval(req))

    def list_requests(self, user_id: str) -> List[dict]:
        items = self._repo.list_approvals(user_id)
        items.sort(key=lambda r: r.created_at, reverse=True)
        return [asdict(i) for i in items]

    def get_request(self, user_id: str, approval_id: str) -> ApprovalRequest:
        item = self._repo.get_approval(user_id, approval_id)
        if not item:
            raise HTTPException(status_code=404, detail="Approval request not found.")
        return item

    def decide(self, user_id: str, approval_id: str, decision: str) -> dict:
        item = self.get_request(user_id, approval_id)
        if item.status != "pending":
            raise HTTPException(
                status_code=409,
                detail=f"Approval request is already '{item.status}'.",
            )
        item.status = "approved" if decision == "approve" else "cancelled"
        item.resolved_at = utc_now().isoformat()
        return asdict(self._repo.save_approval(item))

    def mark_executed(self, user_id: str, approval_id: str) -> dict:
        item = self.get_request(user_id, approval_id)
        item.status = "executed"
        item.resolved_at = item.resolved_at or utc_now().isoformat()
        return asdict(self._repo.save_approval(item))
