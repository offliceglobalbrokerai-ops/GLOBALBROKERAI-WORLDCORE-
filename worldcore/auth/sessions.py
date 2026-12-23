"""Persistent bearer-session lifecycle."""
from __future__ import annotations
import time
from typing import Any
from worldcore.auth.store import AuthStore
from worldcore.auth.tokens import new_secret,token_digest

class SessionManager:
    def __init__(self,store: AuthStore,*,lifetime_seconds: int=86400) -> None:
        if not 300<=lifetime_seconds<=2592000: raise ValueError("Session lifetime must be between 5 minutes and 30 days")
        self.store,self.lifetime_seconds=store,lifetime_seconds
    def create(
        self, user_id: str, *, now: int | None = None, mfa_verified: bool = False
    ) -> str:
        issued=int(time.time()) if now is None else now
        token=new_secret()
        self.store.create_session(
            user_id=user_id, token_hash=token_digest(token),
            expires_at=issued+self.lifetime_seconds, mfa_verified=mfa_verified,
        )
        return token
    def mark_mfa_verified(self, token: str) -> bool:
        try:
            return self.store.mark_session_mfa_verified(token_digest(token))
        except ValueError:
            return False
    def resolve(self,token: str,*,now: int|None=None) -> dict[str,Any]|None:
        current=int(time.time()) if now is None else now
        try: return self.store.get_session_user(token_digest(token),current)
        except ValueError: return None
    def revoke(self,token: str) -> bool:
        try: return self.store.revoke_session(token_digest(token))
        except ValueError: return False
    def list_for_user(self, user_id: str) -> list[dict[str, Any]]:
        return self.store.list_user_sessions(user_id)

    def revoke_for_user(self, user_id: str, session_id: str) -> bool:
        return self.store.revoke_user_session(user_id, session_id)

    def revoke_all(self,user_id: str) -> int: return self.store.revoke_user_sessions(user_id)
    def revoke_all(self,user_id: str) -> int: return self.store.revoke_user_sessions(user_id)
