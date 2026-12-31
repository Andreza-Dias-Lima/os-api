from copy import deepcopy

from pydantic import BaseModel


class ProblemDetailsResponse(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    instance: str
    errors: list[dict[str, object]] | None = None


_PROBLEM_SCHEMA = ProblemDetailsResponse.model_json_schema()


def problem_response_documentation(description: str) -> dict[str, object]:
    return {
        "description": description,
        "content": {
            "application/problem+json": {
                "schema": deepcopy(_PROBLEM_SCHEMA)
            }
        }
    }
