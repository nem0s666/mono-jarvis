"""
MONO Jarvis v3.0 - RAG Context Manager
Автоматическая подгрузка релевантного контекста из памяти
"""
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from loguru import logger


class RAGContextManager:
    """
    Менеджер контекста с RAG (Retrieval Augmented Generation).
    
    Автоматически подгружает из памяти:
    • Похожие разговоры
    • Предпочтения пользователя
    • Контакты
    • Проекты
    • Паттерны
    
    И добавляет это в системный промпт LLM.
    """
    
    def __init__(self, memory_db):
        self.memory = memory_db
        
        # Настройки
        self.max_conversation_results = 3
        self.min_importance_threshold = 0.5
        self.context_window_hours = 24  # Помним контекст последних 24 часов
        
        # Кэш краткосрочной памяти
        self.short_term_cache: List[Dict] = []
        self.max_cache_size = 20
        
        logger.info("🧠 RAGContextManager инициализирован")
    
    async def get_context_for_request(self, user_input: str) -> Dict:
        """
        Получить релевантный контекст для запроса.
        
        Args:
            user_input: Запрос пользователя
        
        Returns:
            Словарь с контекстом для LLM
        """
        context = {
            "timestamp": datetime.now().isoformat(),
            "similar_conversations": [],
            "preferences": {},
            "contacts": [],
            "projects": [],
            "patterns": [],
            "recent_context": self._get_recent_context()
        }
        
        # 1. Поиск похожих разговоров
        if self.memory:
            similar = self.memory.search_conversations(
                user_input,
                limit=self.max_conversation_results
            )
            context["similar_conversations"] = similar
        
        # 2. Загрузка предпочтений
        if self.memory:
            # Загружаем все предпочтения (их немного)
            prefs = self._load_all_preferences()
            context["preferences"] = prefs
        
        # 3. Поиск контактов (если в запросе есть имя)
        contact = self._extract_contact_from_query(user_input)
        if contact:
            context["contacts"].append(contact)
        
        # 4. Проекты (если запрос про код/работу)
        if self._is_project_related(user_input):
            context["projects"] = self.memory.get_projects()[:3] if self.memory else []
        
        # 5. Паттерны (если есть похожие)
        if self.memory:
            patterns = self.memory.get_frequent_patterns(limit=3)
            for pattern in patterns:
                if self._query_matches_pattern(user_input, pattern["trigger"]):
                    context["patterns"].append(pattern)
        
        # 6. Сохранение в кэш
        self._add_to_cache(user_input, context)
        
        logger.debug(f"🧠 RAG контекст получен: {len(context['similar_conversations'])} разговоров, {len(context['preferences'])} предпочтений")
        
        return context
    
    def format_context_for_llm(self, context: Dict) -> str:
        """
        Форматировать контекст для вставки в системный промпт LLM.
        ОПТИМИЗАЦИЯ: Ограничиваем вывод чтобы не перегружать модель.

        Returns:
            Строка с контекстом
        """
        formatted = []

        # Похожие разговоры — ТОЛЬКО 1 самый похожий
        if context.get("similar_conversations"):
            formatted.append("\n📚 ПОХОЖИЕ:")
            for conv in context["similar_conversations"][:1]:  # Было [:2]
                formatted.append(f"  Q: {conv['user_input'][:50]}...")
                formatted.append(f"  A: {conv['jarvis_response'][:50]}...")

        # Предпочтения — только важные
        if context.get("preferences"):
            formatted.append("\n⚙️ ПРЕДПОЧТЕНИЯ:")
            for key, value in list(context["preferences"].items())[:3]:  # Ограничиваем
                formatted.append(f"  {key}: {value}")

        # Контакты — только если есть
        if context.get("contacts"):
            formatted.append("\n📇 КОНТАКТЫ:")
            for contact in context["contacts"][:2]:  # Ограничиваем
                aliases = ", ".join(contact.get("aliases", []))
                formatted.append(f"  {contact['name']} ({aliases})")

        # Проекты — не показываем (экономия токенов)
        # if context.get("projects"):
        #     formatted.append("\n📁 ПРОЕКТЫ:")
        #     for proj in context["projects"][:2]:
        #         formatted.append(f"  {proj['name']}: {proj['path']}")

        # Паттерны — не показываем (экономия токенов)
        # if context.get("patterns"):
        #     formatted.append("\n🔄 ЧАСТЫЕ КОМАНДЫ:")
        #     for pattern in context["patterns"]:
        #         formatted.append(f"  \"{pattern['trigger']}\" → {pattern['action']}")

        # Недавний контекст — ТОЛЬКО 2 последних
        if context.get("recent_context"):
            formatted.append("\n⏰ НЕДАВНИЕ:")
            for item in context["recent_context"][-2:]:  # Было [-3:]
                formatted.append(f"  • {item['input'][:30]}...")

        return "\n".join(formatted) if formatted else ""
    
    def _load_all_preferences(self) -> Dict:
        """Загрузить все предпочтения"""
        if not self.memory:
            return {}
        
        # Загружаем из БД (упрощённо)
        prefs = {}
        
        # Примеры предпочтений
        prefs["name"] = self.memory.get_preference("user_name", "Пользователь")
        prefs["language"] = self.memory.get_preference("language", "русский")
        prefs["timezone"] = self.memory.get_preference("timezone", "Москва")
        
        return prefs
    
    def _extract_contact_from_query(self, query: str) -> Optional[Dict]:
        """Извлечь имя контакта из запроса"""
        if not self.memory:
            return None
        
        # Простой поиск имён
        import re
        
        # Поиск имён в запросе
        potential_names = re.findall(r'\b[A-ZА-Я][a-zа-я]+\b', query)
        
        for name in potential_names:
            contact = self.memory.find_contact(name)
            if contact:
                return contact
        
        return None
    
    def _is_project_related(self, query: str) -> bool:
        """Проверить относится ли запрос к проектам"""
        project_keywords = [
            "код", "программа", "проект", "файл", "скрипт",
            "python", "javascript", "cpp", "java",
            "редактор", "vscode", "ide",
            "компилировать", "запустить", "билд"
        ]
        
        query_lower = query.lower()
        return any(kw in query_lower for kw in project_keywords)
    
    def _query_matches_pattern(self, query: str, pattern_trigger: str) -> bool:
        """Проверить соответствует ли запрос паттерну"""
        from fuzzywuzzy import fuzz
        
        score = fuzz.partial_ratio(query.lower(), pattern_trigger.lower())
        return score > 70
    
    def _get_recent_context(self) -> List[Dict]:
        """Получить недавний контекст из кэша"""
        return self.short_term_cache[-5:]
    
    def _add_to_cache(self, user_input: str, context: Dict):
        """Добавить в кэш краткосрочной памяти"""
        self.short_term_cache.append({
            "timestamp": datetime.now().isoformat(),
            "input": user_input,
            "context": context
        })
        
        # Ограничение размера
        if len(self.short_term_cache) > self.max_cache_size:
            self.short_term_cache = self.short_term_cache[-self.max_cache_size:]
    
    def remember_preference(self, key: str, value: Any, category: str = "general"):
        """Запомнить предпочтение"""
        if self.memory:
            self.memory.set_preference(key, value, category)
            logger.info(f"💾 Предпочтение сохранено: {key} = {value}")
    
    def remember_contact(self, name: str, aliases: List[str], platform: str = "telegram", notes: str = ""):
        """Запомнить контакт"""
        if self.memory:
            self.memory.add_contact(name, aliases, platform, notes)
            logger.info(f"💾 Контакт сохранён: {name}")
    
    def remember_project(self, name: str, path: str, description: str = "", language: str = ""):
        """Запомнить проект"""
        if self.memory:
            self.memory.add_project(name, path, description, language)
            logger.info(f"💾 Проект сохранён: {name}")
    
    def learn_pattern(self, trigger: str, action: str):
        """Запомнить паттерн"""
        if self.memory:
            self.memory.add_pattern(trigger, action)
            logger.info(f"💾 Паттерн изучен: {trigger} → {action}")


# Глобальный RAG менеджер
rag_context: Optional[RAGContextManager] = None


def init_rag_context(memory_db) -> RAGContextManager:
    """Инициализировать RAG контекст"""
    global rag_context
    rag_context = RAGContextManager(memory_db)
    return rag_context


def get_rag_context() -> Optional[RAGContextManager]:
    """Получить RAG контекст"""
    return rag_context
