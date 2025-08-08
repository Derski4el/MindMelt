from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON
from sqlalchemy.sql import func
from database import Base

class RequestHistory(Base):
    __tablename__ = "request_history"

    id = Column(Integer, primary_key=True, index=True)
    topic = Column(String, index=True)
    complexity_level = Column(String)
    include_examples = Column(Boolean)
    request_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    response_timestamp = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())
    explanation = Column(String, nullable=True)
    test_cases = Column(JSON, nullable=True)
    model_used = Column(String, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    was_successful = Column(Boolean)
    error_message = Column(String, nullable=True)