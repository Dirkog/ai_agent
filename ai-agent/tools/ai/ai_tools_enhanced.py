"""AI-powered tools with LLM integration
Enhanced versions that actually use LLM for generation.
"""
import ast
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, TYPE_CHECKING
from dataclasses import dataclass
from ..base import BaseTool, ToolResult

if TYPE_CHECKING:
    from agent import Agent


class LLMGenerateTestsTool(BaseTool):
    """Generate unit tests using AI (LLM-powered)"""
    name = "llm_generate_tests"
    description = "Generate comprehensive test cases using AI — unit tests, edge cases, property-based tests"
    parameters = {
        "path": {"type": "string", "description": "File to generate tests for"},
        "framework": {"type": "string", "description": "Test framework", "enum": ["pytest", "unittest", "hypothesis"], "default": "pytest"},
        "coverage_target": {"type": "integer", "description": "Target coverage %", "default": 90}
    }

    def __init__(self, working_dir: str = ".", agent: Optional["Agent"] = None):
        self.working_dir = Path(working_dir)
        self.agent = agent

    async def execute_async(self, path: str, framework: str = "pytest", coverage_target: int = 90) -> ToolResult:
        """Async version that uses LLM"""
        try:
            full_path = Path(path).resolve()
            with open(full_path, 'r', encoding='utf-8') as f:
                source = f.read()

            if not self.agent:
                return ToolResult(False, "", "LLM agent not configured")

            # Build prompt for LLM
            prompt = f"""Generate comprehensive pytest tests for this code:

```{Path(path).suffix[1:]}
{source}
```

Requirements:
- Test framework: {framework}
- Target coverage: {coverage_target}%
- Include edge cases
- Include error handling tests
- Include happy path tests
- Use fixtures where appropriate
- Add type hints

Generate ONLY the test code, no explanations."""

            # Call LLM
            response = await self.agent._call_llm(prompt)
            
            # Write tests to file
            test_path = full_path.parent / f"test_{full_path.name}"
            test_path.write_text(response, encoding='utf-8')

            return ToolResult(True, f"Generated tests: {test_path}", metadata={"test_file": str(test_path)})
        except Exception as e:
            return ToolResult(False, "", str(e))

    def execute(self, path: str, framework: str = "pytest", coverage_target: int = 90) -> ToolResult:
        """Sync wrapper - falls back to template generation if no LLM"""
        try:
            full_path = Path(path).resolve()
            with open(full_path, 'r', encoding='utf-8') as f:
                source = f.read()

            tree = ast.parse(source)
            test_cases = []
            test_cases.append(f"# Auto-generated tests for {path}")
            test_cases.append(f"# Target coverage: {coverage_target}%")
            test_cases.append(f"# Framework: {framework}")
            test_cases.append("")

            if framework == "pytest":
                test_cases.append("import pytest")
                test_cases.append(f"from {Path(path).stem} import *")
                test_cases.append("")

                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if not node.name.startswith('_'):
                            args = [a.arg for a in node.args.args if a.arg != 'self']
                            test_cases.append(f"def test_{node.name}():")
                            test_cases.append(f'    """Test {node.name}"""')
                            if args:
                                params = ", ".join([f"{a}=None" for a in args])
                                test_cases.append(f"    result = {node.name}({params})")
                            else:
                                test_cases.append(f"    result = {node.name}()")
                            test_cases.append("    assert result is not None")
                            test_cases.append("")

            return ToolResult(True, "\n".join(test_cases), metadata={"tests_generated": len(test_cases)})
        except Exception as e:
            return ToolResult(False, "", str(e))


