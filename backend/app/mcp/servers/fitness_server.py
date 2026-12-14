"""Fitness MCP Server exposing workout and exercise tracking tools."""

from datetime import date
from typing import Optional
from mcp.server.mcpserver import MCPServer

from app.schemas.fitness import ExerciseLogInput, WorkoutCreate
from app.services.fitness_service import FitnessService


def build_fitness_mcp_server(
    fitness_service: FitnessService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("fitness-mcp-server")

    @server.tool(description="Create or schedule a workout session.")
    def create_workout(
        title: str,
        workout_type: str = "strength",
        scheduled_date: Optional[str] = None,
        duration_minutes: int = 30,
        status: str = "planned",
        notes: str = "",
        user_id: str = default_user_id,
    ) -> dict:
        data = WorkoutCreate(
            title=title,
            workout_type=workout_type,
            scheduled_date=scheduled_date or date.today().isoformat(),
            duration_minutes=duration_minutes,
            status=status,  # type: ignore[arg-type]
            notes=notes,
        )
        return fitness_service.create_workout(user_id, data)

    @server.tool(description="Get logged and scheduled workouts.")
    def get_workouts(user_id: str = default_user_id) -> dict:
        overview = fitness_service.get_overview(user_id)
        return {"workouts": overview["workouts"], "total": len(overview["workouts"])}

    @server.tool(description="Log an exercise inside an existing workout.")
    def log_exercise(
        workout_id: str,
        name: str,
        sets: int = 3,
        reps: int = 10,
        weight_kg: Optional[float] = None,
        duration_minutes: Optional[int] = None,
        user_id: str = default_user_id,
    ) -> dict:
        return fitness_service.log_exercise(
            user_id,
            workout_id,
            ExerciseLogInput(
                name=name,
                sets=sets,
                reps=reps,
                weight_kg=weight_kg,
                duration_minutes=duration_minutes,
            ),
        )

    @server.tool(description="Get daily and 7-day fitness activity summary and goals.")
    def get_fitness_summary(user_id: str = default_user_id) -> dict:
        overview = fitness_service.get_overview(user_id)
        return {"summary": overview["summary"], "goals": overview["goals"]}

    return server
