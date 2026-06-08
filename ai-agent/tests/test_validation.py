"""Tests for tool parameter validation"""
import pytest
from tools.validator import ToolValidator, validate_tool_params, TOOL_SCHEMAS
from exceptions import ParameterValidationError


class TestToolValidator:
    def test_valid_read_file_params(self):
        """Test valid read_file parameters"""
        params = {"path": "test.py", "start_line": 1, "end_line": 10}
        ToolValidator.validate("read_file", params, TOOL_SCHEMAS["read_file"])  # Should not raise
    
    def test_missing_required_param(self):
        """Test missing required parameter raises error"""
        params = {"start_line": 1}  # Missing 'path'
        with pytest.raises(ParameterValidationError) as exc:
            ToolValidator.validate("read_file", params, TOOL_SCHEMAS["read_file"])
        assert "path" in str(exc.value)
    
    def test_invalid_type(self):
        """Test type validation"""
        params = {"path": 123}  # Should be str
        with pytest.raises(ParameterValidationError) as exc:
            ToolValidator.validate("read_file", params, TOOL_SCHEMAS["read_file"])
        assert "expected str" in str(exc.value)
    
    def test_min_value_validation(self):
        """Test minimum value validation"""
        params = {"path": "test.py", "start_line": 0}  # min is 1
        with pytest.raises(ParameterValidationError) as exc:
            ToolValidator.validate("read_file", params, TOOL_SCHEMAS["read_file"])
        assert "0 < min 1" in str(exc.value)
    
    def test_max_value_validation(self):
        """Test maximum value validation"""
        params = {"command": "ls", "timeout": 5000}  # max is 3600
        with pytest.raises(ParameterValidationError) as exc:
            ToolValidator.validate("execute_command", params, TOOL_SCHEMAS["execute_command"])
        assert "5000 > max 3600" in str(exc.value)
    
    def test_pattern_validation(self):
        """Test regex pattern validation"""
        schema = {"name": {"required": True, "type": str, "pattern": r"^[a-z]+$"}}
        params = {"name": "Test123"}  # Should only contain lowercase letters
        with pytest.raises(ParameterValidationError) as exc:
            ToolValidator.validate("test_tool", params, schema)
        assert "pattern" in str(exc.value)
    
    def test_choices_validation(self):
        """Test choices validation"""
        schema = {"mode": {"required": True, "type": str, "choices": ["auto", "manual"]}}
        params = {"mode": "fast"}  # Not in choices
        with pytest.raises(ParameterValidationError) as exc:
            ToolValidator.validate("test_tool", params, schema)
        assert "must be one of" in str(exc.value)
    
    def test_validate_tool_params_convenience(self):
        """Test convenience function"""
        params = {"path": "test.py", "content": "print('hello')"}
        validate_tool_params("write_file", params)  # Should not raise


class TestExceptionHierarchy:
    def test_parameter_validation_error_attributes(self):
        """Test ParameterValidationError has correct attributes"""
        error = ParameterValidationError("tool", "param", "reason")
        assert error.tool == "tool"
        assert error.param == "param"
        assert error.reason == "reason"
        assert "Invalid parameter 'param' for tool" in str(error)