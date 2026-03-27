"""
MONO Jarvis v3.0 - Chrome Launcher
Автоматический запуск Chrome с отладкой
"""
import subprocess
import time
import os
from typing import Dict, Any, Optional
from tools.base import BaseTool


class ChromeLauncherTool(BaseTool):
    """Автоматический запуск Chrome с отладкой"""

    name = "chrome_launcher"
    description = "Запуск Chrome с отладкой для управления вкладками"
    category = "browser"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["запусти хром", "chrome launcher", "открой chrome", "запустить chrome", "браузер старт"]

    # 🔥 Примеры для промпта
    examples = [{"request": "запусти хром", "plan": {"tool": "chrome_launcher", "params": {"action": "start"}}}]


    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Действие: 'start', 'check', 'restart'",
                "enum": ["start", "check", "restart"]
            },
            "browser": {
                "type": "string",
                "description": "Браузер: 'chrome', 'yandex', 'edge'",
                "enum": ["chrome", "yandex", "edge"]
            },
            "url": {
                "type": "string",
                "description": "URL для открытия (опционально)"
            }
        },
        "required": ["action"]
    }

    def _find_chrome_path(self, browser: str = "chrome") -> Optional[str]:
        """Найти путь к браузеру"""
        paths = {
            "chrome": [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
            ],
            "yandex": [
                r"C:\Program Files\Yandex\YandexBrowser\Application\browser.exe",
                r"C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe")
            ],
            "edge": [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
            ]
        }

        for path in paths.get(browser, []):
            if os.path.exists(path):
                return path

        return None

    def _is_chrome_running(self, browser: str = "chrome") -> bool:
        """Проверить, запущен ли браузер с отладкой"""
        try:
            import requests
            response = requests.get("http://127.0.0.1:9222", timeout=2)
            return response.status_code == 200
        except:
            return False

    def _start_chrome(self, browser: str = "chrome", url: Optional[str] = None) -> bool:
        """Запустить браузер с отладкой"""
        exe_path = self._find_chrome_path(browser)
        
        if not exe_path:
            return False

        try:
            # Команда запуска
            cmd = [
                exe_path,
                "--remote-debugging-port=9222",
                "--no-first-run",
                "--no-default-browser-check"
            ]

            # Если есть URL — добавляем
            if url:
                cmd.append(url)

            # Запуск
            subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            
            # Ждём пока запустится
            time.sleep(3)

            return self._is_chrome_running(browser)

        except Exception as e:
            return False

    async def execute(
        self,
        action: str,
        browser: str = "chrome",
        url: Optional[str] = None
    ) -> Dict:
        """Выполнить действие"""
        try:
            if action == "check":
                # Проверка
                is_running = self._is_chrome_running(browser)
                return {
                    "success": True,
                    "action": "check",
                    "running": is_running,
                    "browser": browser
                }

            elif action == "start":
                # Запуск
                if self._is_chrome_running(browser):
                    return {
                        "success": True,
                        "action": "start",
                        "message": f"{browser} уже запущен с отладкой",
                        "already_running": True
                    }

                success = self._start_chrome(browser, url)
                
                if success:
                    return {
                        "success": True,
                        "action": "start",
                        "message": f"{browser} запущен с отладкой",
                        "browser": browser,
                        "url": url
                    }
                else:
                    return {
                        "error": f"Не удалось запустить {browser}. Проверьте путь к исполняемому файлу."
                    }

            elif action == "restart":
                # Перезапуск
                # Закрываем все процессы браузера
                import os
                os.system(f"taskkill /f /im {browser}.exe 2>nul")
                time.sleep(2)

                success = self._start_chrome(browser, url)
                
                return {
                    "success": success,
                    "action": "restart",
                    "message": f"{browser} перезапущен" if success else "Не удалось перезапустить"
                }

            else:
                return {"error": f"Неизвестное действие: {action}"}

        except Exception as e:
            await self._log(f"Ошибка запуска браузера: {e}", "error")
            return {"error": str(e)}


# Экспорт
CHROME_LAUNCHER_TOOLS = [ChromeLauncherTool]
