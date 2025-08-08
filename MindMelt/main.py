from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional, List
import json
import re
import logging
from config import settings
from gemini_client import get_gemini_service, GeminiService
# New imports for database functionality
from sqlalchemy.orm import Session
import crud
import models
import schemas
from database import engine, get_db

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create database tables
# This will create the `request_history.db` file and the `request_history` table
# if they don't exist.
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.API_TITLE,
    description=settings.API_DESCRIPTION,
    version=settings.API_VERSION
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    """Root endpoint to check if the service is running."""
    return {"message": "GPT Topic Explanation Service is running"}

@app.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}

def construct_detailed_prompt(topic: str, complexity_level: str, include_examples: bool) -> str:
    """Construct a detailed prompt for the GPT model"""

    complexity_instructions = {
        "beginner": "Explain in simple terms that a beginner can understand. Use basic vocabulary and avoid jargon.",
        "intermediate": "Provide a balanced explanation with some technical details. Assume basic familiarity with the subject.",
        "advanced": "Give a comprehensive, technical explanation with advanced concepts and terminology."
    }

    examples_instruction = "Include practical examples and use cases." if include_examples else "Focus on theoretical concepts without specific examples."

    prompt = f"""
You are an expert educator and technical writer. Your task is to provide a comprehensive explanation of the given topic and create three corresponding multiple-choice test cases.
Don't make examples with code.
Topic: {topic}
Complexity Level: {complexity_level}
Instructions: {complexity_instructions.get(complexity_level, complexity_instructions["intermediate"])}
Examples: {examples_instruction}

Please provide your response in the following JSON format:
{{
    "explanation": "Your detailed explanation of the topic here. Make it comprehensive and well-structured.",
    "test_cases": [
        {{
            "question": "First test question about the topic",
            "options": ["Option A", "Option B", "Option C"],
            "correct_answer": "A",
            "explanation": "Why option A is correct"
        }},
        {{
            "question": "Second test question about the topic",
            "options": ["Option A", "Option B", "Option C"],
            "correct_answer": "B",
            "explanation": "Why option B is correct"
        }},
        {{
            "question": "Third test question about the topic",
            "options": ["Option A", "Option B", "Option C"],
            "correct_answer": "C",
            "explanation": "Why option C is correct"
        }}
    ]
}}

Requirements:
1. The explanation should be accurate, well-structured, and appropriate for the specified complexity level
2. Create exactly 3 multiple-choice test cases that directly relate to the explanation
3. Each test case should have exactly 3 options (A, B, C)
4. Ensure the JSON is properly formatted and valid
5. The explanation should be at least 100 words but not exceed 1000 words
6. Each test case should test different aspects of the topic
7. Make sure only one answer per question is correct
8. Provide clear explanations for why each correct answer is right

Topic to explain: {topic}
"""

    return prompt


def validate_gpt_response(response_text: str) -> dict:
    """Validate and parse the GPT response"""
    try:
        # Try to extract JSON from the response
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if not json_match:
            raise ValueError("No JSON found in response")

        json_str = json_match.group()
        parsed_response = json.loads(json_str)

        # Validate required fields
        required_fields = ["explanation", "test_cases"]
        for field in required_fields:
            if field not in parsed_response:
                raise ValueError(f"Missing required field: {field}")

        # Validate test_cases structure
        test_cases = parsed_response["test_cases"]
        if not isinstance(test_cases, list) or len(test_cases) != 3:
            raise ValueError("Must have exactly 3 test cases")

        for i, test_case in enumerate(test_cases):
            required_test_fields = ["question", "options", "correct_answer", "explanation"]
            for field in required_test_fields:
                if field not in test_case:
                    raise ValueError(f"Missing required test case field '{field}' in test case {i + 1}")

            # Validate options
            if not isinstance(test_case["options"], list) or len(test_case["options"]) != 3:
                raise ValueError(f"Test case {i + 1} must have exactly 3 options")

            # Validate correct answer
            if test_case["correct_answer"] not in ["A", "B", "C"]:
                raise ValueError(f"Test case {i + 1} correct_answer must be A, B, or C")

        # Validate content length
        explanation = parsed_response["explanation"]
        if len(explanation.split()) < 20:
            raise ValueError("Explanation is too short")

        if len(explanation.split()) > 1000:
            raise ValueError("Explanation is too long")

        return parsed_response

    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in response: {str(e)}")
    except Exception as e:
        raise ValueError(f"Response validation failed: {str(e)}")


@app.post("/explain-topic", response_model=schemas.ExplanationResponse)
async def explain_topic(
        request: schemas.TopicRequest,
        db: Session = Depends(get_db),
        gemini_service: GeminiService = Depends(get_gemini_service)
):
    """
    Generate an explanation and test case for a given topic using GPT
    """
    if not settings.validate_gemini_config():
        raise HTTPException(status_code=500, detail="Gemini API key not configured")

    prompt = construct_detailed_prompt(
        request.topic,
        request.complexity_level,
        request.include_examples
    )
    try:
        # Call Gemini API through service
        result = await gemini_service.generate_completion(
            prompt
        )

        # Check for API errors
        if result.get("error"):
            raise Exception(f"Gemini API error: {result['error']}")

        # Validate and parse the response
        validated_response = validate_gpt_response(result["text"])

        # Create the response object
        response_obj = schemas.ExplanationResponse(
            topic=request.topic,
            explanation=validated_response["explanation"],
            test_cases=[schemas.TestCase(**test_case) for test_case in validated_response["test_cases"]],
            complexity_level=request.complexity_level,
            metadata={
                "prompt_length": len(prompt),
                "response_length": len(result["text"]),
                "model_used": result["model"],
                "processing_successful": True,
                "tokens_used": result["usage"]["total_tokens"],
                "prompt_tokens": result["usage"]["prompt_tokens"],
                "completion_tokens": result["usage"]["completion_tokens"]
            }
        )

        # Log successful request to DB
        history_data = schemas.RequestHistoryCreate(
            topic=request.topic,
            complexity_level=request.complexity_level,
            include_examples=request.include_examples,
            explanation=validated_response["explanation"],
            test_cases=[schemas.TestCase(**tc) for tc in validated_response["test_cases"]],
            model_used=result["model"],
            total_tokens=result["usage"]["total_tokens"],
            prompt_tokens=result["usage"]["prompt_tokens"],
            completion_tokens=result["usage"]["completion_tokens"],
            was_successful=True,
        )
        crud.create_request_history(db, history_data=history_data)

        logger.info(f"Successfully processed topic: {request.topic}")
        return response_obj

    except Exception as e:
        error_message = f"Error processing topic '{request.topic}': {str(e)}"
        logger.error(error_message)

        # Log failure to DB
        history_data = schemas.RequestHistoryCreate(
            topic=request.topic,
            complexity_level=request.complexity_level,
            include_examples=request.include_examples,
            was_successful=False,
            error_message=str(e)
        )
        crud.create_request_history(db, history_data=history_data)

        if isinstance(e, ValueError):
            raise HTTPException(status_code=422, detail=f"Response validation error: {str(e)}")
        else:
            raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.get("/history", response_model=List[schemas.RequestHistory])
def read_history(skip: int = 0, limit: int = 10, db: Session = Depends(get_db)):
    """Retrieve the history of topic explanation requests."""
    history = crud.get_history(db, skip=skip, limit=limit)
    return history

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
