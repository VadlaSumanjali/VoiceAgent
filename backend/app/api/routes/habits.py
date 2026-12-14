"""Habit tracking API routes."""

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_current_user_id, get_services
from app.schemas.habits import (
    HabitCompletionRequest,
    HabitCreate,
    HabitListResponse,
    HabitOut,
    HabitUpdate,
)
from app.services.container import ServiceContainer

router = APIRouter(prefix="/habits", tags=["Habits"])


@router.get("", response_model=HabitListResponse)
async def list_habits(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.habits.list_habits(user_id)
    return {"items": items, "total": len(items)}


@router.post("", response_model=HabitOut, status_code=201)
async def create_habit(
    payload: HabitCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.habits.create_habit(user_id, payload)


@router.put("/{habit_id}", response_model=HabitOut)
async def update_habit(
    habit_id: str,
    payload: HabitUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.habits.update_habit(user_id, habit_id, payload)


@router.post("/{habit_id}/complete", response_model=HabitOut)
async def complete_habit(
    habit_id: str,
    payload: HabitCompletionRequest = HabitCompletionRequest(),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.habits.complete_habit(user_id, habit_id, payload.completed_date)


@router.delete("/{habit_id}/complete", response_model=HabitOut)
async def uncomplete_habit(
    habit_id: str,
    completed_date: str | None = Query(default=None),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.habits.uncomplete_habit(user_id, habit_id, completed_date)


@router.delete("/{habit_id}", status_code=204)
async def delete_habit(
    habit_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.habits.delete_habit(user_id, habit_id)
    return Response(status_code=204)
