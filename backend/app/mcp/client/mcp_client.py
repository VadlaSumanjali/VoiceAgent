"""Official MCP Client managing tool discovery and execution across MCP servers."""

from dataclasses import dataclass
import json
import logging
from typing import Any, Dict, List, Optional
import anyio
from mcp import ClientSession
from mcp.server.mcpserver import MCPServer
from mcp.shared.memory import create_client_server_memory_streams

logger = logging.getLogger(__name__)


@dataclass
class DiscoveredTool:
    server_name: str
    name: str
    description: str
    input_schema: Dict[str, Any]


class MCPClientManager:
    """Connects to registered MCPServer instances over the official MCP protocol."""

    def __init__(self, servers: Optional[Dict[str, MCPServer]] = None) -> None:
        self._servers: Dict[str, MCPServer] = servers or {}
        self._tool_index: Dict[str, DiscoveredTool] = {}

    def register_server(self, name: str, server: MCPServer) -> None:
        self._servers[name] = server

    async def _run_session(self, server_name: str, server: MCPServer, callback):
        lowlevel = getattr(server, "_lowlevel_server", None) or getattr(
            server, "_mcp_server", None
        )
        if lowlevel is None:
            raise RuntimeError(f"Unsupported MCPServer implementation for {server_name}")

        async with create_client_server_memory_streams() as (
            client_streams,
            server_streams,
        ):
            c_read, c_write = client_streams
            s_read, s_write = server_streams
            async with anyio.create_task_group() as tg:
                tg.start_soon(
                    lowlevel.run,
                    s_read,
                    s_write,
                    lowlevel.create_initialization_options(),
                )
                async with ClientSession(c_read, c_write) as session:
                    await session.initialize()
                    result = await callback(session)
                tg.cancel_scope.cancel()
            return result

    async def discover_tools(self) -> List[DiscoveredTool]:
        discovered: List[DiscoveredTool] = []
        new_index: Dict[str, DiscoveredTool] = {}

        for server_name, server in self._servers.items():
            try:
                async def _list(session: ClientSession):
                    return await session.list_tools()

                response = await self._run_session(server_name, server, _list)
                for tool in response.tools:
                    raw_schema = (
                        getattr(tool, "input_schema", None)
                        or getattr(tool, "inputSchema", None)
                        or {}
                    )
                    schema = dict(raw_schema)
                    # Strip user_id so the AI cannot override authenticated user isolation.
                    props = dict(schema.get("properties") or {})
                    props.pop("user_id", None)
                    schema["properties"] = props
                    if "required" in schema and isinstance(schema["required"], list):
                        schema["required"] = [
                            r for r in schema["required"] if r != "user_id"
                        ]

                    item = DiscoveredTool(
                        server_name=server_name,
                        name=tool.name,
                        description=tool.description or "",
                        input_schema=schema,
                    )
                    discovered.append(item)
                    new_index[tool.name] = item
            except Exception as exc:
                logger.warning(
                    "MCP server '%s' unavailable during tool discovery: %s",
                    server_name,
                    exc,
                )

        self._tool_index = new_index
        return discovered

    async def call_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        *,
        user_id: str,
    ) -> dict:
        if not self._tool_index:
            await self.discover_tools()

        tool_meta = self._tool_index.get(tool_name)
        if not tool_meta:
            return {"ok": False, "error": f"Unknown MCP tool '{tool_name}'."}

        server = self._servers.get(tool_meta.server_name)
        if not server:
            return {
                "ok": False,
                "error": f"MCP server '{tool_meta.server_name}' is unavailable.",
            }

        safe_args = dict(arguments or {})
        safe_args["user_id"] = user_id

        logger.info(
            "Executing MCP tool '%s' on server '%s'",
            tool_name,
            tool_meta.server_name,
        )

        try:
            async def _invoke(session: ClientSession):
                return await session.call_tool(tool_name, safe_args)

            call_result = await self._run_session(
                tool_meta.server_name, server, _invoke
            )
            is_err = getattr(call_result, "is_error", getattr(call_result, "isError", False))
            if is_err:
                err_text = (
                    call_result.content[0].text
                    if call_result.content and hasattr(call_result.content[0], "text")
                    else "Tool execution failed"
                )
                return {
                    "ok": False,
                    "server": tool_meta.server_name,
                    "tool": tool_name,
                    "error": err_text,
                }

            parsed: Any = None
            structured = getattr(
                call_result,
                "structured_content",
                getattr(call_result, "structuredContent", None),
            )
            if structured is not None:
                parsed = structured
            elif call_result.content and hasattr(call_result.content[0], "text"):
                raw_text = call_result.content[0].text
                try:
                    parsed = json.loads(raw_text)
                except (json.JSONDecodeError, TypeError):
                    parsed = {"text": raw_text}

            return {
                "ok": True,
                "server": tool_meta.server_name,
                "tool": tool_name,
                "result": parsed,
            }
        except Exception as exc:
            logger.exception("MCP tool '%s' raised an exception", tool_name)
            return {
                "ok": False,
                "server": tool_meta.server_name,
                "tool": tool_name,
                "error": str(exc),
            }