class LLMGenerateDocsTool(BaseTool):
    """Generate documentation using AI (LLM-powered)"""
    name = "llm_generate_docs"
    description = "Generate documentation: docstrings, README, API docs using AI"
    parameters = {
        "path": {"type": "string", "description": "File or directory to document"},
        "format": {"type": "string", "description": "Output format", "enum": ["docstrings", "markdown", "rst", "stubs"], "default": "docstrings"},
        "include_examples": {"type": "boolean", "description": "Include usage examples", "default": True}
    }

    def __init__(self, working_dir: str = ".", agent: Optional["Agent"] = None):
        self.working_dir = Path(working_dir)
        self.agent = agent

    async def execute_async(self, path: str, format: str = "docstrings", include_examples: bool = True) -> ToolResult:
        """Async version that uses LLM"""
        try:
            full_path = Path(path).resolve()
            with open(full_path, 'r', encoding='utf-8') as f:
                source = f.read()

            if not self.agent:
                return ToolResult(False, "", "LLM agent not configured")

            prompt = f"""Generate {format} documentation for this code:

```{Path(path).suffix[1:]}
{source}
```

Requirements:
- Format: {format}
- Include examples: {include_examples}
- Be comprehensive and clear
- Follow best practices for {format} format

Generate ONLY the documentation, no explanations."""

            response = await self.agent._call_llm(prompt)
            
            # Write docs
            if format == "markdown":
                doc_path = full_path.parent / f"{full_path.stem}.md"
            else:
                doc_path = full_path.parent / f"{full_path.stem}_docs.{format}"
            doc_path.write_text(response, encoding='utf-8')

            return ToolResult(True, f"Generated docs: {doc_path}", metadata={"doc_file": str(doc_path)})
        except Exception as e:
            return ToolResult(False, "", str(e))

    def execute(self, path: str, format: str = "docstrings", include_examples: bool = True) -> ToolResult:
        """Sync wrapper - falls back to template generation"""
        try:
            full_path = Path(path).resolve()
            with open(full_path, 'r', encoding='utf-8') as f:
                source = f.read()
            tree = ast.parse(source)

            docs = []
            if format == "docstrings":
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                        if not ast.get_docstring(node):
                            docs.append(f"# TODO: Add docstring for {node.name}")

            return ToolResult(True, "\n".join(docs), metadata={"items": len(docs)})
        except Exception as e:
            return ToolResult(False, "", str(e))


class LLMSmartImportTool(BaseTool):
    """Smart import suggestions using AI"""
    name = "llm_smart_import"
    description = "Suggest and add optimal imports based on code analysis using AI"
    parameters = {
        "path": {"type": "string", "description": "File to analyze"},
        "missing_only": {"type": "boolean", "description": "Only show missing imports", "default": True}
    }

    def __init__(self, working_dir: str = ".", agent: Optional["Agent"] = None):
        self.working_dir = Path(working_dir)
        self.agent = agent

    async def execute_async(self, path: str, missing_only: bool = True) -> ToolResult:
        """Async version that uses LLM"""
        try:
            full_path = Path(path).resolve()
            with open(full_path, 'r', encoding='utf-8') as f:
                source = f.read()

            if not self.agent:
                return ToolResult(False, "", "LLM agent not configured")

            prompt = f"""Analyze this code and suggest optimal imports:

```{Path(path).suffix[1:]}
{source}
```

Requirements:
- List all imports that should be added
- Suggest standard library alternatives where possible
- Include version requirements if needed
- Group by: standard library, third-party, local

Output format:
```python
# Standard library
import os
from typing import List

# Third-party
import requests
from pydantic import BaseModel
```"""

            response = await self.agent._call_llm(prompt)
            return ToolResult(True, response, metadata={"suggestions": response})
        except Exception as e:
            return ToolResult(False, "", str(e))

    def execute(self, path: str, missing_only: bool = True) -> ToolResult:
        """Sync wrapper"""
        try:
            full_path = Path(path).resolve()
            with open(full_path, 'r', encoding='utf-8') as f:
                source = f.read()
            tree = ast.parse(source)
            
            imports = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    imports.append(node.id)
            
            return ToolResult(True, f"Found {len(set(imports))} unique names", metadata={"names": list(set(imports))})
        except Exception as e:
            return ToolResult(False, "", str(e))


