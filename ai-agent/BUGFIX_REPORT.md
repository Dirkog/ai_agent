# AI Agent v6 — Bug Analysis & Fixes Report
**Date:** 08.06.2026  
**Status:** CRITICAL ISSUES FOUND

---

## 🔴 CRITICAL BUG #1: Orchestrator НЕ РАБОТАЕТ

### Problem
`Orchestrator` из `swarm/` **НИКОГДА НЕ ИСПОЛЬЗУЕТСЯ** в `Agent`. 

В `agent.py`:
```python
def __init__(self, mode: str = "interactive", working_dir: str = "."):
    self.mode = mode  # Принимается, но НЕ используется!
```

В `web/app.py`:
```python
agent = Agent(mode=format_type)  # Создаётся Agent, но Orchestrator не создаётся
```

### Root Cause
Orchestrator существует как отдельный класс, но **не интегрирован** в Agent. Когда пользователь выбирает "orchestrator" режим, создаётся обычный Agent, который просто использует `provider_manager.complete()` без какой-либо логики Orchestrator.

### Fix Required
Нужно интегрировать `OrchestratorV3` в `Agent` для режима "orchestrator" и "swarm".

---

## 🔴 CRITICAL BUG #2: Web UI НЕДОДЕЛАНА

### Problems
1. **Нет панели логов** — нельзя посмотреть историю логов в интерфейсе
2. **Welcome Screen** показывается при запуске, хотя пользователь хочет выбирать формат ПОСЛЕ запуска
3. **Agent создаётся без правильной инициализации** — mode передаётся, но не используется

### Fix Required
1. Добавить боковую панель с логами
2. Убрать Welcome Screen, показывать выбор формата в интерфейсе
3. Интегрировать Orchestrator в Web UI

---

## 🟡 BUG #3: Две разные системы логирования

### Problem
В проекте **ДВЕ РАЗНЫЕ** системы логирования:

1. **dual_logger.py** — логирует в файл и консоль:
```python
[02:32:07] [INFO] USER: привет
[02:32:07] [INFO] 🤖 MODEL: [mistral-large-3-675b-instruct-2512] nvidia_nim
```

2. **Flask/SocketIO** — логирует в stdout терминала:
```
192.168.1.102 - - [08/Jun/2026 02:30:17] "GET /socket.io/..."
Client connected: 0OJSmA4vVb5T8oK_AAAB
```

### Why Different?
- `dual_logger.py` — это **агентская** система логирования (для отладки агента)
- Flask/SocketIO — это **веб-сервера** логирование (Apache-style access logs)

### Fix Required
Объединить логи в единую систему или хотя бы показывать агентские логи в Web UI.

---

## 🟡 BUG #4: miLM vs llama — разные модели

### Problem
Пользователь видит разные модели:
- `mistral-large-3-675b-instruct-2512` (NVIDIA NIM)
- `llama-3.3-70b-instruct` (OpenRouter)

### Why?
Это **НЕ баг**, а **ожидаемое поведение**:

1. **Provider Manager** использует **failover** — если NVIDIA NIM не работает, переключается на OpenRouter
2. В логах видно: `MODEL: [mistral-large-3...] nvidia_nim` затем `MODEL: [llama-3.3...] openrouter`
3. Это означает что NVIDIA NIM временно упала и включился fallback на OpenRouter

### Fix Required
Это не баг, но можно улучшить:
- Показывать какой провайдер используется
- Добавить индикатор "fallback mode"

---

## ✅ FIXES TO IMPLEMENT

### Fix #1: Integrate Orchestrator into Agent
```python
# In agent.py __init__:
if self.mode in ("orchestrator", "swarm"):
    from swarm.orchestrator_v3 import OrchestratorV3
    self.orchestrator = OrchestratorV3(provider_manager=self.provider_manager)
else:
    self.orchestrator = None
```

### Fix #2: Add Logs Panel to Web UI
Add sidebar with real-time logs display.

### Fix #3: Remove Welcome Screen
Show format selection in main UI instead.

---

## 📋 TODO LIST

- [ ] Integrate OrchestratorV3 into Agent class
- [ ] Add logs panel to Web UI sidebar
- [ ] Remove Welcome Screen, show format selection in UI
- [ ] Unify logging systems
- [ ] Add provider status indicator in UI