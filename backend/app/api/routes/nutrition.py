"""Nutrition and water intake API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import get_current_user_id, get_services
from app.schemas.nutrition import (
    MealCreate,
    MealOut,
    NutritionGoalsUpdate,
    NutritionOverviewResponse,
    WaterEntryOut,
    WaterLogCreate,
)
from app.services.container import ServiceContainer

router = APIRouter(prefix="/nutrition", tags=["Nutrition"])


@router.get("", response_model=NutritionOverviewResponse)
async def get_nutrition_overview(
    date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.nutrition.get_overview(user_id, date)


@router.get("/meals")
async def list_meal_history(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.nutrition.list_meal_history(user_id)
    return {"items": items, "total": len(items)}


@router.post("/meals", response_model=MealOut, status_code=201)
async def log_meal(
    payload: MealCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.nutrition.log_meal(user_id, payload)


@router.delete("/meals/{meal_id}", status_code=204)
async def delete_meal(
    meal_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.nutrition.delete_meal(user_id, meal_id)
    return Response(status_code=204)


@router.post("/water", response_model=WaterEntryOut, status_code=201)
async def log_water(
    payload: WaterLogCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.nutrition.log_water(user_id, payload)


@router.put("/goals", response_model=NutritionGoalsUpdate)
async def update_nutrition_goals(
    payload: NutritionGoalsUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.nutrition.update_goals(user_id, payload)
