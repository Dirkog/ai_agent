"""Parameter validation for tools"""
from typing import Any, Dict, List, Type
from dataclasses import dataclass
from pathlib import Path
import re

from exceptions import ParameterValidationError


@dataclass
class FieldValidator:
    """Single field validation rule"""
    name: str
    required: bool = False
    type: Type = None
    min_value: Any = None
    max_value: Any = None
    pattern: str = None
    choices: List[Any] = None
    custom: callable = None


class ToolValidator:
    """Validates tool parameters against schema"""
    
    @staticmethod
    def validate(tool_name: str, params: Dict, schema: Dict) -> None:
        """Validate parameters against schema
        
        Schema format:
        {
            "param_name": {
                "required": True,
                "type": str,  # int, str, list, dict, bool, Path
                "min": 1,
                "max": 100,
                "pattern": r"^[\w]+$",
                "choices": ["a", "b"],
                "custom": lambda x: x > 0
            }
        }
        """
        if not schema:
            return
        
        # Check required fields
        for name, spec in schema.items():
            if spec.get("required", False) and name not in params:
                raise ParameterValidationError(tool_name, name, "required but missing")
        
        # Validate each provided param
        for name, value in params.items():
            if name not in schema:
                continue  # Unknown params allowed for flexibility
            
            spec = schema[name]
            
            # Type check
            expected_type = spec.get("type")
            if expected_type and not isinstance(value, expected_type):
                raise ParameterValidationError(
                    tool_name, name, 
                    f"expected {expected_type.__name__}, got {type(value).__name__}"
                )
            
            # Min/Max for numbers
            if isinstance(value, (int, float)):
                if "min" in spec and value < spec["min"]:
                    raise ParameterValidationError(tool_name, name, f"value {value} < min {spec['min']}")
                if "max" in spec and value > spec["max"]:
                    raise ParameterValidationError(tool_name, name, f"value {value} > max {spec['max']}")
            
            # Pattern for strings
            pattern = spec.get("pattern")
            if pattern and isinstance(value, str) and not re.match(pattern, value):
                raise ParameterValidationError(tool_name, name, f"value doesn't match pattern {pattern}")
            
            # Choices
            choices = spec.get("choices")
            if choices and value not in choices:
                raise ParameterValidationError(tool_name, name, f"value must be one of {choices}")
            
            # Custom validator
            custom = spec.get("custom")
            if custom and not custom(value):
                raise ParameterValidationError(tool_name, name, "failed custom validation")


# Common schemas for tools
TOOL_SCHEMAS = {
    "read_file": {
        "path": {"required": True, "type": str},
        "start_line": {"required": False, "type": int, "min": 1},
        "end_line": {"required": False, "type": int, "min": 1},
    },
    "write_file": {
        "path": {"required": True, "type": str},
        "content": {"required": True, "type": str},
    },
    "execute_command": {
        "command": {"required": True, "type": str},
        "timeout": {"required": False, "type": int, "min": 1, "max": 3600},
        "cwd": {"required": False, "type": str},
    },
    "search_files": {
        "path": {"required": False, "type": str},
        "regex": {"required": True, "type": str},
        "file_pattern": {"required": False, "type": str},
    },
    "git_checkpoint": {
        "message": {"required": True, "type": str, "min": 1},
    },
    "git_rollback": {
        "commit_hash": {"required": True, "type": str},
    },
}


def validate_tool_params(tool_name: str, params: Dict) -> None:
    """Validate tool parameters using predefined schema"""
    schema = TOOL_SCHEMAS.get(tool_name, {})
    ToolValidator.validate(tool_name, params, schema)