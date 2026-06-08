"""AI Agent Orchestrator v2 — Smart Model Router
Главный оркестратор (NVIDIA NIM) назначает бесплатные модели ролям.
OpenRouter использует ТОЛЬКО бесплатные модели для дебаггера.
"""
import json
import os
import time
import threading
from typing import List, Dict, Any, Optional, Generator, Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from providers.base import BaseProvider, RateLimitError
from providers.openrouter import OpenRouterProvider
from providers.nvidia_nim import NvidiaNimProvider


class AgentRole(Enum):
    ORCHESTRATOR = "orchestrator"
    CODER = "coder"
    REVIEWER = "reviewer"
    TESTER = "tester"
    DEBUGGER = "debugger"
    DEVOPS = "devops"
    SCRUM_MASTER = "scrum"
    ARCHITECT = "architect"
    EXPLAINER = "explainer"
    OPTIMIZER = "optimizer"


# NVIDIA NIM — ВСЕ модели БЕСПЛАТНЫЕ (80+ models, 40 RPM, no credit card)
NVIDIA_FREE_MODELS = {
    # Reasoning / Complex logic
    "deepseek-r1": {
        "id": "deepseek/deepseek-r1-0528",
        "description": "DeepSeek R1 — лучшая для reasoning, математики, алгоритмов",
        "strengths": ["reasoning", "math", "algorithms", "complex_logic", "planning"],
        "rpm": 40,
        "context": 128000
    },
    # Coding specialist
    "qwen3-coder": {
        "id": "qwen/qwen3-235b-a22b",
        "description": "Qwen3 235B — специализированная для кодинга, архитектуры",
        "strengths": ["coding", "architecture", "refactoring", "code_review", "design_patterns"],
        "rpm": 40,
        "context": 128000
    },
    # General purpose / large context
    "kimi-2-5": {
        "id": "moonshotai/kimi-2.5",
        "description": "Kimi 2.5 — огромный контекст, лучшая для анализа больших файлов",
        "strengths": ["long_context", "analysis", "documentation", "summarization", "large_files"],
        "rpm": 40,
        "context": 256000
    },
    # Multilingual / general
    "glm-5-1": {
        "id": "zhipuai/glm-5.1",
        "description": "GLM 5.1 — мультиязычная, хороша для документации и комментариев",
        "strengths": ["multilingual", "documentation", "comments", "general", "chat"],
        "rpm": 40,
        "context": 128000
    },
    # Vision / multimodal
    "nemotron-vision": {
        "id": "nvidia/nemotron-nano-12b-v2-vl",
        "description": "Nemotron Nano VL — vision-language, анализ UI/скриншотов",
        "strengths": ["vision", "ui_analysis", "screenshots", "multimodal", "frontend"],
        "rpm": 40,
        "context": 32000
    },
    # Fast / lightweight
    "gpt-oss-120b": {
        "id": "openai/gpt-oss-120b",
        "description": "GPT-OSS-120B — быстрая, для простых задач и quick fixes",
        "strengths": ["fast", "simple_tasks", "quick_fixes", "lightweight", "responses"],
        "rpm": 40,
        "context": 128000
    },
    # Indic / specialized
    "sarvam-m": {
        "id": "sarvam/sarvam-m",
        "description": "Sarvam-M — для индийских языков и специализированных задач",
        "strengths": ["indic_languages", "specialized", "niche"],
        "rpm": 40,
        "context": 128000
    },
    # Nemotron (original)
    "nemotron-70b": {
        "id": "nvidia/llama-3.1-nemotron-70b-instruct",
        "description": "Nemotron 70B — универсальная, хороший баланс скорости/качества",
        "strengths": ["general", "balanced", "coding", "review", "testing"],
        "rpm": 40,
        "context": 128000
    },
    # DeepSeek Coder
    "deepseek-coder": {
        "id": "deepseek-ai/deepseek-coder-33b-instruct",
        "description": "DeepSeek Coder 33B — специально для программирования",
        "strengths": ["coding", "debugging", "algorithm", "data_structures"],
        "rpm": 40,
        "context": 16000
    },
    # Qwen Coder
    "qwen-2-5-coder": {
        "id": "qwen/qwen-2.5-coder-32b-instruct",
        "description": "Qwen 2.5 Coder 32B — оптимизирована для кода",
        "strengths": ["coding", "completion", "inline_edit", "refactoring"],
        "rpm": 40,
        "context": 128000
    },
    # Mistral
    "mistral-large": {
        "id": "mistralai/mistral-large-instruct-2407",
        "description": "Mistral Large — для ревью и анализа кода",
        "strengths": ["review", "analysis", "security", "best_practices"],
        "rpm": 40,
        "context": 128000
    },
    # Llama
    "llama-3-3-70b": {
        "id": "meta/llama-3.3-70b-instruct",
        "description": "Llama 3.3 70B — для планирования и архитектуры",
        "strengths": ["planning", "architecture", "system_design", "general"],
        "rpm": 40,
        "context": 128000
    },
    # Phi-4
    "phi-4": {
        "id": "microsoft/phi-4-multimodal-instruct",
        "description": "Phi-4 — для тестов и быстрых задач",
        "strengths": ["testing", "quick_tasks", "multimodal", "lightweight"],
        "rpm": 40,
        "context": 128000
    }
}

