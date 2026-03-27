"""
MONO Jarvis v3.0 - Safety & Confirmation System
Система подтверждения опасных команд
"""
import asyncio
from typing import Dict, Any, Optional, List, Callable
from loguru import logger


class SafetyManager:
    """
    Менеджер безопасности.
    
    Черный список команд требующих подтверждения:
    • Удаление файлов (rm, del)
    • Форматирование (format)
    • Изменение реестра (reg add, reg delete)
    • Установка драйверов
    • Отправка больших файлов (>50MB)
    """
    
    # Черный список паттернов
    DANGEROUS_PATTERNS = [
        # Удаление
        "rm -rf", "rm -r", "rm ", "del /s", "del /q", "rmdir /s", "rmdir /q",
        "remove ", "delete ", "удалить ", "стереть ",
        
        # Форматирование
        "format ", "mkfs", "fdisk", "diskpart",
        
        # Реестр
        "reg add", "reg delete", "reg edit", "reg load", "reg unload",
        "изменить реестр", "редактировать реестр",
        
        # Драйверы
        "install driver", "установить драйвер", "devcon",
        
        # Системные файлы
        "system32", "windows\\system", "boot.ini", "ntldr",
        
        # Критичные команды
        "shutdown /s", "shutdown /r", "taskkill /f", "kill -9",
    ]
    
    # Максимальный размер файла для отправки
    MAX_FILE_SIZE_MB = 50
    
    def __init__(self, config: Dict):
        self.config = config
        self.require_confirmation = config.get('agent', {}).get('require_confirmation', True)
        
        # Callback для запроса подтверждения
        self.on_confirm_request: Optional[Callable] = None
        
        logger.info("🔒 SafetyManager инициализирован")
    
    def is_dangerous(self, command: str, params: Dict = None) -> Dict:
        """
        Проверить команду на опасность.
        
        Args:
            command: Название tool/команды
            params: Параметры команды
        
        Returns:
            {
                "is_dangerous": bool,
                "reason": str,
                "risk_level": "low" | "medium" | "high"
            }
        """
        command_lower = command.lower()
        params_str = str(params).lower() if params else ""
        combined = f"{command_lower} {params_str}"
        
        # Проверка паттернов
        for pattern in self.DANGEROUS_PATTERNS:
            if pattern in combined:
                logger.warning(f"⚠️ Обнаружена опасная команда: {pattern}")
                
                return {
                    "is_dangerous": True,
                    "reason": f"Команда содержит опасный паттерн: {pattern}",
                    "risk_level": self._get_risk_level(pattern)
                }
        
        # Проверка размера файла (для отправки)
        if params and 'file_path' in params:
            file_size = self._get_file_size_mb(params['file_path'])
            if file_size > self.MAX_FILE_SIZE_MB:
                return {
                    "is_dangerous": True,
                    "reason": f"Файл слишком большой: {file_size:.1f}MB (лимит {self.MAX_FILE_SIZE_MB}MB)",
                    "risk_level": "medium"
                }
        
        # Проверка на критичные процессы
        if params and 'process_name' in params:
            critical_processes = ['explorer.exe', 'csrss.exe', 'wininit.exe', 'services.exe']
            if any(p in params['process_name'].lower() for p in critical_processes):
                return {
                    "is_dangerous": True,
                    "reason": f"Попытка воздействия на критичный процесс: {params['process_name']}",
                    "risk_level": "high"
                }
        
        return {
            "is_dangerous": False,
            "reason": "",
            "risk_level": "low"
        }
    
    def _get_risk_level(self, pattern: str) -> str:
        """Определить уровень риска"""
        high_risk = ["rm -rf", "format", "del /s", "reg delete", "kill -9"]
        medium_risk = ["delete ", "remove ", "установить драйвер"]
        
        if any(hr in pattern for hr in high_risk):
            return "high"
        elif any(mr in pattern for mr in medium_risk):
            return "medium"
        else:
            return "low"
    
    def _get_file_size_mb(self, file_path: str) -> float:
        """Получить размер файла в MB"""
        try:
            import os
            size_bytes = os.path.getsize(file_path)
            return size_bytes / (1024 * 1024)
        except:
            return 0
    
    async def request_confirmation(self, command: str, reason: str, risk_level: str) -> bool:
        """
        Запросить подтверждение у пользователя.
        
        Args:
            command: Команда которую хочет выполнить
            reason: Почему это опасно
            risk_level: Уровень риска
        
        Returns:
            True если пользователь подтвердил
        """
        if not self.require_confirmation:
            logger.warning(f"⚠️ Подтверждение отключено, разрешаю: {command}")
            return True
        
        logger.warning(f"🔒 Требуется подтверждение для: {command}")
        logger.warning(f"   Причина: {reason}")
        logger.warning(f"   Риск: {risk_level}")
        
        # Высокий риск — всегда требуем подтверждения
        if risk_level == "high":
            logger.error(f"❌ ВЫСОКИЙ РИСК — требуется явное подтверждение!")
        
        # Вызов callback (если есть)
        if self.on_confirm_request:
            return await self.on_confirm_request(command, reason, risk_level)
        
        # По умолчанию — спрашиваем в консоли
        try:
            response = await asyncio.to_thread(
                input,
                f"\n⚠️ ОПАСНАЯ КОМАНДА!\n"
                f"   Команда: {command}\n"
                f"   Причина: {reason}\n"
                f"   Риск: {risk_level}\n"
                f"   Выполнить? (yes/no): "
            )
            
            confirmed = response.lower() in ["yes", "y", "да", "д"]
            
            if confirmed:
                logger.info("✅ Пользователь подтвердил опасную команду")
            else:
                logger.info("❌ Пользователь отменил опасную команду")
            
            return confirmed
            
        except Exception as e:
            logger.error(f"❌ Ошибка запроса подтверждения: {e}")
            return False
    
    def set_confirm_callback(self, callback: Callable):
        """Установить callback для подтверждения"""
        self.on_confirm_request = callback


class SafeToolWrapper:
    """
    Обёртка для tools с проверкой безопасности.
    """
    
    def __init__(self, safety_manager: SafetyManager):
        self.safety = safety_manager
    
    async def execute_safe(self, tool_name: str, tool_execute: Callable, params: Dict) -> Dict:
        """
        Безопасное выполнение tool.
        
        Args:
            tool_name: Название tool
            tool_execute: Функция выполнения
            params: Параметры
        
        Returns:
            Результат выполнения
        """
        # Проверка на опасность
        safety_check = self.safety.is_dangerous(tool_name, params)
        
        if safety_check["is_dangerous"]:
            # Требуется подтверждение
            confirmed = await self.safety.request_confirmation(
                f"{tool_name}({params})",
                safety_check["reason"],
                safety_check["risk_level"]
            )
            
            if not confirmed:
                return {
                    "error": "Команда отменена пользователем",
                    "safety_blocked": True
                }
        
        # Выполнение
        try:
            if asyncio.iscoroutinefunction(tool_execute):
                return await tool_execute(**params)
            else:
                return await asyncio.to_thread(tool_execute, **params)
        except Exception as e:
            return {"error": str(e)}


# Глобальный менеджер
safety_manager: Optional[SafetyManager] = None


def init_safety_manager(config: Dict) -> SafetyManager:
    """Инициализировать менеджер безопасности"""
    global safety_manager
    safety_manager = SafetyManager(config)
    return safety_manager


def get_safety_manager() -> Optional[SafetyManager]:
    """Получить менеджер безопасности"""
    return safety_manager
