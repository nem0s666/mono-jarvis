"""
MONO Jarvis v3.0 - Telegram Tools
MTProto API через Telethon
Отправка сообщений, поиск контактов, чтение уведомлений
"""
import asyncio
import os
from typing import Dict, Any, Optional, List
from pathlib import Path
from loguru import logger
from tools.base import BaseTool

# Глобальный клиент (ленивая инициализация)
_telegram_client = None
_telegram_config = None


async def get_telegram_client(config: Dict):
    """Получение Telegram клиента (ленивая инициализация)"""
    global _telegram_client, _telegram_config
    
    if _telegram_client is not None:
        return _telegram_client
    
    try:
        from telethon import TelegramClient
        
        tg_config = config.get('telegram', {})
        
        api_id = tg_config.get('api_id')
        api_hash = tg_config.get('api_hash')
        phone = tg_config.get('phone')
        session_name = tg_config.get('session_name', 'mono_jarvis')
        
        if not all([api_id, api_hash, phone]):
            return None
        
        # Создание клиента
        _telegram_client = TelegramClient(
            session_name,
            int(api_id),
            api_hash
        )
        
        # Подключение
        await _telegram_client.connect()
        
        # Проверка авторизации
        if not await _telegram_client.is_user_authorized():
            await _telegram_client.send_code_request(phone)
            code = input("Введите код из Telegram: ")
            await _telegram_client.sign_in(phone, code)
        
        _telegram_config = tg_config
        
        return _telegram_client

    except ImportError:
        logger.warning("⚠️ Telethon не установлен: pip install telethon")
        return None
    except Exception as e:
        logger.error(f"❌ Ошибка подключения к Telegram: {e}")
        return None


class SendTelegramMessageTool(BaseTool):
    """Отправить сообщение в Telegram"""

    name = "send_telegram_message"
    description = "Отправить сообщение контакту в Telegram"
    category = "telegram"
    requires_confirmation = True  # Требует подтверждения

    # 🔥 Ключевые слова для фильтрации
    keywords = ["отправь сообщение", "send telegram", "напиши в телеграм", "сообщение tg", "телеграм", "отправить в tg"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "отправь сообщение Теме", "plan": {"tool": "send_telegram_message", "params": {"contact": "Тёма", "message": "привет"}}},
        {"request": "напиши в телеграм", "plan": {"tool": "send_telegram_message", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "contact": {
                "type": "string",
                "description": "Имя контакта (Тёма, Артем, Mama и т.д.)"
            },
            "message": {
                "type": "string",
                "description": "Текст сообщения"
            },
            "file_path": {
                "type": "string",
                "description": "Путь к файлу для отправки (опционально)"
            }
        },
        "required": ["contact", "message"]
    }
    
    async def execute(
        self,
        contact: str,
        message: str,
        file_path: Optional[str] = None
    ) -> Dict:
        """Отправить сообщение"""
        try:
            client = await get_telegram_client(self.config)
            
            if not client:
                return {"error": "Telegram не настроен"}
            
            # Поиск контакта
            contacts = await client.get_contacts()
            
            # fuzzy поиск
            from fuzzywuzzy import fuzz
            
            contact_lower = contact.lower()
            found = None
            
            for c in contacts:
                name = c.first_name or ""
                username = c.username or ""
                
                # Проверка по имени или username
                if (contact_lower in name.lower() or 
                    contact_lower in username.lower() or
                    any(alias.lower() in name.lower() for alias in 
                        self._get_contact_aliases(contact))):
                    found = c
                    break
            
            if not found:
                return {"error": f"Контакт не найден: {contact}"}
            
            # Отправка сообщения
            if file_path and os.path.exists(file_path):
                await client.send_file(found, file_path, caption=message)
            else:
                await client.send_message(found, message)
            
            await self._log(f"Сообщение отправлено: {contact}")
            
            return {
                "success": True,
                "contact": contact,
                "message": message[:100],
                "file": file_path
            }
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}
    
    def _get_contact_aliases(self, contact: str) -> List[str]:
        """Получить алиасы контакта из конфига"""
        tg_config = self.config.get('telegram', {})
        contacts = tg_config.get('contacts', [])
        
        for c in contacts:
            if c.get('name', '').lower() == contact.lower():
                return c.get('aliases', [])
        
        return []


