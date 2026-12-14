"""Conversation and message history service."""

from dataclasses import asdict
import logging
from typing import List, Optional, Tuple
from fastapi import HTTPException

from app.models import ChatMessage, Conversation, utc_now
from app.repositories.interfaces import ConversationRepository

logger = logging.getLogger(__name__)


class ConversationService:
    def __init__(self, repo: ConversationRepository) -> None:
        self._repo = repo

    def list_conversations(self, user_id: str) -> List[dict]:
        items = self._repo.list_conversations(user_id)
        items.sort(key=lambda c: c.updated_at, reverse=True)
        return [asdict(c) for c in items]

    def create_conversation(self, user_id: str, title: str = "New Conversation") -> dict:
        now = utc_now().isoformat()
        conv = Conversation(
            user_id=user_id,
            title=title.strip() or "New Conversation",
            created_at=now,
            updated_at=now,
        )
        return asdict(self._repo.save_conversation(conv))

    def ensure_conversation(
        self,
        user_id: str,
        conversation_id: Optional[str],
        title: str = "New Conversation",
    ) -> Tuple[dict, bool]:
        if conversation_id:
            existing = self._repo.get_conversation(user_id, conversation_id)
            if existing:
                return asdict(existing), False
            logger.warning(
                "Conversation %s missing for user %s; recovering with a new conversation.",
                conversation_id,
                user_id,
            )
            return self.create_conversation(user_id, title=title), True
        return self.create_conversation(user_id, title=title), False

    def get_conversation_with_messages(
        self, user_id: str, conversation_id: str
    ) -> dict:
        conv = self._repo.get_conversation(user_id, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        msgs = self._repo.list_messages(user_id, conversation_id)
        return {
            "conversation": asdict(conv),
            "messages": [asdict(m) for m in msgs],
        }

    def append_message(
        self,
        user_id: str,
        conversation_id: str,
        *,
        role: str,
        content: str,
        tool_calls: Optional[List[dict]] = None,
        approval_request_id: Optional[str] = None,
    ) -> dict:
        conv = self._repo.get_conversation(user_id, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        msg = ChatMessage(
            conversation_id=conversation_id,
            user_id=user_id,
            role=role,
            content=content,
            tool_calls=tool_calls or [],
            approval_request_id=approval_request_id,
        )
        saved = self._repo.save_message(msg)
        if conv.title == "New Conversation" and role == "user":
            conv.title = content.strip()[:48] or "Conversation"
        conv.updated_at = utc_now().isoformat()
        self._repo.save_conversation(conv)
        return asdict(saved)

    def delete_conversation(self, user_id: str, conversation_id: str) -> None:
        if not self._repo.delete_conversation(user_id, conversation_id):
            raise HTTPException(status_code=404, detail="Conversation not found.")
