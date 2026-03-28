"""In-memory storage implementation.

This is a simple implementation meant for demo purposes.
Replace with a real database (e.g. SQLite / PostgreSQL) for production.
"""

import uuid
from typing import Dict, List, Optional

from app.models import Case, Message, UserInDB


class InMemoryStorage:
    def __init__(self) -> None:
        self.users: Dict[str, UserInDB] = {}
        self.cases: Dict[str, Case] = {}
        self.messages: Dict[str, Message] = {}

    # Users
    def create_user(self, user: UserInDB) -> UserInDB:
        self.users[user.id] = user
        return user

    def get_user(self, user_id: str) -> Optional[UserInDB]:
        return self.users.get(user_id)

    def get_user_by_username(self, username: str) -> Optional[UserInDB]:
        return next((u for u in self.users.values() if u.username == username), None)

    # Cases
    def create_case(self, case: Case) -> Case:
        self.cases[case.id] = case
        return case

    def list_cases(self) -> List[Case]:
        return list(self.cases.values())

    def get_case(self, case_id: str) -> Optional[Case]:
        return self.cases.get(case_id)

    # Messages
    def create_message(self, message: Message) -> Message:
        self.messages[message.id] = message
        return message

    def list_messages(self, case_id: str) -> List[Message]:
        return [m for m in self.messages.values() if m.case_id == case_id]


storage = InMemoryStorage()
