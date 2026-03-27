"""
MONO Jarvis v3.0 - Browser Window Tools
Управление окнами браузера через pygetwindow
"""
import asyncio
from typing import Dict, Any, Optional
from tools.base import BaseTool

try:
    import pygetwindow as gw
    import pyautogui
    GETWINDOW_AVAILABLE = True
except ImportError:
    GETWINDOW_AVAILABLE = False


class BrowserWindowTool(BaseTool):
    """Переключение на окно браузера"""

    name = "browser_window"
    description = "Переключиться на окно браузера (Chrome, Яндекс, Edge) по названию"
    category = "browser"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["браузер окно", "browser window", "переключи на браузер", "окно chrome", "управление браузером"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "переключи на браузер", "plan": {"tool": "browser_window", "params": {"action": "activate"}}},
        {"request": "покажи окна браузера", "plan": {"tool": "browser_window", "params": {"action": "list"}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Действие: 'activate', 'list', 'close'",
                "enum": ["activate", "list", "close"]
            },
            "window_title": {
                "type": "string",
                "description": "Название окна (часть заголовка, например 'музыка', 'youtube')"
            },
            "browser": {
                "type": "string",
                "description": "Браузер: 'chrome', 'yandex', 'edge', 'firefox', 'any'",
                "enum": ["chrome", "yandex", "edge", "firefox", "any"]
            }
        },
        "required": ["action"]
    }

    def _find_browser_windows(self, browser: str = "any") -> list:
        """Найти окна браузеров"""
        if not GETWINDOW_AVAILABLE:
            return []

        browser_map = {
            "chrome": ["chrome", "google"],
            "yandex": ["yandex", "яндекс"],
            "edge": ["edge", "microsoft edge"],
            "firefox": ["firefox", "mozilla"],
            "any": ["chrome", "yandex", "edge", "firefox", "opera", "safari"]
        }

        keywords = browser_map.get(browser.lower(), browser_map["any"])
        windows = gw.getAllTitles()

        result = []
        for i, title in enumerate(windows):
            title_lower = title.lower()
            if any(kw in title_lower for kw in keywords):
                if title.strip():  # Не пустое окно
                    result.append({
                        "index": len(result),
                        "title": title,
                        "browser": self._detect_browser(title)
                    })

        return result

    def _detect_browser(self, title: str) -> str:
        """Определить браузер по заголовку"""
        title_lower = title.lower()
        if "yandex" in title_lower or "яндекс" in title_lower:
            return "yandex"
        elif "chrome" in title_lower:
            return "chrome"
        elif "edge" in title_lower:
            return "edge"
        elif "firefox" in title_lower:
            return "firefox"
        elif "opera" in title_lower:
            return "opera"
        else:
            return "unknown"

    def _activate_window(self, title: str) -> bool:
        """Активировать окно"""
        if not GETWINDOW_AVAILABLE:
            return False

        try:
            windows = gw.getWindowsWithTitle(title)
            if windows:
                windows[0].activate()
                return True
        except:
            pass
        return False

    async def execute(
        self,
        action: str,
        window_title: Optional[str] = None,
        browser: str = "any"
    ) -> Dict:
        """Выполнить действие с окном"""
        try:
            if action == "list":
                # Список окон
                windows = self._find_browser_windows(browser)
                return {
                    "success": True,
                    "action": "list",
                    "count": len(windows),
                    "windows": windows
                }

            elif action == "activate":
                # Активировать окно
                if not window_title:
                    return {"error": "Укажите window_title"}

                # Ищем окно по части названия
                windows = self._find_browser_windows(browser)
                matched = None

                for win in windows:
                    if window_title.lower() in win["title"].lower():
                        matched = win
                        break

                if not matched:
                    # Если не нашли точное совпадение, пробуем активировать последнее окно браузера
                    if windows:
                        matched = windows[-1]  # Последнее окно
                    else:
                        return {"error": f"Окно '{window_title}' не найдено"}

                success = self._activate_window(matched["title"])

                return {
                    "success": success,
                    "action": "activate",
                    "window": matched["title"] if success else None
                }

            elif action == "close":
                # Закрыть окно
                if not window_title:
                    return {"error": "Укажите window_title"}

                windows = gw.getWindowsWithTitle(window_title)
                if not windows:
                    return {"error": f"Окно '{window_title}' не найдено"}

                windows[0].close()
                return {
                    "success": True,
                    "action": "close",
                    "closed": window_title
                }

            else:
                return {"error": f"Неизвестное действие: {action}"}

        except Exception as e:
            await self._log(f"Ошибка управления окном: {e}", "error")
            return {"error": str(e)}


# Экспорт
BROWSER_WINDOW_TOOLS = [BrowserWindowTool]
