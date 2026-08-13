"""
server/admin_manager.py

Admin/moderation operations: kick, ban, unban, and statistics.

Every method here takes `actor_role` explicitly and re-checks it before
doing anything destructive. client_handler.py resolves `actor_role`
from the authenticated ClientSession (never from the incoming packet),
so a regular user cannot forge admin packets to gain admin powers --
even if they hand-craft raw protocol JSON.
"""

import time

from shared.config import ROLE_ADMIN
from shared.utils import get_logger

logger = get_logger("admin_manager")


class AdminError(Exception):
    pass


class AdminManager:
    def __init__(self, db):
        self.db = db

    def _require_admin(self, actor_role: str):
        if actor_role != ROLE_ADMIN:
            raise AdminError("Admin privileges required")

    def ban_user(self, actor: str, actor_role: str, target: str, reason: str = ""):
        self._require_admin(actor_role)
        if target == actor:
            raise AdminError("You cannot ban yourself")

        target_row = self.db.query_one(
            "SELECT role FROM users WHERE username = ?", (target,)
        )
        if target_row is None:
            raise AdminError("User does not exist")
        if target_row["role"] == ROLE_ADMIN:
            raise AdminError("Cannot ban another admin")

        self.db.execute(
            "INSERT OR REPLACE INTO banned_users (username, banned_by, reason, banned_at) "
            "VALUES (?, ?, ?, ?)",
            (target, actor, reason, time.time()),
        )
        self._log(actor, "BAN", target, reason)
        logger.info(f"{actor} banned {target}: {reason}")

    def unban_user(self, actor: str, actor_role: str, target: str):
        self._require_admin(actor_role)
        self.db.execute("DELETE FROM banned_users WHERE username = ?", (target,))
        self._log(actor, "UNBAN", target, "")
        logger.info(f"{actor} unbanned {target}")

    def kick_user(self, actor: str, actor_role: str, target: str, reason: str = ""):
        """
        Kicking is a live-connection action (server closes the socket) --
        this method just validates permissions and records the log entry;
        the actual socket close happens in server_main.py, which has
        access to the connection registry.
        """
        self._require_admin(actor_role)
        if target == actor:
            raise AdminError("You cannot kick yourself")
        self._log(actor, "KICK", target, reason)
        logger.info(f"{actor} kicked {target}: {reason}")

    def _log(self, actor: str, action: str, target: str, reason: str):
        self.db.execute(
            "INSERT INTO moderation_logs (action, actor, target, reason, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (action, actor, target, reason, time.time()),
        )

    def get_moderation_logs(self, actor_role: str, limit: int = 100) -> list:
        self._require_admin(actor_role)
        rows = self.db.query_all(
            "SELECT action, actor, target, reason, created_at FROM moderation_logs "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in rows]

    def list_banned(self, actor_role: str) -> list:
        self._require_admin(actor_role)
        rows = self.db.query_all(
            "SELECT username, banned_by, reason, banned_at FROM banned_users "
            "ORDER BY banned_at DESC"
        )
        return [dict(row) for row in rows]

    def get_stats(self, actor_role: str, extra: dict) -> dict:
        self._require_admin(actor_role)
        user_count = self.db.query_one("SELECT COUNT(*) AS c FROM users")["c"]
        room_count = self.db.query_one("SELECT COUNT(*) AS c FROM rooms")["c"]
        message_count = self.db.query_one("SELECT COUNT(*) AS c FROM messages")["c"]
        pending_count = self.db.query_one(
            "SELECT COUNT(*) AS c FROM messages WHERE state = 'PENDING'"
        )["c"]
        banned_count = self.db.query_one("SELECT COUNT(*) AS c FROM banned_users")["c"]
        stats = {
            "total_users": user_count,
            "total_rooms": room_count,
            "total_messages": message_count,
            "pending_messages": pending_count,
            "banned_users": banned_count,
        }
        stats.update(extra)
        return stats