# OpenRouter — ТОЛЬКО БЕСПЛАТНЫЕ модели для дебаггера
OPENROUTER_FREE_MODELS = {
    "deepseek-r1-free": {
        "id": "deepseek/deepseek-r1:free",
        "description": "DeepSeek R1 Free — reasoning для сложного дебаггинга",
        "strengths": ["reasoning", "debugging", "complex_analysis"]
    },
    "llama-4-maverick-free": {
        "id": "meta-llama/llama-4-maverick:free",
        "description": "Llama 4 Maverick Free — для анализа ошибок",
        "strengths": ["analysis", "error_detection", "general"]
    },
    "deepseek-chat-free": {
        "id": "deepseek/deepseek-chat-v3-0324:free",
        "description": "DeepSeek Chat V3 Free — для быстрого дебаггинга",
        "strengths": ["fast_debugging", "quick_fixes", "chat"]
    },
    "qwen3-free": {
        "id": "qwen/qwen3-235b-a22b:free",
        "description": "Qwen3 Free — для анализа кода",
        "strengths": ["code_analysis", "review", "general"]
    },
    "openrouter-free": {
        "id": "openrouter/free",
        "description": "OpenRouter Free Router — случайная бесплатная модель",
        "strengths": ["general", "fallback", "random"]
    }
}


@dataclass
class SubAgent:
    role: AgentRole
    name: str
    model_id: str
    provider: str
    system_prompt: str
    tasks_completed: int = 0
    status: str = "idle"
    output: str = ""
    error_log: List[str] = field(default_factory=list)
    tokens_used: int = 0
    latency_ms: int = 0


@dataclass
class TaskPlan:
    complexity: int
    roles_needed: List[AgentRole]
    model_assignments: Dict[str, str]
    phases: List[Dict[str, Any]]
    estimated_time: int
    reasoning: str
    context_size_estimate: int = 0


class RPMTracker:
    """Отслеживает RPM для NVIDIA (40/мин)"""
    def __init__(self, max_rpm: int = 40):
        self.max_rpm = max_rpm
        self.requests: List[float] = []
        self._lock = threading.Lock()

    def can_request(self) -> bool:
        with self._lock:
            now = time.time()
            self.requests = [t for t in self.requests if now - t < 60]
            return len(self.requests) < self.max_rpm

    def add_request(self):
        with self._lock:
            self.requests.append(time.time())

    def wait_time(self) -> float:
        with self._lock:
            now = time.time()
            self.requests = [t for t in self.requests if now - t < 60]
            if len(self.requests) < self.max_rpm:
                return 0
            oldest = min(self.requests)
            return 60 - (now - oldest)

    def get_status(self) -> Dict:
        with self._lock:
            now = time.time()
            self.requests = [t for t in self.requests if now - t < 60]
            return {
                "used": len(self.requests),
                "limit": self.max_rpm,
                "remaining": self.max_rpm - len(self.requests)
            }


