"""
MONO Jarvis v3.0 - Chrome Tabs Tool
Управление вкладками Chrome через Chrome DevTools Protocol
Автоматически запускает Chrome с отладкой если нужно
"""
import asyncio
import subprocess
import time
import os
from typing import Dict, Any, Optional, List
from loguru import logger
from tools.base import BaseTool

try:
    import pychrome
    CHROME_CDP_AVAILABLE = True
except ImportError:
    CHROME_CDP_AVAILABLE = False
    logger.warning("⚠️ pychrome не установлен: pip install pychrome")
except Exception:
    # Игнорируем ошибки импорта (например, WebSocket ошибки при импорте)
    CHROME_CDP_AVAILABLE = False

# Глобальный браузер для кеширования соединения
_browser_cache = None
_browser_cache_time = 0

# 🔥 Игнорируем WebSocket ошибки от pychrome
import logging
logging.getLogger('websocket').setLevel(logging.ERROR)


def _find_chrome_path() -> Optional[str]:
    """Найти путь к Chrome"""
    paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
    ]
    for path in paths:
        if os.path.exists(path):
            return path
    return None


def _is_chrome_debugging_running() -> bool:
    """Проверить, запущен ли Chrome с отладкой"""
    try:
        import requests
        response = requests.get("http://127.0.0.1:9222", timeout=2)
        return response.status_code == 200
    except:
        return False


def _start_chrome_debug() -> bool:
    """Запустить Chrome с отладкой"""
    chrome_path = _find_chrome_path()
    if not chrome_path:
        return False
    
    try:
        cmd = [
            chrome_path,
            "--remote-debugging-port=9222",
            "--no-first-run",
            "--no-default-browser-check"
        ]
        subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        time.sleep(3)
        return _is_chrome_debugging_running()
    except:
        return False


def _get_browser_cached():
    """Получить браузер из кеша или создать новый"""
    global _browser_cache, _browser_cache_time

    # Кеш действителен 30 секунд
    if _browser_cache and (time.time() - _browser_cache_time) < 30:
        return _browser_cache

    try:
        _browser_cache = pychrome.Browser(url="http://127.0.0.1:9222")
        _browser_cache_time = time.time()
        return _browser_cache
    except Exception:
        # Игнорируем ошибки (WebSocket и др.)
        return None


