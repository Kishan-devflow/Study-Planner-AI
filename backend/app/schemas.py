from pydantic import BaseModel, Field

class StartAssessment(BaseModel):
    subject_id: str = "data-structures"
    difficulty: str = "mixed"
    limit: int = Field(default=20, ge=1, le=40)

class AnswerIn(BaseModel):
    question_id: str
    selected_answer: str = Field(pattern="^[A-D]$")

class SubmitAssessment(BaseModel):
    assessment_id: str
    answers: list[AnswerIn] = Field(min_length=1, max_length=40)

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    education_level: str = "Undergraduate"
    course: str = "Computer Science"
    daily_study_minutes: int = Field(default=45, ge=10, le=480)
    learning_goals: list[str] = []

class CompleteTask(BaseModel):
    duration_minutes: int = Field(default=20, ge=1, le=480)

class GeneratedTask(BaseModel):
    day: int = Field(ge=1, le=14)
    topic: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(min_length=1, max_length=1000)
    estimated_minutes: int = Field(ge=1, le=480)
    objective: str = Field(min_length=1, max_length=300)

class GeneratedPlan(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    tasks: list[GeneratedTask] = Field(min_length=1, max_length=14)
