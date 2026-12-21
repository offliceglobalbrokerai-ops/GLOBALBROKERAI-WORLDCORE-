"""Authenticated organization operations, invitations and audit history."""
from __future__ import annotations
import hashlib, json, secrets, sqlite3, time
from pathlib import Path
from typing import Any
from worldcore.organizations import OrganizationStore

LEVEL={"viewer":0,"member":1,"admin":2,"owner":3}

class OrganizationAccessService:
    def __init__(self,path: str|Path,store: OrganizationStore):
        self.path,self.store=str(path),store
        if self.path!=":memory:": Path(self.path).expanduser().parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS organization_invitations(
              invitation_id TEXT PRIMARY KEY, organization_id TEXT NOT NULL, email TEXT NOT NULL,
              role TEXT NOT NULL CHECK(role IN ('admin','member','viewer')), token_hash TEXT UNIQUE NOT NULL,
              invited_by TEXT NOT NULL, expires_at INTEGER NOT NULL, accepted_at INTEGER,
              created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            CREATE TABLE IF NOT EXISTS organization_audit(
              event_id INTEGER PRIMARY KEY AUTOINCREMENT, organization_id TEXT NOT NULL,
              actor_user_id TEXT NOT NULL, event_type TEXT NOT NULL, subject_user_id TEXT,
              details TEXT NOT NULL DEFAULT '{}',
              created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            CREATE INDEX IF NOT EXISTS idx_org_audit ON organization_audit(organization_id,event_id DESC);
            """)
    def db(self):
        c=sqlite3.connect(self.path,timeout=10); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
    @staticmethod
    def digest(token): return hashlib.sha256(token.encode()).hexdigest()
    def role(self,org,user):
        return next((m["role"] for m in self.store.list_members(org) if m["user_id"]==user),None)
    def require(self,org,user,minimum="viewer"):
        role=self.role(org,user)
        if minimum not in LEVEL or role is None or LEVEL[role]<LEVEL[minimum]:
            raise PermissionError("Insufficient organization permissions")
        return role
    def create(self,name,actor):
        org=self.store.create_organization(name=name,created_by=actor)
        self.audit(org["organization_id"],actor,"organization.created"); return org
    def invite(self,org,actor,email,role="member",lifetime=604800):
        self.require(org,actor,"admin"); email=email.strip().casefold()
        if not email or len(email)>254 or "@" not in email: raise ValueError("Valid invitation email required")
        if role not in {"admin","member","viewer"}: raise ValueError("Invalid invitation role")
        if not 300<=lifetime<=2592000: raise ValueError("Invalid invitation lifetime")
        if self.store.get_organization(org) is None: raise KeyError("Organization not found")
        token=secrets.token_urlsafe(32); iid=secrets.token_hex(16); expiry=int(time.time())+lifetime
        with self.db() as c:
            c.execute("INSERT INTO organization_invitations(invitation_id,organization_id,email,role,token_hash,invited_by,expires_at) VALUES(?,?,?,?,?,?,?)",
                      (iid,org,email,role,self.digest(token),actor,expiry))
        self.audit(org,actor,"member.invitation_created",details={"email":email,"role":role})
        return {"invitation_id":iid,"organization_id":org,"email":email,"role":role,"expires_at":expiry,"invitation_token":token}
    def accept(self, token, user, email):
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Invitation invalid, expired or already used")
        if not isinstance(user, str) or not user.strip():
            raise PermissionError("Authenticated account required")
        if not isinstance(email, str) or not email.strip():
            raise PermissionError("Invitation belongs to another account")

        now = int(time.time())
        with self.db() as c:
            # Serialize acceptance attempts and commit the membership and token
            # consumption in the same SQLite transaction. This prevents two
            # concurrent requests from accepting one invitation independently.
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                """SELECT organization_id, email, role, invitation_id
                   FROM organization_invitations
                   WHERE token_hash=? AND accepted_at IS NULL AND expires_at>?""",
                (self.digest(token.strip()), now),
            ).fetchone()
            if row is None:
                raise ValueError("Invitation invalid, expired or already used")
            if row["email"] != email.strip().casefold():
                raise PermissionError("Invitation belongs to another account")

            try:
                c.execute(
                    """INSERT INTO organization_members(organization_id, user_id, role)
                       VALUES (?, ?, ?)""",
                    (row["organization_id"], user.strip(), row["role"]),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Organization does not exist or account is already a member") from exc

            consumed = c.execute(
                """UPDATE organization_invitations SET accepted_at=?
                   WHERE invitation_id=? AND accepted_at IS NULL AND expires_at>?""",
                (now, row["invitation_id"], now),
            )
            if consumed.rowcount != 1:
                raise ValueError("Invitation invalid, expired or already used")

            c.execute(
                """INSERT INTO organization_audit
                   (organization_id, actor_user_id, event_type, subject_user_id, details)
                   VALUES (?, ?, ?, ?, ?)""",
                (row["organization_id"], user.strip(), "member.invitation_accepted",
                 user.strip(), json.dumps({}, sort_keys=True)),
            )
            membership = c.execute(
                """SELECT organization_id, user_id, role, created_at
                   FROM organization_members WHERE organization_id=? AND user_id=?""",
                (row["organization_id"], user.strip()),
            ).fetchone()
        return dict(membership)
    def change_role(self,org,actor,target,role):
        actor_role=self.require(org,actor,"admin"); target_role=self.role(org,target)
        if target_role is None: raise KeyError("Membership not found")
        if actor_role != "owner" and target_role in {"owner", "admin"}:
            raise PermissionError("Only owner may manage administrator roles")
        if role == "owner":
            raise ValueError("Use the explicit ownership transfer operation")
        result=self.store.set_member_role(org,target,role)
        self.audit(org,actor,"member.role_changed",subject=target,details={"role":role}); return result

    def transfer_ownership(self,org,actor,target):
        self.require(org,actor,"owner")
        result=self.store.transfer_ownership(org,actor,target)
        self.audit(org,actor,"organization.ownership_transferred",subject=target)
        return result
    def remove(self,org,actor,target):
        actor_role=self.require(org,actor,"admin"); target_role=self.role(org,target)
        if target_role is None: return False
        if actor_role != "owner" and target_role in {"owner", "admin"}:
            raise PermissionError("Only owner may remove administrators")
        done=self.store.remove_member(org,target)
        if done: self.audit(org,actor,"member.removed",subject=target)
        return done
    def audit(self,org,actor,event,subject=None,details=None):
        with self.db() as c:
            c.execute("INSERT INTO organization_audit(organization_id,actor_user_id,event_type,subject_user_id,details) VALUES(?,?,?,?,?)",
                      (org,actor,event,subject,json.dumps(details or {},sort_keys=True)))
    def history(self,org,limit=100):
        with self.db() as c:
            rows=c.execute("SELECT * FROM organization_audit WHERE organization_id=? ORDER BY event_id DESC LIMIT ?",(org,limit)).fetchall()
        return [{**dict(r),"details":json.loads(r["details"])} for r in rows]
