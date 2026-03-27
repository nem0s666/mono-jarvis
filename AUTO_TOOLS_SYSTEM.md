# 🔥 Автоматическая система управления инструментами

## 📋 Обзор

Теперь для добавления нового инструмента нужно заполнить **только 2 поля** в классе:
- `keywords` — ключевые слова для фильтрации
- `examples` — примеры использования для промпта

Всё остальное (фильтрация, генерация промпта, маппинг алиасов) работает **автоматически**!

---

## ✅ Что автоматизировано

| Компонент | Как было | Как стало |
|---|---|---|
| **Фильтрация инструментов** | Ручной словарь в `_filter_tools_by_request` | Авто из `keywords` с ранжированием |
| **Генерация промпта** | Ручные примеры в `_build_system_prompt` | Авто из `examples` + `keywords` |
| **Маппинг алиасов** | Только `aliases.json` | Keywords + JSON (совместимость) |
| **Добавление инструмента** | 5 мест для правки | 1 место (класс инструмента) |

---

## 🚀 Как добавить новый инструмент

### Шаг 1: Создайте класс

```python
class MyNewTool(BaseTool):
    """Описание инструмента"""

    name = "my_new_tool"
    description = "Что делает инструмент"
    category = "system"

    # 🔥 Ключевые слова для фильтрации
    keywords = [
        "ключевое слово",
        "фраза для поиска",
        "ещё вариант",
    ]

    # 🔥 Примеры для промпта
    examples = [
        {
            "request": "пользовательская команда",
            "plan": {"tool": "my_new_tool", "params": {"param": "value"}}
        },
    ]

    parameters = {
        "type": "object",
        "properties": {
            "param": {"type": "string", "description": "Описание параметра"}
        },
        "required": ["param"]
    }

    async def execute(self, param: str) -> Dict:
        """Логика инструмента"""
        # ваш код
        return {"success": True}
```

### Шаг 2: Готово!

`main.py` автоматически:
- ✅ Обнаружит инструмент
- ✅ Извлечёт `keywords` и `examples`
- ✅ Добавит в промпт примеры
- ✅ Настроит фильтрацию

---

## 📊 Рекомендации по заполнению

### Keywords (ключевые слова)

**Правила:**
1. Указывайте **разные формулировки** одной команды
2. Добавляйте **русские и английские** варианты
3. Включайте **частные случаи** (например, "открой блокнот")

**Пример для `open_application`:**
```python
keywords = [
    "открой", "запусти", "открыть приложение",
    "открой блокнот", "открой хром", "открой браузер"
]
```

### Examples (примеры)

**Правила:**
1. Минимум **2-3 примера** для частых команд
2. Показывайте **разные варианты** параметров
3. Используйте **естественные формулировки**

**Пример для `clear_recycle_bin`:**
```python
examples = [
    {"request": "очисти корзину", "plan": {"tool": "clear_recycle_bin", "params": {}}},
    {"request": "удали файлы из корзины", "plan": {"tool": "clear_recycle_bin", "params": {}}},
]
```

---

## 🔧 Как работает система

### 1. Фильтрация (`_filter_tools_by_request`)

```python
# Для запроса "очисти корзину":
score = 0
for kw in tool.keywords:
    if kw == "очисти корзину":      # Точное совпадение
        score += 100
    elif kw in "очисти корзину":    # Вхождение
        score += 10

# Возвращаем топ-5 инструментов по score
```

**Результат:** 35 tools → **1 tool** (`clear_recycle_bin`)

### 2. Генерация промпта (`_build_system_prompt`)

```python
# 1. Сначала примеры из examples
for tool in self.tools:
    for example in tool.examples:
        prompt += f'"{example["request"]}" → {json.dumps(example["plan"])}'

# 2. Если мало (< 15), добавляем из keywords
if len(examples) < 15:
    for tool in self.tools:
        prompt += f'"{tool.keywords[0]}" → {{"plan": [{{"tool": "{tool.name}"}}]}}'
```

### 3. Маппинг алиасов (`map_alias_to_tool`)

```python
# Если LLM вернул "clean_recycle_bin" вместо "clear_recycle_bin":
for tool in all_tools:
    for kw in tool.keywords:
        if "clean_recycle_bin" in kw or kw in "clean_recycle_bin":
            return tool.name  # "clear_recycle_bin"
```

---

## 📁 Структура файлов

```
Mono-Jarvis-v3/
├── tools/
│   ├── base.py              # BaseTool с keywords/examples
│   ├── system.py            # 15 инструментов ✅
│   ├── vision.py            # 5 инструментов ✅
│   ├── vision_multimodal.py # 4 инструмента ✅
│   ├── browser_window.py    # 3 инструмента ✅
│   ├── chrome_launcher.py   # (часть browser) ✅
│   ├── chrome_tabs.py       # (часть browser) ✅
│   ├── telegram.py          # 3 инструмента ✅
│   ├── web.py               # 4 инструмента ✅
│   └── indexer.py           # 3 инструмента ✅
├── agent/
│   └── planner.py           # Автоматическая система
└── main.py                  # Регистрация с keywords/examples
```

---

## ✅ Статус инструментов

| Файл | Инструментов | keywords | examples |
|---|---|---|---|
| `system.py` | 15 | ✅ | ✅ |
| `vision.py` | 5 | ✅ | ✅ |
| `vision_multimodal.py` | 4 | ✅ | ✅ |
| `browser_window.py` | 3 | ✅ | ✅ |
| `telegram.py` | 3 | ✅ | ✅ |
| `web.py` | 4 | ✅ | ✅ |
| `indexer.py` | 3 | ✅ | ✅ |
| **ИТОГО** | **37** | **✅** | **✅** |

---

## 🎯 Итог

**Теперь чтобы добавить инструмент:**

1. ✅ Создайте класс с `name`, `description`, `category`
2. ✅ Добавьте `keywords` (5-10 вариантов)
3. ✅ Добавьте `examples` (2-3 примера)
4. ✅ Реализуйте `execute()`

**Всё!** Остальное автоматически:
- ✅ Фильтрация по keywords
- ✅ Примеры в промпте
- ✅ Маппинг алиасов
- ✅ Регистрация в системе

---

## 🐛 Troubleshooting

### Инструмент не находится в фильтрации

**Проверьте:**
1. Есть ли `keywords` в классе?
2. Содержит ли запрос ключевое слово?
3. Правильно ли переданы keywords в `main.py`?

```python
# main.py должно быть так:
agent_tool = AgentTool(
    name=tool.name,
    ...
    keywords=getattr(tool, 'keywords', []),  # ✅
    examples=getattr(tool, 'examples', [])   # ✅
)
```

### Примеры не добавляются в промпт

**Проверьте:**
1. Формат `examples`: `[{"request": "...", "plan": {...}}]`
2. Что `examples` не пустой
3. Что инструмент обёрнут в `Agent.Tool` с передачей `examples`

---

**Дата обновления:** 2026-03-17  
**Версия системы:** 2.0 (полностью автоматическая)
