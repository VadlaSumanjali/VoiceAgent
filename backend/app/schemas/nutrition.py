"""Pydantic schemas for Nutrition and Hydration."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

MealType = Literal["breakfast", "lunch", "dinner", "snack"]


class MealCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    meal_type: MealType = "lunch"
    meal_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    calories: int = Field(default=0, ge=0, le=10000)
    protein_g: float = Field(default=0.0, ge=0, le=1000)
    carbs_g: float = Field(default=0.0, ge=0, le=1000)
    fat_g: float = Field(default=0.0, ge=0, le=1000)
    is_estimated: bool = False
    notes: str = Field(default="", max_length=1000)


class WaterLogCreate(BaseModel):
    amount_ml: int = Field(..., ge=10, le=5000)
    entry_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class NutritionGoalsUpdate(BaseModel):
    daily_calories_target: int = Field(..., ge=500, le=10000)
    daily_water_ml_target: int = Field(..., ge=250, le=10000)
    daily_protein_g_target: int = Field(..., ge=10, le=500)


class MealOut(BaseModel):
    id: str
    name: str
    meal_type: MealType
    meal_date: str
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    is_estimated: bool
    notes: str
    created_at: str


class WaterEntryOut(BaseModel):
    id: str
    entry_date: str
    amount_ml: int
    created_at: str


class NutritionOverviewResponse(BaseModel):
    date: str
    meals: List[MealOut]
    water_entries: List[WaterEntryOut]
    totals: dict
    goals: NutritionGoalsUpdate
