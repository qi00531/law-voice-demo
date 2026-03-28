from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from app.models import Message, MessageCreate, User
from app.routers.auth import get_current_user
from app.services.storage import storage

router = APIRouter()


@router.post("/{case_id}/messages", response_model=Message, status_code=status.HTTP_201_CREATED)
def send_message(case_id: str, message_in: MessageCreate, current_user: User = Depends(get_current_user)):
    case = storage.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    message = Message(
        id=str(len(storage.messages) + 1),
        case_id=case_id,
        author_id=current_user.id,
        content=message_in.content,
    )
    storage.create_message(message)
    return message


@router.get("/{case_id}/messages", response_model=List[Message])
def list_messages(case_id: str, current_user: User = Depends(get_current_user)):
    case = storage.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    return storage.list_messages(case_id)
