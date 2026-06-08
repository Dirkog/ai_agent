"""Ollama Manager — queue limiter, per-model token limits, Modelfile support
"""
import asyncio
import threading
import time
from typing import Dict, Optional, Any
from queue import Queue, Empty
from dataclasses import dataclass
from config import CONFIG


@dataclass
class OllamaRequest:
    """Request to Ollama with metadata"""
    messages: list
    tools: Optional[list] = None
    stream: bool = False
    temperature: float = 0.7
    max_tokens: int = 4096
    future: Optional[asyncio.Future] = None


class OllamaQueueLimiter:
    """
    Queue limiter for Ollama — max 1 concurrent request to prevent OOM.
    Per-model token limits enforced.
    """
    
    def __init__(self, max_concurrent: int = 1):
        self.max_concurrent = max_concurrent
        self.active_requests = 0
        self.queue: Queue = Queue()
        self._lock = threading.Lock()
        self._processing = False
        
        # Per-model token limits (from .env or defaults)
        self.model_max_tokens: Dict[str, int] = {
            "nemotron-3-nano-30b-a3b": 1048576,  # 1M context
            "qwen2.5-coder:32b": 32768,
            "llama3.3:70b": 131072,
        }
        
        # Model aliases (Modelfile names)
        self.model_aliases: Dict[str, str] = {
            "nemotron-3-nano-30b-a3b": "ai-agent-nemotron",
        }
    
    def set_token_limit(self, model: str, max_tokens: int):
        """Set max tokens for a model"""
        self.model_max_tokens[model] = max_tokens
    
    def get_token_limit(self, model: str) -> int:
        """Get max tokens for a model"""
        return self.model_max_tokens.get(model, 4096)
    
    def resolve_model(self, model: str) -> str:
        """Resolve model alias to actual model name"""
        return self.model_aliases.get(model, model)
    
    def register_alias(self, alias: str, model: str):
        """Register a model alias"""
        self.model_aliases[alias] = model
    
    async def acquire(self) -> None:
        """Acquire a slot (wait if max concurrent reached)"""
        while True:
            with self._lock:
                if self.active_requests < self.max_concurrent:
                    self.active_requests += 1
                    return
            await asyncio.sleep(0.1)
    
    def release(self) -> None:
        """Release a slot"""
        with self._lock:
            self.active_requests -= 1
    
    def validate_tokens(self, model: str, max_tokens: int) -> int:
        """Validate and clamp token limit to model max"""
        model_limit = self.get_token_limit(model)
        return min(max_tokens, model_limit)
    
    def get_status(self) -> Dict[str, Any]:
        """Get queue status"""
        return {
            "active_requests": self.active_requests,
            "max_concurrent": self.max_concurrent,
            "queue_size": self.queue.qsize(),
            "model_limits": self.model_max_tokens,
        }


# Global instance
ollama_limiter = OllamaQueueLimiter(max_concurrent=1)


def setup_ollama_modelfile():
    """Setup Modelfile for Ollama models"""
    import subprocess
    import os
    
    modelfile_path = os.path.join(os.path.dirname(__file__), "Ollama.Modelfile")
    
    if os.path.exists(modelfile_path):
        try:
            # Create model from Modelfile
            result = subprocess.run(
                ["ollama", "create", "ai-agent-nemotron", "-f", modelfile_path],
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                print("[OllamaManager] Model 'ai-agent-nemotron' created from Modelfile")
                ollama_limiter.register_alias("nemotron-3-nano-30b-a3b", "ai-agent-nemotron")
            else:
                print(f"[OllamaManager] Modelfile warning: {result.stderr}")
        except Exception as e:
            print(f"[OllamaManager] Modelfile setup failed: {e}")


# Auto-setup on import
if __name__ != "__main__":
    setup_ollama_modelfile()