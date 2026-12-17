"""Single-use password reset workflow with session revocation."""
from __future__ import annotations
import time
from worldcore.auth.passwords import hash_password,validate_password
from worldcore.auth.store import AuthStore
from worldcore.auth.tokens import new_secret,token_digest

class PasswordReset:
    def __init__(self,store: AuthStore,*,lifetime_seconds: int=3600) -> None:
        if not 300<=lifetime_seconds<=86400: raise ValueError("Reset lifetime must be between 5 minutes and 24 hours")
        self.store,self.lifetime_seconds=store,lifetime_seconds
    def issue(self,user_id: str,*,now: int|None=None) -> str:
        current=int(time.time()) if now is None else now
        token=new_secret()
        self.store.create_one_time_token(user_id=user_id,purpose="password_reset",token_hash=token_digest(token),expires_at=current+self.lifetime_seconds)
        return token
    def reset(self,token: str,new_password: str,*,now: int|None=None) -> bool:
        validate_password(new_password)
        current=int(time.time()) if now is None else now
        try:
            uid=self.store.consume_one_time_token(token_hash=token_digest(token),purpose="password_reset",now=current)
            if uid is None: return False
            return self.store.update_password_hash(uid,hash_password(new_password))
        except ValueError: return False
