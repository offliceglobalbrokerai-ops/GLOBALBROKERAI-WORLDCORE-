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
        if (
            not isinstance(org, str) or not org.strip()
            or not isinstance(user, str) or not user.strip()
            or not isinstance(minimum, str) or minimum not in LEVEL
        ):
            raise PermissionError("A valid organization, user and minimum role are required")
        role=self.role(org,user)
        if not isinstance(role, str) or role not in LEVEL:
            raise PermissionError("Organization membership is missing or invalid")
        if LEVEL[role] < LEVEL[minimum]:
            raise PermissionError("Insufficient organization permissions")
        return role
    def create(self,name,actor):
        org=self.store.create_organization(name=name,created_by=actor)
        self.audit(org["organization_id"],actor,"organization.created"); return org
    def invite(self,org,actor,email,role="member",lifetime=604800):
        self.require(org,actor,"admin")
        if not isinstance(email, str):
            raise ValueError("Valid invitation email required")
        email=email.strip().casefold()
        if not email or len(email)>254 or "@" not in email: raise ValueError("Valid invitation email required")
        if not isinstance(role, str) or role not in {"admin","member","viewer"}:
            raise ValueError("Invalid invitation role")
        if type(lifetime) is not int or not 300<=lifetime<=2592000:
            raise ValueError("Invalid invitation lifetime")
        if self.store.get_organization(org) is None: raise KeyError("Organization not found")
        token=secrets.token_urlsafe(32); iid=secrets.token_hex(16); expiry=int(time.time())+lifetime
        with self.db() as c:
            c.execute("INSERT INTO organization_invitations(invitation_id,organization_id,email,role,token_hash,invited_by,expires_at) VALUES(?,?,?,?,?,?,?)",
                      (iid,org,email,role,self.digest(token),actor,expiry))
        self.audit(org,actor,"member.invitation_created",details={"email":email,"role":role})
        return {"invitation_id":iid,"organization_id":org,"email":email,"role":role,"expires_at":expiry,"invitation_token":token}
    def accept(self,token,user,email):
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Valid invitation token required")
        if not isinstance(user, str) or not user.strip():
            raise ValueError("Valid authenticated user required")
        if not isinstance(email, str) or not email.strip():
            raise ValueError("Valid account email required")
        now = int(time.time())
        with self.db() as c:
            # Serialize competing acceptors and make invitation consumption,
            # membership creation, and its audit event one SQLite transaction.
            c.execute("BEGIN IMMEDIATE")
            row=c.execute(
                "SELECT * FROM organization_invitations "
                "WHERE token_hash=? AND accepted_at IS NULL AND expires_at>?",
                (self.digest(token.strip()), now),
            ).fetchone()
            if row is None:
                raise ValueError("Invitation invalid, expired or already used")
            if row["email"]!=email.strip().casefold():
                raise PermissionError("Invitation belongs to another account")
            try:
                c.execute(
                    "INSERT INTO organization_members(organization_id,user_id,role) "
                    "VALUES(?,?,?)",
                    (row["organization_id"], user.strip(), row["role"]),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(
                    "Organization does not exist or user is already a member"
                ) from exc
            claimed=c.execute(
                "UPDATE organization_invitations SET accepted_at=? "
                "WHERE invitation_id=? AND accepted_at IS NULL AND expires_at>?",
                (now, row["invitation_id"], now),
            )
            if claimed.rowcount != 1:
                raise ValueError("Invitation invalid, expired or already used")
            c.execute(
                "INSERT INTO organization_audit"
                "(organization_id,actor_user_id,event_type,subject_user_id,details) "
                "VALUES(?,?,?,?,?)",
                (
                    row["organization_id"], user.strip(),
                    "member.invitation_accepted", user.strip(), "{}",
                ),
            )
            membership=c.execute(
                "SELECT organization_id,user_id,role,created_at "
                "FROM organization_members WHERE organization_id=? AND user_id=?",
                (row["organization_id"], user.strip()),
            ).fetchone()
        return dict(membership)
    def change_role(self,org,actor,target,role):
        if (
            not isinstance(org, str) or not org.strip()
            or not isinstance(actor, str) or not actor.strip()
        ):
            raise PermissionError("A valid organization and actor are required")
        if not isinstance(target, str) or not target.strip():
            raise ValueError("Valid target user ID required")
        if not isinstance(role, str) or role not in {"owner","admin","member","viewer"}:
            raise ValueError("Unknown organization role")
        with self.db() as c:
            # Authorization and mutation share one write transaction. This
            # prevents a concurrent role revocation from racing this update.
            c.execute("BEGIN IMMEDIATE")
            rows=c.execute(
                "SELECT user_id,role FROM organization_members WHERE organization_id=? "
                "AND user_id IN (?,?)",
                (org, actor, target),
            ).fetchall()
            roles={row["user_id"]:row["role"] for row in rows}
            actor_role=roles.get(actor)
            target_role=roles.get(target)
            if actor_role not in {"admin","owner"}:
                raise PermissionError("Insufficient organization permissions")
            if target_role is None:
                raise KeyError("Membership not found")
            if actor_role!="owner" and (target_role=="owner" or role=="owner"):
                raise PermissionError("Only owner may manage ownership")
            if target_role=="owner" and role!="owner":
                owners=c.execute(
                    "SELECT COUNT(*) FROM organization_members "
                    "WHERE organization_id=? AND role='owner'",
                    (org,),
                ).fetchone()[0]
                if owners<=1:
                    raise ValueError("An organization must retain at least one owner")
            c.execute(
                "UPDATE organization_members SET role=? "
                "WHERE organization_id=? AND user_id=?",
                (role,org,target),
            )
            c.execute(
                "INSERT INTO organization_audit"
                "(organization_id,actor_user_id,event_type,subject_user_id,details) "
                "VALUES(?,?,?,?,?)",
                (org,actor,"member.role_changed",target,json.dumps({"role":role},sort_keys=True)),
            )
            result=c.execute(
                "SELECT organization_id,user_id,role,created_at FROM organization_members "
                "WHERE organization_id=? AND user_id=?",
                (org,target),
            ).fetchone()
        return dict(result)
    def remove(self,org,actor,target):
        if (
            not isinstance(org, str) or not org.strip()
            or not isinstance(actor, str) or not actor.strip()
        ):
            raise PermissionError("A valid organization and actor are required")
        if not isinstance(target, str) or not target.strip():
            raise ValueError("Valid target user ID required")
        with self.db() as c:
            # Re-check the actor's current role under the same lock as deletion.
            c.execute("BEGIN IMMEDIATE")
            rows=c.execute(
                "SELECT user_id,role FROM organization_members WHERE organization_id=? "
                "AND user_id IN (?,?)",
                (org,actor,target),
            ).fetchall()
            roles={row["user_id"]:row["role"] for row in rows}
            actor_role=roles.get(actor)
            target_role=roles.get(target)
            if actor_role not in {"admin","owner"}:
                raise PermissionError("Insufficient organization permissions")
            if target_role is None:
                return False
            if actor_role!="owner" and target_role=="owner":
                raise PermissionError("Only owner may remove an owner")
            if target_role=="owner":
                owners=c.execute(
                    "SELECT COUNT(*) FROM organization_members "
                    "WHERE organization_id=? AND role='owner'",
                    (org,),
                ).fetchone()[0]
                if owners<=1:
                    raise ValueError("Transfer ownership before removing the last owner")
            c.execute(
                "DELETE FROM organization_members WHERE organization_id=? AND user_id=?",
                (org,target),
            )
            c.execute(
                "INSERT INTO organization_audit"
                "(organization_id,actor_user_id,event_type,subject_user_id,details) "
                "VALUES(?,?,?,?,?)",
                (org,actor,"member.removed",target,"{}"),
            )
        return True
    def audit(self,org,actor,event,subject=None,details=None):
        with self.db() as c:
            c.execute("INSERT INTO organization_audit(organization_id,actor_user_id,event_type,subject_user_id,details) VALUES(?,?,?,?,?)",
                      (org,actor,event,subject,json.dumps(details or {},sort_keys=True)))
    def history(self,org,limit=100):
        with self.db() as c:
            rows=c.execute("SELECT * FROM organization_audit WHERE organization_id=? ORDER BY event_id DESC LIMIT ?",(org,limit)).fetchall()
        return [{**dict(r),"details":json.loads(r["details"])} for r in rows]
