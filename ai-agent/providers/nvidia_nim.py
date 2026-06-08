"""NVIDIA NIM provider implementation
v6 update: max_tokens=4096, temperature/max_tokens params, status check
"""
import json
from typing import Generator, Optional
from .base import BaseProvider, ProviderError


class NvidiaNimProvider(BaseProvider):
    def chat(self, messages: list, tools: Optional[list] = None,
             stream: bool = False, temperature: float = 0.2,
             max_tokens: int = 4096) -> Generator[str, None, None]:
        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.config.model,
            "messages": messages,
            "stream": stream,
            "temperature": temperature,
            "max_tokens": max_tokens  # FIX: Was hardcoded 1024, now configurable
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        if stream:
            # Используем stream=True для правильной обработки SSE
            response = self.client.post(
                url, 
                headers=headers, 
                json=payload,
                timeout=getattr(self.config, 'timeout', 120),
                stream=True
            )
            
            # Проверяем HTTP статус
            if response.status_code != 200:
                error_text = response.text[:500] if hasattr(response, 'text') else "Unknown error"
                raise ProviderError(f"NVIDIA NIM streaming error: HTTP {response.status_code} - {error_text}")

            # Обрабатываем SSE поток
            for line in response.iter_lines():
                if not line:
                    continue
                    
                line = line.decode('utf-8') if isinstance(line, bytes) else line
                
                # Пропускаем не-data строки
                if not line.startswith('data: '):
                    continue
                    
                data = line[6:].strip()
                
                # Проверяем на [DONE]
                if data == '[DONE]':
                    break
                    
                # Парсим JSON чанк
                try:
                    chunk = json.loads(data)
                    # Извлекаем контент из delta
                    if chunk.get('choices'):
                        choice = chunk['choices'][0]
                        if choice.get('delta') and choice['delta'].get('content'):
                            yield choice['delta']['content']
                        # Проверяем на tool_calls
                        elif choice.get('delta') and choice['delta'].get('tool_calls'):
                            yield json.dumps({"tool_calls": choice['delta']['tool_calls']})
                except json.JSONDecodeError:
                    continue
        else:
            data = self._make_request("POST", url, headers=headers, json=payload)

            if data.get("error"):
                error_msg = data["error"].get("message", "Unknown error")
                raise ProviderError(f"NVIDIA NIM API error: {error_msg}")

            content = data["choices"][0]["message"].get("content", "")
            tool_calls = data["choices"][0]["message"].get("tool_calls", [])

            if tool_calls:
                yield json.dumps({"tool_calls": tool_calls})
            else:
                yield content

    def is_available(self) -> bool:
        """Check if NVIDIA NIM is available.
        FIX: Always return True if API key is set — don't block on network checks.
        The failover logic will handle actual errors during requests.
        """
        if not self.config.api_key:
            return False
        # Always return True — let the actual request handle errors
        # This prevents false negatives from network timeouts
        return True
