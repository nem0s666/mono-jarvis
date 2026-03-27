# MONO Jarvis v3.0 — Context for Qwen Code

## 📋 Project Overview

**MONO Jarvis v3.0** — автономный ИИ-агент для Windows с голосовым управлением, мультимодальным зрением и долговременной памятью.

### Ключевые возможности
- **Голосовое управление**: Vosk STT + edge-tts TTS + wake words ("Моно", "Джарвис")
- **Tool Calling**: 19+ инструментов (система, окна, файлы, зрение, Telegram, web)
- **RAG + Память**: SQLite + векторные эмбеддинги (SentenceTransformers)
- **Зрение**: Скриншоты, OCR (EasyOCR/Tesseract), Moondream для анализа экрана
- **Безопасность**: SafetyManager с подтверждением опасных команд
- **Производительность**: PerformanceMonitor с режимами normal/power_save

---

## 🏗 Архитектура проекта

```
Mono-Jarvis-v3/
├── agent/
│   ├── planner.py          # Ядро: LLM-планирование + Tool Calling
│   └── aliases.json        # Маппинг алиасов на инструменты
├── tools/
│   ├── base.py             # Базовый класс BaseTool + ToolManager
│   ├── system.py           # Приложения, окна, файлы, ввод (5 tools)
│   ├── vision.py           # Скриншоты, OCR (4 tools)
│   ├── vision_multimodal.py # Moondream интеграция
│   ├── indexer.py          # Поиск файлов, hardware info (3 tools)
│   ├── telegram.py         # MTProto messaging (3 tools)
│   └── web.py              # Playwright automation (4 tools)
├── brain/
│   ├── memory_db.py        # SQLite + векторная память
│   ├── rag_context.py      # RAG для контекста в LLM
│   └── auto_learning.py    # Авто-извлечение контактов/предпочтений
├── skills/
│   └── advanced.py         # Высокоуровневые навыки (комбинации tools)
├── core/
│   ├── performance.py      # Мониторинг CPU/RAM/GPU
│   └── safety.py           # Проверка опасных команд
├── audio/
│   └── voice_manager.py    # STT/TTS + wake word detection
├── vision/
│   └── multimodal.py       # Moondream + OCR fallback
├── indexer/
│   └── service.py          # Фоновая индексация файлов
├── config/
│   └── config.yaml         # Основная конфигурация
├── data/
│   ├── logs/               # Логи (rotation 10MB, retention 30 дней)
│   ├── memory/             # SQLite БД
│   └── downloads/          # Загруженные файлы
├── model/                  # Vosk модель (скачивается отдельно)
├── docs/                   # Документация (10+ файлов)
├── main.py                 # Главный файл (784 строки)
├── main_text_only.py       # Лёгкая версия без голоса
└── requirements.txt        # Зависимости Python
```

---

## 🚀 Запуск и разработка

### Установка зависимостей
```bash
cd C:\hyper\Mono-Jarvis-v3
pip install -r requirements.txt
```

### Модели Ollama (обязательно)
```bash
ollama pull qwen2.5-coder:3b    # Основная (быстрая)
ollama pull qwen2.5-coder:7b    # Для сложных задач
ollama pull qwen2.5-coder:14b   # Для очень сложных задач
```

### Vosk модель (для голоса)
Скачать: https://alphacephei.com/vosk/models  
Распаковать `vosk-model-small-ru-0.22` в `model/`

### Playwright (для web-автоматизации)
```bash
playwright install
```

### Запуск
```bash
# Полный режим (голос + текст)
python main.py

# Только текст (лёгкая версия)
python main_text_only.py
```

---

## 🛠 Добавление новых инструментов

1. Создать файл в `tools/`:
```python
from tools.base import BaseTool

class MyNewTool(BaseTool):
    name = "my_new_tool"
    description = "Что делает"
    category = "system"  # system, vision, web, telegram, files

    parameters = {
        "type": "object",
        "properties": {
            "param": {"type": "string", "description": "..."}
        },
        "required": ["param"]
    }

    async def execute(self, param: str) -> Dict:
        # Логика инструмента
        return {"success": True, "result": "..."}
```

2. **ToolManager автоматически обнаружит и зарегистрирует инструмент**

---

## 📊 Конфигурация (config/config.yaml)

### LLM модели
```yaml
llm:
  primary_model: "qwen2.5-coder:3b"
  backup_model: "qwen2.5-coder:7b"
  heavy_model: "qwen2.5-coder:14b"
  base_url: "http://127.0.0.1:11434/v1"
```

### Wake words
```yaml
wake_word:
  enabled: true
  keywords: ["моно", "джарвис", "помощник"]
```

### Безопасность
```yaml
agent:
  require_confirmation: true
  dangerous_commands:
    - "rm -rf"
    - "del /s /q"
    - "format"
    - "reg add"
    - "reg delete"
```

### Производительность
```yaml
performance:
  max_cpu_percent: 80
  max_gpu_percent: 90
  pause_on_high_load: true
  hysteresis_seconds: 10
```

---

## 🧠 MCP серверы (для Qwen Code)

Настроены в `.qwen/settings.json`:

| Сервер | Назначение |
|--------|------------|
| `filesystem` | Доступ к файлам проекта |
| `sequentialthinking` | Планирование задач |
| `cmd` | Ограниченные shell-команды |
| `qwen-code` | Расширенные возможности (trust: true) |

---

## 📁 Ключевые файлы для контекста

| Файл | Описание |
|------|----------|
| `PROJECT_SPEC.md` | Полная спецификация архитектуры |
| `README.md` | Быстрый старт и возможности |
| `main.py` | Оркестрация всех модулей (784 строки) |
| `agent/planner.py` | Tool Calling + JSON планирование (1240 строк) |
| `tools/base.py` | Базовый класс + ToolManager |
| `brain/memory_db.py` | SQLite + векторная память |
| `config/config.yaml` | Основная конфигурация |
| `agent/aliases.json` | Маппинг алиасов на инструменты |

---

## 🎯 Примеры команд

### Голосовые
```
"Моно, открой Steam"
"Джарвис, что у меня открыто?"
"Сделай скриншот"
"Прочитай текст на экране"
"Найди информацию про Python"
```

### Текстовые
```
> "Открой Steam"
> "Закрой браузер"
> "Найди все .py файлы на диске C"
> "Какое у меня железо?"
> "Сделай скриншот"
```

---

## ⚡ Оптимизация под систему

**GTX 1660 / Ryzen 3 3100:**
- 3b модель для простых задач (3-5 сек)
- 7b модель для анализа кода
- GPU memory limit: 3072 MB
- RAM limit: 2048 MB

---

## 📚 Документация

- `docs/00_project_passport_v3.txt` — Паспорт проекта
- `docs/01_quickstart_v3.txt` — Быстрый старт
- `docs/02_full_features.txt` — Все возможности
- `docs/03_voice_control.txt` — Голосовое управление
- `docs/09_ARCHITECTURE.txt` — Архитектура
- `docs/10_PROJECT_STATUS.txt` — Текущий статус

---

**Создано для gpro8 | MONO Jarvis v3.0**
