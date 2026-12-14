"""Nutrition MCP Server exposing meal and water intake tools."""

from typing import Optional
from mcp.server.mcpserver import MCPServer

from app.schemas.nutrition import MealCreate, WaterLogCreate
from app.services.nutrition_service import NutritionService


def build_nutrition_mcp_server(
    nutrition_service: NutritionService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("nutrition-mcp-server")

    @server.tool(description="Log a meal with calories/macros. Mark is_estimated=True if nutritional values are estimated rather than exact.")
    def log_meal(
        name: str,
        meal_type: str = "lunch",
        calories: int = 0,
        protein_g: float = 0.0,
        carbs_g: float = 0.0,
        fat_g: float = 0.0,
        is_estimated: bool = False,
        meal_date: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        data = MealCreate(
            name=name,
            meal_type=meal_type,  # type: ignore[arg-type]
            meal_date=meal_date,
            calories=calories,
            protein_g=protein_g,
            carbs_g=carbs_g,
            fat_g=fat_g,
            is_estimated=is_estimated,
        )
        return nutrition_service.log_meal(user_id, data)

    @server.tool(description="Log water intake in milliliters (e.g., 250 or 500).")
    def log_water_intake(
        amount_ml: int = 250,
        entry_date: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        return nutrition_service.log_water(
            user_id, WaterLogCreate(amount_ml=amount_ml, entry_date=entry_date)
        )

    @server.tool(description="Get daily nutrition totals, meals, water intake, and nutrition goals.")
    def get_daily_nutrition(
        target_date: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        return nutrition_service.get_overview(user_id, target_date)

    @server.tool(description="Get historical meal entries.")
    def get_meal_history(user_id: str = default_user_id) -> dict:
        items = nutrition_service.list_meal_history(user_id)
        return {"items": items, "total": len(items)}

    return server
