import json
import uuid
from datetime import date, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from .config import settings
from .supabase_api import current_user, rest

router = APIRouter(prefix="/api/plans", tags=["study planner"])
TIME_SLOTS = ("Morning", "Afternoon", "Evening")


class SubjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    chapters: int = Field(ge=1, le=200)
    mastery: int = Field(ge=0, le=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Subject name cannot be empty")
        return value


class GeneratePlanRequest(BaseModel):
    exam_date: date
    subjects: list[SubjectInput] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_plan(self):
        if self.exam_date <= date.today():
            raise ValueError("Choose an exam date at least one day from today")
        names = [subject.name.casefold() for subject in self.subjects]
        if len(names) != len(set(names)):
            raise ValueError("Each subject must have a unique name")
        return self


class SavePlanRequest(GeneratePlanRequest):
    schedule: list[dict[str, str]] = Field(min_length=1, max_length=5000)
    ai_generated: bool = False


def _chapter_units(subjects: list[SubjectInput]) -> list[dict[str, str]]:
    ordered = sorted(subjects, key=lambda item: (item.mastery, item.name.casefold()))
    units: list[dict[str, str]] = []
    for chapter_no in range(max(item.chapters for item in ordered)):
        for subject in ordered:
            if chapter_no < subject.chapters:
                units.append({"subject_name": subject.name, "chapter_topic": f"Chapter {chapter_no + 1}"})
    return units


def _base_schedule(exam_date: date, subjects: list[SubjectInput]) -> list[dict[str, str]]:
    units = _chapter_units(subjects)
    days = (exam_date - date.today()).days
    slots = [
        {"date": (date.today() + timedelta(days=day)).isoformat(), "time_slot": slot}
        for day in range(days)
        for slot in TIME_SLOTS
    ]
    # Distribute chapter units across the available daily slots, repeating a slot
    # only when the chapter load is larger than the calendar's slot capacity.
    rows = []
    for index, unit in enumerate(units):
        slot_index = min(len(slots) - 1, (index * len(slots)) // len(units))
        rows.append({**slots[slot_index], **unit})
    return rows


async def _gemini_schedule(exam_date: date, subjects: list[SubjectInput], base: list[dict[str, str]]) -> list[dict[str, str]] | None:
    if not settings.gemini_api_key:
        return None
    model = settings.gemini_model or "gemini-2.0-flash"
    prompt = (
        "Create a personalized exam study schedule. Return only JSON: {\"schedule\":["
        "{\"date\":\"YYYY-MM-DD\",\"time_slot\":\"Morning|Afternoon|Evening\","
        "\"subject_name\":\"exact input name\",\"chapter_topic\":\"exact input chapter label\"}]}. "
        "Use every supplied chapter exactly once. Keep each date before the exam date. "
        "Give lower mastery subjects earlier attention and distribute work evenly. "
        f"Exam date: {exam_date.isoformat()}. Subjects: "
        f"{json.dumps([item.model_dump() for item in subjects])}. Chapter units: {json.dumps(base)}"
    )
    try:
        async with httpx.AsyncClient(timeout=35) as client:
            response = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": settings.gemini_api_key},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}},
            )
        response.raise_for_status()
        raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(raw)
        schedule = data["schedule"]
        return schedule if _valid_ai_schedule(schedule, base, exam_date) else None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None


def _valid_ai_schedule(schedule: Any, base: list[dict[str, str]], exam_date: date) -> bool:
    if not isinstance(schedule, list) or len(schedule) != len(base):
        return False
    expected = sorted((row["subject_name"], row["chapter_topic"]) for row in base)
    actual = []
    for row in schedule:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("date", "time_slot", "subject_name", "chapter_topic")):
            return False
        try:
            row_date = date.fromisoformat(row["date"])
        except ValueError:
            return False
        if row_date < date.today() or row_date >= exam_date or row["time_slot"] not in TIME_SLOTS:
            return False
        actual.append((row["subject_name"], row["chapter_topic"]))
    return sorted(actual) == expected


@router.post("/generate")
async def generate_plan(request: GeneratePlanRequest, user: dict[str, Any] = Depends(current_user)):
    schedule = _base_schedule(request.exam_date, request.subjects)
    ai_schedule = await _gemini_schedule(request.exam_date, request.subjects, schedule)
    return {"exam_date": request.exam_date.isoformat(), "subjects": [item.model_dump() for item in request.subjects], "schedule": ai_schedule or schedule, "ai_generated": ai_schedule is not None}


@router.get("")
async def list_plans(user: dict[str, Any] = Depends(current_user)):
    return await rest(
        user,
        "study_plans",
        params={"select": "id,exam_date,subjects,schedule,ai_generated,created_at", "user_id": f"eq.{user['id']}", "order": "created_at.desc"},
    )


@router.post("")
async def save_plan(request: SavePlanRequest, user: dict[str, Any] = Depends(current_user)):
    expected = sorted((row["subject_name"], row["chapter_topic"]) for row in _base_schedule(request.exam_date, request.subjects))
    if not _valid_ai_schedule(request.schedule, _base_schedule(request.exam_date, request.subjects), request.exam_date):
        raise HTTPException(422, "Schedule does not match the submitted subjects, chapters, or exam dates")
    if expected != sorted((row.get("subject_name", ""), row.get("chapter_topic", "")) for row in request.schedule):
        raise HTTPException(422, "Schedule does not include each chapter exactly once")
    rows = await rest(
        user,
        "study_plans",
        method="POST",
        payload={"id": str(uuid.uuid4()), "user_id": user["id"], "exam_date": request.exam_date.isoformat(), "subjects": [item.model_dump() for item in request.subjects], "schedule": request.schedule, "ai_generated": request.ai_generated},
        prefer="return=representation",
    )
    return rows[0] if rows else {"saved": True}


@router.delete("/{plan_id}")
async def delete_plan(plan_id: uuid.UUID, user: dict[str, Any] = Depends(current_user)):
    await rest(user, "study_plans", method="DELETE", params={"id": f"eq.{plan_id}", "user_id": f"eq.{user['id']}"}, prefer="return=minimal")
    return {"deleted": True}
