"""Facade joining registration, login, profiles, verification and recovery."""
from __future__ import annotations
from typing import Any
from worldcore.auth.email_verification import EmailVerification
from worldcore.auth.password_reset import PasswordReset
from worldcore.auth.passwords import verify_password
from worldcore.auth.sessions import SessionManager
from worldcore.auth.store import AuthStore
from worldcore.auth.users import UserDirectory,normalize_email
from worldcore.auth.mfa import MFAManager

class AuthService:
    """Raw verification/reset tokens are returned only to trusted internal callers."""
    def __init__(self,database_path: str="data/worldcore.db",*,session_lifetime_seconds: int=86400) -> None:
        self.store=AuthStore(database_path)
        self.users=UserDirectory(self.store)
        self.sessions=SessionManager(self.store,lifetime_seconds=session_lifetime_seconds)
        self.email_verification=EmailVerification(self.store)
        self.password_reset=PasswordReset(self.store)
        self.mfa=MFAManager(database_path)
    def register(self,*,email: str,display_name: str,password: str) -> dict[str,Any]:
        return self.users.register(email=email,display_name=display_name,password=password)
    def login(self,*,email: str,password: str) -> tuple[dict[str,Any],str]|None:
        try: normalized=normalize_email(email)
        except ValueError: return None
        record=self.store.get_user_by_email(normalized)
        if not record or not record["is_active"] or not verify_password(password,record["password_hash"]): return None
        public=self.store.get_user(record["user_id"])
        if not public or self.mfa.is_enabled(record["user_id"]):
            return None
        return (public,self.sessions.create(record["user_id"]))
    def login_start(self, *, email: str, password: str) -> dict[str, Any] | None:
        """Verify password and either issue a session or an MFA-only challenge."""
        try:
            normalized = normalize_email(email)
        except ValueError:
            return None
        record = self.store.get_user_by_email(normalized)
        if (
            not record
            or not record["is_active"]
            or not verify_password(password, record["password_hash"])
        ):
            return None
        user = self.store.get_user(record["user_id"])
        if user is None:
            return None
        if self.mfa.is_enabled(record["user_id"]):
            challenge, expires_at = self.mfa.create_challenge(record["user_id"])
            return {
                "mfa_required": True,
                "challenge_token": challenge,
                "expires_at": expires_at,
            }
        return {
            "mfa_required": False,
            "user": user,
            "access_token": self.sessions.create(record["user_id"]),
        }

    def complete_mfa_login(
        self, challenge_token: str, code: str
    ) -> tuple[dict[str, Any], str] | None:
        user_id = self.mfa.verify_challenge(challenge_token, code)
        if user_id is None:
            return None
        user = self.store.get_user(user_id)
        if user is None:
            return None
        token = self.sessions.create(user_id, mfa_verified=True)
        return user, token

    def reauthenticate_with_mfa(self, user_id: str, password: str, code: str) -> bool:
        user = self.users.get(user_id)
        if not user:
            return False
        record = self.store.get_user_by_email(user["email"])
        if not record or not verify_password(password, record["password_hash"]):
            return False
        return self.mfa.verify_reauthentication(user_id, code)

    def mark_session_mfa_verified(self, session_token: str) -> bool:
        return self.sessions.mark_mfa_verified(session_token)

    def authenticate(self,session_token: str) -> dict[str,Any]|None: return self.sessions.resolve(session_token)
    def logout(self,session_token: str) -> bool: return self.sessions.revoke(session_token)
    def list_sessions(self,user_id: str) -> list[dict[str,Any]]:
        return self.sessions.list_for_user(user_id)
    def revoke_session(self,user_id: str,session_id: str) -> bool:
        return self.sessions.revoke_for_user(user_id,session_id)
    def revoke_all_sessions(self,user_id: str) -> int:
        return self.sessions.revoke_all(user_id)
    def logout(self,session_token: str) -> bool: return self.sessions.revoke(session_token)
    def update_display_name(self,user_id: str,display_name: str) -> dict[str,Any]|None:
        return self.users.update_display_name(user_id,display_name)
    def issue_email_verification(self,user_id: str) -> str:
        user=self.users.get(user_id)
        if not user or not user["is_active"] or user["email_verified"]: raise ValueError("Active unverified account not found")
        return self.email_verification.issue(user_id)
    def verify_email(self,token: str) -> bool: return self.email_verification.verify(token)
    def issue_password_reset(self,email: str) -> str|None:
        try: normalized=normalize_email(email)
        except ValueError: return None
        record=self.store.get_user_by_email(normalized)
        if not record or not record["is_active"]: return None
        return self.password_reset.issue(record["user_id"])
    def reset_password(self,token: str,new_password: str) -> bool:
        return self.password_reset.reset(token,new_password)
