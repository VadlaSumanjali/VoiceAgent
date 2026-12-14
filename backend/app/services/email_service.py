"""Email management service with backend-enforced send approval."""

from dataclasses import asdict
from typing import List, Optional, Protocol
from fastapi import HTTPException

from app.models import EmailMessage, utc_now
from app.repositories.interfaces import EmailRepository
from app.schemas.modules import EmailDraftCreate, EmailImportInput, EmailSendRequest
from app.services.approval_service import ApprovalService


class ExternalEmailProvider(Protocol):
    connected: bool
    account_email: Optional[str]

    def send_email(self, recipient: str, subject: str, body: str) -> tuple[bool, str]: ...


class DisconnectedGmailProvider:
    connected = False
    account_email = None

    def send_email(self, recipient: str, subject: str, body: str) -> tuple[bool, str]:
        return (
            False,
            "Gmail OAuth is not connected yet. Configure Google OAuth in Settings (Phase 8) to send external emails.",
        )


class EmailService:
    def __init__(
        self,
        repo: EmailRepository,
        approval_service: ApprovalService,
        provider: Optional[ExternalEmailProvider] = None,
    ) -> None:
        self._repo = repo
        self._approvals = approval_service
        self._provider: ExternalEmailProvider = provider or DisconnectedGmailProvider()

    def set_provider(self, provider: ExternalEmailProvider) -> None:
        self._provider = provider

    def get_provider_status(self) -> dict:
        return {
            "provider": "gmail",
            "connected": self._provider.connected,
            "account_email": self._provider.account_email,
        }

    def list_emails(
        self,
        user_id: str,
        *,
        folder: Optional[str] = None,
        search: Optional[str] = None,
        important_only: bool = False,
    ) -> List[dict]:
        emails = self._repo.list_emails(user_id)
        if folder:
            emails = [e for e in emails if e.folder == folder]
        if important_only:
            emails = [e for e in emails if e.is_important]
        if search:
            q = search.strip().lower()
            emails = [
                e
                for e in emails
                if q in e.subject.lower()
                or q in e.body.lower()
                or q in e.sender.lower()
                or q in e.recipient.lower()
            ]
        emails.sort(key=lambda e: e.created_at, reverse=True)
        return [asdict(e) for e in emails]

    def get_email(self, user_id: str, email_id: str) -> dict:
        email = self._repo.get_email(user_id, email_id)
        if not email:
            raise HTTPException(status_code=404, detail="Email not found.")
        return asdict(email)

    def delete_email(self, user_id: str, email_id: str) -> None:
        if not self._repo.delete_email(user_id, email_id):
            raise HTTPException(status_code=404, detail="Email not found.")

    def import_local_email(self, user_id: str, data: EmailImportInput) -> dict:
        """Store a local/sample inbox email for testing or offline triage."""
        now = utc_now().isoformat()
        email = EmailMessage(
            user_id=user_id,
            folder="inbox",
            sender=data.sender.strip(),
            recipient=data.recipient.strip(),
            subject=data.subject.strip(),
            body=data.body.strip(),
            is_important=data.is_important,
            is_read=False,
            status="received",
            provider="local",
            created_at=now,
            updated_at=now,
        )
        return asdict(self._repo.save_email(email))

    def create_draft(self, user_id: str, data: EmailDraftCreate) -> dict:
        now = utc_now().isoformat()
        email = EmailMessage(
            user_id=user_id,
            folder="drafts",
            sender=self._provider.account_email or "local-draft",
            recipient=data.recipient.strip(),
            subject=data.subject.strip(),
            body=data.body.strip(),
            status="draft",
            is_read=True,
            provider="gmail" if self._provider.connected else "local",
            created_at=now,
            updated_at=now,
        )
        return asdict(self._repo.save_email(email))

    def toggle_important(self, user_id: str, email_id: str) -> dict:
        email = self._repo.get_email(user_id, email_id)
        if not email:
            raise HTTPException(status_code=404, detail="Email not found.")
        email.is_important = not email.is_important
        email.updated_at = utc_now().isoformat()
        return asdict(self._repo.save_email(email))

    def summarize_email(self, user_id: str, email_id: str) -> dict:
        email = self._repo.get_email(user_id, email_id)
        if not email:
            raise HTTPException(status_code=404, detail="Email not found.")
        sentences = [
            s.strip()
            for s in email.body.replace("\n", " ").split(".")
            if s.strip()
        ]
        summary = ". ".join(sentences[:2])
        if summary and not summary.endswith("."):
            summary += "."
        if not summary:
            summary = email.subject
        email.summary = summary
        email.updated_at = utc_now().isoformat()
        return asdict(self._repo.save_email(email))

    def request_or_execute_send(self, user_id: str, data: EmailSendRequest) -> dict:
        """Require explicit backend approval before attempting external email send."""
        draft: Optional[EmailMessage] = None
        if data.draft_id:
            draft = self._repo.get_email(user_id, data.draft_id)
            if not draft:
                raise HTTPException(status_code=404, detail="Email draft not found.")

        recipient = (data.recipient or (draft.recipient if draft else "")).strip()
        subject = (data.subject or (draft.subject if draft else "")).strip()
        body = (data.body or (draft.body if draft else "")).strip()

        if not recipient or not subject or not body:
            raise HTTPException(
                status_code=422,
                detail="recipient, subject, and body are required to send an email.",
            )

        if not data.approval_id:
            approval = self._approvals.create_request(
                user_id,
                action_type="send_email",
                target_service="email",
                summary=f"Send email to {recipient}: '{subject}'",
                payload={
                    "draft_id": draft.id if draft else None,
                    "recipient": recipient,
                    "subject": subject,
                    "body_preview": body[:240],
                },
            )
            if draft:
                draft.status = "pending_approval"
                draft.updated_at = utc_now().isoformat()
                self._repo.save_email(draft)
            return {
                "status": "approval_required",
                "approval_request": approval,
                "message": "Explicit user confirmation is required before sending email.",
            }

        approval = self._approvals.get_request(user_id, data.approval_id)
        if approval.action_type != "send_email":
            raise HTTPException(status_code=400, detail="Approval request action mismatch.")
        if approval.status != "approved":
            raise HTTPException(
                status_code=403,
                detail=f"Approval request is '{approval.status}'. Email send blocked.",
            )

        if not self._provider.connected:
            raise HTTPException(
                status_code=503,
                detail="Gmail account is not connected. Approval verified, but external sending requires Gmail OAuth (Phase 8).",
            )

        ok, detail = self._provider.send_email(recipient, subject, body)
        if not ok:
            raise HTTPException(status_code=502, detail=detail)

        now = utc_now().isoformat()
        if draft:
            draft.folder = "sent"
            draft.status = "sent"
            draft.updated_at = now
            saved = self._repo.save_email(draft)
        else:
            saved = self._repo.save_email(
                EmailMessage(
                    user_id=user_id,
                    folder="sent",
                    sender=self._provider.account_email or "me",
                    recipient=recipient,
                    subject=subject,
                    body=body,
                    status="sent",
                    is_read=True,
                    provider="gmail",
                    created_at=now,
                    updated_at=now,
                )
            )
        self._approvals.mark_executed(user_id, approval.id)
        return {"status": "sent", "email": asdict(saved), "detail": detail}
