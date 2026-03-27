"""
MONO Jarvis v3.0 - Base Tool Class
Базовый класс для всех инструментов агента
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from loguru import logger


class BaseTool(ABC):
    """
    Базовый класс для всех tools/instruments.
    
    Чтобы добавить новый tool:
    1. Создать класс наследник BaseTool
    2. Реализовать execute()
    3. Положить файл в папку tools/
    4. Агент автоматически обнаружит и зарегистрирует tool
    """
    
    # Обязательно переопределить
    name: str = "base_tool"
    description: str = "Базовый инструмент"

    # JSON Schema параметров (OpenAI format)
    parameters: Dict[str, Any] = {
        "type": "object",
        "properties": {},
        "required": []
    }

    # Метаданные
    category: str = "general"  # category: system, vision, web, telegram, files
    critical: bool = False  # True = ошибка останавливает выполнение плана
    requires_confirmation: bool = False  # True = требует подтверждения пользователя

    # 🔥 Ключевые слова для фильтрации и алиасов (обязательно для новых инструментов)
    keywords: List[str] = []  # ["корзина", "очистить корзину", "recycle bin"]

    # 🔥 Примеры использования для авто-генерации промпта
    examples: List[Dict[str, Any]] = []  # [{"request": "...", "plan": {...}}]
    
    def __init__(self, agent_context: Dict):
        """
        Инициализация инструмента.
        
        Args:
            agent_context: Контекст агента (config, memory, другие tools)
        """
        self.context = agent_context
        self.config = agent_context.get('config', {})
        self.memory = agent_context.get('memory', None)
        self.logger = logger
        
        self._post_init()
    
    def _post_init(self):
        """Метод вызывается после инициализации (для переопределения)"""
        pass
    
    @abstractmethod
    async def execute(self, **kwargs) -> Any:
        """
        Выполнение инструмента.
        
        Args:
            **kwargs: Параметры из плана агента
        
        Returns:
            Результат выполнения (любой тип)
        """
        pass
    
    def get_openai_format(self) -> Dict:
        """Формат для OpenAI Function Calling"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters
            }
        }
    
    async def _log(self, message: str, level: str = "info"):
        """Логирование с именем tool"""
        # 🔥 Безопасное логирование для Windows (кодировка cp1251)
        try:
            log_func = getattr(self.logger, level)
            log_func(f"[{self.name}] {message}")
        except UnicodeEncodeError:
            # Если не удалось закодировать - заменяем проблемные символы
            safe_message = message.encode('cp1251', errors='replace').decode('cp1251')
            log_func = getattr(self.logger, level)
            log_func(f"[{self.name}] {safe_message}")
    
    def _get_tool(self, name: str) -> Optional['BaseTool']:
        """Получить другой tool по имени"""
        tools = self.context.get('tools', {})
        return tools.get(name)
    
    async def _call_tool(self, name: str, **kwargs) -> Any:
        """Вызвать другой tool"""
        tool = self._get_tool(name)
        if not tool:
            await self._log(f"Tool не найден: {name}", "error")
            return {"error": f"Tool not found: {name}"}
        
        return await tool.execute(**kwargs)


class ToolManager:
    """
    Менеджер инструментов.
    Автоматически обнаруживает и регистрирует tools.
    """
    
    def __init__(self, agent_context: Dict):
        self.context = agent_context
        self.tools: Dict[str, BaseTool] = {}
        self.tools_path = None  # Будет установлено при инициализации
    
    def discover_tools(self, tools_dir: str):
        """
        Автоматическое обнаружение tools в папке.
        
        Args:
            tools_dir: Путь к папке с tools
        """
        import os
        import importlib
        from pathlib import Path
        
        self.tools_path = Path(tools_dir)
        
        if not self.tools_path.exists():
            self.logger.error(f"Папка tools не найдена: {tools_dir}")
            return
        
        # Рекурсивный поиск .py файлов
        for py_file in self.tools_path.rglob("*.py"):
            if py_file.name.startswith("_"):
                continue
            
            try:
                # Импортируем модуль
                relative_path = py_file.relative_to(self.tools_path.parent)
                module_path = str(relative_path.with_suffix('')).replace(os.sep, '.')
                
                module = importlib.import_module(module_path)
                
                # Ищем классы наследники BaseTool
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    
                    if (isinstance(attr, type) and 
                        issubclass(attr, BaseTool) and 
                        attr is not BaseTool and
                        hasattr(attr, 'name') and
                        attr.name != "base_tool"):
                        
                        # Создаём экземпляр
                        tool = attr(self.context)
                        self.register_tool(tool)
                        
            except Exception as e:
                logger.error(f"❌ Ошибка загрузки tool из {py_file}: {e}")
        
        logger.info(f"✅ Обнаружено tools: {len(self.tools)}")
    
    def register_tool(self, tool: BaseTool):
        """Регистрация инструмента"""
        self.tools[tool.name] = tool
        logger.debug(f"🔌 Зарегистрирован tool: {tool.name} ({tool.category})")
    
    def get_tool(self, name: str) -> Optional[BaseTool]:
        """Получить tool по имени"""
        return self.tools.get(name)
    
    def get_tools_by_category(self, category: str) -> List[BaseTool]:
        """Получить tools по категории"""
        return [t for t in self.tools.values() if t.category == category]
    
    def list_tools(self) -> List[Dict]:
        """Список всех tools (для отладки)"""
        return [
            {
                "name": t.name,
                "description": t.description,
                "category": t.category,
                "critical": t.critical
            }
            for t in self.tools.values()
        ]
