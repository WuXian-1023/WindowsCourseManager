"""纯 Python AI 配置及课程离线查询入口。"""
from .course_ai.core import (
    AssistantError, CourseManagerAgent, FUNCTIONS, SCHEMAS, execute_tool,
    request_model, validate_arguments,
)

from .course_ai.core import DEFAULT_URL, MODELS, ModelSettings, normalize_base, completion_url

DEFAULT_MODEL = MODELS[0]

__all__ = [
    "AssistantError", "CourseManagerAgent", "FUNCTIONS", "SCHEMAS",
    "execute_tool", "request_model", "validate_arguments",
    "DEFAULT_URL", "DEFAULT_MODEL", "MODELS", "ModelSettings", "normalize_base", "completion_url",
]
