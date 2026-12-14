"""Email management API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_current_user_id, get_services
from app.schemas.modules import EmailDraftCreate, EmailImportInput, EmailSendRequest
from app.services.container import ServiceContainer

router = APIRouter(prefix="/email", tags=["Email"])


@router.get("")
async def list_emails(
    folder: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    important_only: bool = Query(default=False),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.email.list_emails(
        user_id, folder=folder, search=search, important_only=important_only
    )
    return {
        "items": items,
        "total": len(items),
        "provider_status": services.email.get_provider_status(),
    }


@router.post("/import", status_code=201)
async def import_local_email(
    payload: EmailImportInput,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.email.import_local_email(user_id, payload)


@router.post("/drafts", status_code=201)
async def create_draft(
    payload: EmailDraftCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.email.create_draft(user_id, payload)


@router.post("/{email_id}/important")
async def toggle_important(
    email_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.email.toggle_important(user_id, email_id)


@router.post("/{email_id}/summarize")
async def summarize_email(
    email_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.email.summarize_email(user_id, email_id)


@router.post("/send")
async def send_email(
    payload: EmailSendRequest,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.email.request_or_execute_send(user_id, payload)


@router.delete("/{email_id}", status_code=204)
async def delete_email(
    email_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.email.delete_email(user_id, email_id)
    return Response(status_code=204)
