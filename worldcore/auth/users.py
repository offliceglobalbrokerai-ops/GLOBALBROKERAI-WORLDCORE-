"""User directory operations and public profile validation."""
from __future__ import annotations
import re
from typing import Any
from worldcore.auth.passwords import hash_password
from worldcore.auth.store import AuthStore

_EMAIL=re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
def normalize_email(email: str) -> str:
    if not isinstance(email,str): raise ValueError("A valid email address is required")
    value=email.strip().casefold()
    if len(value)>254 or not _EMAIL.fullmatch(value): raise ValueError("A valid email address is required")
    return value

class UserDirectory:
    def __init__(self, store: AuthStore) -> None: self.store=store
    def register(self, *, email: str, display_name: str, password: str) -> dict[str,Any]:
        name=display_name.strip() if isinstance(display_name,str) else ""
        if not name or len(name)>120: raise ValueError("Display name must contain 1 to 120 characters")
        return self.store.create_user(email=normalize_email(email),display_name=name,password_hash=hash_password(password))
    def get(self,user_id: str) -> dict[str,Any] | None: return self.store.get_user(user_id)
    def update_display_name(self,user_id: str,display_name: str) -> dict[str,Any] | None:
        name=display_name.strip() if isinstance(display_name,str) else ""
        if not name or len(name)>120: raise ValueError("Display name must contain 1 to 120 characters")
        return self.store.update_profile(user_id,display_name=name)
