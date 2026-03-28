"""
MONO Jarvis v3.0 - Autonomous AI Agent Core
Tool Calling + JSON Planning System
"""
import asyncio
import json
import os  # 🔥 Для загрузки aliases.json
import re  # 🔥 Для извлечения текста из запроса
from typing import List, Dict, Any, Optional, Callable
from loguru import logger
from openai import AsyncOpenAI  # Асинхронный клиент
import httpx

# Forward import для RAG
from brain.rag_context import RAGContextManager


class Tool:
    """Инструмент (skill/tool) для агента"""

    def __init__(
        self,
        name: str,
        description: str,
        parameters: Dict[str, Any],
        function: Callable,
        keywords: List[str] = None,  # 🔥 Сохраняем keywords
        examples: List[Dict] = None   # 🔥 Сохраняем examples
    ):
        self.name = name
        self.description = description
        self.parameters = parameters
        self.function = function
        # Ожидаемые параметры (из схемы)
        self.expected_params = set(parameters.get('properties', {}).keys())
        
        # 🔥 Сохраняем keywords и examples из оригинального инструмента
        self.keywords = keywords or []
        self.examples = examples or []

    def to_openai_format(self) -> Dict:
        """Формат для OpenAI/Ollama Function Calling"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters
            }
        }
    
    async def execute(self, **kwargs) -> Any:
        """Выполнение инструмента"""
        logger.info(f"🔧 Выполнение tool: {self.name} → {kwargs}")
        
        try:
            if asyncio.iscoroutinefunction(self.function):
                result = await self.function(**kwargs)
            else:
                result = await asyncio.to_thread(self.function, **kwargs)
            
            logger.info(f"✅ Tool {self.name} выполнен: {str(result)[:100]}")
            return result
            
        except Exception as e:
            logger.error(f"❌ Ошибка tool {self.name}: {e}")
            return {"error": str(e)}


# 🔥 ЗАГРУЗКА АЛИАСОВ ИЗ JSON (вместо хардкода)
def load_tool_aliases() -> Dict:
    """Загрузить маппинг алиасов из JSON файла"""
    try:
        aliases_path = os.path.join(os.path.dirname(__file__), 'aliases.json')
        with open(aliases_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"⚠️ Не удалось загрузить aliases.json: {e}")
        return {}


TOOL_ALIASES = load_tool_aliases()


def map_alias_to_tool(tool_name: str, params: Dict, request: str, all_tools: List = None) -> tuple:
    """
    🔥 НОВАЯ ВЕРСИЯ: Маппинг алиаса на реальный инструмент.
    1. Сначала ищем по keywords инструментов
    2. Затем по aliases.json (для совместимости)
    
    Возвращает: (tool_name, params) или (None, None) если не найдено
    """
    import re

    logger.debug(f"🔍 Маппинг: {tool_name} → ? (params={params})")

    tool_name_lower = tool_name.lower()

    # 🔥 ШАГ 1: Поиск по keywords инструментов (если all_tools передан)
    if all_tools:
        for tool in all_tools:
            # Проверяем наличие keywords
            tool_keywords = getattr(tool, 'keywords', [])
            if tool_keywords:
                for kw in tool_keywords:
                    kw_lower = kw.lower()
                    
                    # Точное совпадение
                    if kw_lower == tool_name_lower:
                        logger.debug(f"✅ Найдено совпадение по keyword: {kw} → {tool.name}")
                        return tool.name, params
                    
                    # Частичное совпадение (alias в tool_name или tool_name в alias)
                    if (kw_lower in tool_name_lower) or (tool_name_lower in kw_lower):
                        logger.debug(f"✅ Частичное совпадение: {kw} ~ {tool_name} → {tool.name}")
                        return tool.name, params

    # 🔥 ШАГ 2: Поиск по aliases.json (для совместимости)
    if not TOOL_ALIASES:
        return None, None

    # Проходим по всем инструментам в JSON
    for real_tool, alias_groups in TOOL_ALIASES.items():
        # Пропускаем не-dict значения (например, 'comment')
        if not isinstance(alias_groups, dict):
            continue

        for param_key, aliases in alias_groups.items():
            for alias in aliases:
                # ПРОВЕРЯЕМ: точное совпадение ИЛИ алиас в tool_name ИЛИ tool_name в алиасе
                if alias == tool_name_lower or (alias in tool_name_lower) or (tool_name_lower in alias):
                    logger.debug(f"✅ Найдено совпадение в aliases.json: {alias} → {real_tool} ({param_key})")

                    # 📁 ОТКРЫТИЕ ПРИЛОЖЕНИЙ
                    if real_tool == 'open_application':
                        if param_key == 'explorer':
                            return real_tool, {'app_name': 'explorer'}
                        elif param_key == 'блокнот':
                            return real_tool, {'app_name': 'блокнот'}
                        else:  # default
                            if 'app_name' in params:
                                return real_tool, params
                            elif 'program' in params:
                                prog = params.pop('program')
                                if 'notepad' in prog.lower():
                                    return real_tool, {'app_name': 'блокнот'}
                                elif 'explorer' in prog.lower():
                                    return real_tool, {'app_name': 'explorer'}
                                else:
                                    return real_tool, {'app_name': prog}
                            elif 'file_type' in params:
                                ft = params.pop('file_type')
                                if 'notepad' in ft.lower():
                                    return real_tool, {'app_name': 'блокнот'}
                                else:
                                    return real_tool, {'app_name': ft}
                            elif 'editor_type' in params:
                                et = params.pop('editor_type')
                                if 'notepad' in et.lower():
                                    return real_tool, {'app_name': 'блокнот'}
                                else:
                                    return real_tool, {'app_name': et}
                            else:
                                return real_tool, params

                    # ⌨️ ВВОД ТЕКСТА
                    elif real_tool == 'input_action':
                        if param_key == 'type_hello':
                            text_match = re.search(r'(привет|пока|тест|hello|test)', request.lower())
                            return real_tool, {'action': 'type', 'text': text_match.group(1) if text_match else 'привет'}
                        else:  # type_default
                            if 'text' in params:
                                return real_tool, {'action': 'type', 'text': params['text']}
                            else:
                                return real_tool, {'action': 'type', 'text': 'текст'}

                    # 🔥 ЗАКРЫТИЕ ОКОН
                    elif real_tool == 'close_window':
                        return real_tool, {'window_name': param_key}

                    # 🔥 ВОССТАНОВЛЕНИЕ ОКОН
                    elif real_tool == 'restore_window':
                        return real_tool, {'window_name': param_key}

                    # 💾 СОХРАНЕНИЕ
                    elif real_tool == 'save_dialog':
                        return real_tool, {'action': param_key}

                    # 🗑️ ОЧИСТКА КОРЗИНЫ
                    elif real_tool == 'clear_recycle_bin':
                        return real_tool, params

                    # Остальные инструменты
                    else:
                        return real_tool, params

    return None, None


class AgentPlanner:
    """
    Планировщик задач агента.
    Преобразует запрос пользователя в JSON-план действий.
    """
    
    def __init__(self, config: Dict):
        self.config = config
        self.tools: List[Tool] = []
        self.llm_client: Optional[AsyncOpenAI] = None  # Асинхронный клиент

        # Модели
        self.primary_model = config.get('llm', {}).get('primary_model', 'jarvis-7b-fast:latest')
        self.backup_model = config.get('llm', {}).get('backup_model', 'jarvis-7b-fast:latest')
        self.heavy_model = config.get('llm', {}).get('heavy_model', 'jarvis-7b-fast:latest')

        # RAG контекст
        self.rag_context = None

        # Системный промпт
        self.system_prompt = self._build_system_prompt()

        logger.info("🧠 AgentPlanner инициализирован")
    
    def set_rag_context(self, rag_context: RAGContextManager):
        """Установить RAG контекст"""
        self.rag_context = rag_context
        logger.info("🧠 RAG контекст подключён")
    
    def _build_system_prompt(self) -> str:
        """
        🔥 АВТО-ГЕНЕРАЦИЯ системного промпта из examples и keywords инструментов.
        """
        import json
        
        prompt = """
Ты MONO — ИИ-агент для управления Windows. Отвечай ТОЛЬКО JSON: {"plan": [{"tool": "name", "params": {}}], "comment": ""}

