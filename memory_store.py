"""Optional MongoDB Atlas long-term memory. Failures never stop the app."""
import hashlib
from datetime import datetime, timezone

from pymongo import MongoClient


class MemoryStore:
    def __init__(self, uri: str, memory_key: str):
        self.client = MongoClient(uri, serverSelectionTimeoutMS=4000)
        self.client.admin.command("ping")
        self.col = self.client["repopilot"]["profiles"]
        self.uid = hashlib.sha256(memory_key.encode()).hexdigest()

    def load(self) -> dict:
        return self.col.find_one({"_id": self.uid}) or {}

    def save_preferences(self, text: str) -> None:
        self.col.update_one({"_id": self.uid}, {"$set": {"preferences": text[:500]}}, upsert=True)

    def add_repo(self, name: str) -> None:
        self.col.update_one({"_id": self.uid}, {"$pull": {"repos": {"name": name}}})
        item = {"name": name, "at": datetime.now(timezone.utc)}
        self.col.update_one({"_id": self.uid},
                            {"$push": {"repos": {"$each": [item], "$slice": -20}}}, upsert=True)