class SmartOrchestrator:
    """
    Главный оркестратор:
    - NVIDIA NIM: ВСЕ модели бесплатные (80+ models, 40 RPM)
    - OpenRouter: ТОЛЬКО бесплатные модели для дебаггера
    - Автоматический выбор модели под задачу
    - RPM контроль
    """

    def __init__(self, nvidia_api_key: str, openrouter_api_key: Optional[str] = None):
        # Главный мозг — NVIDIA (бесплатно)
        self.brain = NvidiaNimProvider(
            api_key=nvidia_api_key,
            model="deepseek/deepseek-r1-0528"  # Лучшая для reasoning
        )

        # Резервный дебаггер — OpenRouter (бесплатно)
        self.debugger = None
        if openrouter_api_key:
            self.debugger = OpenRouterProvider(
                api_key=openrouter_api_key,
                model="deepseek/deepseek-r1:free"  # Бесплатная!
            )

        # RPM трекер для NVIDIA
        self.rpm_tracker = RPMTracker(max_rpm=40)

        self.agents: List[SubAgent] = []
        self.task_history: List[Dict] = []

        # Callbacks
        self.on_status_update: Optional[Callable] = None
        self.on_agent_complete: Optional[Callable] = None
        self.on_error: Optional[Callable] = None

    def _select_model_for_role(self, role: AgentRole, task_description: str, 
                               complexity: int, context_size: int) -> str:
        """
        Выбирает лучшую бесплатную NVIDIA модель для роли.
        Учитывает: роль, сложность, размер контекста, специализацию модели.
        """
        role_str = role.value

        # Для больших контекстов — Kimi 2.5 (256K)
        if context_size > 100000:
            return NVIDIA_FREE_MODELS["kimi-2-5"]["id"]

        # Для reasoning / planning / architect
        if role in (AgentRole.ARCHITECT, AgentRole.SCRUM_MASTER, AgentRole.ORCHESTRATOR) or complexity >= 8:
            if "reasoning" in task_description.lower() or "algorithm" in task_description.lower():
                return NVIDIA_FREE_MODELS["deepseek-r1"]["id"]
            return NVIDIA_FREE_MODELS["llama-3-3-70b"]["id"]

        # Для кодинга
        if role == AgentRole.CODER:
            if "refactor" in task_description.lower() or "optimize" in task_description.lower():
                return NVIDIA_FREE_MODELS["qwen-2-5-coder"]["id"]
            if "complex" in task_description.lower() or "algorithm" in task_description.lower():
                return NVIDIA_FREE_MODELS["qwen3-coder"]["id"]
            return NVIDIA_FREE_MODELS["deepseek-coder"]["id"]

        # Для ревью
        if role == AgentRole.REVIEWER:
            return NVIDIA_FREE_MODELS["mistral-large"]["id"]

        # Для тестов
        if role == AgentRole.TESTER:
            return NVIDIA_FREE_MODELS["phi-4"]["id"]

        # Для дебаггинга
        if role == AgentRole.DEBUGGER:
            return NVIDIA_FREE_MODELS["deepseek-r1"]["id"]

        # Для DevOps
        if role == AgentRole.DEVOPS:
            return NVIDIA_FREE_MODELS["gpt-oss-120b"]["id"]

        # Для объяснений / документации
        if role == AgentRole.EXPLAINER:
            return NVIDIA_FREE_MODELS["glm-5-1"]["id"]

        # Для оптимизации
        if role == AgentRole.OPTIMIZER:
            return NVIDIA_FREE_MODELS["qwen-2-5-coder"]["id"]

        # Default — универсальная
        return NVIDIA_FREE_MODELS["nemotron-70b"]["id"]

    def _call_brain(self, prompt: str, temperature: float = 0.3) -> str:
        """Вызов главного оркестратора (NVIDIA) с контролем RPM"""
        while not self.rpm_tracker.can_request():
            wait = self.rpm_tracker.wait_time()
            if self.on_status_update:
                self.on_status_update(f"[RPM] Ждём {wait:.1f}с (лимит 40/мин)")
            time.sleep(wait)

        self.rpm_tracker.add_request()

        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.brain.complete(messages, temperature=temperature)
            return response
        except RateLimitError as e:
            retry_after = e.retry_after or 60
            if self.on_status_update:
                self.on_status_update(f"[RateLimit] NVIDIA: ждём {retry_after}с")
            time.sleep(retry_after)
            return self._call_brain(prompt, temperature)
        except Exception as e:
            if self.on_error:
                self.on_error(f"[Brain Error] {str(e)}")
            raise

    def analyze_task(self, task: str) -> TaskPlan:
        """Главный оркестратор анализирует задачу и выбирает модели"""

        # Оцениваем размер контекста
        context_size = len(task) * 4  # примерно 4 токена на символ

        prompt = f"""Ты — Главный Оркестратор AI Agent. Проанализируй задачу и составь план.

Доступные БЕСПЛАТНЫЕ модели NVIDIA NIM (80+ models, 40 RPM, no credit card):
{json.dumps(NVIDIA_FREE_MODELS, indent=2, ensure_ascii=False)}

Задача: {task}

Проанализируй:
1. Сложность задачи (1-10)
2. Какие роли нужны (coder, reviewer, tester, debugger, devops, scrum, architect, explainer, optimizer)
3. Какую модель NVIDIA назначить каждой роли (по силам модели)
4. Порядок выполнения фаз
5. Оцени размер контекста в токенах
6. Оцени время в минутах

Верни ТОЛЬКО JSON:
{{
    "complexity": 7,
    "roles_needed": ["scrum", "architect", "coder", "tester", "reviewer"],
    "model_assignments": {{
        "scrum": "llama-3-3-70b",
        "architect": "deepseek-r1",
        "coder": "qwen3-coder",
        "tester": "phi-4",
        "reviewer": "mistral-large"
    }},
    "phases": [
        {{"role": "scrum", "task": "Разбить на подзадачи", "depends_on": [], "estimated_tokens": 2000}},
        {{"role": "architect", "task": "Спроектировать архитектуру", "depends_on": ["scrum"], "estimated_tokens": 4000}},
        {{"role": "coder", "task": "Написать код", "depends_on": ["architect"], "estimated_tokens": 8000}},
        {{"role": "tester", "task": "Написать тесты", "depends_on": ["coder"], "estimated_tokens": 3000}},
        {{"role": "reviewer", "task": "Ревью кода", "depends_on": ["coder"], "estimated_tokens": 5000}}
    ],
    "estimated_time": 15,
    "context_size_estimate": 22000,
    "reasoning": "Задача средней сложности, нужен план + архитектура + код + тесты + ревью"
}}
"""

        response = self._call_brain(prompt, temperature=0.2)

        try:
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                plan_data = json.loads(json_match.group())
            else:
                plan_data = json.loads(response)

            roles = []
            for r in plan_data.get("roles_needed", []):
                try:
                    roles.append(AgentRole(r))
                except ValueError:
                    pass

            return TaskPlan(
                complexity=plan_data.get("complexity", 5),
                roles_needed=roles,
                model_assignments=plan_data.get("model_assignments", {}),
                phases=plan_data.get("phases", []),
                estimated_time=plan_data.get("estimated_time", 10),
                reasoning=plan_data.get("reasoning", ""),
                context_size_estimate=plan_data.get("context_size_estimate", 0)
            )
        except Exception as e:
            # Fallback
            return TaskPlan(
                complexity=5,
                roles_needed=[AgentRole.CODER],
                model_assignments={"coder": "nemotron-70b"},
                phases=[{"role": "coder", "task": task, "depends_on": [], "estimated_tokens": 4000}],
                estimated_time=10,
                reasoning=f"Fallback: {str(e)}",
                context_size_estimate=len(task) * 4
            )

    def create_agents(self, plan: TaskPlan) -> List[SubAgent]:
        """Создаёт агентов по плану с автоматическим выбором моделей"""
        self.agents = []

        for role in plan.roles_needed:
            role_str = role.value

            # Получаем модель из плана или автовыбор
            model_key = plan.model_assignments.get(role_str)
            if model_key and model_key in NVIDIA_FREE_MODELS:
                model_info = NVIDIA_FREE_MODELS[model_key]
            else:
                # Автовыбор по роли и контексту
                task_desc = ""
                for phase in plan.phases:
                    if phase.get("role") == role_str:
                        task_desc = phase.get("task", "")
                        break
                model_id = self._select_model_for_role(role, task_desc, plan.complexity, plan.context_size_estimate)
                # Найдём ключ по ID
                model_key = next((k for k, v in NVIDIA_FREE_MODELS.items() if v["id"] == model_id), "nemotron-70b")
                model_info = NVIDIA_FREE_MODELS[model_key]

            agent = SubAgent(
                role=role,
                name=f"{role_str}_{model_key}",
                model_id=model_info["id"],
                provider="nvidia",
                system_prompt=self._get_role_prompt(role)
            )
            self.agents.append(agent)

        return self.agents

    def _get_role_prompt(self, role: AgentRole) -> str:
        prompts = {
            AgentRole.ORCHESTRATOR: "Ты — Главный Оркестратор. Анализируй, планируй, назначай.",
            AgentRole.ARCHITECT: "Ты — Software Architect. Проектируй чистые, масштабируемые системы. Только дизайн, без имплементации.",
            AgentRole.CODER: "Ты — Senior Developer. Пиши production-ready код. Follow best practices, SOLID, DRY.",
            AgentRole.REVIEWER: "Ты — Code Reviewer. Ищи баги, уязвимости, проблемы производительности. Давай конкретные строки.",
            AgentRole.TESTER: "Ты — QA Engineer. Пиши comprehensive тесты. Coverage > 80%. Edge cases.",
            AgentRole.DEBUGGER: "Ты — Debugger. Анализируй ошибки, находи root cause. Предлагай фиксы с объяснением.",
            AgentRole.DEVOPS: "Ты — DevOps. Docker, CI/CD, мониторинг. Infrastructure as Code.",
            AgentRole.SCRUM_MASTER: "Ты — Project Manager. Декомпозируй задачи, оценивай, трека прогресс. Acceptance criteria.",
            AgentRole.EXPLAINER: "Ты — Technical Writer. Объясняй сложное просто. Документация, комментарии, docstrings.",
            AgentRole.OPTIMIZER: "Ты — Performance Engineer. Оптимизируй код. Профилирование, алгоритмы, memory.",
        }
        return prompts.get(role, "Выполни свою роль профессионально.")

    def run_task(self, task: str) -> Generator[str, None, None]:
        """Главный метод — запускает полный workflow"""

        yield f"🧠 [Оркестратор] Анализирую задачу...\n"
        yield f"📋 Задача: {task[:200]}...\n"

        # Шаг 1: Анализ
        plan = self.analyze_task(task)
        yield f"\n📊 Анализ:\n"
        yield f"   Сложность: {plan.complexity}/10\n"
        yield f"   Роли: {[r.value for r in plan.roles_needed]}\n"
        yield f"   Модели: {plan.model_assignments}\n"
        yield f"   Контекст: ~{plan.context_size_estimate} токенов\n"
        yield f"   Время: ~{plan.estimated_time} мин\n"
        yield f"   Логика: {plan.reasoning}\n"

        # Шаг 2: Создаём агентов
        agents = self.create_agents(plan)
        yield f"\n👥 Создано агентов: {len(agents)}\n"
        for a in agents:
            model_name = next((k for k, v in NVIDIA_FREE_MODELS.items() if v["id"] == a.model_id), "unknown")
            yield f"   • {a.name} → {model_name} ({a.model_id})\n"

        # Шаг 3: Выполняем фазы
        completed_phases = set()

        for phase in plan.phases:
            role_str = phase["role"]
            phase_task = phase["task"]
            depends = phase.get("depends_on", [])
            est_tokens = phase.get("estimated_tokens", 4000)

            # Ждём зависимости
            if depends:
                yield f"\n⏳ Жду завершения: {depends}\n"
                while not all(d in completed_phases for d in depends):
                    time.sleep(0.5)

            # Находим агента
            agent = next((a for a in agents if a.role.value == role_str), None)
            if not agent:
                yield f"⚠️ Агент {role_str} не найден, пропускаю\n"
                continue

            yield f"\n{'='*60}\n"
            yield f"🚀 Фаза: {role_str.upper()} — {phase_task}\n"
            yield f"🤖 Модель: {agent.model_id}\n"
            yield f"📊 Оценка токенов: {est_tokens}\n"
            yield f"{'='*60}\n"

            agent.status = "working"

            try:
                result = self._execute_agent_task(agent, phase_task, agents)
                agent.output = result
                agent.status = "done"
                agent.tasks_completed += 1

                yield f"\n✅ {agent.name} завершил\n"
                yield f"📤 Результат: {result[:500]}...\n"

                completed_phases.add(role_str)

                if self.on_agent_complete:
                    self.on_agent_complete(agent)

            except Exception as e:
                agent.status = "error"
                agent.error_log.append(str(e))

                yield f"\n❌ ОШИБКА в {agent.name}: {str(e)}\n"

                # Дебаггер (OpenRouter бесплатный)
                if self.debugger:
                    yield f"\n🔍 Вызываю дебаггера (OpenRouter FREE)...\n"
                    debug_result = self._call_debugger(agent, str(e), task)
                    yield f"🩺 Диагноз: {debug_result[:1000]}...\n"

                    # Перепланируем с учётом диагноза
                    yield f"\n🔄 Перепланирую с учётом диагноза...\n"
                else:
                    yield f"⚠️ Дебаггер не настроен\n"

        # Итог
        yield f"\n{'='*60}\n"
        yield f"🏁 ВСЕ ФАЗЫ ЗАВЕРШЕНЫ\n"
        yield f"{'='*60}\n"

        success = sum(1 for a in agents if a.status == "done")
        errors = sum(1 for a in agents if a.status == "error")

        yield f"\n📊 Статистика:\n"
        yield f"   ✅ Успешно: {success}/{len(agents)}\n"
        yield f"   ❌ Ошибок: {errors}\n"
        yield f"   🔄 RPM использовано: {self.rpm_tracker.get_status()}\n"

        for a in agents:
            model_name = next((k for k, v in NVIDIA_FREE_MODELS.items() if v["id"] == a.model_id), "unknown")
            yield f"\n   {a.name} ({model_name}): {a.status.upper()} ({a.tasks_completed} задач)\n"

    def _execute_agent_task(self, agent: SubAgent, task: str, context_agents: List[SubAgent]) -> str:
        """Выполняет задачу агента через его модель NVIDIA"""

        context = ""
        for a in context_agents:
            if a != agent and a.status == "done" and a.output:
                context += f"\n[{a.role.value.upper()} OUTPUT]:\n{a.output[:2000]}\n"

        prompt = f"""{agent.system_prompt}

КОНТЕКСТ ОТ ДРУГИХ АГЕНТОВ:
{context}

ТВОЯ ЗАДАЧА:
{task}

Выполни задачу профессионально. Верни результат.
"""

        # Создаём провайдер для этой модели
        provider = NvidiaNimProvider(
            api_key=self.brain.api_key,
            model=agent.model_id
        )

        # RPM контроль
        while not self.rpm_tracker.can_request():
            time.sleep(self.rpm_tracker.wait_time())
        self.rpm_tracker.add_request()

        messages = [{"role": "user", "content": prompt}]
        start = time.time()
        response = provider.complete(messages, temperature=0.3)
        agent.latency_ms = int((time.time() - start) * 1000)
        agent.tokens_used = len(prompt) // 4 + len(response) // 4

        return response

    def _call_debugger(self, failed_agent: SubAgent, error: str, original_task: str) -> str:
        """Вызывает OpenRouter дебаггер (бесплатную модель)"""

        if not self.debugger:
            return "Дебаггер не настроен"

        # Выбираем лучшую бесплатную модель для дебаггинга
        # Пробуем DeepSeek R1 Free для сложного reasoning
        debug_model = OPENROUTER_FREE_MODELS["deepseek-r1-free"]

        prompt = f"""Ты — Senior Debugger. Проанализируй ошибку и дай рекомендации.

Оригинальная задача: {original_task}

Агент: {failed_agent.name}
Модель NVIDIA: {failed_agent.model_id}
Роль: {failed_agent.role.value}

Ошибка:
{error}

Вывод агента перед ошибкой:
{failed_agent.output[:3000]}

Проанализируй:
1. Причина ошибки (root cause)
2. Что пошло не так в логике модели
3. Как исправить (конкретные шаги)
4. Нужна ли другая модель NVIDIA для этой подзадачи (из списка: deepseek-r1, qwen3-coder, kimi-2-5, mistral-large, phi-4)
5. Команда для оркестратора

Верни структурированный ответ.
"""

        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.debugger.complete(messages, temperature=0.2)
            return response
        except Exception as e:
            return f"Ошибка дебаггера: {str(e)}"

    def get_status(self) -> Dict[str, Any]:
        return {
            "rpm": self.rpm_tracker.get_status(),
            "agents": [
                {
                    "name": a.name,
                    "role": a.role.value,
                    "status": a.status,
                    "model": a.model_id,
                    "tasks": a.tasks_completed,
                    "errors": len(a.error_log),
                    "tokens": a.tokens_used,
                    "latency_ms": a.latency_ms
                }
                for a in self.agents
            ],
            "brain_model": self.brain.model if hasattr(self.brain, 'model') else "unknown",
            "debugger_available": self.debugger is not None,
            "debugger_model": self.debugger.model if self.debugger else None,
            "nvidia_models_available": len(NVIDIA_FREE_MODELS),
            "openrouter_free_models": len(OPENROUTER_FREE_MODELS)
        }