ПРАВИЛА:
1. "открой [приложение]" → open_application(app_name="...")
2. "закрой [окно]" → close_window(window_name="...") — ЗАКРЫВАЕТ приложение
3. "напиши/введи [текст]" → input_action(action="type", text="...")
4. "сохрани" → save_file()
5. "закрой его/это" → close_window(window_name=последнее_окно)
6. "разверни/восстанови [окно]" → restore_window(window_name="...") — РАЗВОРАЧИВАЕТ из панели задач
7. "сверни [окно]" → minimize_window(window_name="...") — СВЁРТЫВАЕТ в панель задач
8. "переключись на вкладку [название]" → chrome_tabs(action="switch", query="[название]") — ПЕРЕКЛЮЧАЕТ вкладку Chrome
9. "покажи вкладки/какие вкладки открыты" → chrome_tabs(action="list") — ПОКАЗАТЬ список вкладок
10. "открой сайт [URL]" → chrome_tabs(action="navigate", url="[URL]") — ОТКРЫТЬ сайт в текущей вкладке
11. "открой новую вкладку" → chrome_tabs(action="new") — ОТКРЫТЬ новую пустую вкладку
12. "открой новую вкладку с [сайт]" → chrome_tabs(action="new", url="https://[сайт].com") — ОТКРЫТЬ новую вкладку с сайтом
13. "запусти хром" → chrome_launcher(action="start", browser="chrome") — ЗАПУСТИТЬ Chrome с отладкой
14. "очисти корзину" → clear_recycle_bin() — ОЧИСТИТЬ корзину Windows

ВАЖНО для сайтов: youtube → https://youtube.com, vk → https://vk.com, telegram → https://telegram.org, google → https://google.com

БРАУЗЕР (Chrome с отладкой):
- "какие вкладки открыты?" → chrome_tabs(action="list")
- "что у меня открыто?" → chrome_tabs(action="list")
- "переключись на вкладку [название]" → chrome_tabs(action="switch", query="[название]")
- "открой новую вкладку" → chrome_tabs(action="new")
- "открой новую вкладку с [сайт]" → chrome_tabs(action="new", url="https://[сайт]")
- "открой [сайт]" → chrome_tabs(action="navigate", url="https://[сайт]") — в ТЕКУЩЕЙ вкладке
- "открой в текущей вкладке [сайт]" → chrome_tabs(action="navigate", url="https://[сайт]")
- "закрой вкладку [номер]" → chrome_tabs(action="close", tab_index=[номер])
- "запусти chrome" → chrome_launcher(action="start", browser="chrome")

ВАЖНО: Если Chrome уже запущен — НЕ запускай новый, используй chrome_tabs!

АВТОМАТИЧЕСКИЙ ЗАПУСК:
Если просят открыть вкладку/youtube/vk/музыку, а Chrome не запущен:
1. Сначала: chrome_launcher(action="start", browser="chrome", url="https://...")
2. Затем: chrome_tabs(action="switch", query="...")

ВАЖНО: Chrome запускается с --remote-debugging-port=9222 автоматически!

НЕЛЬЗЯ: выдумывать tools, отвечать без JSON.