class FindTelegramContactTool(BaseTool):
    """Найти контакт в Telegram"""

    name = "find_telegram_contact"
    description = "Найти контакт в Telegram по имени"
    category = "telegram"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["найди контакт", "find telegram contact", "контакт телеграм", "поиск контакта", "tg контакт"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "найди контакт Тёма", "plan": {"tool": "find_telegram_contact", "params": {"name": "Тёма"}}},
        {"request": "поиск контакта", "plan": {"tool": "find_telegram_contact", "params": {"name": ""}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Имя для поиска"
            }
        },
        "required": ["name"]
    }
    
    async def execute(self, name: str) -> Dict:
        """Найти контакт"""
        try:
            client = await get_telegram_client(self.config)
            
            if not client:
                return {"error": "Telegram не настроен"}
            
            contacts = await client.get_contacts()
            
            from fuzzywuzzy import fuzz
            
            name_lower = name.lower()
            found = []
            
            for c in contacts:
                full_name = f"{c.first_name or ''} {c.last_name or ''}".strip()
                username = c.username or ""
                
                # fuzzy matching
                ratio = fuzz.partial_ratio(name_lower, full_name.lower())
                
                if ratio > 60 or name_lower in full_name.lower() or name_lower in username.lower():
                    found.append({
                        "id": c.id,
                        "name": full_name,
                        "username": username,
                        "phone": c.phone or "скрыт"
                    })
            
            if found:
                await self._log(f"Найдено контактов: {len(found)}")
                return {
                    "success": True,
                    "count": len(found),
                    "contacts": found[:10]  # Максимум 10
                }
            else:
                return {
                    "success": True,
                    "found": False,
                    "search": name
                }
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class GetTelegramMessagesTool(BaseTool):
    """Прочитать последние сообщения"""

    name = "get_telegram_messages"
    description = "Прочитать последние сообщения от контакта"
    category = "telegram"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["получи сообщения", "get telegram messages", "прочитай телеграм", "история сообщений", "сообщения tg"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "получи сообщения от Тёмы", "plan": {"tool": "get_telegram_messages", "params": {"contact": "Тёма"}}},
        {"request": "прочитай телеграм", "plan": {"tool": "get_telegram_messages", "params": {"contact": ""}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "contact": {
                "type": "string",
                "description": "Имя контакта"
            },
            "limit": {
                "type": "integer",
                "description": "Количество сообщений (по умолчанию 5)"
            }
        },
        "required": ["contact"]
    }
    
    async def execute(self, contact: str, limit: int = 5) -> Dict:
        """Прочитать сообщения"""
        try:
            client = await get_telegram_client(self.config)
            
            if not client:
                return {"error": "Telegram не настроен"}
            
            # Поиск контакта
            contacts = await client.get_contacts()
            
            contact_lower = contact.lower()
            found = None
            
            for c in contacts:
                name = c.first_name or ""
                if contact_lower in name.lower():
                    found = c
                    break
            
            if not found:
                return {"error": f"Контакт не найден: {contact}"}
            
            # Чтение сообщений
            messages = []
            async for message in client.iter_messages(found, limit=limit):
                messages.append({
                    "id": message.id,
                    "text": message.text or "",
                    "date": message.date.isoformat() if message.date else "",
                    "from": message.sender.first_name if message.sender else ""
                })
            
            await self._log(f"Прочитано сообщений: {len(messages)}")
            
            return {
                "success": True,
                "contact": contact,
                "count": len(messages),
                "messages": messages
            }
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


# Экспорт всех tools
TELEGRAM_TOOLS = [
    SendTelegramMessageTool,
    FindTelegramContactTool,
    GetTelegramMessagesTool,
]
