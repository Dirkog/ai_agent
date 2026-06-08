"""Ollama provider implementation (OpenAI-compatible API)
v6 update: Queue limiter, per-model token limits, Modelfile support
"""
import json
import asyncio
from typing import Generator, Optional
from .base import BaseProvider, ProviderError

# Import queue limiter
try:
    from ollama_manager import ollama_limiter
except ImportError:
    ollama_limiter = None


class OllamaProvider(BaseProvider):
    def chat(self, messages: list, tools: Optional[list] = None,
             stream: bool = False, temperature: float = 0.7,
             max_tokens: int = 4096) -> Generator[str, None, None]:
        
        # Apply queue limiter and token limits
        if ollama_limiter:
            # Resolve model alias
            model = ollama_limiter.resolve_model(self.config.model)
            # Clamp tokens to model limit
            max_tokens = ollama_limiter.validate_tokens(model, max_tokens)
        else:
            model = self.config.model
        
        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json"
        }
        # Ollama doesn't require Authorization header
        if self.config.api_key and self.config.api_key != "ollama":
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        payload = {
            "model": model,
            "messages": messages,
            "stream": stream,
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        # Queue limiter — max 1 concurrent request (sync approach)
        if ollama_limiter:
            # Wait for slot using sync method
            import time
            while ollama_limiter.active_requests >= ollama_limiter.max_concurrent:
                time.sleep(0.1)
            ollama_limiter.active_requests += 1
            try:
                if stream:
                    yield from self._chat_stream(url, headers, payload)
                else:
                    yield from self._chat_string(url, headers, payload)
            finally:
                ollama_limiter.active_requests -= 1
        else:
            if stream:
                yield from self._chat_stream(url, headers, payload)
            else:
                yield from self._chat_string(url, headers, payload)
    
    def _chat_stream(self, url: str, headers: dict, payload: dict) -> Generator[str, None, None]:
        """Stream chat implementation"""
        response = self.client.post(url, headers=headers, json=payload,
                                   timeout=getattr(self.config, 'timeout', 300))
        if response.status_code != 200:
            raise ProviderError(f"Ollama error: {response.text[:500]}")

        response.raise_for_status()

        for line in response.iter_lines():
            if line:
                line = line.decode('utf-8') if isinstance(line, bytes) else line
                if line.startswith('data: '):
                    data = line[6:]
                    if data == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data)
                        if chunk.get('choices') and chunk['choices'][0].get('delta', {}).get('content'):
                            yield chunk['choices'][0]['delta']['content']
                    except json.JSONDecodeError:
                        continue
    
    def _chat_string(self, url: str, headers: dict, payload: dict) -> Generator[str, None, None]:
        """Non-streaming chat implementation"""
        data = self._make_request("POST", url, headers=headers, json=payload)

        if data.get("error"):
            raise ProviderError(f"Ollama error: {data['error']}")

        content = data["choices"][0]["message"].get("content", "")
        tool_calls = data["choices"][0]["message"].get("tool_calls", [])

        if tool_calls:
            yield json.dumps({"tool_calls": tool_calls})
        else:
            yield content

    def is_available(self) -> bool:
        try:
            response = self.client.get(f"{self.config.base_url}/models", timeout=5)
            return response.status_code == 200
        except Exception:
            return False
