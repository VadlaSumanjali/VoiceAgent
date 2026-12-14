"""MCP tool discovery and diagnostic API routes."""

from dataclasses import asdict
from fastapi import APIRouter, Depends

from app.api.deps import get_current_user_id, get_services
from app.services.container import ServiceContainer

router = APIRouter(prefix="/mcp", tags=["MCP"])


@router.get("/tools")
async def list_mcp_tools(
    services: ServiceContainer = Depends(get_services),
    _user_id: str = Depends(get_current_user_id),
) -> dict:
    tools = await services.mcp_client.discover_tools()
    return {
        "servers": sorted({t.server_name for t in tools}),
        "total_tools": len(tools),
        "tools": [asdict(t) for t in tools],
    }