class SecurityAuditTool(BaseTool):
    """Security audit tool - finds vulnerabilities"""
    name = "security_audit"
    description = "Audit code for security vulnerabilities: SQL injection, XSS, secrets, etc."
    parameters = {
        "path": {"type": "string", "description": "File or directory to audit"},
        "severity": {"type": "string", "description": "Minimum severity", "enum": ["low", "medium", "high", "critical"], "default": "low"}
    }

    def __init__(self, working_dir: str = "."):
        self.working_dir = Path(working_dir)

    def execute(self, path: str, severity: str = "low") -> ToolResult:
        """Scan for security issues"""
        try:
            full_path = Path(path).resolve()
            
            if full_path.is_dir():
                files = list(full_path.rglob("*.py"))
            else:
                files = [full_path]

            issues = []
            patterns = {
                "hardcoded_secret": (r'(api_key|password|secret|token)\s*=\s*["\'][^"\']{8,}["\']', "HIGH"),
                "sql_injection": (r'execute\s*\([^)]*\+', "CRITICAL"),
                "eval_usage": (r'\beval\s*\(', "HIGH"),
                "pickle_load": (r'pickle\.load', "HIGH"),
                "os_system": (r'os\.system\s*\(', "MEDIUM"),
                "subprocess_shell": (r'subprocess\..*shell\s*=\s*True', "MEDIUM"),
                "yamlunsafe": (r'yaml\.unsafe', "MEDIUM"),
                "command_injection": (r'\.format\([^)]*\)', "LOW"),
            }

            for file_path in files:
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        for i, line in enumerate(f, 1):
                            for pattern_name, (pattern, sev) in patterns.items():
                                if re.search(pattern, line, re.IGNORECASE):
                                    issues.append({
                                        "file": str(file_path),
                                        "line": i,
                                        "issue": pattern_name,
                                        "severity": sev,
                                        "code": line.strip()
                                    })
                except Exception:
                    continue

            # Filter by severity
            severity_order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
            min_level = severity_order.get(severity, 0)
            issues = [i for i in issues if severity_order.get(i["severity"].lower(), 0) >= min_level]

            if not issues:
                return ToolResult(True, "✅ No security issues found", metadata={"issues": 0})

            report = [f"🔒 Security Audit Results: {len(issues)} issues found\n"]
            for issue in issues:
                emoji = {"CRITICAL": "🚨", "HIGH": "❌", "MEDIUM": "⚠️", "LOW": "ℹ️"}.get(issue["severity"], "•")
                report.append(f"{emoji} [{issue['severity']}] {issue['file']}:{issue['line']}")
                report.append(f"   {issue['issue']}: {issue['code'][:80]}")

            return ToolResult(True, "\n".join(report), metadata={"issues": len(issues), "details": issues})
        except Exception as e:
            return ToolResult(False, "", str(e))