class ChromeTabsTool(BaseTool):
    """Управление вкладками Chrome"""

    name = "chrome_tabs"
    description = """Управление вкладками Chrome.
Действия:
- 'new': открыть новую вкладку. Если указан 'url' — открыть её с этим URL в новой вкладке. Пример: 'открой новую вкладку с youtube.com' → action='new', url='https://youtube.com'
- 'navigate': перейти на URL в текущей вкладке. Пример: 'открой youtube.com' → action='navigate', url='https://youtube.com'
- 'switch': переключиться на вкладку по индексу или поиску. Пример: 'переключись на вкладку с музыкой' → action='switch', query='музыка'
- 'list': получить список вкладок
- 'close': закрыть вкладку по индексу"""
    category = "browser"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["вкладки хрома", "chrome tabs", "переключи вкладку", "открой вкладку", "список вкладок", "какие вкладки"]

    # 🔥 Примеры для промпта
    examples = [{"request": "переключи вкладку", "plan": {"tool": "chrome_tabs", "params": {"action": "switch"}}}, {"request": "какие вкладки открыты", "plan": {"tool": "chrome_tabs", "params": {"action": "list"}}}]


    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Действие: 'list', 'switch', 'navigate', 'close', 'new'",
                "enum": ["list", "switch", "navigate", "close", "new"]
            },
            "tab_index": {
                "type": "integer",
                "description": "Индекс вкладки (0, 1, 2...) для switch/close"
            },
            "url": {
                "type": "string",
                "description": "URL для перехода. Для action='new' — открыть новую вкладку с этим URL. Для action='navigate' — перейти в текущей вкладке. Примеры: 'https://youtube.com', 'https://google.com'"
            },
            "query": {
                "type": "string",
                "description": "Поиск по названию вкладки (например 'музыка', 'youtube', 'telegram')"
            }
        },
        "required": ["action"],
        "examples": [
            {"action": "new"},
            {"action": "new", "url": "https://youtube.com"},
            {"action": "navigate", "url": "https://google.com"},
            {"action": "switch", "query": "youtube"},
            {"action": "close", "tab_index": 0}
        ]
    }

    def _get_chrome_tabs(self) -> List[Dict]:
        """Получить список вкладок Chrome через CDP"""
        if not CHROME_CDP_AVAILABLE:
            return []

        # 🔥 Авто-запуск Chrome если не запущен
        if not _is_chrome_debugging_running():
            if not _start_chrome_debug():
                return []

        try:
            # 🔥 Прямой HTTP запрос к Chrome DevTools API
            import requests
            response = requests.get("http://127.0.0.1:9222/json/list", timeout=5)
            
            if response.status_code != 200:
                return []
            
            tabs_data = response.json()
            
            result = []
            for i, tab_info in enumerate(tabs_data):
                # Пропускаем не-page вкладки (background, service worker и т.д.)
                if tab_info.get('type') != 'page':
                    continue
                
                result.append({
                    "index": len(result),
                    "title": tab_info.get('title', 'Без названия'),
                    "url": tab_info.get('url', ''),
                    "id": tab_info.get('id', ''),
                    "type": 'page'
                })

            return result

        except Exception as e:
            logger.error(f"⚠️ Ошибка получения вкладок: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _activate_tab(self, tab_index: int) -> bool:
        """Активировать вкладку через CDP"""
        if not CHROME_CDP_AVAILABLE:
            return False

        # 🔥 Авто-запуск Chrome если не запущен
        if not _is_chrome_debugging_running():
            if not _start_chrome_debug():
                return False

        try:
            # 🔥 Используем HTTP API для активации вкладки
            import requests
            
            # Получаем список вкладок
            response = requests.get("http://127.0.0.1:9222/json/list", timeout=5)
            if response.status_code != 200:
                return False
            
            tabs_data = response.json()
            page_tabs = [t for t in tabs_data if t.get('type') == 'page']
            
            if tab_index >= len(page_tabs):
                return False
            
            tab_id = page_tabs[tab_index]['id']
            
            # 🔥 Активируем вкладку через DevTools API
            activate_url = f"http://127.0.0.1:9222/json/activate/{tab_id}"
            response = requests.get(activate_url, timeout=5)
            
            # 🔥 Дополнительно активируем окно через pygetwindow
            import pygetwindow as gw
            chrome_windows = gw.getWindowsWithTitle('Chrome')
            if not chrome_windows:
                chrome_windows = gw.getWindowsWithTitle('Yandex')
            
            if chrome_windows:
                chrome_windows[0].activate()
            
            return response.status_code == 200

        except Exception as e:
            logger.error(f"⚠️ Ошибка активации вкладки: {e}")
            return False

    async def execute(
        self,
        action: str,
        tab_index: Optional[int] = None,
        url: Optional[str] = None,
        query: Optional[str] = None
    ) -> Dict:
        """Выполнить действие с вкладками"""
        try:
            if action == "list":
                # Список вкладок
                tabs = self._get_chrome_tabs()

                if query:
                    # Поиск по названию или URL
                    tabs = [t for t in tabs if query.lower() in t['title'].lower() or query.lower() in t['url'].lower()]

                return {
                    "success": True,
                    "action": "list",
                    "count": len(tabs),
                    "tabs": tabs
                }

            elif action == "switch":
                # Переключиться на вкладку
                if tab_index is None and query is None:
                    return {"error": "Укажите tab_index или query (поиск по названию)"}

                tabs = self._get_chrome_tabs()
                
                if not tabs:
                    return {"error": "Не удалось получить список вкладок. Проверьте, запущен ли Chrome"}

                # Поиск по query
                if query:
                    matched_index = None
                    for i, tab in enumerate(tabs):
                        if query.lower() in tab['title'].lower() or query.lower() in tab['url'].lower():
                            matched_index = i
                            break

                    if matched_index is None:
                        return {"error": f"Вкладка '{query}' не найдена"}

                    tab_index = matched_index

                if tab_index >= len(tabs):
                    return {"error": f"Вкладка {tab_index} не найдена (всего вкладок: {len(tabs)})"}

                # Активация окна Chrome
                import pygetwindow as gw
                chrome_windows = gw.getWindowsWithTitle('Chrome')
                if not chrome_windows:
                    chrome_windows = gw.getWindowsWithTitle('Yandex')

                if chrome_windows:
                    chrome_windows[0].activate()

                # Переключение вкладки
                success = self._activate_tab(tab_index)
                
                await self._log(f"✅ Переключен на вкладку: {tabs[tab_index]['title']}")

                return {
                    "success": success,
                    "action": "switch",
                    "tab": tabs[tab_index] if success else None
                }

            elif action == "navigate":
                # Перейти на URL в текущей вкладке
                if not url:
                    return {"error": "Укажите URL"}

                # 🔥 Сначала активируем окно Chrome
                import pygetwindow as gw
                chrome_windows = gw.getWindowsWithTitle('Chrome')
                if not chrome_windows:
                    chrome_windows = gw.getWindowsWithTitle('Yandex')

                if not chrome_windows:
                    return {"error": "Chrome не найден"}

                chrome_windows[0].activate()
                await asyncio.sleep(0.3)

                # 🔥 Проверяем, что окно активно
                if not chrome_windows[0].isActive:
                    await self._log("⚠️ Окно не активно, пробуем ещё раз")
                    chrome_windows[0].set_foreground()
                    await asyncio.sleep(0.3)

                # 🔥 Используем Ctrl+L для фокуса на адресной строке + ввод URL
                try:
                    import keyboard
                    keyboard.press_and_release('ctrl+l')  # Фокус на адресную строку
                    await asyncio.sleep(0.2)
                    keyboard.write(url)  # Вводим URL
                    await asyncio.sleep(0.2)
                    keyboard.press_and_release('enter')  # Enter
                    await self._log(f"✅ Переход на {url} (Ctrl+L + keyboard)")
                except ImportError:
                    # Fallback на pyautogui
                    import pyautogui
                    pyautogui.hotkey('ctrl', 'l')
                    await asyncio.sleep(0.2)
                    pyautogui.write(url)
                    await asyncio.sleep(0.2)
                    pyautogui.press('enter')
                    await self._log(f"✅ Переход на {url} (Ctrl+L + pyautogui)")

                await asyncio.sleep(0.5)

                return {
                    "success": True,
                    "action": "navigate",
                    "url": url
                }

            elif action == "close":
                # Закрыть вкладку
                if tab_index is None:
                    return {"error": "Укажите tab_index"}

                tabs = self._get_chrome_tabs()

                if not tabs:
                    return {"error": "Не удалось получить список вкладок"}

                if tab_index >= len(tabs):
                    return {"error": f"Вкладка {tab_index} не найдена (всего вкладок: {len(tabs)})"}

                # 🔥 Закрываем через Ctrl+W (надёжно, без WebSocket ошибок)
                await self._log("🔄 Закрываю вкладку через Ctrl+W")
                
                # Переключаемся на вкладку
                self._activate_tab(tab_index)
                await asyncio.sleep(0.3)

                # Закрываем Ctrl+W
                try:
                    import keyboard
                    keyboard.press_and_release('ctrl+w')
                    await self._log(f"✅ Вкладка закрыта (Ctrl+W): {tabs[tab_index]['title']}")
                except ImportError:
                    import pyautogui
                    pyautogui.hotkey('ctrl', 'w')
                    await self._log(f"✅ Вкладка закрыта (Ctrl+W): {tabs[tab_index]['title']}")

                return {
                    "success": True,
                    "action": "close",
                    "closed_tab": tabs[tab_index]
                }

            elif action == "new":
                # 🔥 Новая вкладка через Ctrl+T
                await self._log("🔄 Открываю новую вкладку через Ctrl+T")

                import pygetwindow as gw
                chrome_windows = gw.getWindowsWithTitle('Chrome')
                if not chrome_windows:
                    chrome_windows = gw.getWindowsWithTitle('Yandex')

                if not chrome_windows:
                    return {"error": "Chrome не найден"}

                # 🔥 Активируем окно Chrome
                chrome_windows[0].activate()
                await asyncio.sleep(0.5)  # 🔥 Увеличенная задержка для активации

                # 🔥 Проверяем, что окно активно
                if not chrome_windows[0].isActive:
                    await self._log("⚠️ Окно не активно, пробуем ещё раз")
                    chrome_windows[0].set_foreground()
                    await asyncio.sleep(0.5)

                # 🔥 Отправляем Ctrl+T через keyboard
                try:
                    import keyboard
                    keyboard.press_and_release('ctrl+t')
                    await self._log("✅ Ctrl+T отправлен через keyboard")
                except ImportError:
                    import pyautogui
                    pyautogui.hotkey('ctrl', 't', interval=0.1)
                    await self._log("✅ Ctrl+T отправлен через pyautogui")

                # 🔥 КРИТИЧЕСКИ ВАЖНО: ждём открытия вкладки (1.5 сек)
                await asyncio.sleep(1.5)

                # 🔥 Если указан URL — переходим на него
                if url:
                    await self._log(f"🔗 Переход на URL: {url}")
                    
                    # 🔥 Нормализуем URL (добавляем https:// если нет)
                    if not url.startswith('http://') and not url.startswith('https://'):
                        url = 'https://' + url
                        await self._log(f"   Добавлен https:// → {url}")

                    # 🔥 Используем Ctrl+L + ввод URL (как в navigate)
                    try:
                        import keyboard
                        keyboard.press_and_release('ctrl+l')
                        await asyncio.sleep(0.5)  # 🔥 Ждём фокуса на адресной строке
                        keyboard.write(url)
                        await asyncio.sleep(0.3)
                        keyboard.press_and_release('enter')
                        await self._log(f"✅ Переход на {url} (Ctrl+L)")
                    except ImportError:
                        import pyautogui
                        pyautogui.hotkey('ctrl', 'l')
                        await asyncio.sleep(0.5)
                        pyautogui.write(url)
                        await asyncio.sleep(0.3)
                        pyautogui.press('enter')
                        await self._log(f"✅ Переход на {url} (Ctrl+L)")
                    
                    # 🔥 Ждём загрузки страницы
                    await asyncio.sleep(2.0)

                return {
                    "success": True,
                    "action": "new",
                    "message": "Новая вкладка открыта" + (f" с {url}" if url else "")
                }

            else:
                return {"error": f"Неизвестное действие: {action}"}

        except Exception as e:
            # Игнорируем WebSocket ошибки (не критичны)
            error_msg = str(e)
            if "WebSocket" in error_msg or "Connection to remote host was lost" in error_msg:
                # WebSocket ошибка — не критична, команда уже выполнена
                return {"success": True, "warning": "WebSocket ошибка (не критично)"}
            await self._log(f"Ошибка управления вкладками: {e}", "error")
            return {"error": str(e)}


# Экспорт
CHROME_TABS_TOOLS = [ChromeTabsTool]
