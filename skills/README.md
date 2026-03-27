# MONO Jarvis v3.0 - Skills (Навыки)

## Что такое Skills?

**Skills** — это высокоуровневые навыки, которые комбинируют несколько tools для выполнения сложных задач.

### Отличие от tools:

| Tools | Skills |
|-------|--------|
| Простые действия (открыть, закрыть, нажать) | Сложные сценарии (несколько шагов) |
| Одна функция | Комбинация tools + LLM анализ |
| ~35 инструментов | Несколько навыков |

## 📦 Доступные скиллы:

### 1. 🔍 CodeAnalyzer — Анализ кода

**Команда:** "проанализируй код на экране"

**Что делает:**
1. Делает скриншот активного окна
2. Распознаёт текст (OCR)
3. Анализирует код через LLM

**Действия:**
- `find_error` — найти ошибки
- `explain` — объяснить что делает код
- `optimize` — предложить оптимизацию

**Примеры:**
```
проанализируй код на экране, найди ошибки
объясни что делает этот код
предложи оптимизацию кода
```

---

### 2. 🌐 WebResearch — Исследование в интернете

**Команда:** "найди информацию о..."

**Что делает:**
1. Ищет в Google по запросу
2. Посещает несколько источников
3. Собирает информацию
4. Делает краткую выжимку через LLM

**Примеры:**
```
найди информацию про Python 4.0
исследуй тему искусственного интеллекта
что нового в TypeScript 5.0
```

**Параметры:**
- `query` — поисковый запрос
- `sources` — количество источников (1-5)
- `language` — язык результатов (ru/en)

---

### 3. 📄 DocumentProcessor — Обработка документов

**Команда:** "прочитай файл..."

**Что делает:**
1. Читает файл (TXT, PY, JS, MD, JSON, YAML)
2. Анализирует содержимое через LLM
3. Возвращает выжимку или найденную информацию

**Действия:**
- `summarize` — краткая выжимка
- `extract_key_points` — извлечь главное
- `find_in_file` — найти в файле

**Примеры:**
```
прочитай последний файл и сделай выжимку
найди в файле main.py все функции
извлеки главные идеи из readme.md
```

---

## 🔧 Использование в коде:

```python
from skills import CODE_ANALYZER, WEB_RESEARCH, DOCUMENT_PROCESSOR

# Анализ кода
result = await CODE_ANALYZER.execute(action="find_error")

# Исследование
result = await WEB_RESEARCH.execute(query="Python 4.0", sources=3)

# Обработка документа
result = await DOCUMENT_PROCESSOR.execute(
    file_path="readme.md",
    action="summarize"
)
```

## ➕ Добавление нового скилла:

1. Создайте файл `skills/<название>.py`
2. Унаследуйтесь от `BaseTool`
3. Реализуйте `execute()` с комбинацией tools
4. Добавьте в `skills/__init__.py`

```python
from tools.base import BaseTool

class MySkill(BaseTool):
    name = "my_skill"
    description = "Описание навыка"
    
    async def execute(self, param: str) -> dict:
        # Шаг 1: первый tool
        result1 = await self._call_tool("tool_name", param=value)
        
        # Шаг 2: второй tool
        result2 = await self._call_tool("another_tool", data=result1)
        
        # Шаг 3: LLM анализ
        from agent.planner import get_agent
        agent = get_agent()
        llm_result = await agent.plan("проанализируй...", use_tools=False)
        
        return {"success": True, "result": llm_result}
```

## 📊 Статус скиллов:

| Скилл | Статус | Готовность |
|-------|--------|------------|
| CodeAnalyzer | ✅ Готов | 100% |
| WebResearch | ✅ Готов | 100% |
| DocumentProcessor | ✅ Готов | 100% |