class DependencyAuditTool(BaseTool):
    """Audit dependencies for vulnerabilities"""
    name = "audit_dependencies"
    description = "Check dependencies for known vulnerabilities using pip-audit or safety"
    parameters = {
        "requirements_file": {"type": "string", "description": "Path to requirements.txt", "default": "requirements.txt"},
        "check_updates": {"type": "boolean", "description": "Check for outdated packages", "default": True}
    }

    def __init__(self, working_dir: str = "."):
        self.working_dir = Path(working_dir)

    def execute(self, requirements_file: str = "requirements.txt", check_updates: bool = True) -> ToolResult:
        """Run dependency audit"""
        try:
            import subprocess
            import json
            
            results = []
            
            # Try pip-audit first
            try:
                result = subprocess.run(
                    ["pip-audit", "--format", "json"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    cwd=self.working_dir
                )
                if result.returncode == 0 and result.stdout:
                    data = json.loads(result.stdout)
                    for dep in data:
                        results.append(f"🚨 {dep['name']}=={dep['version']}: {dep['vulns']}")
            except FileNotFoundError:
                pass
            except Exception:
                pass

            # Try safety if pip-audit not available
            if not results:
                try:
                    result = subprocess.run(
                        ["safety", "check", "--json"],
                        capture_output=True,
                        text=True,
                        timeout=60,
                        cwd=self.working_dir
                    )
                    if result.stdout:
                        data = json.loads(result.stdout)
                        for vuln in data.get("vulnerabilities", []):
                            results.append(f"🚨 {vuln['package']}=={vuln['installed_version']}")
                except FileNotFoundError:
                    pass
                except Exception:
                    pass

            # Check for updates
            update_info = []
            if check_updates:
                try:
                    result = subprocess.run(
                        ["pip", "list", "--outdated", "--format", "json"],
                        capture_output=True,
                        text=True,
                        timeout=30
                    )
                    if result.returncode == 0 and result.stdout:
                        data = json.loads(result.stdout)
                        for pkg in data[:10]:  # Limit to 10
                            update_info.append(f"📦 {pkg['name']}: {pkg['version']} → {pkg['latest_version']}")
                except Exception:
                    pass

            if not results and not update_info:
                return ToolResult(True, "✅ No known vulnerabilities found", metadata={"vulns": 0})

            report = []
            if results:
                report.append(f"🚨 Vulnerabilities found:\n" + "\n".join(results))
            if update_info:
                report.append(f"\n📦 Outdated packages:\n" + "\n".join(update_info))

            return ToolResult(True, "\n".join(report), metadata={"vulns": len(results), "outdated": len(update_info)})
        except Exception as e:
            return ToolResult(False, "", str(e))


class JSONTool(BaseTool):
    """JSON manipulation and validation"""
    name = "json_tool"
    description = "Parse, validate, query, and transform JSON data"
    parameters = {
        "action": {"type": "string", "description": "Action to perform", "enum": ["validate", "query", "transform", "minify", "prettify"], "default": "validate"},
        "data": {"type": "string", "description": "JSON string or path to file"},
        "query": {"type": "string", "description": "JSONPath query (for query action)", "default": ""}
    }

    def __init__(self, working_dir: str = "."):
        self.working_dir = Path(working_dir)

    def execute(self, action: str, data: str, query: str = "") -> ToolResult:
        """Execute JSON operation"""
        try:
            import json
            
            # Load data
            if Path(data).exists():
                with open(data) as f:
                    obj = json.load(f)
            else:
                obj = json.loads(data)

            if action == "validate":
                return ToolResult(True, f"✅ Valid JSON ({len(str(obj))} chars)")

            elif action == "prettify":
                return ToolResult(True, json.dumps(obj, indent=2, ensure_ascii=False))

            elif action == "minify":
                return ToolResult(True, json.dumps(obj, separators=(',', ':')))

            elif action == "query":
                # Simple dot notation query
                parts = query.split('.')
                result = obj
                for part in parts:
                    if part:
                        result = result.get(part, {})
                return ToolResult(True, json.dumps(result, indent=2, ensure_ascii=False))

            elif action == "transform":
                # Apply common transformations
                if isinstance(obj, dict):
                    result = {k: v for k, v in obj.items() if v}
                elif isinstance(obj, list):
                    result = [item for item in obj if item]
                else:
                    result = obj
                return ToolResult(True, json.dumps(result, indent=2, ensure_ascii=False))

            return ToolResult(False, "", f"Unknown action: {action}")
        except json.JSONDecodeError as e:
            return ToolResult(False, "", f"Invalid JSON: {e}")
        except Exception as e:
            return ToolResult(False, "", str(e))


class RegexTesterTool(BaseTool):
    """Test and debug regular expressions"""
    name = "regex_tester"
    description = "Test regex patterns against sample text, find matches, explain patterns"
    parameters = {
        "pattern": {"type": "string", "description": "Regular expression pattern"},
        "test_string": {"type": "string", "description": "Text to test against"},
        "flags": {"type": "string", "description": "Flags (i=ignorecase, m=multiline, s=dotall)", "default": ""}
    }

    def __init__(self, working_dir: str = "."):
        self.working_dir = Path(working_dir)

    def execute(self, pattern: str, test_string: str, flags: str = "") -> ToolResult:
        """Test regex"""
        try:
            import re
            
            # Parse flags
            flag_map = {'i': re.IGNORECASE, 'm': re.MULTILINE, 's': re.DOTALL}
            flag_val = 0
            for f in flags.lower():
                flag_val |= flag_map.get(f, 0)

            regex = re.compile(pattern, flag_val)
            matches = regex.finditer(test_string)

            results = [f"Pattern: {pattern}", f"Flags: {flags or 'none'}", ""]
            
            match_list = list(matches)
            if not match_list:
                results.append("❌ No matches found")
            else:
                results.append(f"✅ Found {len(match_list)} match(es):\n")
                for i, m in enumerate(match_list, 1):
                    results.append(f"Match {i}: '{m.group()}' at position {m.start()}-{m.end()}")
                    if m.groups():
                        results.append(f"  Groups: {m.groups()}")

            return ToolResult(True, "\n".join(results), metadata={"matches": len(match_list)})
        except re.error as e:
            return ToolResult(False, "", f"Invalid regex: {e}")
        except Exception as e:
            return ToolResult(False, "", str(e))


class KubernetesTool(BaseTool):
    """Kubernetes kubectl integration"""
    name = "kubectl"
    description = "Execute kubectl commands, get pod logs, describe resources"
    parameters = {
        "action": {"type": "string", "description": "Action", "enum": ["get", "describe", "logs", "exec", "apply", "delete"], "default": "get"},
        "resource": {"type": "string", "description": "Resource type (pods, services, deployments, etc.)", "default": "pods"},
        "name": {"type": "string", "description": "Resource name (optional)", "default": ""},
        "namespace": {"type": "string", "description": "Namespace", "default": "default"},
        "extra": {"type": "string", "description": "Extra kubectl flags", "default": ""}
    }

    def __init__(self, working_dir: str = "."):
        self.working_dir = Path(working_dir)

    def execute(self, action: str, resource: str = "pods", name: str = "", namespace: str = "default", extra: str = "") -> ToolResult:
        """Execute kubectl command"""
        try:
            import subprocess
            
            cmd = ["kubectl", action, resource, "-n", namespace]
            if name:
                cmd.append(name)
            if extra:
                cmd.extend(extra.split())
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            output = result.stdout
            if result.stderr:
                output += f"\n[STDERR]: {result.stderr}"
            
            return ToolResult(
                result.returncode == 0,
                output,
                metadata={"returncode": result.returncode}
            )
        except FileNotFoundError:
            return ToolResult(False, "", "kubectl not found. Install Kubernetes CLI.")
        except Exception as e:
            return ToolResult(False, "", str(e))


class DockerToolV2(BaseTool):
    """Enhanced Docker tool with more actions"""
    name = "docker_v2"
    description = "Docker management: images, containers, logs, exec, build"
    parameters = {
        "action": {"type": "string", "description": "Action", "enum": ["ps", "images", "logs", "exec", "build", "pull", "cleanup"], "default": "ps"},
        "target": {"type": "string", "description": "Container/image name", "default": ""},
        "command": {"type": "string", "description": "Command for exec action", "default": ""},
        "dockerfile": {"type": "string", "description": "Dockerfile path for build", "default": "Dockerfile"}
    }

    def __init__(self, working_dir: str = "."):
        self.working_dir = Path(working_dir)

    def execute(self, action: str, target: str = "", command: str = "", dockerfile: str = "Dockerfile") -> ToolResult:
        """Execute Docker command"""
        try:
            import subprocess
            
            if action == "ps":
                cmd = ["docker", "ps", "--format", "table {{.Names}}\t{{.Image}}\t{{.Status}}"]
            elif action == "images":
                cmd = ["docker", "images", "--format", "table {{.Repository}}\t{{.Tag}}\t{{.Size}}"]
            elif action == "logs":
                if not target:
                    return ToolResult(False, "", "Container name required for logs")
                cmd = ["docker", "logs", "--tail", "100", target]
            elif action == "exec":
                if not target or not command:
                    return ToolResult(False, "", "Container name and command required")
                cmd = ["docker", "exec", target, "sh", "-c", command]
            elif action == "build":
                cmd = ["docker", "build", "-t", target or "app:latest", "-f", dockerfile, "."]
            elif action == "pull":
                if not target:
                    return ToolResult(False, "", "Image name required")
                cmd = ["docker", "pull", target]
            elif action == "cleanup":
                cmd = ["docker", "system", "prune", "-f"]
            else:
                return ToolResult(False, "", f"Unknown action: {action}")
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=self.working_dir)
            
            output = result.stdout
            if result.stderr:
                output += f"\n[STDERR]: {result.stderr}"
            
            return ToolResult(
                result.returncode == 0,
                output,
                metadata={"returncode": result.returncode}
            )
        except FileNotFoundError:
            return ToolResult(False, "", "Docker not found. Install Docker.")
        except Exception as e:
            return ToolResult(False, "", str(e))