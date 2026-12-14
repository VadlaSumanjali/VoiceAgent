"""Task API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_current_user_id, get_services
from app.schemas.tasks import TaskCreate, TaskListResponse, TaskOut, TaskUpdate
from app.services.container import ServiceContainer

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    view: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.tasks.list_tasks(
        user_id,
        view=view,
        status=status,
        priority=priority,
        category=category,
        search=search,
        sort_by=sort_by,
    )
    return {"items": items, "total": len(items)}


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(
    payload: TaskCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.tasks.create_task(user_id, payload)


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.tasks.get_task(user_id, task_id)


@router.put("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: str,
    payload: TaskUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.tasks.update_task(user_id, task_id, payload)


@router.post("/{task_id}/complete", response_model=TaskOut)
async def complete_task(
    task_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.tasks.complete_task(user_id, task_id)


@router.delete("/{task_id}", status_code=204)
async def delete_task(
    task_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.tasks.delete_task(user_id, task_id)
    return Response(status_code=204)
