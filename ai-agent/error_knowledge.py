"""Error Knowledge Base — learns from errors and applies solutions automatically"""
import json
import time
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from collections import defaultdict
import hashlib


@dataclass
class ErrorSolution:
    """A solved error with its resolution"""
    error_type: str          # e.g., "RateLimitError", "ProviderTimeout"
    error_pattern: str       # Regex pattern to match error message
    provider: str            # Which provider had this error
    root_cause: str          # Why it happened
    solution: str             # How to fix it
    solution_type: str       # "retry", "switch_provider", "reduce_context", "wait"
    retry_after: int         # Seconds to wait (for retry type)
    fallback_provider: str    # Provider to switch to (for switch type)
    times_occurred: int = 0
    times_solved: int = 0
    last_seen: float = 0
    last_solved: float = 0
    success_rate: float = 1.0


class ErrorKnowledgeBase:
    """
    Learns from errors and applies known solutions automatically.
    
    Flow:
    1. Error occurs → check KB for known solution
    2. If found → apply solution automatically
    3. If not found → use OpenRouter to analyze and find solution
    4. Save solution to KB for future use
    """
    
    def __init__(self, kb_path: str = ".ai-agent/error_knowledge.json"):
        self.kb_path = Path(kb_path)
        self.kb_path.parent.mkdir(parents=True, exist_ok=True)
        self.solutions: Dict[str, ErrorSolution] = {}
        self._error_stats: Dict[str, int] = defaultdict(int)
        self._load()
    
    def _load(self):
        """Load knowledge base from disk"""
        if self.kb_path.exists():
            try:
                with open(self.kb_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for key, sol_data in data.items():
                        self.solutions[key] = ErrorSolution(**sol_data)
                print(f"[ErrorKB] Loaded {len(self.solutions)} solutions")
            except Exception as e:
                print(f"[ErrorKB] Failed to load: {e}")
    
    def _save(self):
        """Save knowledge base to disk"""
        try:
            data = {k: asdict(v) for k, v in self.solutions.items()}
            with open(self.kb_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[ErrorKB] Failed to save: {e}")
    
    def _generate_key(self, error_type: str, provider: str) -> str:
        """Generate unique key for error solution"""
        return f"{provider}:{error_type}"
    
    def find_solution(self, error: Exception, provider: str) -> Optional[ErrorSolution]:
        """Find known solution for error"""
        error_type = type(error).__name__
        error_msg = str(error)
        
        # Try exact match first
        key = self._generate_key(error_type, provider)
        if key in self.solutions:
            sol = self.solutions[key]
            sol.times_occurred += 1
            sol.last_seen = time.time()
            self._error_stats[error_type] += 1
            return sol
        
        # Try pattern matching
        for key, sol in self.solutions.items():
            if sol.provider == provider and sol.error_pattern:
                import re
                if re.search(sol.error_pattern, error_msg, re.IGNORECASE):
                    sol.times_occurred += 1
                    sol.last_seen = time.time()
                    self._error_stats[error_type] += 1
                    return sol
        
        return None
    
    def add_solution(self, error: Exception, provider: str, solution: ErrorSolution):
        """Add new solution to knowledge base"""
        key = self._generate_key(type(error).__name__, provider)
        solution.times_solved += 1
        solution.last_solved = time.time()
        solution.success_rate = solution.times_solved / max(1, solution.times_occurred)
        
        self.solutions[key] = solution
        self._save()
        print(f"[ErrorKB] Added solution: {key}")
    
    def mark_solved(self, error_type: str, provider: str, success: bool):
        """Mark if solution worked"""
        key = self._generate_key(error_type, provider)
        if key in self.solutions:
            sol = self.solutions[key]
            if success:
                sol.times_solved += 1
                sol.last_solved = time.time()
            sol.success_rate = sol.times_solved / max(1, sol.times_occurred)
            self._save()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get error statistics"""
        return {
            "total_solutions": len(self.solutions),
            "error_stats": dict(self._error_stats),
            "top_errors": sorted(
                self._error_stats.items(), 
                key=lambda x: x[1], 
                reverse=True
            )[:10]
        }


class ErrorResolver:
    """
    Resolves unknown errors using OpenRouter and saves to KB.
    """
    
    def __init__(self, openrouter_provider, knowledge_base: ErrorKnowledgeBase):
        self.kb = knowledge_base
        self.openrouter = openrouter_provider
    
    async def resolve_error(self, error: Exception, provider: str, context: Dict) -> ErrorSolution:
        """Use OpenRouter to analyze error and find solution"""
        
        # Check KB first
        known = self.kb.find_solution(error, provider)
        if known:
            return known
        
        # Need to resolve with OpenRouter
        prompt = f"""Analyze this error and provide a solution.

Error Type: {type(error).__name__}
Error Message: {str(error)}
Provider: {provider}
Context: {json.dumps(context, indent=2)}

Respond with ONLY JSON (no markdown):
{{
    "error_type": "{type(error).__name__}",
    "error_pattern": "regex pattern to match this error",
    "root_cause": "why this error happens",
    "solution": "how to fix it",
    "solution_type": "retry|switch_provider|reduce_context|wait|skip",
    "retry_after": 60,
    "fallback_provider": "ollama|nvidia_nim"
}}

Examples of solution_type:
- retry: Try again after waiting
- switch_provider: Use different provider
- reduce_context: Make context smaller
- wait: Rate limit, wait specified seconds
- skip: Task not possible, skip
"""
        
        try:
            response = await self.openrouter.chat([
                {"role": "user", "content": prompt}
            ])
            
            # Parse response and create solution
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                solution = ErrorSolution(
                    error_type=data.get("error_type", type(error).__name__),
                    error_pattern=data.get("error_pattern", ""),
                    provider=provider,
                    root_cause=data.get("root_cause", ""),
                    solution=data.get("solution", ""),
                    solution_type=data.get("solution_type", "retry"),
                    retry_after=data.get("retry_after", 60),
                    fallback_provider=data.get("fallback_provider", "")
                )
                
                # Save to KB
                self.kb.add_solution(error, provider, solution)
                return solution
                
        except Exception as e:
            print(f"[ErrorResolver] Failed to resolve: {e}")
        
        # Fallback: basic retry solution
        return ErrorSolution(
            error_type=type(error).__name__,
            error_pattern=".*",
            provider=provider,
            root_cause="Unknown",
            solution="Retry after waiting",
            solution_type="retry",
            retry_after=60
        )
    
    def apply_solution(self, solution: ErrorSolution) -> Dict[str, Any]:
        """Apply solution and return action to take"""
        return {
            "action": solution.solution_type,
            "retry_after": solution.retry_after,
            "fallback_provider": solution.fallback_provider,
            "solution": solution.solution
        }