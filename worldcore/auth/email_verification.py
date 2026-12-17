"""Single-use email verification tokens; delivery adapter is intentionally external."""
from __future__ import annotations
import time
from worldcore.auth.store import AuthStore
from worldcore.auth.tokens import new_secret,token_digest

class EmailVerification:
    def __init__(self,store: AuthStore,*,lifetime_seconds: int=86400) -> None:
        if not 300<=lifetime_seconds<=604800: raise ValueError("Verification lifetime must be between 5 minutes and 7 days")
        self.store,self.lifetime_seconds=store,lifetime_seconds
    def issue(self,user_id: str,*,now: int|None=None) -> str:
        current=int(time.time()) if now is None else now
        token=new_secret()
        self.store.create_one_time_token(user_id=user_id,purpose="email_verification",token_hash=token_digest(token),expires_at=current+self.lifetime_seconds)
        return token
    def verify(self,token: str,*,now: int|None=None) -> bool:
        current=int(time.time()) if now is None else now
        try: uid=self.store.consume_one_time_token(token_hash=token_digest(token),purpose="email_verification",now=current)
        except ValueError: return False
        return bool(uid and self.store.set_email_verified(uid))
