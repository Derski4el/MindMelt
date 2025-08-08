from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import datetime

class TopicRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=500, description="The topic to explain")
    complexity_level: Optional[str] = Field("intermediate",
                                            description="Complexity level: beginner, intermediate, or advanced")
    include_examples: Optional[bool] = Field(True, description="Whether to include practical examples")


class TestCase(BaseModel):
    question: str = Field(..., description="Test question")
    options: List[str] = Field(..., description="Multiple choice options (A, B, C)")
    correct_answer: str = Field(..., description="Correct answer (A, B, or C)")
    explanation: str = Field(..., description="Explanation of why this answer is correct")


class ExplanationResponse(BaseModel):
    topic: str = Field(..., description="The original topic")
    explanation: str = Field(..., description="Detailed explanation from GPT")
    test_cases: List[TestCase] = Field(..., description="Three test cases to validate the explanation")
    complexity_level: str = Field(..., description="Complexity level used")
    metadata: dict = Field(..., description="Additional metadata about the response")


class RequestHistoryCreate(BaseModel):
    topic: str
    complexity_level: str
    include_examples: bool
    was_successful: bool
    explanation: Optional[str] = None
    test_cases: Optional[List[TestCase]] = None
    model_used: Optional[str] = None
    total_tokens: Optional[int] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    error_message: Optional[str] = None

class RequestHistory(RequestHistoryCreate):
    id: int
    request_timestamp: datetime.datetime
    response_timestamp: Optional[datetime.datetime] = None

    class Config:
        orm_mode = True