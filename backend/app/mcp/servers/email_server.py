"""Email MCP Server exposing search, summarize, draft, and approval-gated send tools."""

from typing import Optional
from mcp.server.mcpserver import MCPServer

from app.schemas.modules import EmailDraftCreate, EmailSendRequest
from app.services.email_service import EmailService


def build_email_mcp_server(
    email_service: EmailService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("email-mcp-server")

    @server.tool(description="Search emails by keyword, folder (inbox/drafts/sent), or important_only flag.")
    def search_emails(
        search: Optional[str] = None,
        folder: Optional[str] = None,
        important_only: bool = False,
        user_id: str = default_user_id,
    ) -> dict:
        items = email_service.list_emails(
            user_id, folder=folder, search=search, important_only=important_only
        )
        return {
            "items": items,
            "total": len(items),
            "provider_status": email_service.get_provider_status(),
        }

    @server.tool(description="Get a specific email message by ID.")
    def get_email(email_id: str, user_id: str = default_user_id) -> dict:
        return email_service.get_email(user_id, email_id)

    @server.tool(description="Generate and store a concise summary for an email by ID.")
    def summarize_email(email_id: str, user_id: str = default_user_id) -> dict:
        return email_service.summarize_email(user_id, email_id)

    @server.tool(description="Prepare and save an email draft without sending it.")
    def draft_email(
        recipient: str,
        subject: str,
        body: str,
        user_id: str = default_user_id,
    ) -> dict:
        return email_service.create_draft(
            user_id, EmailDraftCreate(recipient=recipient, subject=subject, body=body)
        )

    @server.tool(description="Request sending an email. Always creates an explicit approval request if approval_id is not yet confirmed.")
    def send_email(
        recipient: Optional[str] = None,
        subject: Optional[str] = None,
        body: Optional[str] = None,
        draft_id: Optional[str] = None,
        approval_id: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        return email_service.request_or_execute_send(
            user_id,
            EmailSendRequest(
                draft_id=draft_id,
                recipient=recipient,
                subject=subject,
                body=body,
                approval_id=approval_id,
            ),
        )

    return server
