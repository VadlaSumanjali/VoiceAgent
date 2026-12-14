"""Calendar and meetings API routes."""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_current_user_id, get_services
from app.schemas.calendar import (
    CalendarEventCreate,
    CalendarEventCreateResponse,
    CalendarEventListResponse,
    CalendarEventUpdate,
)
from app.services.container import ServiceContainer

router = APIRouter(prefix="/calendar", tags=["Calendar"])


@router.get("/events", response_model=CalendarEventListResponse)
async def list_events(
    start: Optional[datetime] = Query(default=None),
    end: Optional[datetime] = Query(default=None),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.calendar.list_events(user_id, start=start, end=end)
    return {"items": items, "total": len(items)}


@router.post("/events", response_model=CalendarEventCreateResponse, status_code=201)
async def create_event(
    payload: CalendarEventCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.calendar.create_event(user_id, payload)


@router.put("/events/{event_id}", response_model=CalendarEventCreateResponse)
async def update_event(
    event_id: str,
    payload: CalendarEventUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.calendar.update_event(user_id, event_id, payload)


@router.delete("/events/{event_id}", status_code=204)
async def delete_event(
    event_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.calendar.delete_event(user_id, event_id)
    return Response(status_code=204)


@router.get("/conflicts")
async def check_conflicts(
    start_time: datetime = Query(...),
    end_time: datetime = Query(...),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    conflicts = services.calendar.find_conflicts(user_id, start_time, end_time)
    return {"has_conflicts": len(conflicts) > 0, "conflicts": conflicts}
