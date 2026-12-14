"""Nutrition and hydration tracking service."""

from dataclasses import asdict
from datetime import date
from typing import Optional
from fastapi import HTTPException

from app.models import MealEntry, WaterIntakeEntry
from app.repositories.interfaces import NutritionRepository
from app.schemas.nutrition import MealCreate, NutritionGoalsUpdate, WaterLogCreate


class NutritionService:
    def __init__(self, repo: NutritionRepository) -> None:
        self._repo = repo

    def get_overview(self, user_id: str, target_date: Optional[str] = None) -> dict:
        day = target_date or date.today().isoformat()
        meals = [m for m in self._repo.list_meals(user_id) if m.meal_date == day]
        meals.sort(key=lambda m: m.created_at, reverse=True)

        water = [w for w in self._repo.list_water(user_id) if w.entry_date == day]
        water.sort(key=lambda w: w.created_at, reverse=True)

        goals = self._repo.get_goals(user_id)

        return {
            "date": day,
            "meals": [asdict(m) for m in meals],
            "water_entries": [asdict(w) for w in water],
            "totals": {
                "calories": sum(m.calories for m in meals),
                "protein_g": round(sum(m.protein_g for m in meals), 1),
                "carbs_g": round(sum(m.carbs_g for m in meals), 1),
                "fat_g": round(sum(m.fat_g for m in meals), 1),
                "water_ml": sum(w.amount_ml for w in water),
                "estimated_meals_count": sum(1 for m in meals if m.is_estimated),
                "user_entered_meals_count": sum(1 for m in meals if not m.is_estimated),
            },
            "goals": goals,
        }

    def list_meal_history(self, user_id: str) -> list[dict]:
        meals = self._repo.list_meals(user_id)
        meals.sort(key=lambda m: (m.meal_date, m.created_at), reverse=True)
        return [asdict(m) for m in meals]

    def log_meal(self, user_id: str, data: MealCreate) -> dict:
        meal = MealEntry(
            user_id=user_id,
            name=data.name.strip(),
            meal_type=data.meal_type,
            meal_date=data.meal_date or date.today().isoformat(),
            calories=data.calories,
            protein_g=data.protein_g,
            carbs_g=data.carbs_g,
            fat_g=data.fat_g,
            is_estimated=data.is_estimated,
            notes=data.notes.strip(),
        )
        return asdict(self._repo.save_meal(meal))

    def delete_meal(self, user_id: str, meal_id: str) -> None:
        if not self._repo.delete_meal(user_id, meal_id):
            raise HTTPException(status_code=404, detail="Meal entry not found.")

    def log_water(self, user_id: str, data: WaterLogCreate) -> dict:
        entry = WaterIntakeEntry(
            user_id=user_id,
            entry_date=data.entry_date or date.today().isoformat(),
            amount_ml=data.amount_ml,
        )
        return asdict(self._repo.add_water(entry))

    def update_goals(self, user_id: str, data: NutritionGoalsUpdate) -> dict:
        return self._repo.save_goals(user_id, data.model_dump())
