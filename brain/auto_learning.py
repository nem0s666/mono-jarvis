"""
MONO Jarvis v3.0 - Auto Memory Learning
Автоматическое запоминание контактов, паттернов и важности
"""
import re
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import Counter
from loguru import logger


class AutoMemoryLearner:
    """
    Автоматическое обучение памяти.
    
    Что делает:
    • Авто-запоминание контактов из разговоров
    • Авто-обучение паттернов (частые команды)
    • Авто-оценка важности разговоров
    • Авто-забывание (decay) старых данных
    """
    
    def __init__(self, memory_db, rag_context):
        self.memory = memory_db
        self.rag = rag_context
        
        # Счётчик команд для авто-паттернов
        self.command_counter: Counter = Counter()
        self.max_counter_size = 100
        
        # Паттерны для извлечения имён
        self.name_patterns = [
            r"познакомься с ([А-Яа-яA-Z]+)",
            r"это ([А-Яа-яA-Z]+)",
            r"мой друг ([А-Яа-яA-Z]+)",
            r"контакт ([А-Яа-яA-Z]+)",
            r"напиши ([А-Яа-яA-Z]+)",
            r"скинь ([А-Яа-яA-Z]+)",
            r"отправь ([А-Яа-яA-Z]+)",
        ]
        
        # Паттерны важности
        self.importance_keywords = {
            "очень важно": 1.0,
            "важно": 0.9,
            "срочно": 0.85,
            "критично": 0.95,
            "запомни": 0.8,
            "навсегда": 0.9,
            "обычно": 0.5,
            "часто": 0.6,
            "иногда": 0.4,
        }
        
        logger.info("🧠 AutoMemoryLearner инициализирован")
    
    async def process_conversation(self, user_input: str, jarvis_response: str) -> Dict:
        """
        Обработать разговор и автоматически запомнить полезное.
        
        Args:
            user_input: Что сказал пользователь
            jarvis_response: Что ответил Jarvis
        
        Returns:
            Что было запомнено
        """
        learned = {
            "contacts": [],
            "patterns": [],
            "preferences": [],
            "importance": 0.5
        }
        
        # 1. Авто-запоминание контактов
        contacts = self._extract_contacts(user_input)
        for contact in contacts:
            self._remember_contact_auto(contact, user_input)
            learned["contacts"].append(contact)
        
        # 2. Авто-обучение паттернов
        self.command_counter[user_input] += 1
        
        # Если команда используется часто → паттерн
        if self.command_counter[user_input] >= 3:
            action = self._infer_action_from_response(jarvis_response)
            if action:
                self.rag.learn_pattern(user_input, action)
                learned["patterns"].append({"trigger": user_input, "action": action})
                logger.info(f"📈 Авто-паттерн изучен: {user_input} → {action}")
        
        # Очистка счётчика
        if len(self.command_counter) > self.max_counter_size:
            self.command_counter = Counter(dict(self.command_counter.most_common(50)))
        
        # 3. Авто-оценка важности
        learned["importance"] = self._estimate_importance(user_input, jarvis_response)
        
        # 4. Авто-запоминание предпочтений
        prefs = self._extract_preferences(user_input, jarvis_response)
        for pref_key, pref_value in prefs:
            self.rag.remember_preference(pref_key, pref_value)
            learned["preferences"].append({"key": pref_key, "value": pref_value})
        
        if learned["contacts"] or learned["patterns"] or learned["preferences"]:
            logger.info(f"💾 Авто-запоминание: {len(learned['contacts'])} контактов, {len(learned['patterns'])} паттернов, {len(learned['preferences'])} предпочтений")
        
        return learned
    
    def _extract_contacts(self, text: str) -> List[str]:
        """Извлечь имена контактов из текста"""
        contacts = []
        
        for pattern in self.name_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            contacts.extend(matches)
        
        # Очистка имён
        contacts = [c.strip() for c in contacts if len(c.strip()) > 1]
        
        # Исключения (не имена)
        exclusions = ["код", "файл", "проект", "скрипт", "программа", "стим", "дискорд", "телеграм", "ютуб", "гугл"]
        contacts = [c for c in contacts if c.lower() not in exclusions]
        
        return list(set(contacts))
    
    def _remember_contact_auto(self, name: str, context: str):
        """Автоматически запомнить контакт"""
        # Извлечь платформу из контекста
        platform = "telegram"  # по умолчанию
        
        if "телеграм" in context.lower() or "telegram" in context.lower():
            platform = "telegram"
        elif "дискорд" in context.lower() or "discord" in context.lower():
            platform = "discord"
        elif "почта" in context.lower() or "email" in context.lower():
            platform = "email"
        elif "телефон" in context.lower():
            platform = "phone"
        
        # Генерация алиасов
        aliases = self._generate_aliases(name)
        
        # Сохранение
        self.rag.remember_contact(name, aliases, platform, f"Авто-запомнено из: {context[:100]}")
        logger.info(f"📇 Авто-контакт: {name} ({platform})")
    
    def _generate_aliases(self, name: str) -> List[str]:
        """Сгенерировать алиасы для имени"""
        aliases = [name]
        
        # Русские → английские транслитерации (упрощённо)
        translit = {
            "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D",
            "Е": "E", "Ё": "YO", "Ж": "ZH", "З": "Z", "И": "I",
            "Й": "Y", "К": "K", "Л": "L", "М": "M", "Н": "N",
            "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T",
            "У": "U", "Ф": "F", "Х": "H", "Ц": "TS", "Ч": "CH",
            "Ш": "SH", "Щ": "SCH", "Ъ": "", "Ы": "Y", "Ь": "",
            "Э": "E", "Ю": "YU", "Я": "YA",
        }
        
        # Транслитерация
        en_name = "".join(translit.get(c.upper(), c) for c in name)
        if en_name != name:
            aliases.append(en_name)
            aliases.append(en_name.lower())
        
        # Нижний регистр
        aliases.append(name.lower())
        
        return list(set(aliases))
    
    def _infer_action_from_response(self, response: str) -> Optional[str]:
        """Определить действие из ответа Jarvis"""
        response_lower = response.lower()
        
        # Маппинг ответов на действия
        action_map = {
            "открыто": "open_application",
            "запущен": "open_application",
            "закрыл": "close_window",
            "закрыто": "close_window",
            "отправил": "send_message",
            "отправлено": "send_message",
            "написал": "send_message",
            "найдено": "search_files",
            "скриншот": "take_screenshot",
            "прочитал": "ocr_screen",
            "скачал": "browser_download",
            "сохранено": "save_file",
        }
        
        for key, action in action_map.items():
            if key in response_lower:
                return action
        
        return None
    
    def _estimate_importance(self, user_input: str, response: str) -> float:
        """Оценить важность разговора"""
        importance = 0.5  # Базовая важность
        
        combined = f"{user_input} {response}".lower()
        
        # Ключевые слова важности
        for keyword, weight in self.importance_keywords.items():
            if keyword in combined:
                importance = max(importance, weight)
        
        # Вопросы с "что" "как" "почему" — важнее
        if any(q in user_input.lower() for q in ["что ", "как ", "почему ", "зачем "]):
            importance = max(importance, 0.6)
        
        # Команды с "запомни" — очень важно
        if "запомни" in user_input.lower():
            importance = max(importance, 0.9)
        
        # Повторяющиеся команды — важнее
        if self.command_counter[user_input] >= 2:
            importance = max(importance, 0.7)
        
        return importance
    
    def _extract_preferences(self, user_input: str, response: str) -> List[tuple]:
        """Извлечь предпочтения из разговора"""
        preferences = []
        
        # Паттерны предпочтений
        pref_patterns = [
            (r"меня зовут ([А-Яа-яA-Z0-9_]+)", "user_name"),
            (r"я люблю ([а-яa-z]+)", "favorite_$1"),
            (r"мой язык ([а-яa-z]+)", "language"),
            (r"предпочитаю ([а-яa-z]+)", "preference_$1"),
            (r"часовой пояс ([А-Яа-яA-Z]+)", "timezone"),
            (r"город ([А-Яа-яA-Z]+)", "city"),
        ]
        
        for pattern, key_template in pref_patterns:
            matches = re.findall(pattern, user_input, re.IGNORECASE)
            for match in matches:
                if "$1" in key_template:
                    key = key_template.replace("$1", match.lower())
                    value = match
                else:
                    key = key_template
                    value = match
                
                preferences.append((key, value))
        
        return preferences
    
    async def run_decay(self):
        """
        Авто-забывание старых данных.
        
        Запускается раз в 24 часа.
        """
        if not self.memory:
            return
        
        logger.info("🕰️ Запуск авто-забывания...")
        
        # Удаляем разговоры старше 30 дней с важностью < 0.3
        conn = self.memory.db_path
        import sqlite3
        conn = sqlite3.connect(conn)
        cursor = conn.cursor()
        
        old_date = (datetime.now() - timedelta(days=30)).isoformat()
        
        cursor.execute("""
            DELETE FROM conversations
            WHERE timestamp < ? AND importance < 0.3
        """, (old_date,))
        
        deleted = cursor.rowcount
        conn.commit()
        conn.close()
        
        if deleted > 0:
            logger.info(f"🗑️ Удалено {deleted} старых разговоров")
        else:
            logger.debug("Нет старых разговоров для удаления")


# Глобальный авто-learner
auto_learner: Optional[AutoMemoryLearner] = None


def init_auto_learner(memory_db, rag_context) -> AutoMemoryLearner:
    """Инициализировать авто-обучение"""
    global auto_learner
    auto_learner = AutoMemoryLearner(memory_db, rag_context)
    return auto_learner


def get_auto_learner() -> Optional[AutoMemoryLearner]:
    """Получить авто-learner"""
    return auto_learner
