from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from app.models import Case, CaseCreate, User
from app.routers.auth import get_current_user
from app.services.storage import storage

router = APIRouter()


@router.post("/", response_model=Case, status_code=status.HTTP_201_CREATED)
def create_case(case_create: CaseCreate, current_user: User = Depends(get_current_user)):
    case = Case(
        id=str(len(storage.cases) + 1),
        title=case_create.title,
        description=case_create.description,
        participants=case_create.participants or [current_user.id],
    )
    storage.create_case(case)
    return case


@router.get("/", response_model=List[Case])
def list_cases(current_user: User = Depends(get_current_user)):
    return storage.list_cases()


@router.get("/{case_id}", response_model=Case)
def get_case(case_id: str, current_user: User = Depends(get_current_user)):
    case = storage.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case
