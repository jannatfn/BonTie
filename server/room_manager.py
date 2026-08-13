"""Room membership and creator-controlled join approvals."""
from shared.protocol import timestamp
from shared.security import ValidationError, validate_room_name
from shared.utils import get_logger

logger = get_logger("room_manager")


class RoomError(Exception):
    pass


class RoomManager:
    def __init__(self, db):
        self.db = db

    def create_room(self, room_name: str, created_by: str) -> str:
        try:
            room_name = validate_room_name(room_name)
        except ValidationError as exc:
            raise RoomError(str(exc))
        if self.db.query_one("SELECT id FROM rooms WHERE room_name = ?", (room_name,)):
            raise RoomError("A room with that name already exists")
        self.db.execute(
            "INSERT INTO rooms (room_name, created_by, created_at) VALUES (?, ?, ?)",
            (room_name, created_by, timestamp()),
        )
        self._add_member(room_name, created_by)
        logger.info(f"Room created: '{room_name}' by {created_by}")
        return room_name

    def join_room(self, room_name: str, username: str) -> str:
        """Internal/backward-compatible direct membership helper used by tests and trusted code."""
        if not self.room_exists(room_name):
            raise RoomError("Room does not exist")
        self._add_member(room_name, username)
        return room_name

    def request_join(self, room_name: str, username: str) -> str:
        room = self.db.query_one("SELECT room_name, created_by FROM rooms WHERE room_name = ?", (room_name,))
        if room is None:
            raise RoomError("Room does not exist")
        if self.is_member(room_name, username):
            return "member"
        existing = self.db.query_one(
            "SELECT 1 FROM room_join_requests WHERE room_name = ? AND username = ?",
            (room_name, username),
        )
        if existing:
            return "pending"
        self.db.execute(
            "INSERT INTO room_join_requests (room_name, username, requested_at) VALUES (?, ?, ?)",
            (room_name, username, timestamp()),
        )
        return "requested"

    def approve_request(self, room_name: str, username: str, creator: str):
        room = self.db.query_one("SELECT created_by FROM rooms WHERE room_name = ?", (room_name,))
        if room is None:
            raise RoomError("Room does not exist")
        if room["created_by"] != creator:
            raise RoomError("Only the room creator can approve join requests")
        request = self.db.query_one(
            "SELECT 1 FROM room_join_requests WHERE room_name = ? AND username = ?",
            (room_name, username),
        )
        if request is None:
            raise RoomError("No pending join request from that user")
        self._add_member(room_name, username)
        self.db.execute(
            "DELETE FROM room_join_requests WHERE room_name = ? AND username = ?",
            (room_name, username),
        )

    def reject_request(self, room_name: str, username: str, creator: str):
        room = self.db.query_one("SELECT created_by FROM rooms WHERE room_name = ?", (room_name,))
        if room is None:
            raise RoomError("Room does not exist")
        if room["created_by"] != creator:
            raise RoomError("Only the room creator can reject join requests")
        deleted = self.db.execute(
            "DELETE FROM room_join_requests WHERE room_name = ? AND username = ?",
            (room_name, username),
        ).rowcount
        if not deleted:
            raise RoomError("No pending join request from that user")

    def pending_requests(self, room_name: str, creator: str) -> list:
        room = self.db.query_one("SELECT created_by FROM rooms WHERE room_name = ?", (room_name,))
        if room is None:
            raise RoomError("Room does not exist")
        if room["created_by"] != creator:
            raise RoomError("Only the room creator can view join requests")
        rows = self.db.query_all(
            "SELECT username, requested_at FROM room_join_requests WHERE room_name = ? ORDER BY requested_at ASC",
            (room_name,),
        )
        return [dict(row) for row in rows]

    def pending_request_count(self, room_name: str) -> int:
        row = self.db.query_one("SELECT COUNT(*) AS count FROM room_join_requests WHERE room_name = ?", (room_name,))
        return int(row["count"] if row else 0)

    def is_pending(self, room_name: str, username: str) -> bool:
        return self.db.query_one(
            "SELECT 1 FROM room_join_requests WHERE room_name = ? AND username = ?",
            (room_name, username),
        ) is not None

    def _add_member(self, room_name: str, username: str):
        self.db.execute(
            "INSERT OR IGNORE INTO room_members (room_name, username, joined_at) VALUES (?, ?, ?)",
            (room_name, username, timestamp()),
        )

    def leave_room(self, room_name: str, username: str):
        self.db.execute("DELETE FROM room_members WHERE room_name = ? AND username = ?", (room_name, username))

    def is_member(self, room_name: str, username: str) -> bool:
        return self.db.query_one(
            "SELECT 1 FROM room_members WHERE room_name = ? AND username = ?", (room_name, username)
        ) is not None

    def get_members(self, room_name: str) -> list:
        rows = self.db.query_all("SELECT username FROM room_members WHERE room_name = ?", (room_name,))
        return [row["username"] for row in rows]

    def list_rooms(self, username: str = None) -> list:
        rows = self.db.query_all(
            "SELECT room_name, created_by, created_at FROM rooms ORDER BY created_at ASC"
        )
        result = []
        for row in rows:
            item = dict(row)
            if username:
                item["is_member"] = self.is_member(item["room_name"], username)
                item["is_creator"] = item["created_by"] == username
                item["join_pending"] = self.is_pending(item["room_name"], username)
                item["pending_count"] = self.pending_request_count(item["room_name"]) if item["is_creator"] else 0
                item["pending_users"] = [r["username"] for r in self.db.query_all(
                    "SELECT username FROM room_join_requests WHERE room_name = ? ORDER BY requested_at ASC",
                    (item["room_name"],),
                )] if item["is_creator"] else []
            result.append(item)
        return result

    def room_exists(self, room_name: str) -> bool:
        return self.db.query_one("SELECT 1 FROM rooms WHERE room_name = ?", (room_name,)) is not None
