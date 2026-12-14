"""Fitness API routes."""

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_current_user_id, get_services
from app.schemas.fitness import (
    ExerciseLogInput,
    FitnessGoalsUpdate,
    FitnessOverviewResponse,
    WorkoutCreate,
    WorkoutOut,
    WorkoutUpdate,
)
from app.services.container import ServiceContainer

router = APIRouter(prefix="/fitness", tags=["Fitness"])


@router.get("", response_model=FitnessOverviewResponse)
async def get_fitness_overview(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.fitness.get_overview(user_id)


@router.post("/workouts", response_model=WorkoutOut, status_code=201)
async def create_workout(
    payload: WorkoutCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.fitness.create_workout(user_id, payload)


@router.put("/workouts/{workout_id}", response_model=WorkoutOut)
async def update_workout(
    workout_id: str,
    payload: WorkoutUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.fitness.update_workout(user_id, workout_id, payload)


@router.post("/workouts/{workout_id}/exercises", response_model=WorkoutOut)
async def log_exercise(
    workout_id: str,
    payload: ExerciseLogInput,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.fitness.log_exercise(user_id, workout_id, payload)


@router.delete("/workouts/{workout_id}", status_code=204)
async def delete_workout(
    workout_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.fitness.delete_workout(user_id, workout_id)
    return Response(status_code=204)


@router.put("/goals", response_model=FitnessGoalsUpdate)
async def update_fitness_goals(
    payload: FitnessGoalsUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.fitness.update_goals(user_id, payload)