ПРИМЕРЫ:
"открой блокнот" → {"plan": [{"tool": "open_application", "params": {"app_name": "блокнот"}}]}
"открой проводник" → {"plan": [{"tool": "open_application", "params": {"app_name": "explorer"}}]}
"закрой блокнот" → {"plan": [{"tool": "close_window", "params": {"window_name": "блокнот"}}]}
"напиши привет" → {"plan": [{"tool": "input_action", "params": {"action": "type", "text": "привет"}}]}
"сохрани" → {"plan": [{"tool": "save_file", "params": {}}]}
"разверни проводник" → {"plan": [{"tool": "restore_window", "params": {"window_name": "проводник"}}]}
"сверни хром" → {"plan": [{"tool": "minimize_window", "params": {"window_name": "chrome"}}]}
"переключись на вкладку музыка" → {"plan": [{"tool": "chrome_tabs", "params": {"action": "switch", "query": "музыка"}}]}
"покажи вкладки" → {"plan": [{"tool": "chrome_tabs", "params": {"action": "list"}}]}
""".strip()

        # 🔥 Авто-генерация примеров из examples инструментов
        examples_added = set()  # Для уникальности
        
        # Сначала добавляем примеры из tools.examples
        for tool in self.tools:
            # Проверяем наличие examples (может не быть для обёрнутых tools)
            if hasattr(tool, 'examples') and tool.examples:
                for example in tool.examples:
                    if isinstance(example, dict) and 'request' in example and 'plan' in example:
                        example_key = example['request']
                        if example_key not in examples_added:
                            prompt += f'\n"{example_key}" → {json.dumps(example["plan"])}'
                            examples_added.add(example_key)
        
        # 🔥 Если примеров мало (< 10), добавляем из keywords
        if len(examples_added) < 15:
            for tool in self.tools:
                # Проверяем наличие keywords
                if hasattr(tool, 'keywords') and tool.keywords:
                    # Берём первый keyword как пример
                    kw = tool.keywords[0] if tool.keywords else None
                    if kw and kw not in examples_added:
                        # Формируем простой пример
                        prompt += f'\n"{kw}" → {{"plan": [{{"tool": "{tool.name}", "params": {{}}}}]}}'
                        examples_added.add(kw)
                        
                        if len(examples_added) >= 25:  # Максимум 25 примеров
                            break

        return prompt

    def _filter_tools_by_request(self, user_request: str) -> List[Tool]:
        """
        🔥 НОВАЯ ВЕРСИЯ: Фильтрация на основе keywords из инструментов.
        Использует ранжирование по релевантности.
        """
        import time
        t0 = time.time()

        request_lower = user_request.lower()
        
        # 🔥 Словарь для ранжирования: tool -> score
        tool_scores = {}

        # Проходим по всем инструментам и ищем совпадения по keywords
        for tool in self.tools:
            score = 0
            
            # Проверяем keywords инструмента (если есть)
            tool_keywords = getattr(tool, 'keywords', [])
            if tool_keywords:
                for kw in tool_keywords:
                    kw_lower = kw.lower()
                    
                    # Точное совпадение (наибольший приоритет)
                    if kw_lower == request_lower:
                        score += 100
                    
                    # Ключевое слово полностью в запросе
                    elif kw_lower in request_lower:
                        score += 10
                    
                    # Запрос в ключевом слове (частичное совпадение)
                    elif request_lower in kw_lower:
                        score += 5
                    
                    # Совпадение части слова (для коротких запросов)
                    elif len(kw_lower) > 3 and len(request_lower) > 3:
                        # Проверяем совпадение первых символов
                        if kw_lower[:4] == request_lower[:4]:
                            score += 2
            
            if score > 0:
                tool_scores[tool] = score

        # Если ничего не найдено — возвращаем все tools (сложный запрос)
        if not tool_scores:
            logger.debug(f"⏱️ _filter_tools_by_request: {time.time() - t0:.3f} сек (нет совпадений, возвращаем все)")
            return self.tools[:15]  # Возвращаем первые 15 для сложных запросов

        # 🔥 Сортируем по score и берём топ-5
        sorted_tools = sorted(tool_scores.items(), key=lambda x: x[1], reverse=True)
        
        # Берём топ-5, но минимум 1
        top_tools = [tool for tool, score in sorted_tools[:5]]
        
        t1 = time.time()
        logger.debug(f"⏱️ _filter_tools_by_request: {t1 - t0:.3f} сек (найдено {len(top_tools)} tools из {len(tool_scores)})")
        
        return top_tools

    def register_tool(self, tool: Tool):
        """Регистрация инструмента"""
        self.tools.append(tool)
        # 🔥 Проверяем наличие keywords (может не быть для обёрнутых tools)
        keywords = getattr(tool, 'keywords', 'N/A')
        logger.debug(f"🔌 Зарегистрирован tool: {tool.name} (keywords: {keywords})")

    def get_tool(self, name: str) -> Optional[Tool]:
        """Получить инструмент по имени"""
        for tool in self.tools:
            if tool.name == name:
                return tool
        return None
    
    def _get_llm_client(self) -> AsyncOpenAI:
        """Получение асинхронного LLM клиента (ленивая инициализация)"""
        if self.llm_client is None:
            base_url = self.config.get('llm', {}).get('base_url', 'http://localhost:11434/v1')
            api_key = self.config.get('llm', {}).get('api_key', 'ollama')

            # Создаём асинхронный HTTP клиент
            http_client = httpx.AsyncClient(
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
                timeout=httpx.Timeout(120.0)
            )

            self.llm_client = AsyncOpenAI(
                base_url=base_url,
                api_key=api_key,
                http_client=http_client
            )

            logger.info(f"✅ Асинхронный LLM клиент подключён: {base_url}")

        return self.llm_client
    
    async def plan(self, user_request: str, conversation_history: Optional[List[Dict]] = None, use_backup_model: bool = False) -> Optional[Dict]:
        """
        Составление плана действий.

        Args:
            user_request: Запрос пользователя
            conversation_history: История диалога (опционально)
            use_backup_model: Если True — использовать backup модель вместо primary

        Returns:
            План (список действий) или None
        """
        import time
        t_start = time.time()
        
        client = self._get_llm_client()

        # 🔥 ВЫБОР МОДЕЛИ: короткие → 3B (скорость), сложные → 7B (точность)
        request_words = len(user_request.split())

        # Если use_backup_model=True — используем backup модель
        if use_backup_model:
            current_model = self.backup_model
            logger.info(f"🔄 Повторный запрос с {self.backup_model}")
        elif request_words <= 8:  # 🔥 Увеличено с 5 до 8 слов для 3B
            current_model = self.primary_model  # 3B - быстрая модель
            logger.info(f"⚡ Короткий запрос ({request_words} слов) → {self.primary_model}")
        else:
            current_model = self.backup_model  # 7B - для сложных задач
            logger.info(f"🧠 Длинный запрос ({request_words} слов) → {self.backup_model}")

        # 🔥 ЛЕНИВАЯ ФИЛЬТРАЦИЯ TOOLS
        tools_to_send = self._filter_tools_by_request(user_request)
        logger.info(f"📦 Tools в запросе: {len(tools_to_send)} (было {len(self.tools)})")

        # 🔥 RAG: Получаем контекст ТОЛЬКО для длинных запросов (>10 слов)
        rag_context_str = ""
        if self.rag_context and request_words > 10:  # 🔥 Увеличено с 7 до 10
            context = await self.rag_context.get_context_for_request(user_request)
            rag_context_str = self.rag_context.format_context_for_llm(context)

        # Формируем сообщения с RAG контекстом
        system_message = self.system_prompt

        if rag_context_str:
            system_message += f"\n\n{rag_context_str}"

        messages = [
            {"role": "system", "content": system_message},
        ]

        # 🔥 ДОБАВЛЯЕМ ИСТОРИЮ (если есть) — ТОЛЬКО ПОСЛЕДНИЕ 5 СООБЩЕНИЙ
        if conversation_history:
            limited_history = conversation_history[-5:]  # Оставляем только последние 5
            messages.extend(limited_history)

        messages.append({"role": "user", "content": user_request})

        # 🔥 ОТФИЛЬТРОВАННЫЕ инструменты
        tools = [tool.to_openai_format() for tool in tools_to_send]

        t_before_llm = time.time()
        logger.info(f"⏱️ Подготовка к LLM заняла: {t_before_llm - t_start:.2f} сек")

        try:
            logger.info(f"🤖 Планирование: {user_request[:100]}...")
            logger.info(f"📡 Модель: {current_model}")
            logger.info(f"🔧 Tools доступно: {len(tools)}")
            logger.info("⏳ Отправка запроса к LLM...")

            # 🔥 ДИНАМИЧЕСКИЙ max_tokens: короткие запросы → 128, средние → 256, длинные → 1024
            if request_words <= 5:
                dynamic_max_tokens = 128  # 🔥 Уменьшено с 256 для скорости
            elif request_words <= 10:
                dynamic_max_tokens = 256
            else:
                dynamic_max_tokens = self.config.get('llm', {}).get('max_tokens', 1024)

            # Асинхронный запрос к LLM
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=current_model,
                    messages=messages,
                    tools=tools if tools else None,
                    tool_choice="auto" if tools else None,
                    max_tokens=dynamic_max_tokens,
                    temperature=self.config.get('llm', {}).get('temperature', 0.7),
                ),
                timeout=60.0  # Ждём максимум 60 секунд
            )

            t_after_llm = time.time()
            logger.info(f"⏱️ Запрос к LLM занял: {t_after_llm - t_before_llm:.2f} сек")

            logger.info("✅ Ответ LLM получен")

            choice = response.choices[0]

            # Логирование сырого ответа (INFO уровень для отладки)
            raw_content = choice.message.content[:500] if choice.message.content else 'None'
            raw_tool_calls = str(choice.message.tool_calls)[:500] if choice.message.tool_calls else 'None'
            logger.info(f"📝 Сырой ответ LLM: content={raw_content}, tool_calls={raw_tool_calls}")

            # Если LLM вернул tool calls
            if choice.message.tool_calls:
                plan = []
                for tool_call in choice.message.tool_calls:
                    plan.append({
                        "tool": tool_call.function.name,
                        "params": json.loads(tool_call.function.arguments) if tool_call.function.arguments else {}
                    })

                logger.info(f"📋 План составлен: {len(plan)} шагов")
                return {"plan": plan, "comment": choice.message.content or ""}

            # Если LLM вернул просто текст (парсим JSON)
            content = choice.message.content.strip()

            # Пытаемся найти JSON в ответе
            import re
            result = None
            
            # Сохраняем запрос для исправления ошибок LLM
            request = user_request

            # Сначала ищем JSON в markdown блоках
            markdown_json = re.search(r'```(?:json)?\s*\{[\s\S]*?\}\s*```', content)
            if markdown_json:
                json_str = markdown_json.group()
                # Очищаем от markdown
                json_str = re.sub(r'```(?:json)?\s*', '', json_str)
                json_str = re.sub(r'\s*```$', '', json_str)
                try:
                    result = json.loads(json_str)
                    logger.info(f"📋 План извлечён из markdown JSON")
                except:
                    pass

            # Затем ищем обычный JSON
            if result is None:
                json_match = re.search(r'\{[\s\S]*\}', content)
                if json_match:
                    json_str = json_match.group()
                    # Заменяем русские кавычки на обычные
                    json_str = json_str.replace('«', '"').replace('»', '"')
                    json_str = json_str.replace('"', '"').replace('"', '"')
                    # Удаляем комментарии // ... до конца строки (невалидный JSON)
                    json_str = re.sub(r'//.*$', '', json_str, flags=re.MULTILINE)
                    # Удаляем комментарии /* ... */ (невалидный JSON)
                    json_str = re.sub(r'/\*.*?\*/', '', json_str, flags=re.DOTALL)
                    # Исправляем JSON без кавычек для строковых значений (e.g., {"name": describe_screen})
                    json_str = re.sub(r':\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*([,}])', r': "\1"\2', json_str)
                    try:
                        result = json.loads(json_str)
                        logger.info(f"📋 План извлечён из текста")
                    except Exception as e:
                        logger.warning(f"⚠️ Ошибка парсинга JSON: {e}")
                        logger.warning(f"   JSON после очистки: {json_str[:200]}")
                        
                        # 🔥 ПЫТАЕМСЯ ИЗВЛЕЧЬ НЕСКОЛЬКО JSON-ОБЪЕКТОВ (если LLM вернул несколько)
                        # Ищем все JSON-объекты в content (поддерживаем вложенные структуры)
                        json_objects = re.findall(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', content)
                        if len(json_objects) > 1:
                            logger.info(f"📋 Найдено {len(json_objects)} JSON-объектов, пытаюсь распарсить каждый...")
                            parsed_tools = []
                            for json_obj in json_objects:
                                try:
                                    tool_data = json.loads(json_obj)
                                    # Поддерживаем форматы: {"name": "...", "arguments": {...}} или {"tool": "...", "params": {...}}
                                    if "name" in tool_data:
                                        parsed_tools.append({
                                            "tool": tool_data["name"],
                                            "params": tool_data.get("arguments", {})
                                        })
                                    elif "tool" in tool_data:
                                        parsed_tools.append(tool_data)
                                except Exception as parse_err:
                                    logger.warning(f"   ⚠️ Не удалось распарсить JSON: {parse_err}")
                            
                            if parsed_tools:
                                logger.info(f"✅ Успешно распарсено {len(parsed_tools)} инструментов")
                                result = {"plan": parsed_tools, "comment": ""}
                        else:
                            pass
            
            # 🔥 ЕСЛИ МОДЕЛЬ ВЕРНУЛА ПРОСТО СЛОВО ("Выполнено", "Готово") — КОНВЕРТИРУЕМ В ПЛАН
            if result is None and content.strip() not in ['', 'None']:
                # 🔥 КОМАНДЫ СОХРАНЕНИЯ С ИМЕНЕМ ФАЙЛА ("в поле имя файла напиши X")
                import re
                # 🔥 ИСПРАВЛЕНИЕ: поддерживаем опечатку "в после" и извлекаем только имя файла
                filename_match = re.search(r'(?:в поле имя файла напиши|в после имя файла напиши|сохрани как|имя файла)\s+(.+)', request.lower())
                if filename_match:
                    filename = filename_match.group(1).strip()
                    # 🔥 Убираем лишние слова если LLM добавил "напиши"
                    if filename.startswith('напиши '):
                        filename = filename[7:].strip()
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'имя файла {filename}' → конвертирую в save_dialog (type_filename)")
                    result = {
                        "plan": [{"tool": "save_dialog", "params": {"action": "type_filename", "filename": filename}}],
                        "comment": ""
                    }
                # 🔥 КОМАНДЫ НАЖАТИЯ КНОПКИ ("нажми сохранить", "нажми не сохранять")
                elif 'нажми' in request.lower():
                    if 'сохран' in request.lower():
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'нажми сохранить' → конвертирую в save_dialog")
                        result = {
                            "plan": [{"tool": "save_dialog", "params": {"action": "save"}}],
                            "comment": ""
                        }
                    elif 'не сохран' in request.lower():
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'нажми не сохранять' → конвертирую в save_dialog")
                        result = {
                            "plan": [{"tool": "save_dialog", "params": {"action": "dont_save"}}],
                            "comment": ""
                        }
                    elif 'отмена' in request.lower() or 'esc' in request.lower():
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'нажми отмена' → конвертирую в save_dialog")
                        result = {
                            "plan": [{"tool": "save_dialog", "params": {"action": "cancel"}}],
                            "comment": ""
                        }
                # 🔥 КОМАНДЫ ПОДТВЕРЖДЕНИЯ ЗАМЕНЫ ФАЙЛА ("да", "нет")
                elif request.lower() in ['да', 'yes', 'замени', 'заменить', 'да замени']:
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'да' → конвертирую в save_dialog (save)")
                    result = {
                        "plan": [{"tool": "save_dialog", "params": {"action": "save"}}],
                        "comment": ""
                    }
                elif request.lower() in ['нет', 'no', 'не надо', 'отмена']:
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'нет' → конвертирую в save_dialog (cancel)")
                    result = {
                        "plan": [{"tool": "save_dialog", "params": {"action": "cancel"}}],
                        "comment": ""
                    }
                # 🔥 КОМАНДЫ СОХРАНЕНИЯ (после обнаружения диалога)
                elif request.lower() in ['сохранить', 'save', 'да', 'yes', 'теперь сохрани', 'теперь сохран']:
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'сохранить' → конвертирую в save_dialog")
                    result = {
                        "plan": [{"tool": "save_dialog", "params": {"action": "save"}}],
                        "comment": ""
                    }
                elif request.lower() in ['не сохранять', 'не сохраняй', 'нет', 'dont_save', 'no']:
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'не сохранять' → конвертирую в save_dialog")
                    result = {
                        "plan": [{"tool": "save_dialog", "params": {"action": "dont_save"}}],
                        "comment": ""
                    }
                elif request.lower() in ['отмена', 'cancel', 'esc']:
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'отмена' → конвертирую в save_dialog")
                    result = {
                        "plan": [{"tool": "save_dialog", "params": {"action": "cancel"}}],
                        "comment": ""
                    }
                # 🔥 КОМАНДЫ ЗАКРЫТИЯ (ПРОВЕРЯЕМ ПЕРЕД "сверни", чтобы не путать)
                elif 'закрой' in request.lower() or 'закройте' in request.lower():
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'закрой' → конвертирую в close_window")
                    # 🔥 ПРОВЕРКА: есть ли контекст последнего окна?
                    from tools.system import get_last_window
                    last_win = get_last_window()
                    window_to_close = last_win if last_win else 'блокнот'
                    logger.warning(f"🔧 'закрой' → использую окно: {window_to_close}")
                    result = {
                        "plan": [{"tool": "close_window", "params": {"window_name": window_to_close}}],
                        "comment": ""
                    }
                # 🔥 КОМАНДЫ ОТКРЫТИЯ
                elif 'открой' in request.lower() or 'откройте' in request.lower():
                    # 🔥 ПРОВЕРКА: если "открой файл X" — используем open_file
                    if 'файл' in request.lower():
                        # Извлекаем имя файла после "файл"
                        import re
                        match = re.search(r'файл\s+(\S+)', request.lower())
                        filename = match.group(1) if match else 'файл'
                        logger.warning(f"🔧 Запрос 'открой файл {filename}' → использую open_file")
                        result = {
                            "plan": [{"tool": "open_file", "params": {"path": filename}}],
                            "comment": ""
                        }
                    # 🔥 ПРОВЕРКА: определяем приложение из запроса
                    elif 'проводник' in request.lower() or 'explorer' in request.lower():
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'открой проводник' → конвертирую в open_application(explorer)")
                        result = {
                            "plan": [{"tool": "open_application", "params": {"app_name": "explorer"}}],
                            "comment": ""
                        }
                    elif 'блокнот' in request.lower():
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'открой блокнот' → конвертирую в open_application(блокнот)")
                        result = {
                            "plan": [{"tool": "open_application", "params": {"app_name": "блокнот"}}],
                            "comment": ""
                        }
                    elif 'браузер' in request.lower() or 'хром' in request.lower():
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'открой браузер' → конвертирую в open_application(хром)")
                        result = {
                            "plan": [{"tool": "open_application", "params": {"app_name": "хром"}}],
                            "comment": ""
                        }
                    else:
                        logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'открой' → конвертирую в open_application(блокнот)")
                        result = {
                            "plan": [{"tool": "open_application", "params": {"app_name": "блокнот"}}],
                            "comment": ""
                        }
                # 🔥 КОМАНДЫ РАЗВЁРТЫВАНИЯ/ВОССТАНОВЛЕНИЯ
                elif 'разверни' in request.lower() or 'разверните' in request.lower() or 'восстанови' in request.lower():
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'разверни' → конвертирую в restore_window")
                    # Определяем окно из запроса
                    if 'проводник' in request.lower() or 'explorer' in request.lower():
                        window_name = 'проводник'
                    elif 'блокнот' in request.lower():
                        window_name = 'блокнот'
                    elif 'браузер' in request.lower() or 'хром' in request.lower():
                        window_name = 'chrome'
                    else:
                        # Берём последнее окно
                        from tools.system import get_last_window
                        window_name = get_last_window() or 'проводник'
                    logger.warning(f"🔧 'разверни' → использую окно: {window_name}")
                    result = {
                        "plan": [{"tool": "restore_window", "params": {"window_name": window_name}}],
                        "comment": ""
                    }
                # 🔥 КОМАНДЫ СВЁРТЫВАНИЯ
                elif 'сверни' in request.lower() or 'сверните' in request.lower():
                    logger.warning(f"⚠️ Модель вернула '{content.strip()}' вместо JSON для 'сверни' → конвертирую в minimize_window")
                    # Определяем окно из запроса
                    if 'проводник' in request.lower() or 'explorer' in request.lower():
                        window_name = 'проводник'
                    elif 'блокнот' in request.lower():
                        window_name = 'блокнот'
                    elif 'хром' in request.lower() or 'chrome' in request.lower() or 'браузер' in request.lower():
                        window_name = 'chrome'
                    elif 'edge' in request.lower():
                        window_name = 'edge'
                    elif 'telegram' in request.lower():
                        window_name = 'telegram'
                    elif 'vscode' in request.lower() or 'code' in request.lower():
                        window_name = 'vscode'
                    else:
                        # Берём последнее активное окно
                        from tools.system import get_last_window
                        window_name = get_last_window()
                        if not window_name:
                            # Если контекста нет — берём активное окно прямо сейчас
                            import pygetwindow as gw
                            active = gw.getActiveWindow()
                            window_name = active.title if active else 'активное окно'
                    logger.warning(f"🔧 'сверни' → использую окно: {window_name}")
                    result = {
                        "plan": [{"tool": "minimize_window", "params": {"window_name": window_name}}],
                        "comment": ""
                    }

            # Если результат содержит 'tool' и 'params' но нет 'plan' — оборачиваем в план
            if result is not None and isinstance(result, dict):
                # 🔥 LLM вернул {"tool_call": {"type": ..., "arguments": ...}}
                if 'tool_call' in result and isinstance(result['tool_call'], dict):
                    tool_call = result['tool_call']
                    if 'type' in tool_call and 'arguments' in tool_call:
                        logger.info(f"📋 LLM вернул tool_call формат, конвертирую")
                        result = {
                            "plan": [{"tool": tool_call['type'], "params": tool_call['arguments']}],
                            "comment": result.get('comment', '')
                        }

                # 🔥 LLM вернул {"function": ..., "arguments": ...}
                if 'function' in result and 'arguments' in result and 'plan' not in result:
                    logger.info(f"📋 LLM вернул function формат, конвертирую")
                    result = {
                        "plan": [{"tool": result['function'], "params": result['arguments']}],
                        "comment": result.get('comment', '')
                    }

                # 🔥 LLM вернул {"tool": ..., "arguments": ...} вместо {"tool": ..., "params": ...}
                if 'tool' in result and 'arguments' in result and 'plan' not in result:
                    logger.info(f"📋 LLM вернул OpenAI Tool Call формат (arguments), конвертирую")
                    result = {
                        "plan": [{"tool": result['tool'], "params": result['arguments']}],
                        "comment": result.get('comment', '')
                    }

                # 🔥 LLM вернул {"name": ..., "arguments": ...} — OpenAI Tool Call
                if 'name' in result and 'arguments' in result and 'plan' not in result:
                    logger.info(f"📋 LLM вернул OpenAI Tool Call формат (name), конвертирую")

                    # 🔥 ПРОВЕРЯЕМ АЛИАСЫ для имени инструмента
                    tool_name = result['name']
                    tool_args = result['arguments']

                    mapped_tool, mapped_params = map_alias_to_tool(tool_name, tool_args, user_request, self.tools)
                    if mapped_tool:
                        logger.info(f"✅ Алиас распознан: {tool_name} → {mapped_tool}")
                        tool_name = mapped_tool
                        tool_args = mapped_params

                    result = {
                        "plan": [{"tool": tool_name, "params": tool_args}],
                        "comment": result.get('comment', '')
                    }

                # 🔥 LLM вернул {"function-name": ..., "arguments": ...} — альтернативный формат
                if 'function-name' in result and 'arguments' in result and 'plan' not in result:
                    logger.info(f"📋 LLM вернул формат (function-name), конвертирую")
                    # Маппинг function-name на tool
                    func_name = result['function-name']
                    args = result['arguments']
                    
                    # Определяем tool по function-name
                    if func_name == 'write_to_active_window' or func_name == 'type_text':
                        tool_name = 'input_action'
                        params = {'action': 'type', 'text': args.get('text', '')}
                    elif func_name == 'open_app':
                        tool_name = 'open_application'
                        params = {'app_name': args.get('app_name', '')}
                    else:
                        # Пытаемся угадать по названию
                        tool_name = func_name
                        params = args
                    
                    result = {
                        "plan": [{"tool": tool_name, "params": params}],
                        "comment": result.get('comment', '')
                    }

                # 🔥 LLM вернул {"type": ..., "action": ...} — упрощённый формат
                if 'type' in result and 'action' in result and 'plan' not in result and 'tool' not in result:
                    logger.info(f"📋 LLM вернул упрощённый формат (type/action), конвертирую")
                    # Извлекаем только action, остальные параметры если есть
                    params = {"action": result['action']}
                    # Добавляем filename если есть
                    if 'filename' in result:
                        params['filename'] = result['filename']
                    result = {
                        "plan": [{"tool": result['type'], "params": params}],
                        "comment": result.get('comment', '')
                    }

                # 🔥 LLM вернул только параметры (например, {"window_name": ""}) — определяем инструмент из запроса
                if 'plan' not in result and 'tool' not in result and 'function' not in result and 'name' not in result:
                    if 'закрой' in request.lower() or 'закройте' in request.lower() or 'закр' in request.lower():
                        logger.info(f"📋 LLM вернул только параметры для 'закрой', добавляю close_window")
                        result = {
                            "plan": [{"tool": "close_window", "params": result}],
                            "comment": result.get('comment', '')
                        }
                    elif 'открой' in request.lower() or 'откройте' in request.lower():
                        logger.info(f"📋 LLM вернул только параметры для 'открой', добавляю open_application")
                        result = {
                            "plan": [{"tool": "open_application", "params": result}],
                            "comment": result.get('comment', '')
                        }

                if 'tool' in result and 'params' in result and 'plan' not in result:
                    logger.info(f"📋 LLM вернул один tool, оборачиваю в план")

                    # Исправляем ошибки LLM
                    params = result['params']
                    tool_name = result['tool']

                    # 🔥 ПРИНУДИТЕЛЬНОЕ ИСПРАВЛЕНИЕ: если в запросе "закрой", а LLM отправил не close_window
                    if 'закрой' in request.lower() or 'закройте' in request.lower() or 'закр' in request.lower():
                        if tool_name != 'close_window':
                            logger.warning(f"⚠️ КРИТИЧЕСКАЯ ОШИБКА LLM: пользователь просит ЗАКРЫТЬ, а LLM отправил {tool_name} → принудительно меняю на close_window")
                            tool_name = 'close_window'
                            params = {'window_name': ''}  # Сбрасываем параметры

                        # 🔥 Если close_window без window_name — пытаемся определить из запроса
                        if tool_name == 'close_window' and ('window_name' not in params or not params.get('window_name')):
                            # 🔥 ИСПРАВЛЕНИЕ: "закрой его" = закрыть последнее приложение
                            if 'его' in request.lower() or 'её' in request.lower() or 'это' in request.lower():
                                # Пробуем получить последнее окно из контекста
                                from tools.system import get_last_window
                                last_win = get_last_window()
                                if last_win:
                                    logger.warning(f"🔧 'закрой его' → использую последнее окно: {last_win}")
                                    params['window_name'] = last_win
                                else:
                                    logger.warning(f"🔧 'закрой его' → контекст пуст, ставлю 'блокнот'")
                                    params['window_name'] = 'блокнот'
                            elif 'проводник' in request.lower() or 'explorer' in request.lower():
                                logger.warning(f"🔧 close_window без window_name → ставлю 'проводник'")
                                params['window_name'] = 'проводник'
                            elif 'блокнот' in request.lower():
                                logger.warning(f"🔧 close_window без window_name → ставлю 'блокнот'")
                                params['window_name'] = 'блокнот'
                            elif 'браузер' in request.lower() or 'хром' in request.lower():
                                logger.warning(f"🔧 close_window без window_name → ставлю 'chrome'")
                                params['window_name'] = 'chrome'

                        # 🔥 Если window_name всё ещё пустой — используем "блокнот" по умолчанию (чаще всего это он)
                        if tool_name == 'close_window' and ('window_name' not in params or not params.get('window_name')):
                            logger.warning(f"🔧 close_window без window_name → ставлю 'блокнот' по умолчанию")
                            params['window_name'] = 'блокнот'

                    # Исправляем open_application
                    if tool_name == 'open_application' and 'app_name' in params:
                        app_name = params['app_name'].lower()
                        if 'блокнот' in request.lower() and app_name in ['vscode', 'notepad', 'code', 'notepad++', 'notepad plus']:
                            logger.warning(f"⚠️ LLM ошибся: пользователь просил 'блокнот', а LLM отправил '{app_name}' → исправляю на 'блокнот'")
                            params['app_name'] = 'блокнот'
                        elif 'хром' in request.lower() and app_name in ['chrome', 'browser']:
                            logger.warning(f"⚠️ LLM ошибся: пользователь просил 'хром', а LLM отправил '{app_name}' → исправляю на 'хром'")

                    # 🔥 ПОСТ-ОБРАБОТКА: если chrome_tabs + action="new" без url, но в запросе есть "с [сайт]" — добавляем url
                    if tool_name == 'chrome_tabs' and params.get('action') == 'new' and 'url' not in params:
                        # Ищем паттерн "открой новую вкладку с [сайт]" или "вкладку с [сайт]"
                        import re
                        match = re.search(r'вкладку\s+с\s+([a-zA-Zа-яА-Я0-9_-]+)', request.lower())
                        if match:
                            site_name = match.group(1).strip()
                            # Пропускаем если это просто слово "ю" или другое короткое
                            if len(site_name) > 1:
                                # Формируем URL
                                url = f"https://{site_name}.com"
                                # Популярные домены
                                if site_name in ['youtube', 'ютуб', 'ютубе']:
                                    url = "https://youtube.com"
                                elif site_name in ['vk', 'вк', 'вконтакте']:
                                    url = "https://vk.com"
                                elif site_name in ['telegram', 'телеграм', 'тг']:
                                    url = "https://telegram.org"
                                elif site_name in ['google', 'гугл', 'googlecom']:
                                    url = "https://google.com"
                                elif site_name in ['deepseek', 'deepseekcom']:
                                    url = "https://deepseek.com"
                                elif site_name in ['github', 'гитхаб']:
                                    url = "https://github.com"
                                
                                params['url'] = url
                                logger.warning(f"🔧 ПОСТ-ОБРАБОТКА: добавлен url='{url}' из запроса (было action='new' без url)")

                    # 🔥 ПОСТ-ОБРАБОТКА: если chrome_launcher + action="start" + url, но Chrome уже запущен — конвертируем в chrome_tabs navigate
                    if tool_name == 'chrome_launcher' and params.get('action') == 'start' and params.get('url'):
                        # Проверяем, запущен ли Chrome
                        try:
                            import requests
                            response = requests.get("http://127.0.0.1:9222", timeout=1)
                            if response.status_code == 200:
                                # Chrome запущен — конвертируем в chrome_tabs
                                url_val = params.get('url')
                                tool_name = 'chrome_tabs'
                                params = {'action': 'navigate', 'url': url_val}
                                logger.warning(f"🔧 ПОСТ-ОБРАБОТКА: Chrome уже запущен — конвертирую chrome_launcher в chrome_tabs(navigate, url={url_val})")
                        except:
                            pass
                    
                    # 🔥 ПОСТ-ОБРАБОТКА: если chrome_launcher + action="start" БЕЗ url и Chrome запущен — оставляем как есть (откроет новое окно)
                    # Это нужно для команд типа "открой хром", "запусти браузер"

                    # Исправляем close_window — если пользователь назвал окно, а LLM отправил другое
                    if tool_name == 'close_window' and 'window_name' in params:
                        window_name_val = params['window_name'].lower()
                        # Извлекаем названия окон из запроса
                        if 'блокнот' in request.lower() and window_name_val not in ['блокнот', 'notepad']:
                            logger.warning(f"⚠️ LLM ошибся: пользователь просил закрыть 'блокнот', а LLM отправил '{window_name_val}' → исправляю на 'блокнот'")
                            params['window_name'] = 'блокнот'
                        elif 'параметр' in request.lower() and 'параметр' not in window_name_val:
                            logger.warning(f"⚠️ LLM ошибся: пользователь просил закрыть параметры, а LLM отправил '{window_name_val}' → исправляю на 'параметры'")
                            params['window_name'] = 'параметры'

                    result = {
                        "plan": [{"tool": tool_name, "params": params}],
                        "comment": result.get('comment', '')
                    }

            # 🔥 ИСПРАВЛЕНИЕ ОШИБОК LLM ПОСЛЕ КОНВЕРТАЦИИ
            # Если result уже содержит plan, проверяем и исправляем ошибки
            if result is not None and isinstance(result, dict) and 'plan' in result:
                for step in result['plan']:
                    if isinstance(step, dict) and 'tool' in step and 'params' in step:
                        tool_name = step['tool']
                        params = step['params']
                        request_for_correction = user_request  # Используем user_request для исправлений

                        # 🔥 ИСПРАВЛЕНИЕ: close_window с пустыми параметрами — определяем последнее окно
                        if tool_name == 'close_window' and ('window_name' not in params or not params.get('window_name')):
                            logger.warning(f"⚠️ close_window без window_name → определяю последнее окно")
                            
                            # 🔥 КОНТЕКСТ: "закрой его", "закрой её", "закрой это"
                            pronouns = ['его', 'её', 'это', 'этот', 'эта', 'оно', 'они', 'их']
                            file_in_request = 'файл' in request_for_correction.lower()
                            has_pronoun = any(pron in request_for_correction.lower() for pron in pronouns)
                            
                            from tools.system import get_last_window
                            last_win = get_last_window()
                            
                            # 🔥 Если есть местоимение или "файл" — используем контекст
                            if has_pronoun or file_in_request:
                                if last_win:
                                    logger.warning(f"🔧 'Закрой его' → последнее окно: {last_win}")
                                    params['window_name'] = last_win
                                elif file_in_request:
                                    # Ищем имя файла в запросе
                                    import re
                                    file_match = re.search(r'файл\s+(\S+)', request_for_correction.lower())
                                    if file_match:
                                        filename = file_match.group(1)
                                        logger.warning(f"🔧 'Закрой файл {filename}' → окно: {filename}")
                                        params['window_name'] = filename
                                    else:
                                        params['window_name'] = ''
                                else:
                                    params['window_name'] = ''
                            elif last_win:
                                logger.warning(f"🔧 Последнее окно: {last_win}")
                                params['window_name'] = last_win
                            else:
                                logger.warning(f"🔧 Контекст пуст, ставлю 'блокнот'")
                                params['window_name'] = 'блокнот'

                        # 🔥 ИСПРАВЛЕНИЕ: LLM использует неправильные имена параметров
                        if tool_name == 'close_window' and 'window_title' in params:
                            logger.warning(f"⚠️ LLM использует window_title → исправляю на window_name")
                            params['window_name'] = params.pop('window_title')

                        # 🔥 ИСПРАВЛЕНИЕ: open_application — исправляем названия приложений
                        if tool_name == 'open_application' and 'app_name' in params:
                            app_name = params['app_name'].lower()
                            if 'блокнот' in request_for_correction.lower() and app_name in ['vscode', 'notepad', 'code', 'notepad++', 'notepad plus', 'blocknote']:
                                logger.warning(f"⚠️ LLM ошибся: пользователь просил 'блокнот', а LLM отправил '{app_name}' → исправляю на 'блокнот'")
                                params['app_name'] = 'блокнот'
                            elif 'хром' in request_for_correction.lower() and app_name in ['chrome', 'browser']:
                                logger.warning(f"⚠️ LLM ошибся: пользователь просил 'хром', а LLM отправил '{app_name}' → исправляю на 'хром'")
                                params['app_name'] = 'хром'

                        # 🔥 ИСПРАВЛЕНИЕ: close_window — исправляем названия окон
                        if tool_name == 'close_window' and 'window_name' in params:
                            window_name_val = params['window_name'].lower()
                            
                            if 'блокнот' in request_for_correction.lower() and window_name_val not in ['блокнот', 'notepad']:
                                logger.warning(f"⚠️ LLM ошибся: пользователь просил закрыть 'блокнот', а LLM отправил '{window_name_val}' → исправляю на 'блокнот'")
                                params['window_name'] = 'блокнот'
                            
                            if 'параметр' in request.lower() and 'параметр' not in window_name_val:
                                logger.warning(f"⚠️ LLM ошибся: пользователь просил закрыть параметры, а LLM отправил '{window_name_val}' → исправляю на 'параметры'")
                                params['window_name'] = 'параметры'
                            
                            if 'проводник' in request.lower() and window_name_val not in ['проводник', 'explorer']:
                                logger.warning(f"⚠️ LLM ошибся: пользователь просил закрыть 'проводник', а LLM отправил '{window_name_val}' → исправляю на 'проводник'")
                                params['window_name'] = 'проводник'
                            
                            if 'хром' in request.lower() and window_name_val not in ['хром', 'chrome', 'google chrome']:
                                logger.warning(f"⚠️ LLM ошибся: пользователь просил закрыть 'хром', а LLM отправил '{window_name_val}' → исправляю на 'хром'")
                                params['window_name'] = 'хром'

                    # 🔥 ПРИНУДИТЕЛЬНОЕ ИСПРАВЛЕНИЕ: если в запросе "свёрнутый" или "разверни", используем restore_window
                    # 🔥 НО НЕ для навигации по папкам! "разверни документы" = restore_window(window_name='Документы'), а не navigate_explorer
                    folder_keywords = ['документ', 'изображ', 'картин', 'загруз', 'рабоч', 'стол', 'видео', 'музык', 'диск c', 'диск d', 'c:', 'd:', 'компьютер', 'сеть']
                    is_folder_in_request = any(kw in request.lower() for kw in folder_keywords)
                    
                    if 'свёрнут' in request.lower() or 'разверн' in request.lower():
                        if tool_name != 'restore_window':
                            logger.warning(f"⚠️ КРИТИЧЕСКАЯ ОШИБКА LLM: пользователь просит развернуть свёрнутое окно, а LLM отправил {tool_name} → принудительно меняю на restore_window")
                            tool_name = 'restore_window'
                            
                            # 🔥 Если есть папка в запросе — используем её как название окна
                            if is_folder_in_request:
                                if 'документ' in request.lower():
                                    params = {'window_name': 'Документы'}
                                elif 'изображ' in request.lower() or 'картин' in request.lower():
                                    params = {'window_name': 'Изображения'}
                                elif 'загруз' in request.lower():
                                    params = {'window_name': 'Загрузки'}
                                elif 'рабоч' in request.lower() or 'стол' in request.lower():
                                    params = {'window_name': 'Рабочий стол'}
                                elif 'видео' in request.lower():
                                    params = {'window_name': 'Видео'}
                                elif 'музык' in request.lower():
                                    params = {'window_name': 'Музыка'}
                                elif 'диск c' in request.lower() or 'c:' in request.lower():
                                    params = {'window_name': 'Локальный диск (C:)'}
                                elif 'диск d' in request.lower() or 'd:' in request.lower():
                                    params = {'window_name': 'Локальный диск (D:)'}
                                else:
                                    params = {'window_name': ''}
                            # 🔥 Если нет папки — определяем по названию приложения
                            elif 'проводник' in request.lower():
                                params = {'window_name': 'Проводник'}
                            elif 'блокнот' in request.lower():
                                params = {'window_name': 'Блокнот'}
                            elif 'хром' in request.lower():
                                params = {'window_name': 'Chrome'}
                            else:
                                params = {'window_name': ''}
                    
                    # 🔥 ПРИНУДИТЕЛЬНОЕ ИСПРАВЛЕНИЕ: если в запросе "сверни", используем minimize_window
                    if 'сверн' in request.lower() and 'разверн' not in request.lower():
                        if tool_name != 'minimize_window':
                            logger.warning(f"⚠️ КРИТИЧЕСКАЯ ОШИБКА LLM: пользователь просит св��рнуть окно, а LLM отправил {tool_name} → принудительно меняю на minimize_window")
                            tool_name = 'minimize_window'
                            # Извлекаем название окна из запроса
                            if 'проводник' in request.lower():
                                params = {'window_name': 'Проводник'}
                            elif 'блокнот' in request.lower():
                                params = {'window_name': 'Блокнот'}
                            elif 'хром' in request.lower():
                                params = {'window_name': 'Chrome'}
                            else:
                                params = {'window_name': ''}
                    
                    # 🔥 ПРИНУДИТЕЛЬНОЕ ИСПРАВЛЕН����Е: если в запросе "перейди" + папка, используем navigate_explorer
                    folder_keywords = ['документ', 'изображ', 'картин', 'загруз', 'рабо��', 'стол', 'видео', 'музык', 'диск c', 'диск d', 'c:', 'd:', 'компьютер', 'сеть']
                    if any(kw in request.lower() for kw in folder_keywords):
                        if 'перейд' in request.lower() or 'откр' in request.lower() or 'покаж' in request.lower():
                            if tool_name == 'chrome_tabs':
                                # Это переключение вкладки браузера, не трогаем
                                pass
                            elif tool_name != 'navigate_explorer':
                                logger.warning(f"⚠️ КРИТИЧЕСКАЯ ОШИБКА LLM: пользователь просит перейти в папку, а LLM отправил {tool_name} → прин��дительно меняю на navigate_explorer")
                                tool_name = 'navigate_explorer'
                                # Извлекаем название папки из запроса
                                if 'документ' in request.lower():
                                    params = {'folder': 'документы'}
                                elif 'изображ' in request.lower() or 'картин' in request.lower():
                                    params = {'folder': 'изображения'}
                                elif 'загруз' in request.lower():
                                    params = {'folder': 'загрузки'}
                                elif 'рабоч' in request.lower() or 'стол' in request.lower():
                                    params = {'folder': 'рабочий стол'}
                                elif 'видео' in request.lower():
                                    params = {'folder': 'видео'}
                                elif 'музык' in request.lower():
                                    params = {'folder': 'музыка'}
                                elif 'диск c' in request.lower() or 'c:' in request.lower():
                                    params = {'folder': 'диск C'}
                                elif 'диск d' in request.lower() or 'd:' in request.lower():
                                    params = {'folder': 'диск D'}
                                elif 'компьютер' in request.lower():
                                    params = {'folder': 'компьютер'}
                                else:
                                    params = {'folder': ''}
                    
                    # Исправляем restore_window если LLM отправил английское название
                    if tool_name == 'restore_window' and 'window_name' in params:
                        window_name_val = params['window_name'].lower()
                        if 'проводник' in request.lower() and window_name_val not in ['проводник', 'explorer', 'file explorer']:
                            logger.warning(f"⚠️ LLM ошибся: пользователь просил 'проводник', а LLM отправил '{window_name_val}' → исправляю на 'Проводник'")
                            params['window_name'] = 'Проводник'
                        elif 'блокнот' in request.lower() and window_name_val not in ['блокнот', 'notepad']:
                            logger.warning(f"⚠️ LLM ошибся: пользователь просил 'блокнот', а LLM отправил '{window_name_val}' → исправляю на 'Блокнот'")
                            params['window_name'] = 'Блокнот'

                    result = {
                        "plan": [{"tool": tool_name, "params": params}],
                        "comment": result.get('comment', '')
                    }

            # Если не удалось распарсить
            if result is None:
                logger.warning(f"⚠️ Не удалось распарсить план: {content[:200]}")
                
                # Проверяем, может это ответ в стиле чата (не требует ��ействий)
                chat_phrases = [
                    'извините', 'sorry', 'не могу', 'не могу помочь', 'не понимаю',
                    'как у тебя', 'как дела', 'настроение', 'привет', 'здравствуй'
                ]
                content_lower = content.lower()

                # 🔥 ПРОВЕРКА: если запрос про сохранение — используем save_file
                save_keywords = ['сохрани', 'сохранить', 'сохраняю', 'saving', 'save it']
                if any(kw in request.lower() for kw in save_keywords):
                    logger.warning(f"🔧 Запрос про сохранение, но LLM вернул '{content[:50]}' → использую save_file")
                    return {
                        "plan": [{"tool": "save_file", "params": {}}],
                        "comment": "Сохраняю файл через Ctrl+S"
                    }

                if any(phrase in content_lower for phrase in chat_phrases):
                    # Это просто ответ, а не план
                    return {"plan": [], "comment": content[:100]}
                
                return {"plan": [], "comment": content}
            
            # Валидация результата — должен быть словарём с ключом 'plan'
            if not isinstance(result, dict):
                logger.warning(f"⚠️ Результат не dict: {type(result)}")
                return {"plan": [], "comment": content}
            
            if 'plan' not in result:
                logger.warning(f"⚠️ В результате нет кл��ча 'plan': {result.keys() if isinstance(result, dict) else 'N/A'}")
                return {"plan": [], "comment": content}
            
            t_after_parse = time.time()
            logger.info(f"⏱️ Парсинг ответа занял: {t_after_parse - t_after_llm:.2f} сек")
            logger.info(f"⏱️ ОБЩЕЕ время планирования: {t_after_parse - t_start:.2f} сек")

            t_after_parse = time.time()
            logger.info(f"⏱️ Парсинг ответ�� занял: {t_after_parse - t_after_llm:.2f} сек")
            logger.info(f"⏱️ ОБЩЕЕ время планирования: {t_after_parse - t_start:.2f} сек")

            return result

        except asyncio.TimeoutError:
            logger.error(f"⏰ Таймаут о��вета от LLM (60 сек)")
            return {"plan": [], "comment": "Таймаут ответа от нейросети"}

        except Exception as e:
            logger.error(f"❌ Ошибка планирования: {e}", exc_info=True)

            # 🔥 Пробуем резервную модель ТОЛЬКО для этого запроса
            # НЕ меняем self.primary_model навсегда!
            if hasattr(self, '_retry_with_backup') and not self._retry_with_backup:
                self._retry_with_backup = True
                logger.info(f"🔄 Повтор с {self.backup_model}...")
                result = await self.plan(user_request, conversation_history, use_backup_model=True)
                self._retry_with_backup = False
                return result

            return None

    async def execute_plan(self, plan: Any, request: Optional[str] = None) -> Any:
        """
        Выполнение плана.

        Args:
            plan: План (список действий)
            request: Исходный запрос пользователя (для context в tools)

        Returns:
            Результат выполнения
        """
        # Защита от некорректного типа plan
        if not isinstance(plan, dict):
            logger.error(f"❌ plan должен быть dict, а не {type(plan)}")
            return {"error": f"Некорректный тип плана: {type(plan)}"}
        
        steps = plan.get('plan', [])
        comment = plan.get('comment', '')

        logger.info(f"📋 План к выполнению: {len(steps)} шагов")
        logger.info(f"💬 Комментарий: {comment}")
        
        for i, step in enumerate(steps):
            logger.info(f"   Шаг {i+1}: {step.get('tool')} → {step.get('params')}")

        if not steps:
            logger.warning("⚠️ План пуст")
            return {"error": "План пуст", "comment": comment}

        results = []
        last_result = None

        for i, step in enumerate(steps):
            tool_name = step.get('tool')
            params = step.get('params', {})

            logger.info(f"▶️ ШАГ {i+1}/{len(steps)}: {tool_name}")
            logger.info(f"   Параметры: {params}")

            # 🔥 АВТО-ЗАПУСК CHROME если нужен chrome_tabs
            if tool_name == 'chrome_tabs':
                try:
                    import requests
                    if not requests.get("http://127.0.0.1:9222", timeout=2).status_code == 200:
                        logger.info("🔴 Chrome DevTools не запущен, запускаю...")
                        # Запускаем Chrome через chrome_launcher
                        launcher_tool = next((t for t in self.tools if t.name == 'chrome_launcher'), None)
                        if launcher_tool:
                            await launcher_tool.execute(action="start", browser="chrome")
                            await asyncio.sleep(2)  # Ждём запуска
                            logger.info("✅ Chrome запущен с отладкой")
                except Exception as e:
                    logger.warning(f"⚠️ Не удалось авто-запустить Chrome: {e}")

            # Находим инструмент
            tool = next((t for t in self.tools if t.name == tool_name), None)

            if not tool:
                logger.error(f"❌ Tool не найден: {tool_name}")
                logger.error(f"   Доступные инструменты: {[t.name for t in self.tools]}")
                results.append({"error": f"Tool not found: {tool_name}"})
                continue

            # Добавляем контекст из предыдущих шагов
            # ТОЛЬКО для определённых инструментов и ТОЛЬКО нужные параметры
            if last_result and isinstance(last_result, dict):
                # Передаём контекст ТОЛЬКО если текущий инструмент — save_dialog или input_action
                # и только если в params нет нужных ключей
                if tool_name in ['save_dialog', 'input_action']:
                    # Для save_dialog передаём только hwnd из предыдущего шага
                    if tool_name == 'save_dialog' and 'hwnd' not in params and 'hwnd' in last_result:
                        params['hwnd'] = last_result['hwnd']
                        logger.info(f"   📎 Добавлен hwnd из предыдущего шага: {last_result['hwnd']}")
                    # Для input_action НЕ передаём контекст автоматически
                    # (чтобы избежать передачи лишних параметров)

            # 🔥 АВТО-МАППИНГ ПАРАМЕТРОВ: исправляем частые ошибки LLM
            # open_file: file_name → path
            if tool_name == 'open_file' and 'file_name' in params and 'path' not in params:
                params['path'] = params['file_name']
                logger.info(f"   🔄 Авто-маппинг: file_name → path для open_file")
            # chrome_tabs: tab_index → index (если нужно)
            if tool_name == 'chrome_tabs' and 'tab_index' in params and 'index' not in params:
                params['index'] = params['tab_index']
                logger.info(f"   🔄 Авто-маппинг: tab_index → index для chrome_tabs")

            # Фильтруем параметры: оставляем только ожидаемые инструментом
            if hasattr(tool, 'expected_params') and tool.expected_params:
                filtered_params = {k: v for k, v in params.items() if k in tool.expected_params}
                if len(filtered_params) != len(params):
                    removed = set(params.keys()) - set(filtered_params.keys())
                    logger.info(f"   🗑️ Удалены лишние параметры для {tool_name}: {removed}")
                params = filtered_params
                logger.info(f"   ✅ Отфильтрованные параметры: {params}")

            # Выполняем — передаём request для input_action
            logger.info(f"   🔧 Вызов tool.execute(**{params})")
            if tool_name == 'input_action' and request:
                last_result = await tool.execute(**params, request=request)
            else:
                last_result = await tool.execute(**params)
            logger.info(f"   📋 Результат: {last_result}")
            results.append(last_result)

            # Проверка на оши��ку
            if isinstance(last_result, dict) and last_result.get('error'):
                logger.warning(f"⚠️ Ошибка на шаге {i+1}: {last_result['error']}")

                # Пробуем продолжить или откатить
                if step.get('critical', False):
                    logger.error("❌ Критическая ошибка, остановка")
                    break

        logger.info(f"✅ План выполнен: {len(results)} шагов")
        
        # 🔥 ОБРАБОТКА результатов chrome_tabs для красивого вывода
        for result in results:
            if isinstance(result, dict) and result.get('action') == 'list' and 'tabs' in result:
                tabs = result.get('tabs', [])
                # Преобразуем GenericAttr в строки если нужно
                for tab in tabs:
                    if isinstance(tab.get('title'), str):
                        pass  # Уже строка
                    elif hasattr(tab.get('title'), '__str__'):
                        tab['title'] = str(tab['title'])
                    if isinstance(tab.get('url'), str):
                        pass  # Уже строка
                    elif hasattr(tab.get('url'), '__str__'):
                        tab['url'] = str(tab['url'])
                
                # Выводим список вкладок красиво
                count = result.get('count', len(tabs))
                logger.info(f"📑 Вкладки Chrome ({count}):")
                for i, tab in enumerate(tabs[:10]):  # Показываем первые 10
                    title = tab.get('title', 'Без названия')[:60]
                    logger.info(f"   {i+1}. {title}")
                if count > 10:
                    logger.info(f"   ... и ещё {count - 10}")
        
        return {
            "success": True,
            "results": results,
            "comment": comment
        }
    
    async def process_request(self, user_request: str, conversation_history: Optional[List[Dict]] = None) -> Dict:
        """
        Полный цикл: запрос → план → выполнение.

        Args:
            user_request: Запрос пользователя
            conversation_history: История диалога (опционально, для текстового режима)

        Returns:
            Результат выполнения
        """
        logger.info(f"🎯 Запрос агента: {user_request[:100]}...")
        logger.info(f"📊 Всего инструментов зарегистрировано: {len(self.tools)}")
        logger.info(f"🔧 Доступные инструменты: {[t.name for t in self.tools]}")

        # Планирование
        logger.info(f"🤖 Начинаю планирование...")
        plan = await self.plan(user_request, conversation_history)
        logger.info(f"📋 Получен план: {plan}")

        if not plan or not plan.get('plan'):
            logger.warning(f"⚠️ Не удалось составить план")
            return {
                "success": False,
                "error": "Не удалось составить план",
                "comment": plan.get('comment', '') if plan else ''
            }

        # Выполнение
        logger.info(f"▶️ Начинаю выполнение плана...")
        result = await self.execute_plan(plan, request=user_request)
        logger.info(f"📋 Результат выполнения: {result}")

        return result


# Глобальный агент (будет инициализирован в main.py)
agent: Optional[AgentPlanner] = None


def get_agent() -> AgentPlanner:
    """П��лучение глобального агента"""
    if agent is None:
        raise RuntimeError("AgentPlanner не инициализирован")
    return agent
