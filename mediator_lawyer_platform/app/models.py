from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class Role(str, Enum):
    mediator = "mediator"
    lawyer = "lawyer"


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    role: Role


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)


class User(UserBase):
    id: str


class UserInDB(User):
    password_hash: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CaseStatus(str, Enum):
    open = "open"
    closed = "closed"


class CaseBase(BaseModel):
    title: str
    description: Optional[str] = None
    participants: List[str] = []


class CaseCreate(CaseBase):
    pass


class Case(CaseBase):
    id: str
    status: CaseStatus = CaseStatus.open
    created_at: datetime = Field(default_factory=datetime.utcnow)


class MessageBase(BaseModel):
    content: str


class MessageCreate(MessageBase):
    pass


class Message(MessageBase):
    id: str
    case_id: str
    author_id: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
