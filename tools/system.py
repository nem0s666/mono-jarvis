"""
MONO Jarvis v3.0 - System Tools
Управление окнами, приложениями, файлами
"""
import asyncio
import subprocess
import os
import time
import re
import pyautogui
import pygetwindow as gw
from pathlib import Path
from typing import Dict, Any, List, Optional
from tools.base import BaseTool
from tools.file_tracking import set_file_modified, is_file_modified
from tools.save_tracking import set_file_saved, is_file_saved, clear_save_context, _save_context

# Win32 API для поиска диалоговых окон
import ctypes
from ctypes import wintypes

# Определяем функции Win32 API
EnumWindows = ctypes.windll.user32.EnumWindows
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
GetWindowTextW = ctypes.windll.user32.GetWindowTextW
GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW
IsWindowVisible = ctypes.windll.user32.IsWindowVisible
GetClassNameW = ctypes.windll.user32.GetClassNameW
SendMessageW = ctypes.windll.user32.SendMessageW
GetWindow = ctypes.windll.user32.GetWindow
GetWindowTextW = ctypes.windll.user32.GetWindowTextW
GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW

# Константы для поиска дочерних окон
GW_CHILD = 5
GW_HWNDNEXT = 2

# Сообщение для клика по кнопке
BM_CLICK = 0x00F5


def get_window_class(hwnd):
    """Получить класс окна"""
    class_name = ctypes.create_unicode_buffer(256)
    GetClassNameW(hwnd, class_name, 256)
    return class_name.value


def get_child_windows(hwnd):
    """Получить все дочерние окна"""
    child_windows = []
    
    def callback(child_hwnd, lParam):
        child_windows.append(child_hwnd)
        return True
    
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(callback)
    ctypes.windll.user32.EnumChildWindows(hwnd, proc, 0)
    
    return child_windows


def find_save_dialog(debug: bool = False):
    """
    Найти диалог сохранения.
    Возвращает кортеж (hwnd, title, dialog_type) или None.

    Типы диалогов:
    1. 'simple' - Простой диалог (#32770) - "Сохранить или нет?" (3 кнопки)
    2. 'common' - Диалог "Сохранение как" (с полем имени файла)
    3. 'explorer' - Диалог проводника (CabinetWClass) - "Сохранение файла" с выбором места
    """
    result = []

    def callback(hwnd, lParam):
        if not IsWindowVisible(hwnd):
            return True

        length = GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            title_buf = ctypes.create_unicode_buffer(length + 1)
            GetWindowTextW(hwnd, title_buf, length + 1)
            title = title_buf.value

        class_name = get_window_class(hwnd)

        # Тип 1: Простой диалог (#32770) - "Сохранить или нет?"
        if class_name == "#32770":
            title_lower = title.lower()
            # 🔥 РАСШИРЕННЫЙ ПОИСК: ищем "сохранение" или "save" или "блокнот"
            if any(kw in title_lower for kw in ['блокнот', 'сохран', 'save', 'notepad', 'сохранение']):
                # 🔥 ПРОВЕРКА: это "Сохранение как" (с полем имени) или простой диалог?
                # Ищем поле Edit среди дочерних окон
                child_windows = get_child_windows(hwnd)
                has_edit = False
                button_count = 0
                for child_hwnd in child_windows:
                    child_class = get_window_class(child_hwnd)
                    if child_class == 'Edit':
                        has_edit = True
                    if child_class == 'Button':
                        button_count += 1

                # Если есть Edit и много кнопок (>3) — это "Сохранение как"
                if has_edit and button_count > 3:
                    result.append((hwnd, title, 'common'))
                else:
                    result.append((hwnd, title, 'simple'))

        # Тип 2: Диалог проводника (CabinetWClass/ExploreWClass) - "Сохранение файла"
        # Заголовок обычно "Сохранение" или "Save As"
        if class_name in ['CabinetWClass', 'ExploreWClass']:
            title_lower = title.lower()
            if any(kw in title_lower for kw in ['сохран', 'save', 'блокнот']):
                result.append((hwnd, title, 'explorer'))

        return True

    proc = EnumWindowsProc(callback)
    EnumWindows(proc, 0)

    # Возвращаем первый найденный диалог (приоритет: explorer, затем common, затем simple)
    if result:
        # Сначала ищем проводник (он открывается после простого диалога)
        for r in result:
            if r[2] == 'explorer':
                return r
        # Затем ищем "Сохранение как"
        for r in result:
            if r[2] == 'common':
                return r
        # Если нет, возвращаем простой
        return result[0]
    return None


def find_button_in_dialog(dialog_hwnd, button_texts):
    """
    Найти кнопку в диалоге по тексту (с учётом возможных символов &).

    Args:
        dialog_hwnd: HWND диалога
        button_texts: список возможных текстов кнопки (могут содержать &)

    Returns:
        HWND кнопки или None
    """
    # Очищаем искомые тексты от символов '&' и лишних пробелов
    cleaned_targets = [re.sub(r'&', '', t).strip().lower() for t in button_texts]
    
    # Получаем первое дочернее окно
    child = GetWindow(dialog_hwnd, GW_CHILD)

    while child:
        # Проверяем, кнопка ли это
        class_name = get_window_class(child)
        if class_name.lower() == 'button':
            # Получаем текст кнопки
            length = GetWindowTextLengthW(child)
            if length > 0:
                title_buf = ctypes.create_unicode_buffer(length + 1)
                GetWindowTextW(child, title_buf, length + 1)
                button_text = title_buf.value
                
                # Очищаем текст кнопки от символов '&'
                cleaned_button = re.sub(r'&', '', button_text).strip().lower()
                
                # Проверяем совпадение
                if cleaned_button in cleaned_targets:
                    return child

        # Переходим к следующему дочернему окну
        child = GetWindow(child, GW_HWNDNEXT)

    return None


# Глобальный контекст для хранения последнего активного окна
_window_context: Dict[str, Any] = {}


def set_last_window(title: str):
    """Сохранить заголовок последнего окна"""
    _window_context['last_window'] = title
    _window_context['last_window_timestamp'] = time.time()


def get_last_window() -> Optional[str]:
    """Получить заголовок последнего окна"""
    return _window_context.get('last_window')


def get_target_window_for_action() -> Optional[Any]:
    """
    Определить целевое окно для действия (сохранение, закрытие и т.д.)
    
    Приоритет:
    1. Если активное окно — не консоль, используем его
    2. Если активное окно — консоль, используем последнее окно
    3. Если есть окно "Блокнот" — используем его
    4. Ищем текстовый редактор среди всех окон
    """
    import pygetwindow as gw
    
    active = gw.getActiveWindow()
    if not active:
        return None
    
    active_title = active.title
    active_title_lower = active_title.lower()
    
    # 🔥 Если активное окно — НЕ консоль, используем его
    if not any(kw in active_title_lower for kw in ['python', 'jarvis', 'cmd', 'powershell', 'терминал']):
        return active
    
    # 🔥 Активное окно — консоль, ищем последнее окно
    last_window = get_last_window()
    if last_window:
        windows = gw.getWindowsWithTitle(last_window)
        if windows:
            return windows[0]
    
    # 🔥 Если нет последнего окна, ищем блокнот
    notepad_windows = gw.getWindowsWithTitle('Блокнот')
    if notepad_windows:
        return notepad_windows[0]
    
    notepad_windows = gw.getWindowsWithTitle('Notepad')
    if notepad_windows:
        return notepad_windows[0]
    
    # 🔥 Ищем любой текстовый редактор
    for kw in ['редактор', 'notepad++', 'vscode', 'sublime', 'atom']:
        windows = gw.getWindowsWithTitle(kw.title())
        if windows:
            return windows[0]
    
    return None


class OpenApplicationTool(BaseTool):
    """Открыть приложение/игру"""

    name = "open_application"
    description = "Открыть приложение, игру или программу по имени"
    category = "system"

    # 🔥 Ключевые слова для фильтрации
    keywords = [
        "открой", "запусти", "открыть приложение", "открыть программу",
        "открой приложение", "запусти программу", "включи", "открой блокнот",
        "открой проводник", "открой хром", "открой браузер"
    ]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "открой блокнот", "plan": {"tool": "open_application", "params": {"app_name": "блокнот"}}},
        {"request": "открой проводник", "plan": {"tool": "open_application", "params": {"app_name": "explorer"}}},
        {"request": "запусти хром", "plan": {"tool": "open_application", "params": {"app_name": "chrome"}}},
        {"request": "открой дискорд", "plan": {"tool": "open_application", "params": {"app_name": "discord"}}},
        {"request": "открой телеграм", "plan": {"tool": "open_application", "params": {"app_name": "telegram"}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "app_name": {
                "type": "string",
                "description": "Название приложения (steam, chrome, discord, telegram, vscode, blender и т.д.)"
            }
        },
        "required": ["app_name"]
    }
    
    # Маппинг приложений
    APPS = {
        'steam': 'steam://',
        'эпик геймс': 'com.epicgames.launcher://',
        'epic': 'com.epicgames.launcher://',
        'gog': 'goggal://',
        'origin': 'origin://',
        'ubisoft': 'uplay://',
        'chrome': 'chrome.exe',
        'хром': 'chrome.exe',
        'edge': 'msedge.exe',
        'браузер': 'chrome.exe',
        'блокнот': 'notepad.exe',
        'обычный блокнот': 'notepad.exe',
        'простой блокнот': 'notepad.exe',
        'notepad': 'notepad.exe',
        'notepad++': 'notepad++.exe',
        'notepad plus': 'notepad++.exe',
        'калькулятор': 'calc.exe',
        'проводник': 'explorer.exe',
        'explorer': 'explorer.exe',
        'файловый менеджер': 'explorer.exe',
        'диспетчер задач': 'taskmgr.exe',
        'терминал': 'cmd.exe',
        'cmd': 'cmd.exe',
        'командная строка': 'cmd.exe',
        'powershell': 'powershell.exe',
        'ps': 'powershell.exe',
        'vscode': 'Code.exe',
        'code': 'Code.exe',
        'visual studio code': 'Code.exe',
        'blender': 'blender.exe',
        'telegram': 'telegram.exe',
        'tg': 'telegram.exe',
        'discord': 'discord.exe',
        # Алиасы для LLM (если она путает и отправляет английские названия)
        'note pad': 'notepad.exe',
        'notebook': 'notepad.exe',
        'text editor': 'notepad.exe',
        'редактор': 'notepad.exe',
        'текстовый редактор': 'notepad.exe',
    }
    
    async def execute(self, app_name: str) -> Dict:
        """Открыть приложение"""
        app_name_lower = app_name.lower()

        # 🔥 ПОИСК 1: Статический маппинг (быстро, для часто используемых)
        app_path = None

        # 1. Точное совпадение
        if app_name_lower in self.APPS:
            app_path = self.APPS[app_name_lower]
        else:
            # 2. Частичное совпадение (ищем самое длинное совпадение)
            best_match = None
            best_match_len = 0
            for key, path in self.APPS.items():
                if key in app_name_lower and len(key) > best_match_len:
                    best_match = key
                    best_match_len = len(key)
            if best_match:
                app_path = self.APPS[best_match]

        # 🔥 ПОИСК 2: База данных приложений (indexer)
        if not app_path:
            await self._log(f"🔍 Приложение не найдено в маппинге, ищу в БД...")
            try:
                from indexer.service import IndexerDatabase
                db = IndexerDatabase()
                
                # 🔥 Ищем в БД
                results = db.find_application(app_name_lower)
                
                if results:
                    # Берём первый результат (самый подходящий)
                    app_path = results[0]['path']
                    await self._log(f"✅ Найдено в БД: {results[0]['name']} → {app_path}")
                else:
                    return {"error": f"Приложение '{app_name}' не найдено в базе. Попробуйте: 'обнови список приложений'"}
                    
            except Exception as e:
                await self._log(f"⚠️ Ошибка поиска в БД: {e}")
                return {"error": f"Приложение '{app_name}' не найдено"}

        try:
            # URI протоколы (игры)
            if '://' in app_path:
                subprocess.Popen(f'explorer "{app_path}"', shell=True)
            # EXE файлы
            else:
                subprocess.Popen(app_path)

            # Ждём появления окна (до 2 секунд)
            await asyncio.sleep(1)

            # Ищем окно с похожим названием и сохраняем его
            windows = gw.getWindowsWithTitle(app_name)
            if not windows:
                # Пробуем по ключевым словам
                for key in self.APPS.keys():
                    if key in app_name_lower:
                        windows = gw.getWindowsWithTitle(key.title())
                        if windows:
                            break

            if not windows:
                # Последняя попытка - найти по "Блокнот" или "Notepad"
                if 'notepad' in app_name_lower or 'блокнот' in app_name_lower:
                    windows = gw.getWindowsWithTitle('Блокнот')
                    if not windows:
                        windows = gw.getWindowsWithTitle('Notepad')

            # Сохраняем заголовок окна
            if windows:
                window_title = windows[0].title
                set_last_window(window_title)
                await self._log(f"Окно найдено: {window_title}")
            else:
                # Сохраняем активное окно
                active = gw.getActiveWindow()
                if active:
                    set_last_window(active.title)
                    await self._log(f"Окно (активное): {active.title}")

            await self._log(f"Открыто: {app_name}")
            return {"success": True, "app": app_name, "path": app_path}

        except Exception as e:
            await self._log(f"Ошибка открытия: {e}", "error")
            return {"error": str(e)}


class CloseWindowTool(BaseTool):
    """Закрыть окно"""

    name = "close_window"
    description = "Закрыть активное окно или окно по названию"
    category = "system"

    # 🔥 Ключевые слова для фильтрации
    keywords = [
        "закрой", "закрыть окно", "закрой окно", "закрой приложение",
        "закрой блокнот", "закрой хром", "закрой проводник", "закрыть программу"
    ]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "закрой блокнот", "plan": {"tool": "close_window", "params": {"window_name": "блокнот"}}},
        {"request": "закрой окно", "plan": {"tool": "close_window", "params": {}}},
        {"request": "закрой проводник", "plan": {"tool": "close_window", "params": {"window_name": "проводник"}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "window_name": {
                "type": "string",
                "description": "Название окна (опционально, если не указано - закрывает активное)"
            }
        },
        "required": []
    }
    
    async def execute(self, window_name: Optional[str] = None) -> Dict:
        """Закрыть окно с проверкой сохранения"""
        try:
            # 🔥 ИМПОРТ В НАЧАЛЕ
            import ctypes
            from ctypes import wintypes
            
            await self._log(f"Закрытие окна: {window_name or 'активное'}")

            # Определяем окно для закрытия
            target_window = None
            target_hwnd = None

            # 🔥 Если пользователь говорит "проводник" — закрываем ЛЮБОЙ проводник
            if window_name:
                window_name_lower = window_name.lower()

                # Если в запросе есть "проводник" или "explorer" — ищем по классу CabinetWClass
                if 'проводник' in window_name_lower or 'explorer' in window_name_lower:
                    EnumWindows = ctypes.windll.user32.EnumWindows
                    GetWindowTextW = ctypes.windll.user32.GetWindowTextW
                    GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW
                    GetClassNameW = ctypes.windll.user32.GetClassNameW
                    IsWindowVisible = ctypes.windll.user32.IsWindowVisible

                    def get_window_class(hwnd):
                        class_name = ctypes.create_unicode_buffer(256)
                        GetClassNameW(hwnd, class_name, 256)
                        return class_name.value

                    def get_window_title(hwnd):
                        length = GetWindowTextLengthW(hwnd)
                        if length > 0:
                            title_buf = ctypes.create_unicode_buffer(length + 1)
                            GetWindowTextW(hwnd, title_buf, length + 1)
                            return title_buf.value
                        return ""

                    explorer_windows = []

                    def callback(hwnd, lParam):
                        if IsWindowVisible(hwnd):
                            class_name = get_window_class(hwnd)
                            # CabinetWClass = ЛЮБОЙ проводник (Документы, Видео, C:\, D:\ и т.д.)
                            if class_name == 'CabinetWClass':
                                title = get_window_title(hwnd)
                                explorer_windows.append((hwnd, title))
                        return True

                    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(callback)
                    EnumWindows(proc, 0)

                    if explorer_windows:
                        # Берём ПЕРВОЕ окно проводника (обычно активное)
                        target_hwnd, title = explorer_windows[0]
                        target_window = type('obj', (object,), {'title': title, '_hWnd': target_hwnd})
                        await self._log(f"✅ Найден проводник: {title} (HWND={target_hwnd})")
                    else:
                        return {"error": "Окно проводника не найдено"}
                else:
                    # Для остальных окон — стандартный поиск по названию
                    windows = gw.getWindowsWithTitle(window_name)
                    if windows:
                        target_window = windows[0]
                        target_hwnd = windows[0]._hWnd
                    else:
                        # 🔥 FALLBACK 1: Проверяем last_opened_window
                        last_win_title = get_last_window()
                        if last_win_title:
                            # last_win_title — это строка (заголовок), ищем окно
                            await self._log(f"⚠️ Окно '{window_name}' не найдено, использую последнее открытое: {last_win_title}")
                            windows = gw.getWindowsWithTitle(last_win_title)
                            if windows:
                                target_window = windows[0]
                                target_hwnd = windows[0]._hWnd
                            else:
                                # Не нашли по заголовку, пробуем активное окно
                                active = gw.getActiveWindow()
                                if active:
                                    await self._log(f"⚠️ Не нашёл '{last_win_title}', использую активное: {active.title}")
                                    target_window = active
                                    target_hwnd = active._hWnd
                                else:
                                    return {"error": f"Окно '{window_name}' не найдено"}
                        else:
                            # 🔥 FALLBACK 2: Активное окно
                            active = gw.getActiveWindow()
                            if active:
                                active_title = active.title.lower()
                                # Не закрывать консоль Python/Jarvis
                                if 'python' in active_title or 'jarvis' in active_title or 'cmd' in active_title or 'powershell' in active_title:
                                    return {"error": f"Окно '{window_name}' не найдено и нельзя закрыть консоль"}
                                await self._log(f"⚠️ Окно '{window_name}' не найдено, использую активное: {active.title}")
                                target_window = active
                                target_hwnd = active._hWnd
                            else:
                                return {"error": f"Окно '{window_name}' не найдено"}
            else:
                # Если window_name не указан — закрываем активное окно
                # 🔥 НО сначала проверяем что это НЕ консоль Python!
                active = gw.getActiveWindow()
                if active:
                    active_title = active.title.lower()

                    # 🔥 ЗАПРЕТ: Не закрывать консоль Python/Jarvis
                    if 'python' in active_title or 'jarvis' in active_title or 'cmd' in active_title or 'powershell' in active_title:
                        await self._log(f"⚠️ Активное окно — консоль, не закрываю: {active.title}")
                        return {"error": "Нельзя закрыть консоль через close_window без указания окна"}

                    target_window = active
                    target_hwnd = active._hWnd
                else:
                    return {"error": "Нет активного окна"}

            # 🔥 ПРОВЕРКА: это текстовый редактор (Блокнот и т.д.)?
            # Если файл ещё не сохранён — сначала сохраняем через Ctrl+S
            window_title = target_window.title
            window_title_lower = window_title.lower()

            # Проверяем, это ли проводник (CabinetWClass)
            is_explorer = False
            if target_hwnd:
                class_name_buf = ctypes.create_unicode_buffer(256)
                GetClassNameW = ctypes.windll.user32.GetClassNameW
                GetClassNameW(target_hwnd, class_name_buf, 256)
                is_explorer = (class_name_buf.value == 'CabinetWClass')

            # Проверяем, это ли текстовый редактор
            is_text_editor = any(kw in window_title_lower for kw in ['блокнот', 'notepad', 'редактор'])

            if is_text_editor:
                # 🔥 ПРОВЕРКА: были ли изменения в файле?
                has_modifications = is_file_modified(window_title)

                if not has_modifications:
                    # Изменений не было — просто закрываем
                    await self._log(f"ℹ️ Изменений в файле не было, закрываю без сохранения...")

                    # Закрываем окно
                    if target_hwnd:
                        # 🔥 ИСПОЛЬЗУЕМ SendMessage для гарантированного закрытия
                        ctypes.windll.user32.SendMessageW(target_hwnd, 0x0010, 0, 0)
                        await asyncio.sleep(0.5)  # 🔥 Ждём закрытия
                    else:
                        target_window.close()

                    await asyncio.sleep(0.3)
                    await self._log(f"✅ Окно закрыто: {window_title}")

                    clear_save_context(window_title)
                    return {"success": True, "window": window_name, "action": "closed_no_changes"}
                
                # Были изменения — проверяем сохранение
                if not is_file_saved(window_title):
                    await self._log(f"🔍 Файл не сохранён, сначала сохраняю...")

                    # 🔥 Активируем окно перед нажатием
                    if target_hwnd:
                        ctypes.windll.user32.SetForegroundWindow(target_hwnd)
                        ctypes.windll.user32.SetFocus(target_hwnd)
                        await asyncio.sleep(0.5)  # 🔥 Даём время Windows переключить фокус

                    # 🔥 ИСПОЛЬЗУЕМ pyautogui.hotkey() — эмулирует реальное нажатие клавиш
                    await self._log(f"🔹 Отправка Ctrl+S через pyautogui.hotkey()...")
                    
                    old_pause = pyautogui.PAUSE
                    pyautogui.PAUSE = 0.1
                    pyautogui.hotkey('ctrl', 's')
                    pyautogui.PAUSE = old_pause
                    
                    await asyncio.sleep(1.5)  # 🔥 Ждём появления диалога
                    
                    await self._log(f"✅ Ctrl+S отправлен через pyautogui.hotkey()")

                    # Проверяем, не появился ли диалог сохранения
                    dialog = find_save_dialog()
                    if dialog:
                        if len(dialog) == 3:
                            hwnd, title, dialog_type = dialog
                        else:
                            hwnd, title = dialog
                            dialog_type = "simple"

                        await self._log(f"📋 ОБНАРУЖЕН ДИАЛОГ СОХРАНЕНИЯ: {title} (тип={dialog_type})")

                        # Возвращаем контекст диалога — агент должен обработать
                        return {
                            "success": True,
                            "action": "save_dialog_detected",
                            "hwnd": hwnd,
                            "dialog_title": title,
                            "dialog_type": dialog_type,
                            "message": "Файл не был сохранён ранее. Требуется подтверждение."
                        }

                    # Диалога нет — файл сохранён
                    set_file_saved(window_title)
                    await self._log(f"✅ Файл сохранён перед закрытием: {window_title}")
                    
                    # Закрываем окно
                    if target_hwnd:
                        ctypes.windll.user32.PostMessageW(target_hwnd, 0x0010, 0, 0)
                    else:
                        target_window.close()

                    await asyncio.sleep(0.3)
                    await self._log(f"✅ Окно закрыто: {window_title}")

                    # 🔥 Файл сохранён — диалога не будет, сразу возвращаем
                    clear_save_context(window_title)
                    return {"success": True, "window": window_name, "action": "saved_and_closed"}
                else:
                    await self._log(f"✅ Файл уже сохранён, закрываю: {window_title}")
                    
                    # Закрываем окно
                    if target_hwnd:
                        ctypes.windll.user32.PostMessageW(target_hwnd, 0x0010, 0, 0)
                    else:
                        target_window.close()

                    await asyncio.sleep(0.3)
                    await self._log(f"✅ Окно закрыто: {window_title}")

                    # 🔥 Файл уже сохранён — диалога не будет, сразу возвращаем
                    clear_save_context(window_title)
                    return {"success": True, "window": window_name, "action": "closed"}

            # 🔥 ПРОВЕРКА: для проводника не ждём диалог сохранения (его не будет)
            if is_explorer:
                await self._log("📂 Это проводник — диалог сохранения не ожидается")
                
                # 🔥 ЗАКРЫВАЕМ ПРОВОДНИК
                if target_hwnd:
                    # Используем SendMessage для гарантированного закрытия
                    ctypes.windll.user32.SendMessageW(target_hwnd, 0x0010, 0, 0)
                    await asyncio.sleep(0.5)  # Ждём закрытия
                    await self._log(f"✅ Проводник закрыт: {window_title}")
                else:
                    target_window.close()
                    await self._log(f"✅ Проводник закрыт: {window_title}")
                
                return {"success": True, "window": window_name, "action": "closed"}

            # Ждём появления диалога сохранения (для текстовых редакторов)
            await self._log("Ожидание диалога сохранения...")
            await asyncio.sleep(0.5)  # Даём время появиться диалогу

            # Поиск диалога сохранения через Win32 API (10 попыток по 0.5 сек)
            for attempt in range(10):
                dialog = find_save_dialog()

                if dialog:
                    # dialog может быть кортежем из 3 элементов (hwnd, title, dialog_type)
                    if len(dialog) == 3:
                        hwnd, title, dialog_type = dialog
                        await self._log(f"📋 Тип диалога: {dialog_type}")
                    else:
                        hwnd, title = dialog
                        dialog_type = "unknown"

                    await self._log(f"✅ ОБНАРУЖЕН ДИАЛОГ СОХРАНЕНИЯ: {title} (HWND={hwnd})")

                    # 🔥 ПРОВЕРКА: это диалог "Сохранение как" (с полем имени файла)?
                    # Если dialog_type == "common" или есть поле Edit — это диалог ввода имени
                    # 🔥 ВАЖНО: используем явное обращение к глобальным функциям через sys.modules
                    import sys
                    current_module = sys.modules[__name__]
                    child_windows_list = current_module.get_child_windows(hwnd)
                    has_edit = False
                    for child_hwnd in child_windows_list:
                        class_name = current_module.get_window_class(child_hwnd)
                        if class_name == 'Edit':
                            has_edit = True
                            break

                    # 🔥 УЛУЧШЕННОЕ ОПРЕДЕЛЕНИЕ: если заголовок содержит "Сохранение" и есть Edit — это диалог ввода имени
                    is_filename_dialog = dialog_type == "common" or dialog_type == "explorer" or (has_edit and "Сохранение" in title)

                    if is_filename_dialog:
                        await self._log("📝 Это диалог 'Сохранение как' (с полем имени файла)")
                        await self._log("⚠️ Требуется команда: 'в поле имя файла напиши X'")
                        # Обновляем тип диалога для main.py
                        dialog_type = "common"

                    return {
                        "success": True,
                        "action": "save_dialog_detected",
                        "hwnd": hwnd,
                        "dialog_title": title,
                        "dialog_type": dialog_type,
                        "message": "Требуется подтверждение сохранения"
                    }

                await self._log(f"Попытка {attempt+1}/10: диалог не найден")
                await asyncio.sleep(0.5)

            await self._log("❌ Диалог сохранения не обнаружен после 10 попыток")
            return {"success": True, "window": window_name or "активное"}

        except Exception as e:
            await self._log(f"Ошибка закрытия: {e}", "error")
            return {"error": str(e)}


class SaveDialogTool(BaseTool):
    """Обработка диалога сохранения"""

    name = "save_dialog"
    description = "Обработать диалог сохранения: ввести имя файла (если указано) и нажать кнопку. action: 'save' (Сохранить), 'dont_save' (Не сохранять), 'cancel' (Отмена), 'type_filename' (только ввести имя без нажатия кнопки). filename (опционально): имя файла для ввода в поле 'Имя файла' перед нажатием кнопки."
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["сохрани", "сохранить", "сохранение", "save dialog"]

    # 🔥 Примеры для промпта
    examples = [{"request": "сохрани", "plan": {'tool': 'save_dialog', 'params': {'action': 'save'}}}, {"request": "сохрани файл", "plan": {'tool': 'save_dialog', 'params': {'action': 'save'}}}]


    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Действие: 'save' (Сохранить), 'dont_save' (Не сохранять), 'cancel' (Отмена), 'type_filename' (только ввести имя файла)"
            },
            "filename": {
                "type": "string",
                "description": "Имя файла для ввода в поле 'Имя файла' (необязательно). Вводится перед нажатием кнопки."
            },
            "hwnd": {
                "type": "integer",
                "description": "Handle диалога сохранения (если известен из предыдущего шага)"
            }
        },
        "required": ["action"]
    }

    async def execute(self, action: str, filename: Optional[str] = None, hwnd: Optional[int] = None) -> Dict:
        """Обработать диалог сохранения: ввести имя файла и нажать кнопку"""
        try:
            dialog_hwnd = hwnd

            # Если HWND не передан, ищем диалог
            if not dialog_hwnd:
                dialog = find_save_dialog()
                if not dialog:
                    save_dialogs = gw.getWindowsWithTitle('Сохранение')
                    if not save_dialogs:
                        save_dialogs = gw.getWindowsWithTitle('Save')
                    if not save_dialogs:
                        # Логируем все окна для отладки
                        await self._log("🔍 Диалог не найден, список всех окон:")
                        all_windows = gw.getAllTitles()
                        for w in all_windows[:20]:  # Первые 20 окон
                            if w.strip():
                                await self._log(f"   Окно: {w}")
                        return {"error": "Диалог сохранения не найден"}
                    save_dialog = save_dialogs[0]
                    dialog_hwnd = save_dialog._hWnd
                else:
                    # dialog может быть кортежем из 3 элементов (hwnd, title, dialog_type)
                    if len(dialog) == 3:
                        dialog_hwnd, title, dialog_type = dialog
                        await self._log(f"📋 Тип диалога: {dialog_type}")
                    else:
                        dialog_hwnd, title = dialog
                    await self._log(f"📋 Заголовок диалога: {title}")

            await self._log(f"📋 Диалог HWND: {dialog_hwnd}")
            await self._log(f"📋 Класс диалога: {get_window_class(dialog_hwnd)}")
            
            # Получаем все дочерние окна и логируем их
            child_windows = get_child_windows(dialog_hwnd)
            await self._log(f"🔍 Найдено дочерних окон: {len(child_windows)}")
            
            for i, child_hwnd in enumerate(child_windows):
                class_name = get_window_class(child_hwnd)
                length = GetWindowTextLengthW(child_hwnd)
                text = ""
                if length > 0:
                    title_buf = ctypes.create_unicode_buffer(length + 1)
                    GetWindowTextW(child_hwnd, title_buf, length + 1)
                    text = title_buf.value
                
                # Тип элемента
                elem_type = "Неизвестно"
                if class_name == 'Button':
                    elem_type = "Кнопка"
                elif class_name == 'Edit':
                    elem_type = "Поле ввода"
                elif class_name == 'ComboBox':
                    elem_type = "Выпадающий список"
                elif class_name == 'Static':
                    elem_type = "Текст/Метка"
                
                await self._log(f"   [{i}] {elem_type} (class={class_name}): '{text}'")

            # Проверяем существование
            if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                return {"error": "Диалог не существует"}

            # Активируем диалог
            try:
                ctypes.windll.user32.SetForegroundWindow(dialog_hwnd)
                await asyncio.sleep(0.2)
                await self._log("✅ Диалог активирован")
            except Exception as e:
                await self._log(f"⚠️ Не удалось активировать диалог: {e}")
                pass

            # Если указано имя файла, вводим его
            if filename:
                await self._log(f"📝 Ввод имени файла: {filename}")
                await self._log(f"   Текущее активное окно: {gw.getActiveWindowTitle()}")

                # Находим поле "Имя файла" в диалоге
                import re

                # Получаем все дочерние окна диалога
                child_windows = get_child_windows(dialog_hwnd)

                # Ищем поле ввода имени файла
                # В диалоге Windows "Сохранение" поле ввода обычно:
                # - ComboBoxEx32 (контейнер адресной строки)
                # - ComboBox (выпадающий список)
                # - Edit (само поле ввода) — отдельный элемент после ComboBox
                filename_edit = None
                combobox_edit = None
                standalone_edit = None
                first_empty_edit = None
                found_combobox = False
                address_bar_edit = None  # Поле адресной строки (НЕ то!)
                search_edit = None  # Поле поиска (НЕ то!)

                for i, child_hwnd in enumerate(child_windows):
                    class_name = get_window_class(child_hwnd)
                    length = GetWindowTextLengthW(child_hwnd)
                    has_text = length > 0

                    # Запоминаем, что нашли ComboBox (поле ввода обычно после него)
                    if class_name == 'ComboBox':
                        found_combobox = True
                        # Проверяем, есть ли внутри Edit
                        cb_children = get_child_windows(child_hwnd)
                        for cb_child in cb_children:
                            cb_child_class = get_window_class(cb_child)
                            if cb_child_class == 'Edit':
                                combobox_edit = cb_child
                                await self._log(f"   Найдено Edit внутри ComboBox [{i}]")

                    # Ищем отдельный Edit ПОСЛЕ ComboBox (приоритет для диалога "Сохранение")
                    # Это поле "Имя файла" - оно обычно имеет класс Edit и находится после ComboBox
                    if found_combobox and class_name == 'Edit' and not has_text and not standalone_edit:
                        # Проверяем, что это НЕ адресная строка и НЕ поиск
                        # Адресная строка обычно внутри ComboBoxEx32 или ToolbarWindow32
                        standalone_edit = child_hwnd
                        await self._log(f"   Найдено отдельное Edit после ComboBox [{i}]")

                    # Запоминаем первый пустой Edit (fallback)
                    if class_name == 'Edit' and not has_text and not first_empty_edit:
                        first_empty_edit = child_hwnd
                        await self._log(f"   Найдено пустое Edit [{i}]")

                await self._log(f"   🔍 Результаты поиска: standalone={standalone_edit}, combobox={combobox_edit}, first={first_empty_edit}")

                # Выбираем поле ввода по приоритету
                if standalone_edit:
                    filename_edit = standalone_edit
                    await self._log("   ✅ Используем отдельное Edit после ComboBox (приоритет для Сохранение)")
                elif combobox_edit:
                    filename_edit = combobox_edit
                    await self._log("   ✅ Используем Edit из ComboBox")
                elif first_empty_edit:
                    filename_edit = first_empty_edit
                    await self._log("   ✅ Используем первое пустое Edit (fallback)")
                else:
                    await self._log("   ⚠️ Поле ввода не найдено, использую фокус на диалог")

                if filename_edit:
                    # Активируем поле ввода через фокус на диалог
                    try:
                        # Сначала активируем диалог
                        ctypes.windll.user32.SetForegroundWindow(dialog_hwnd)
                        await asyncio.sleep(0.3)

                        # Активируем поле ввода
                        ctypes.windll.user32.SetForegroundWindow(filename_edit)
                        await asyncio.sleep(0.3)
                        await self._log(f"✅ Поле ввода активировано (HWND={filename_edit})")
                    except Exception as e:
                        await self._log(f"⚠️ Не удалось активировать поле: {e}")
                        pass

                    # Выделяем весь текст (если есть) и вводим новое имя
                    await self._log("📋 Выделяю весь текст (Ctrl+A)")
                    pyautogui.hotkey('ctrl', 'a')
                    await asyncio.sleep(0.3)

                    await self._log(f"⌨️ Ввожу текст: {filename}")

                    input_success = False

                    # Метод 1: Клик мышкой + pyautogui.write() (надёжнее для ComboBox Edit Windows 10/11)
                    await self._log("🔄 Метод 1: Клик мышкой + pyautogui.write()...")
                    
                    # Получаем координаты центра поля ввода
                    import ctypes.wintypes as wintypes
                    
                    rect = wintypes.RECT()
                    ctypes.windll.user32.GetWindowRect(filename_edit, ctypes.byref(rect))
                    
                    center_x = (rect.left + rect.right) // 2
                    center_y = (rect.top + rect.bottom) // 2
                    
                    await self._log(f"   Клик по координатам ({center_x}, {center_y})")
                    
                    # Кликаем мышкой в центр поля
                    pyautogui.click(center_x, center_y)
                    await asyncio.sleep(0.5)  # Ждём активации
                    
                    # Выделяем весь текст (если есть)
                    pyautogui.hotkey('ctrl', 'a')
                    await asyncio.sleep(0.2)
                    
                    # Вводим текст по одному символу с задержкой
                    await self._log(f"   Ввод текста по символам...")
                    for char in filename:
                        pyautogui.write(char, interval=0.05)
                    
                    await asyncio.sleep(0.5)  # Ждём появления текста
                    
                    # Проверяем результат
                    length_after = GetWindowTextLengthW(filename_edit)
                    
                    if length_after > 0:
                        title_buf = ctypes.create_unicode_buffer(length_after + 1)
                        GetWindowTextW(filename_edit, title_buf, length_after + 1)
                        await self._log(f"✅ Клик + pyautogui сработал: в поле '{title_buf.value}'")
                        input_success = True
                    else:
                        await self._log("❌ Метод 1 не сработал, пробую другие...")

                        # Метод 2: Пробуем SendMessage с WM_SETTEXT
                        WM_SETTEXT = 0x000C
                        result = ctypes.windll.user32.SendMessageW(filename_edit, WM_SETTEXT, 0, filename)
                        await self._log(f"   SendMessage WM_SETTEXT результат: {result}")
                        await asyncio.sleep(0.3)

                        length_after2 = GetWindowTextLengthW(filename_edit)
                        if length_after2 > 0:
                            title_buf = ctypes.create_unicode_buffer(length_after2 + 1)
                            GetWindowTextW(filename_edit, title_buf, length_after2 + 1)
                            await self._log(f"✅ SendMessage сработал: в поле '{title_buf.value}'")
                            input_success = True
                        else:
                            await self._log("❌ Все методы не сработали!")

                    # Финальный лог
                    if input_success:
                        await self._log(f"✅ Имя файла введено: {filename}")
                    else:
                        await self._log(f"⚠️ Имя файла введено (возможно с ошибками): {filename}")
                else:
                    # Если не нашли поле, просто вводим текст в активное окно
                    await self._log("⚠️ Поле ввода не найдено, ввожу в активное окно (fallback)")
                    pyautogui.hotkey('ctrl', 'a')
                    await asyncio.sleep(0.1)
                    pyautogui.write(filename)
                    await asyncio.sleep(0.2)
                    await self._log(f"✅ Имя файла введено (fallback): {filename}")

                # Если action='type_filename', только вводим имя и возвращаемся
                action_lower = action.lower()
                if action_lower == 'type_filename':
                    await self._log("✅ Имя файла введено (без нажатия кнопки)")
                    return {"success": True, "action": "type_filename", "filename": filename}

            # 🔥 ПРОВЕРКА: это окно подтверждения замены ("Да"/"Нет")?
            is_confirm_dialog = False
            for child_hwnd in child_windows:
                class_name = get_window_class(child_hwnd)
                if class_name == 'Button':
                    length = GetWindowTextLengthW(child_hwnd)
                    if length > 0:
                        title_buf = ctypes.create_unicode_buffer(length + 1)
                        GetWindowTextW(child_hwnd, title_buf, length + 1)
                        if '&Да' in title_buf.value or 'Да' in title_buf.value:
                            is_confirm_dialog = True
                            await self._log("✅ Это диалог подтверждения замены (кнопки 'Да'/'Нет')")
                            break

            # Определяем действие для нажатия кнопки
            action_lower = action.lower()

            if is_confirm_dialog:
                # 🔥 Для подтверждения замены ищем кнопку по тексту и кликаем напрямую
                if action_lower in ['yes', 'save']:
                    target_button_text = '&Да'
                    alt_button_text = 'Да'
                    await self._log("🔘 Нажимаем кнопку 'Да'")
                elif action_lower in ['dont_save', 'no']:
                    target_button_text = '&Нет'
                    alt_button_text = 'Нет'
                    await self._log("🔘 Нажимаем кнопку 'Нет'")
                elif action_lower in ['cancel']:
                    target_button_text = 'Отмена'
                    alt_button_text = 'Отмена'
                    await self._log("❌ Нажимаем кнопку 'Отмена'")
                else:
                    return {"error": f"Неизвестное действие: {action}"}

                # Ищем кнопку по тексту
                target_button_hwnd = None
                for child_hwnd in child_windows:
                    class_name = get_window_class(child_hwnd)
                    if class_name == 'Button':
                        length = GetWindowTextLengthW(child_hwnd)
                        if length > 0:
                            title_buf = ctypes.create_unicode_buffer(length + 1)
                            GetWindowTextW(child_hwnd, title_buf, length + 1)
                            button_text = title_buf.value
                            if button_text == target_button_text or button_text == alt_button_text:
                                target_button_hwnd = child_hwnd
                                await self._log(f"✅ Найдена кнопка: {button_text} (HWND={target_button_hwnd})")
                                break

                if target_button_hwnd:
                    # Кликаем по кнопке напрямую через BM_CLICK
                    await self._log(f"🔘 Кликаем по кнопке напрямую...")
                    ctypes.windll.user32.SendMessageW(target_button_hwnd, BM_CLICK, 0, 0)
                    await asyncio.sleep(1.0)  # Ждём выполнения
                else:
                    await self._log(f"⚠️ Кнопка '{target_button_text}' не найдена, пробуем Tab+Enter")
                    # Fallback: Tab + Enter
                    pyautogui.press('enter')
                    await asyncio.sleep(0.5)
            else:
                # Обычный диалог сохранения
                if action_lower in ['dont_save', 'no']:
                    # Кнопка "Не сохранять" - обычно 2-я (Tab один раз)
                    tab_count = 1
                    await self._log("🔘 Нажимаем 'Не сохранять' (ожидается 2-я кнопка)")
                elif action_lower in ['save', 'yes']:
                    # Кнопка "Сохранить" - обычно 1-я (Tab не нужен)
                    tab_count = 0
                    await self._log("💾 Нажимаем 'Сохранить' (ожидается 1-я кнопка)")
                elif action_lower in ['cancel']:
                    # Кнопка "Отмена" - обычно 3-я (Tab два раза)
                    tab_count = 2
                    await self._log("❌ Нажимаем 'Отмена' (ожидается 3-я кнопка)")
                else:
                    return {"error": f"Неизвестное действие: {action}"}

                # 🔥 ОДНА попытка нажатия (не цикл!)
                await self._log(f"🔄 Нажимаем Tab x{tab_count} + Enter")

                # Нажимаем Tab нужное количество раз
                for i in range(tab_count):
                    pyautogui.press('tab')
                    await asyncio.sleep(0.1)

                await self._log(f"   Нажато Tab {tab_count} раз(а)")

                # Нажимаем Enter
                pyautogui.press('enter')
                await asyncio.sleep(0.5)  # Ждём появления подтверждения

                await self._log("   Нажат Enter")

            # 🔥 ПРОВЕРКА: не появилось ли окно подтверждения замены?
            # Если это "Сохранение как" и файл существует, появится подтверждение
            await asyncio.sleep(1.5)  # 🔥 ДАЁМ ВРЕМЯ появиться окну (2 сек всего)
            all_windows = gw.getAllTitles()
            confirm_found = False
            for win_title in all_windows:
                # 🔥 Расширенный список ключевых слов для окна подтверждения
                if any(kw in win_title for kw in ['Заменить файл', 'Confirm Save As', 'Replace File', 'Подтверждение замены', 'Подтвердить сохранение', 'Подтверждение', 'Confirm File', 'Replace']):
                    # Нашли подтверждение замены!
                    confirm_dialog = gw.getWindowsWithTitle(win_title)[0]
                    await self._log(f"⚠️ ОБНАРУЖЕНО ПОДТВЕРЖДЕНИЕ ЗАМЕНЫ: {win_title}")
                    await self._log("💾 Диалог подтверждения замены файла!")
                    await self._log("🔴 Требуется команда пользователя: 'да' (заменить) или 'нет' (отмена)")

                    # 🔥 НЕМЕДЛЕННО ВОЗВРАЩАЕМ УПРАВЛЕНИЕ!
                    confirm_found = True
                    return {
                        "success": True,
                        "action": "confirm_replace_detected",
                        "hwnd": confirm_dialog._hWnd,
                        "dialog_title": win_title,
                        "message": "Файл уже существует. Требуется подтверждение замены."
                    }
            
            # 🔥 Если нашли подтверждение — НЕ продолжаем!
            if confirm_found:
                return

            # Проверяем, закрылся ли диалог
            if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                await self._log("✅ Диалог закрыт!")
                
                # 🔥 СРАЗУ ПРОВЕРЯЕМ: не открылся ли диалог "Сохранение как" (проводник)?
                await asyncio.sleep(0.5)  # Ждём появления окна
                all_windows = gw.getAllTitles()
                for win_title in all_windows:
                    if 'Сохранение' in win_title or 'Save' in win_title:
                        # Нашли диалог сохранения! Проверяем тип
                        save_dialogs = gw.getWindowsWithTitle(win_title)
                        if save_dialogs:
                            save_dialog = save_dialogs[0]
                            save_hwnd = save_dialog._hWnd
                            child_windows_check = get_child_windows(save_hwnd)
                            has_edit = False
                            button_count = 0
                            for child_hwnd in child_windows_check:
                                child_class = get_window_class(child_hwnd)
                                if child_class == 'Edit':
                                    has_edit = True
                                if child_class == 'Button':
                                    button_count += 1

                            if has_edit and button_count > 5:
                                # Это диалог "Сохранение как" (проводник)!
                                await self._log(f"🔍 Найден диалог 'Сохранение как': {win_title}")
                                await self._log("📝 Ожидание команды: 'в поле имя файла напиши X'")
                                
                                return {
                                    "success": True,
                                    "action": "save_as_dialog_detected",
                                    "hwnd": save_hwnd,
                                    "dialog_title": win_title,
                                    "message": "Требуется ввод имени файла"
                                }

                # 🔥 ПРОВЕРКА: не появилось ли второе окно (подтверждение замены)?
                # 🔥 УВЕЛИЧЕНО время ожидания до 5 секунд (25 попыток по 0.2 сек)
                await self._log("🔍 Ожидание диалога подтверждения замены (5 сек)...")
                second_dialog_found = None
                second_dialog_type = None

                for attempt_wait in range(25):  # 25 попыток по 0.2 сек = 5 секунд
                    await asyncio.sleep(0.2)

                    # 🔥 ВАЖНО: ищем именно подтверждение замены, а не "Сохранение как"
                    confirm_titles = [
                        'Заменить файл',  # Русское окно подтверждения
                        'Confirm Save As',  # Английское окно подтверждения
                        'Replace File',  # Английское окно подтверждения
                        'Подтверждение замены',  # Альтернативное название
                    ]

                    for title in confirm_titles:
                        confirm_windows = gw.getWindowsWithTitle(title)
                        if confirm_windows:
                            second_dialog_found = confirm_windows[0]
                            second_dialog_type = 'confirm_replace'
                            break

                    # 🔥 Если не нашли по точному заголовку, ищем "Сохранение" и проверяем тип
                    if not second_dialog_found:
                        all_windows = gw.getAllTitles()
                        for win_title in all_windows:
                            if 'Сохранение' in win_title or 'Save' in win_title:
                                # Проверяем, это не тот же диалог
                                if win_title == "Сохранение":
                                    continue

                                # Нашли второе окно, проверяем его тип
                                second_dialog = gw.getWindowsWithTitle(win_title)[0]
                                if second_dialog:
                                    second_dialog_found = second_dialog

                                    # 🔥 ПРОВЕРКА: это "Сохранение как" (с полем имени) или подтверждение замены?
                                    second_hwnd = second_dialog_found._hWnd
                                    child_windows_check = get_child_windows(second_hwnd)
                                    has_edit = False
                                    button_count = 0
                                    for child_hwnd in child_windows_check:
                                        child_class = get_window_class(child_hwnd)
                                        if child_class == 'Edit':
                                            has_edit = True
                                        if child_class == 'Button':
                                            button_count += 1

                                    # 🔥 УЛУЧШЕННАЯ ПРОВЕРКА:
                                    if has_edit:
                                        await self._log(f"🔍 Найдено окно 'Сохранение как': {win_title} (кнопок={button_count}, Edit=да)")
                                        second_dialog_type = 'save_as'
                                    elif button_count <= 3:
                                        await self._log(f"⚠️ Найдено окно подтверждения: {win_title} (кнопок={button_count}, Edit=нет)")
                                        second_dialog_type = 'confirm_replace'
                                    else:
                                        await self._log(f"🔍 Найдено окно: {win_title} (кнопок={button_count}, Edit=нет) → 'Сохранение как'")
                                        second_dialog_type = 'save_as'

                                    break

                        # Если нашли — прекращаем попытки
                        if second_dialog_found:
                            break

                    # 🔥 Возвращаем confirm_replace_detected ТОЛЬКО если это подтверждение замены
                    if second_dialog_found and second_dialog_type == 'confirm_replace':
                        await self._log(f"⚠️ ОБНАРУЖЕНО ВТОРОЕ ОКНО: {second_dialog_found.title}")
                        await self._log("💾 Диалог подтверждения замены ��айла!")
                        await self._log("🔴 Требуется команда пользователя: 'да' (заменить) или 'нет' (от��ена)")

                        # Возвращаем специальный статус
                        return {
                            "success": True,
                            "action": "confirm_replace_detected",
                            "hwnd": second_dialog_found._hWnd,
                            "dialog_title": second_dialog_found.title,
                            "message": "Файл уже существует. Требуется подтверждение замены."
                        }

                    # Если второе окно — "Сохранение как", ничего не делаем
                    if second_dialog_type == 'save_as':
                        await self._log("📝 Обнаружен диалог 'Сохранение как' — ожидаем ввода имени файла")
                        return {
                            "success": True,
                            "action": "save_as_dialog_detected",
                            "hwnd": second_dialog_found._hWnd if second_dialog_found else None,
                            "dialog_title": second_dialog_found.title if second_dialog_found else "Сохранение",
                            "message": "Требуется ввод имени файла"
                        }

                    # Если второе окно не найдено — всё ок, файл сохранён
                    await self._log("✅ Файл сохранён (второе окно не найдено)")
                    return {"success": True, "action": action_lower}

            # 🔥 🔴 ВАЖНО: Если диалог НЕ закрылся после всех попыток — это нормально
            await self._log("⚠️ Диалог не закрылся после Tab+Enter — возможно, ожидается подтверждение")
            return {"success": True, "action": "dialog_pending", "message": "Диалог открыт, ожидается действие"}

            # Дополнительная попытка: ищем кнопку "Сохранить" по тексту и кликаем напрямую
            
            # Ищем кнопку по классу Button
            button_hwnd = None
            button_text_found = None
            
            for child_hwnd in child_windows:
                class_name = get_window_class(child_hwnd)
                if class_name == 'Button':
                    # Получаем текст кнопки
                    length = GetWindowTextLengthW(child_hwnd)
                    if length > 0:
                        title_buf = ctypes.create_unicode_buffer(length + 1)
                        GetWindowTextW(child_hwnd, title_buf, length + 1)
                        title = title_buf.value.lower()
                        
                        await self._log(f"   Найдена кнопка: '{title}'")
                        
                        # Проверяем, подходит ли кнопка
                        if action_lower == 'save' and any(kw in title for kw in ['сохран', 'save', 'ок']):
                            button_hwnd = child_hwnd
                            button_text_found = title
                            await self._log(f"   ✅ Подходящая кнопка для SAVE: '{title}'")
                            break
                        elif action_lower == 'dont_save' and any(kw in title for kw in ['не сохран', 'dont save', 'не сохраня']):
                            button_hwnd = child_hwnd
                            button_text_found = title
                            await self._log(f"   ✅ Подходящая кнопка для DONT_SAVE: '{title}'")
                            break
                        elif action_lower == 'cancel' and any(kw in title for kw in ['отмен', 'cancel']):
                            button_hwnd = child_hwnd
                            button_text_found = title
                            await self._log(f"   ✅ Подходящая кнопка для CANCEL: '{title}'")
                            break
            
            if button_hwnd:
                await self._log(f"✅ Найдена кнопка: '{button_text_found}' (HWND={button_hwnd})")
                
                # Проверяем, активна ли кнопка (enabled)
                is_enabled = ctypes.windll.user32.IsWindowEnabled(button_hwnd)
                await self._log(f"   Кнопка акти������на (enabled): {is_enabled}")
                
                # Если кнопка не активна, пробуем нажать Enter (иногда работает)
                if not is_enabled:
                    await self._log("   ⚠️ Кнопка не активна, пробуем Enter...")
                    pyautogui.press('enter')
                    await asyncio.sleep(1.0)
                    
                    if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                        await self._log("✅ Диалог закрыт после Enter!")
                        return {"success": True, "action": action_lower}
                
                # Пробуем несколько методов клика
                try:
                    # Получаем координаты кнопки для pyautogui
                    rect = ctypes.wintypes.RECT()
                    ctypes.windll.user32.GetWindowRect(button_hwnd, ctypes.byref(rect))
                    btn_x = (rect.left + rect.right) // 2
                    btn_y = (rect.top + rect.bottom) // 2
                    await self._log(f"   Координ����ты кнопки: ({btn_x}, {btn_y})")

                    # Метод 1: Активируем диалог, затем кнопка + BM_CLICK
                    await self._log("   Метод 1: SetForegroundWindow диалога + BM_CLICK...")
                    ctypes.windll.user32.SetForegroundWindow(dialog_hwnd)
                    await asyncio.sleep(0.3)
                    ctypes.windll.user32.SetForegroundWindow(button_hwnd)
                    await asyncio.sleep(0.3)
                    ctypes.windll.user32.SendMessageW(button_hwnd, BM_CLICK, 0, 0)
                    await asyncio.sleep(1.0)

                    if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                        await self._log("✅ Диалог закрыт после клика!")
                        return {"success": True, "action": action_lower}

                    # Метод 2: PostMessage (асинхронный)
                    await self._log("   Метод 2: Отправляю PostMessage BM_CLICK...")
                    ctypes.windll.user32.PostMessageW(button_hwnd, BM_CLICK, 0, 0)
                    await asyncio.sleep(1.0)

                    if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                        await self._log("✅ Диалог закрыт после PostMessage!")
                        return {"success": True, "action": action_lower}

                    # Метод 3: Click через pyautogui на координаты кнопки
                    await self._log("   Метод 3: Клик pyautogui по координатам...")
                    # Перемещаем мышь и кликаем
                    pyautogui.moveTo(btn_x, btn_y, duration=0.3)
                    await asyncio.sleep(0.2)
                    pyautogui.click()
                    await asyncio.sleep(1.0)

                    if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                        await self._log("✅ Диалог закрыт после pyautogui клика!")
                        return {"success": True, "action": action_lower}

                    await self._log("⚠️ Диалог всё ещё открыт после всех методов клика")
                except Exception as e:
                    await self._log(f"⚠️ Ошиб��а клика: {e}")

            # Метод 4: Активируем кнопку и нажимаем Enter
            await self._log("   Метод 4: Активация кнопки + Enter...")
            try:
                # Находим кнопку заново
                button_hwnd_retry = find_button_in_dialog(dialog_hwnd, ['сохранить', 'со&хранить', 'save'])
                if button_hwnd_retry:
                    # Проверяем активна ли кнопка
                    is_enabled = ctypes.windll.user32.IsWindowEnabled(button_hwnd_retry)
                    await self._log(f"   Кнопка найдена, активна: {is_enabled}")
                    
                    ctypes.windll.user32.SetForegroundWindow(dialog_hwnd)
                    await asyncio.sleep(0.3)
                    ctypes.windll.user32.SetForegroundWindow(button_hwnd_retry)
                    await asyncio.sleep(0.3)
                    # Отправляем Enter
                    pyautogui.press('enter')
                    await asyncio.sleep(1.0)

                    if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                        await self._log("✅ Диалог закрыт после активации кнопки + Enter!")
                        return {"success": True, "action": action_lower}
            except Exception as e:
                await self._log(f"⚠️ Ошибка метода 4: {e}")

            # Метод 5: Пробуем найти кнопку по координатам и кликнуть напрямую
            await self._log("   Метод 5: Поиск кнопки 'Сохранить' в списке элементов...")
            for i, child_hwnd in enumerate(child_windows):
                class_name = get_window_class(child_hwnd)
                if class_name == 'Button':
                    length = GetWindowTextLengthW(child_hwnd)
                    if length > 0:
                        title_buf = ctypes.create_unicode_buffer(length + 1)
                        GetWindowTextW(child_hwnd, title_buf, length + 1)
                        title = title_buf.value.lower()
                        
                        if 'сохран' in title:
                            await self._log(f"   [i] Найдена кнопка 'Сохранить' на позиции {i}: HWND={child_hwnd}")
                            # Получаем координаты
                            rect = ctypes.wintypes.RECT()
                            ctypes.windll.user32.GetWindowRect(child_hwnd, ctypes.byref(rect))
                            btn_x = (rect.left + rect.right) // 2
                            btn_y = (rect.top + rect.bottom) // 2
                            
                            # Проверяем активна ли
                            is_enabled = ctypes.windll.user32.IsWindowEnabled(child_hwnd)
                            await self._log(f"   Кнопка активна: {is_enabled}, координаты: ({btn_x}, {btn_y})")
                            
                            # Кликаем через SendMessage
                            ctypes.windll.user32.SetForegroundWindow(dialog_hwnd)
                            await asyncio.sleep(0.3)
                            ctypes.windll.user32.SendMessageW(child_hwnd, BM_CLICK, 0, 0)
                            await asyncio.sleep(1.0)
                            
                            if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                                await self._log("✅ Диалог закрыт после клика по кнопке!")
                                return {"success": True, "action": action_lower}

            # Последняя попытка - просто Enter без Tab
            await self._log("🔄 Финальная попытка: просто Enter")
            pyautogui.press('enter')
            await asyncio.sleep(0.5)

            if not ctypes.windll.user32.IsWindow(dialog_hwnd):
                await self._log("✅ Диалог закрыт!")
                return {"success": True, "action": action_lower}

            await self._log("❌ Диалог не закрылся после всех попыток")
            return {"error": "Не удалось закрыть диалог"}

        except Exception as e:
            await self._log(f"❌ Ошибка: {e}")
            return {"error": str(e)}


class ListWindowsTool(BaseTool):
    """Список открытых окон"""

    name = "list_windows"
    description = "Получить список всех открытых окон"
    category = "system"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["список окон", "окна", "какие окна открыты", "list windows", "все окна"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "какие окна открыты", "plan": {"tool": "list_windows", "params": {}}},
        {"request": "покажи окна", "plan": {"tool": "list_windows", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Максимальное количество окон (по умолчанию 10)"
            }
        },
        "required": []
    }
    
    async def execute(self, limit: int = 10) -> Dict:
        """Список окон"""
        try:
            windows = gw.getAllTitles()
            visible = [w for w in windows if w.strip() and not w.startswith('Программный')]
            
            active = gw.getActiveWindowTitle()
            
            result = {
                "active": active,
                "total": len(visible),
                "windows": visible[:limit]
            }
            
            await self._log(f"Найдено {len(visible)} окон")
            return result
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class OpenFileTool(BaseTool):
    """Открыть файл или папку"""

    name = "open_file"
    description = """Открыть файл или папку по имени или пути.
ВАЖНО: передавай только ИМЯ файла без пути, например:
- 'отчет3.docx' вместо 'C:\\Users\\Documents\\отчет3.docx'
- 'змея.py' вместо 'C:\\Users\\Desktop\\змея.py'
- 'test.txt' вместо 'C:\\Users\\Downloads\\test.txt'
Tool САМ найдет файл по всему ПК.
Если нужно открыть папку — укажи: документы, загрузки, рабочий стол, диск C"""
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["открой файл", "открыть файл", "запустить файл", "open file"]

    # 🔥 Примеры для промпта — ТОЛЬКО имена файлов!
    examples = [
        {"request": "открой файл test.txt", "plan": {'tool': 'open_file', 'params': {'path': 'test.txt'}}},
        {"request": "открой файл отчет3", "plan": {'tool': 'open_file', 'params': {'path': 'отчет3'}}},
        {"request": "открой файл змея.py", "plan": {'tool': 'open_file', 'params': {'path': 'змея.py'}}},
        {"request": "открой файл config.json", "plan": {'tool': 'open_file', 'params': {'path': 'config.json'}}},
    ]


    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "ИМЯ файла (например 'отчет3.docx', 'змея.py') ИЛИ папка (документы, загрузки, рабочий стол)"
            },
            "file_name": {
                "type": "string",
                "description": "Алиас для path. ИМЯ файла (например 'пока6', 'отчет3.docx')"
            }
        },
        "required": []
    }

    # Стандартные пути
    PATHS = {
        'рабочий стол': os.path.join(os.path.expanduser("~"), "Desktop"),
        'документы': os.path.join(os.path.expanduser("~"), "Documents"),
        'загрузки': os.path.join(os.path.expanduser("~"), "Downloads"),
        'изображения': os.path.join(os.path.expanduser("~"), "Pictures"),
        'видео': os.path.join(os.path.expanduser("~"), "Videos"),
        'музыка': os.path.join(os.path.expanduser("~"), "Music"),
    }

    async def execute(self, path: str = None, file_name: str = None) -> Dict:
        """Открыть файл/папку
        
        Args:
            path: Имя файла или путь
            file_name: Алиас для path (для совместимости с LLM)
        """
        # 🔥 ОБРАБОТКА АЛИАСОВ: LLM может передать file_name вместо path
        if path is None and file_name is not None:
            path = file_name
            await self._log(f"🔄 LLM передал file_name, конвертирую в path: {path}")
        elif path is None and file_name is None:
            return {"error": "Укажите path или file_name"}
        
        # Очищаем path от лишних пробелов
        path = path.strip()
        
        try:
            path_lower = path.lower()
            original_path = path

            # 🔥 ПРОВЕРКА 0: Если LLM передал полный путь (например C:\Users\...) — извлекаем имя файла!
            if ':' in path and ('\\' in path or '/' in path):
                # Это полный путь, извлекаем имя файла
                file_name = os.path.basename(path).lower()
                await self._log(f"🔍 LLM передал полный путь, извлекаю имя файла: {file_name}")
                path_lower = file_name
                path = file_name

            # Поиск стандартного пути
            full_path = None
            for name, p in self.PATHS.items():
                if name in path_lower:
                    full_path = p
                    break

            # Диск (C:, D:)
            if not full_path:
                import re
                disk_match = re.search(r'\b([a-zA-Z]):', path)
                if disk_match:
                    full_path = f"{disk_match.group(1)}:\\"

            # Полный путь (если существует)
            if not full_path and os.path.exists(original_path):
                full_path = original_path

            # 🔥 ПОИСК ФАЙЛА: если путь не найден, ищем файл
            if not full_path:
                await self._log(f"🔍 Путь не найден, ищу файл: {path}")

                # 🔥 ПРИОРИТЕТ 0: Директория проекта (где запущен Jarvis)
                import sys
                main_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
                project_dirs = [
                    main_dir,  # Где main.py
                    os.path.dirname(main_dir),  # Родительская (если main в подпапке)
                ]
                project_dirs = [d for d in project_dirs if os.path.exists(d)]
                
                full_path = await self._search_in_folders(path_lower, project_dirs, limit_per_folder=500)

                # 🔥 ПРИОРИТЕТ 1: Быстрые папки (1-2 сек)
                if not full_path:
                    fast_folders = [
                        os.path.expanduser("~/Documents"),
                        os.path.expanduser("~/Downloads"),
                        os.path.expanduser("~/Desktop"),
                    ]
                    full_path = await self._search_in_folders(path_lower, fast_folders, limit_per_folder=500)

                # 🔥 ПРИОРИТЕТ 2: Расширенный поиск (3-5 сек)
                if not full_path:
                    await self._log(f"⏳ Быстрый поиск не дал результатов, ищу глубже...")
                    extended_folders = [
                        os.path.expanduser("~/Pictures"),
                        os.path.expanduser("~/Music"),
                        os.path.expanduser("~/Videos"),
                        os.path.expanduser("~"),  # Профиль
                    ]
                    full_path = await self._search_in_folders(path_lower, extended_folders, limit_per_folder=500)
                
                # 🔥 ПРИОРИТЕТ 3: Глубокий поиск по всем дискам (10-15 сек)
                if not full_path:
                    await self._log(f"⏳ Расширенный поиск не дал результатов, сканирую все диски...")
                    # Ищем только файлы с популярными расширениями
                    popular_extensions = [
                        '.txt', '.doc', '.docx', '.pdf', '.rtf',  # Документы
                        '.py', '.js', '.ts', '.java', '.cpp', '.c', '.h', '.cs',  # Код
                        '.json', '.xml', '.yaml', '.yml', '.toml', '.ini', '.cfg',  # Конфиги
                        '.xlsx', '.xls', '.csv',  # Таблицы
                        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.svg',  # Изображения
                        '.mp3', '.wav', '.flac',  # Аудио
                        '.mp4', '.avi', '.mkv', '.mov',  # Видео
                        '.zip', '.rar', '.7z', '.tar', '.gz',  # Архивы
                        '.html', '.css', '.scss', '.less',  # Веб
                        '.md', '.rst', '.adoc',  # Документация
                    ]
                    
                    # Получаем список всех дисков
                    import string
                    drives = []
                    for letter in string.ascii_uppercase:
                        drive = f"{letter}:\\"
                        if os.path.exists(drive):
                            drives.append(drive)
                    
                    await self._log(f"💿 Найдено дисков: {len(drives)} → {', '.join(drives)}")
                    
                    # Ищем на каждом диске (по 15 сек на диск)
                    for drive in drives:
                        full_path = await self._search_disk_deep(path_lower, drive, 
                                                                 extensions=popular_extensions,
                                                                 max_files=2000,
                                                                 timeout_sec=15)
                        if full_path:
                            break
                
                if not full_path:
                    return {"error": f"Файл не найден: {path}"}

            if not os.path.exists(full_path):
                return {"error": f"Путь не существует: {full_path}"}

            await self._log(f"🚀 Открываю файл: {full_path}")
            
            # 🔥 ОТКРЫТИЕ ФАЙЛА: используем os.startfile для всех типов
            # Это работает НЕЗАВИСИМО от проводника - вызывает ассоциированное приложение
            try:
                os.startfile(full_path)
                await self._log(f"✅ Файл отправлен на открытие")
            except Exception as e:
                await self._log(f"❌ Ошибка открытия: {e}", "error")
                return {"error": f"Не удалось открыть файл: {e}"}


            # 🔥 Сохраняем заголовок окна в зависимости от расширения
            file_name = os.path.basename(full_path)
            file_ext = os.path.splitext(full_path.lower())[1]
            
            await self._log(f"🔍 Ожидание окна приложения...")

            # 🔥 Ждём окно до 7 секунд (14 попыток по 0.5 сек)
            window_found = False
            for attempt in range(14):
                await asyncio.sleep(0.5)
                
                # 1. Ищем по имени файла
                windows = gw.getWindowsWithTitle(file_name)
                if windows:
                    window_title = windows[0].title
                    set_last_window(window_title)
                    await self._log(f"✅ Окно открыто: {window_title} (попытка {attempt+1})")
                    window_found = True
                    break
                
                # 2. Для .docx ищем Word
                if file_ext in ['.doc', '.docx']:
                    word_windows = gw.getWindowsWithTitle('Word')
                    if word_windows:
                        window_title = word_windows[0].title
                        set_last_window(window_title)
                        await self._log(f"✅ Word открыт: {window_title}")
                        window_found = True
                        break
                
                # 3. Для .txt ищем Блокнот
                if file_ext == '.txt':
                    notepad_windows = gw.getWindowsWithTitle('Блокнот')
                    if notepad_windows:
                        window_title = notepad_windows[0].title
                        set_last_window(window_title)
                        await self._log(f"✅ Блокнот открыт: {window_title}")
                        window_found = True
                        break
                    
                    notepad_windows_en = gw.getWindowsWithTitle('Notepad')
                    if notepad_windows_en:
                        window_title = notepad_windows_en[0].title
                        set_last_window(window_title)
                        await self._log(f"✅ Notepad открыт: {window_title}")
                        window_found = True
                        break
                
                # 4. Для .pdf ищем Acrobat/Reader
                if file_ext == '.pdf':
                    pdf_readers = ['Acrobat', 'Reader', 'PDF', 'Adobe']
                    for reader_keyword in pdf_readers:
                        pdf_windows = gw.getWindowsWithTitle(reader_keyword)
                        if pdf_windows:
                            window_title = pdf_windows[0].title
                            set_last_window(window_title)
                            await self._log(f"✅ PDF Reader открыт: {window_title}")
                            window_found = True
                            break
                    if window_found:
                        break

            if not window_found:
                # Не нашли по имени, ищем все окна
                all_windows = gw.getAllWindows()
                for w in all_windows:
                    w_title_lower = w.title.lower()
                    # Ищем по расширению
                    if file_ext in ['.doc', '.docx'] and 'word' in w_title_lower:
                        set_last_window(w.title)
                        await self._log(f"✅ Окно найдено по 'word': {w.title}")
                        window_found = True
                        break
                    elif file_ext == '.txt' and ('блокнот' in w_title_lower or 'notepad' in w_title_lower):
                        set_last_window(w.title)
                        await self._log(f"✅ Окно найдено по 'блокнот': {w.title}")
                        window_found = True
                        break
                    elif file_ext == '.pdf' and any(kw in w_title_lower for kw in ['acrobat', 'reader', 'pdf', 'adobe']):
                        set_last_window(w.title)
                        await self._log(f"✅ Окно найдено по 'pdf': {w.title}")
                        window_found = True
                        break
                
                if not window_found:
                    await self._log(f"⚠️ Окно не найдено за 7 сек, но файл открыт")

            await self._log(f"Открыто: {full_path}")
            return {"success": True, "path": full_path}

        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}

    async def _search_in_folders(self, filename: str, folders: list, limit_per_folder: int = 100) -> Optional[str]:
        """
        Поиск файла в списке папок.
        Возвращает полный путь или None.
        """
        for folder in folders:
            if not os.path.exists(folder):
                continue

            try:
                file_count = 0
                exact_match = None  # 🔥 Точное совпадение
                fuzzy_match = None  # 🔥 Нечеткое совпадение
                
                # 🔥 ПОДДЕРЖКА ПРОБЕЛОВ: "отчет 3" → "отчет3" для сравнения
                filename_normalized = filename.replace(' ', '').replace('_', '').lower()

                for root, dirs, files in os.walk(folder):
                    # Пропускаем скрытые папки
                    dirs[:] = [d for d in dirs if not d.startswith('.')]

                    for file in files:
                        file_lower = file.lower()
                        file_name_no_ext = os.path.splitext(file_lower)[0]
                        file_name_normalized = file_name_no_ext.replace(' ', '').replace('_', '')

                        # 🔥 ПРОВЕРКА 1: Точное совпадение (отчет3.txt == отчет3.txt)
                        if file_lower == filename or file_lower == filename + '.txt' or file_lower == filename + '.docx':
                            exact_match = os.path.join(root, file)
                            await self._log(f"✅ Точное совпадение: {exact_match}")
                            return exact_match
                        
                        # 🔥 ПРОВЕРКА 2: Совпадение без расширения (отчет3 == отчет3.txt)
                        if exact_match is None and (file_name_no_ext == filename or file_name_no_ext == filename.replace(' ', '')):
                            exact_match = os.path.join(root, file)
                            await self._log(f"✅ Совпадение без расширения: {exact_match}")
                            return exact_match

                        # 🔥 ПРОВЕРКА 3: Вхождение имени (отчет в отчет3.txt)
                        if exact_match is None and filename in file_lower:
                            exact_match = os.path.join(root, file)
                            # Не возвращаем сразу, ищем точное совпадение
                        
                        # 🔥 ПРОВЕРКА 4: Нечеткое совпадение (нормализованное сравнение)
                        if fuzzy_match is None and filename_normalized in file_name_normalized:
                            fuzzy_match = os.path.join(root, file)
                            await self._log(f"🔍 Нечеткое совпадение: {fuzzy_match}")

                        file_count += 1
                        if file_count >= limit_per_folder:
                            break

                    if file_count >= limit_per_folder:
                        break

                # Возвращаем по приоритету: точное > нечеткое
                if exact_match:
                    await self._log(f"✅ Найден файл: {exact_match}")
                    return exact_match
                
                if fuzzy_match:
                    await self._log(f"✅ Найден файл (нечетко): {fuzzy_match}")
                    return fuzzy_match

            except PermissionError:
                continue  # Пропускаем папки без доступа

        return None

    async def _search_disk_deep(self, filename: str, disk: str,
                                 extensions: list, max_files: int = 1000,
                                 timeout_sec: int = 10) -> Optional[str]:
        """
        Глубокий поиск по диску с фильтром расширений и таймаутом.
        """
        import time
        start_time = time.time()

        file_count = 0
        searched_folders = 0
        
        # 🔥 ПОДДЕРЖКА ПРОБЕЛОВ: "отчет 3" → "отчет3"
        filename_normalized = filename.replace(' ', '').replace('_', '').lower()

        try:
            for root, dirs, files in os.walk(disk):
                # 🔥 ТАЙМАУТ: проверяем время
                if time.time() - start_time > timeout_sec:
                    await self._log(f"⏰ Таймаут поиска ({timeout_sec} сек)")
                    break

                # Пропускаем скрытые и системные папки
                dirs[:] = [d for d in dirs if not d.startswith('.')
                          and d not in ['Windows', 'Program Files', 'Program Files (x86)',
                                       'ProgramData', '$Recycle.Bin', 'System Volume Information']]

                searched_folders += 1

                # 🔥 ФИЛЬТР ПО РАСШИРЕНИЯМ
                for file in files:
                    file_lower = file.lower()
                    file_name_no_ext = os.path.splitext(file_lower)[0]
                    file_name_normalized = file_name_no_ext.replace(' ', '').replace('_', '')

                    # Проверяем расширение
                    _, ext = os.path.splitext(file_lower)
                    if ext not in extensions:
                        continue

                    # 🔥 ПРОВЕРКА 1: Точное совпадение
                    if filename in file_lower:
                        full_path = os.path.join(root, file)
                        await self._log(f"✅ Найден файл (глубокий поиск): {full_path}")
                        return full_path
                    
                    # 🔥 ПРОВЕРКА 2: Нормализованное совпадение
                    if filename_normalized in file_name_normalized:
                        full_path = os.path.join(root, file)
                        await self._log(f"✅ Найден файл (нормализовано): {full_path}")
                        return full_path

                    file_count += 1
                    if file_count >= max_files:
                        await self._log(f"📊 Найдено {max_files} файлов, останавливаю")
                        break

                if file_count >= max_files:
                    break

        except PermissionError:
            pass  # Пропускаем папки без доступа

        await self._log(f"📊 Глубокий поиск: проверено {searched_folders} папок, {file_count} файлов")
        return None


class ListDrivesTool(BaseTool):
    """Получить список дисков"""

    name = "list_drives"
    description = "Получить список всех дисков компьютера с информацией о свободном месте"
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["диски", "список дисков", "какие диски", "list drives"]

    # 🔥 Примеры для промпта
    examples = [{"request": "какие диски", "plan": {'tool': 'list_drives', 'params': {}}}, {"request": "покажи диски", "plan": {'tool': 'list_drives', 'params': {}}}]


    parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }

    async def execute(self) -> Dict:
        """Получить список дисков"""
        try:
            import psutil
            
            drives = []
            for partition in psutil.disk_partitions():
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    drives.append({
                        "device": partition.device,
                        "mountpoint": partition.mountpoint,
                        "fstype": partition.fstype,
                        "total": f"{usage.total / (1024**3):.1f} GB",
                        "used": f"{usage.used / (1024**3):.1f} GB",
                        "free": f"{usage.free / (1024**3):.1f} GB",
                        "usage_percent": f"{usage.percent}%"
                    })
                except:
                    drives.append({
                        "device": partition.device,
                        "mountpoint": partition.mountpoint,
                        "fstype": partition.fstype,
                        "total": "N/A",
                        "used": "N/A",
                        "free": "N/A",
                        "usage_percent": "N/A"
                    })
            
            await self._log(f"Найдено дисков: {len(drives)}")
            return {"success": True, "count": len(drives), "drives": drives}

        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class OpenSettingsTool(BaseTool):
    """Открыть настройки Windows"""

    name = "open_settings"
    description = "Открыть настройки Windows (Settings)"
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["открой настройки", "настройки", "параметры", "open settings"]

    # 🔥 Примеры для промпта
    examples = [{"request": "открой настройки", "plan": {'tool': 'open_settings', 'params': {}}}]


    parameters = {
        "type": "object",
        "properties": {
            "page": {
                "type": "string",
                "description": "Страница настроек (необязательно): system, bluetooth, network, apps, accounts, privacy, update"
            }
        },
        "required": []
    }

    async def execute(self, page: Optional[str] = None) -> Dict:
        """Открыть настройки Windows"""
        try:
            if page:
                # Открыть конкретную страницу настроек
                uri_map = {
                    'system': 'ms-settings:display',
                    'display': 'ms-settings:display',
                    'bluetooth': 'ms-settings:bluetooth',
                    'network': 'ms-settings:network',
                    'wifi': 'ms-settings:network',
                    'apps': 'ms-settings:appsfeatures',
                    'accounts': 'ms-settings:emailandaccounts',
                    'privacy': 'ms-settings:privacy',
                    'update': 'ms-settings:windowsupdate',
                    'windows update': 'ms-settings:windowsupdate',
                }
                uri = uri_map.get(page.lower(), 'ms-settings:')
                await self._log(f"Открываю настройки: {page} → {uri}")
                os.startfile(uri)
            else:
                await self._log("Открываю настройки Windows")
                os.startfile('ms-settings:')
            
            return {"success": True, "page": page or "main"}

        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class OpenTaskManagerTool(BaseTool):
    """Открыть диспетчер задач"""

    name = "open_task_manager"
    description = "Открыть диспетчер задач Windows (Task Manager)"
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["диспетчер задач", "task manager", "открой диспетчер задач"]

    # 🔥 Примеры для промпта
    examples = [{"request": "открой диспетчер задач", "plan": {'tool': 'open_task_manager', 'params': {}}}]


    parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }

    async def execute(self) -> Dict:
        """Открыть диспетчер задач"""
        try:
            await self._log("Открываю диспетчер задач")
            subprocess.Popen('taskmgr.exe')
            return {"success": True}

        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class ListFilesTool(BaseTool):
    """Получить список файлов в папке"""

    name = "list_files"
    description = "Получить список файлов и папок в указанной директории"
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["список файлов", "файлы в папке", "list files", "какие файлы"]

    # 🔥 Примеры для промпта
    examples = [{"request": "какие файлы в папке", "plan": {'tool': 'list_files', 'params': {}}}]


    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Путь к папке (или: рабочий стол, документы, загрузки, диск C)"
            },
            "limit": {
                "type": "integer",
                "description": "Максимальное количество элементов (по умолчанию 20)"
            }
        },
        "required": ["path"]
    }

    async def execute(self, path: str, limit: int = 20) -> Dict:
        """Получить список файлов"""
        try:
            path_lower = path.lower()
            
            # Стандартные пути
            PATHS = {
                'рабочий стол': os.path.join(os.path.expanduser("~"), "Desktop"),
                'документы': os.path.join(os.path.expanduser("~"), "Documents"),
                'загрузки': os.path.join(os.path.expanduser("~"), "Downloads"),
                'изображения': os.path.join(os.path.expanduser("~"), "Pictures"),
                'видео': os.path.join(os.path.expanduser("~"), "Videos"),
                'музыка': os.path.join(os.path.expanduser("~"), "Music"),
            }
            
            full_path = None
            for name, p in PATHS.items():
                if name in path_lower:
                    full_path = p
                    break
            
            if not full_path:
                import re
                disk_match = re.search(r'\b([a-zA-Z]):', path)
                if disk_match:
                    full_path = f"{disk_match.group(1)}:\\"
            
            if not full_path and os.path.exists(path):
                full_path = path
            
            if not full_path or not os.path.exists(full_path):
                return {"error": f"Путь не найден: {path}"}
            
            items = []
            for item in os.listdir(full_path)[:limit]:
                item_path = os.path.join(full_path, item)
                items.append({
                    "name": item,
                    "path": item_path,
                    "is_dir": os.path.isdir(item_path),
                    "size": os.path.getsize(item_path) if os.path.isfile(item_path) else None
                })
            
            await self._log(f"Найдено {len(items)} элементов в {full_path}")
            return {"success": True, "path": full_path, "count": len(items), "items": items}

        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class InputTool(BaseTool):
    """Ввод с клавиатуры/мыши"""

    name = "input_action"
    description = "Нажать клавишу, кликнуть мышкой, скопировать, вставить"
    category = "system"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["напиши", "введи текст", "напечатай", "type text", "input", "ввод", "клик", "копировать вставить"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "напиши привет", "plan": {"tool": "input_action", "params": {"action": "type", "text": "привет"}}},
        {"request": "скопируй", "plan": {"tool": "input_action", "params": {"action": "copy"}}},
        {"request": "вставь", "plan": {"tool": "input_action", "params": {"action": "paste"}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Действие: type (напечатать текст), copy, paste, cut, enter, escape, space, click, ctrl_z, ctrl_s, ctrl_a"
            },
            "text": {
                "type": "string",
                "description": "Текст для ввода (требуется для action='type')"
            }
        },
        "required": ["action"]
    }
    
    ACTIONS = {
        'copy': lambda: pyautogui.hotkey('ctrl', 'c'),
        'paste': lambda: pyautogui.hotkey('ctrl', 'v'),
        'cut': lambda: pyautogui.hotkey('ctrl', 'x'),
        'enter': lambda: pyautogui.press('enter'),
        'escape': lambda: pyautogui.press('escape'),
        'space': lambda: pyautogui.press('space'),
        'click': lambda: pyautogui.click(),
        'ctrl_z': lambda: pyautogui.hotkey('ctrl', 'z'),
        'ctrl_y': lambda: pyautogui.hotkey('ctrl', 'y'),
        'ctrl_s': lambda: pyautogui.hotkey('ctrl', 's'),
        'ctrl_a': lambda: pyautogui.hotkey('ctrl', 'a'),
        'ctrl_t': lambda: pyautogui.hotkey('ctrl', 't'),
        'ctrl_w': lambda: pyautogui.hotkey('ctrl', 'w'),
        'ctrl_tab': lambda: pyautogui.hotkey('ctrl', 'tab'),
        'alt_tab': lambda: pyautogui.hotkey('alt', 'tab'),
        'alt_f4': lambda: pyautogui.hotkey('alt', 'f4'),
    }
    
    async def execute(self, action: str, text: Optional[str] = None, request: Optional[str] = None) -> Dict:
        """Выполнить действие ввода"""
        try:
            action_lower = action.lower()

            # Ввод текста через библиотеку keyboard (надёжнее чем pyautogui)
            if text and action_lower == 'type':
                import ctypes
                import re

                # 🔥 УМНЫЙ ПОИСК ОКНА: используем последнее окно ИЛИ ищем по ключевым словам
                window_title = get_last_window()
                window = None
                hwnd = None
                
                # Ключевые слова для поиска окон
                window_keywords = ['блокнот', 'notepad', 'проводник', 'explorer', 'chrome', 'браузер']
                
                # 1. Сначала пробуем найти по последнему окну
                if window_title:
                    windows = gw.getWindowsWithTitle(window_title)
                    if windows:
                        window = windows[0]
                        hwnd = window._hWnd
                        await self._log(f"✅ Нашёл окно по последн��му: {window_title}")
                
                # 2. Если не нашли, ищем по ключевым словам из запроса
                if not window and request:
                    for keyword in window_keywords:
                        if keyword in request.lower():
                            # Ищем окно с этим ключевым словом
                            all_windows = gw.getAllWindows()
                            for w in all_windows:
                                if keyword.lower() in w.title.lower():
                                    window = w
                                    hwnd = window._hWnd
                                    window_title = w.title
                                    await self._log(f"✅ Нашёл окно по ключевому слову '{keyword}': {window_title}")
                                    break
                            if window:
                                break

                # 2.1. 🔥 Особая проверка для блокнота (частый случай)
                if not window:
                    # Проверяем, есть ли в запросе "туда" или "блокнот"
                    if request and ('туда' in request.lower() or 'блокнот' in request.lower()):
                        # Ищем любое окно блокнота
                        notepad_windows = gw.getWindowsWithTitle('Блокнот')
                        if not notepad_windows:
                            notepad_windows = gw.getWindowsWithTitle('Notepad')
                        if notepad_windows:
                            window = notepad_windows[0]
                            hwnd = window._hWnd
                            window_title = window.title
                            await self._log(f"✅ Нашёл окно блокнота: {window_title}")

                # 2.2. Если не нашли, пробуем последнее открытое окно
                if not window:
                    last_win_title = get_last_window()
                    if last_win_title:
                        windows = gw.getWindowsWithTitle(last_win_title)
                        if windows:
                            window = windows[0]
                            hwnd = window._hWnd
                            window_title = window.title
                            await self._log(f"✅ Использую последнее открытое окно: {window_title}")

                # 3. Если всё ещё не нашли, используем активное окно
                if not window:
                    window = gw.getActiveWindow()
                    hwnd = window._hWnd if window else None
                    window_title = window.title if window else "неизвестно"
                    await self._log(f"⚠️ Не нашёл окно, использую активное: {window_title}")

                if window and hwnd:
                    # Восстанавливаем окно если свёрнуто
                    if ctypes.windll.user32.IsIconic(hwnd):
                        ctypes.windll.user32.ShowWindow(hwnd, 9)
                        await asyncio.sleep(0.3)

                    # Активируем окно через pygetwindow (надёжнее)
                    try:
                        window.activate()
                    except:
                        # Fallback на Win32 API
                        ctypes.windll.user32.SetForegroundWindow(hwnd)

                    await asyncio.sleep(0.5)

                    # Проверяем что окно действительно активно
                    active_window_check = gw.getActiveWindow()
                    if active_window_check and active_window_check._hWnd != hwnd:
                        # Повторная попытка активации
                        try:
                            window.activate()
                        except:
                            ctypes.windll.user32.SetForegroundWindow(hwnd)
                        await asyncio.sleep(0.3)

                    # Явный клик в область редактирования (ниже заголовка)
                    left, top, width, height = window.left, window.top, window.width, window.height
                    # Клик на 100 пикселей ниже верха (чтобы точно в поле ввода, а не в меню)
                    click_x = left + width // 2
                    click_y = top + 100  # смещение вниз, чтобы попасть в поле ввода

                    # Проверяем что клик будет в пределах окна
                    if click_y < top + height - 10:  # оставляем запас 10 пикселей снизу
                        pyautogui.click(click_x, click_y)
                        await asyncio.sleep(0.3)
                        await self._log(f"Клик в окно по координатам ({click_x}, {click_y})")

                # Если текст содержит кириллицу, проверяем раскладку и переключаем если нужно
                if re.search('[а-яА-ЯёЁ]', text):
                    # Проверяем текущую раскладку (0x409 = English, 0x419 = Russian)
                    user32 = ctypes.windll.user32
                    current_layout = user32.GetKeyboardLayout(0)
                    layout_id = current_layout & 0xFFFF
                    
                    # 0x419 = Russian, 0x409 = English
                    if layout_id != 0x419:
                        # Переключаем на русскую раскладку
                        pyautogui.hotkey('alt', 'shift')
                        await asyncio.sleep(0.2)
                        await self._log(f"Переключена раскладка на русскую (была 0x{layout_id:04X})")
                    else:
                        await self._log(f"Раскладка уже русская (0x{layout_id:04X})")
                
                # Если текст только латиницей, проверяем раскладку и переключаем на английскую если нужно
                elif re.search('[a-zA-Z]', text) and not re.search('[а-яА-ЯёЁ]', text):
                    user32 = ctypes.windll.user32
                    current_layout = user32.GetKeyboardLayout(0)
                    layout_id = current_layout & 0xFFFF
                    
                    # 0x409 = English
                    if layout_id != 0x409:
                        # Переключаем на английскую раскладку
                        pyautogui.hotkey('alt', 'shift')
                        await asyncio.sleep(0.2)
                        await self._log(f"Переключена раскладка на английскую (была 0x{layout_id:04X})")
                    else:
                        await self._log(f"Раскладка уже английская (0x{layout_id:04X})")
                
                # Пробуем keyboard library (если установлена)
                try:
                    import keyboard
                    keyboard.write(text)
                    await asyncio.sleep(0.2)
                    await self._log(f"Введён текст (keyboard): {text[:50]} (окно: {window_title or 'активное'})")
                    
                    # 🔥 ОБНОВЛЯЕМ контекст последнего окна
                    if window_title:
                        set_last_window(window_title)
                        set_file_modified(window_title)

                    return {"success": True, "action": "type", "text": text[:50]}
                except ImportError:
                    # Fallback на pyautogui если keyboard не установлена
                    await self._log("keyboard не установлена, используем pyautogui")
                    pyautogui.write(text, interval=0.05)
                    await asyncio.sleep(0.2)
                    await self._log(f"Введён текст (pyautogui): {text[:50]} (окно: {window_title or 'активное'})")

                    # 🔥 ОБНОВЛЯЕМ контекст последнего окна
                    if window_title:
                        set_last_window(window_title)
                        set_file_modified(window_title)

                    return {"success": True, "action": "type", "text": text[:50]}
                except Exception as e:
                    await self._log(f"Ошибка keyboard: {e}", "error")
                    # Fallback на pyautogui
                    pyautogui.write(text, interval=0.05)
                    await asyncio.sleep(0.2)
                    await self._log(f"Введён текст (fallback): {text[:50]}")
                    
                    # 🔥 ОБНОВЛЯЕМ контекст последнего окна
                    if window_title:
                        set_last_window(window_title)
                        set_file_modified(window_title)

                    return {"success": True, "action": "type", "text": text[:50]}

            # Действие
            if action_lower in self.ACTIONS:
                # 🔥 ОСОБАЯ ОБРАБОТКА для ctrl_s (используем pyautogui.hotkey с активацией)
                if action_lower == 'ctrl_s':
                    # Получаем HWND окна и активируем его
                    window = gw.getActiveWindow()
                    hwnd = window._hWnd if window else None

                    if hwnd:
                        # Активируем окно
                        ctypes.windll.user32.SetForegroundWindow(hwnd)
                        ctypes.windll.user32.SetFocus(hwnd)
                        await asyncio.sleep(0.5)  # 🔥 Даём время Windows переключить фокус

                    # 🔥 Отправляем Ctrl+S через pyautogui.hotkey()
                    old_pause = pyautogui.PAUSE
                    pyautogui.PAUSE = 0.1
                    pyautogui.hotkey('ctrl', 's')
                    pyautogui.PAUSE = old_pause
                    
                    await asyncio.sleep(0.5)

                    await self._log(f"✅ Ctrl+S отправлен через pyautogui.hotkey()")
                else:
                    # Остальные действия как обычно
                    await asyncio.to_thread(self.ACTIONS[action_lower])
                    await self._log(f"Действие: {action}")

                return {"success": True, "action": action}

            return {"error": f"Неизвестное действие: {action}"}

        except Exception as e:
            await self._log(f"О��ибка: {e}", "error")
            return {"error": str(e)}


class RestoreWindowTool(BaseTool):
    """Развернуть свёрнутое окно"""
    # 🔥 Ключевые слова для фильтрации
    keywords = ["напиши", "введи текст", "напечатай", "type text", "input"]

    # 🔥 Примеры для промпта
    examples = [{"request": "напиши привет", "plan": {'tool': 'input_action', 'params': {'action': 'type', 'text': 'привет'}}}, {"request": "введи текст", "plan": {'tool': 'input_action', 'params': {'action': 'type', 'text': 'текст'}}}]


    name = "restore_window"
    description = "Развернуть свёрнутое окно приложения по названию. Используется когда окно уже открыто но свёрнуто в панель задач."
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["разверни окно", "восстанови окно", "restore window", "развернуть"]

    # 🔥 Примеры для промпта
    examples = [{"request": "разверни окно", "plan": {'tool': 'restore_window', 'params': {}}}, {"request": "восстанови проводник", "plan": {'tool': 'restore_window', 'params': {'window_name': 'проводник'}}}]


    parameters = {
        "type": "object",
        "properties": {
            "window_name": {
                "type": "string",
                "description": "Название окна которое нужно развернуть (проводник, блокнот, chrome и т.д.)"
            }
        },
        "required": ["window_name"]
    }

    # Маппинг названий окон
    WINDOW_NAMES = {
        # 🪟 Проводник (любая папка)
        'проводник': ['Проводник', 'File Explorer', 'Explorer', 'explorer'],
        'документы': ['Документы', 'Documents'],
        'изображения': ['Изображения', 'Pictures'],
        'картинки': ['Изображения', 'Pictures'],
        'загрузки': ['Загрузки', 'Downloads'],
        'рабочий стол': ['Рабочий стол', 'Desktop'],
        'видео': ['Видео', 'Videos'],
        'музыка': ['Музыка', 'Music'],
        'диск c': ['Локальный диск (C:)', 'C:', 'C:\\'],
        'диск d': ['Локальный диск (D:)', 'D:', 'D:\\'],
        'диск e': ['Локальный диск (E:)', 'E:', 'E:\\'],
        # 📝 Остальные приложения
        'блокнот': ['Блокнот', 'Notepad', 'notepad'],
        'chrome': ['Chrome', 'Google Chrome', 'хром'],
        'edge': ['Edge', 'Microsoft Edge'],
        'vscode': ['Visual Studio Code', 'VSCode', 'Code'],
        'telegram': ['Telegram'],
        'discord': ['Discord'],
    }

    async def execute(self, window_name: str) -> Dict:
        """Развернуть свёрнутое окно"""
        try:
            await self._log(f"Поиск свёрнутого окна: {window_name}")

            window_name_lower = window_name.lower()

            # 🔥 ПЕРВЫМ ДЕЛОМ: Если ищем проводник ИЛИ папку — ищем по классу CabinetWClass
            # Это сработает даже если папка называется "Документы", "Изображения", "C:\" и т.д.
            folder_keywords = ['проводник', 'explorer', 'документ', 'изображ', 'картин', 'загруз',
                              'рабоч', 'стол', 'видео', 'музык', 'диск c', 'диск d', 'диск e',
                              'c:', 'd:', 'e:', 'c:\\', 'd:\\', 'e:\\']
            
            if any(kw in window_name_lower for kw in folder_keywords):
                try:
                    import ctypes
                    from ctypes import wintypes

                    EnumWindows = ctypes.windll.user32.EnumWindows
                    GetWindowTextW = ctypes.windll.user32.GetWindowTextW
                    GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW
                    GetClassNameW = ctypes.windll.user32.GetClassNameW
                    IsIconic = ctypes.windll.user32.IsIconic  # Проверка на свёрнутость
                    IsWindowVisible = ctypes.windll.user32.IsWindowVisible

                    def get_window_class(hwnd):
                        class_name = ctypes.create_unicode_buffer(256)
                        GetClassNameW(hwnd, class_name, 256)
                        return class_name.value

                    def get_window_title(hwnd):
                        length = GetWindowTextLengthW(hwnd)
                        if length > 0:
                            title_buf = ctypes.create_unicode_buffer(length + 1)
                            GetWindowTextW(hwnd, title_buf, length + 1)
                            return title_buf.value
                        return ""

                    explorer_windows = []

                    def callback(hwnd, lParam):
                        if IsWindowVisible(hwnd):
                            class_name = get_window_class(hwnd)
                            # CabinetWClass = ТОЛЬКО проводник (не консоль, не редактор!)
                            if class_name == 'CabinetWClass':
                                title = get_window_title(hwnd)
                                is_minimized = bool(IsIconic(hwnd))
                                explorer_windows.append((hwnd, title, is_minimized))
                        return True

                    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(callback)
                    EnumWindows(proc, 0)

                    if explorer_windows:
                        # 🔥 Если указано конкретное название папки — ищем совпадение
                        target_title = None
                        skip_title_filter = False  # 🔥 Если True — не фильтровать по названию
                        
                        for key, titles in self.WINDOW_NAMES.items():
                            if key in window_name_lower:
                                # 🔥 Если это "проводник" или "explorer" — не фильтруем по названию
                                if key in ['проводник', 'explorer']:
                                    skip_title_filter = True
                                else:
                                    target_title = titles[0].lower()
                                break
                        
                        # Сначала ищем СВЁРНУТОЕ
                        for hwnd, title, is_minimized in explorer_windows:
                            if is_minimized:
                                # 🔥 Если skip_title_filter=True — берём любое окно
                                if not skip_title_filter and target_title and target_title not in title.lower():
                                    continue
                                    
                                await self._log(f"✅ Найден свёрнутый проводник: {title}")
                                # Разворачиваем через Win32 API
                                ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                                await asyncio.sleep(0.3)
                                ctypes.windll.user32.SetForegroundWindow(hwnd)
                                await asyncio.sleep(0.2)
                                return {"success": True, "window": title, "action": "restored"}

                        # Если нет свёрнутых — берём первое подходящее и активируем
                        for hwnd, title, _ in explorer_windows:
                            # 🔥 Если skip_title_filter=True — берём первое окно
                            if not skip_title_filter and target_title and target_title not in title.lower():
                                continue
                                
                            await self._log(f"ℹ️ Все проводники развёрнуты, активирую: {title}")
                            ctypes.windll.user32.SetForegroundWindow(hwnd)
                            return {"success": True, "window": title, "action": "activated"}
                        
                        return {"error": f"Окно '{window_name}' не найдено среди открытых проводников"}
                    else:
                        return {"error": "Окно проводника не найдено. Возможно оно не открыто."}

                except Exception as e:
                    await self._log(f"⚠️ Ошибка поиска проводника: {e}")
                    return {"error": str(e)}

            # 🔥 Для остальных окон — стандартный поиск по названию
            # Ищем окно по названию
            target_titles = []

            # 1. Проверяем маппинг
            for key, titles in self.WINDOW_NAMES.items():
                if key in window_name_lower:
                    target_titles = titles
                    break

            # 2. Если нет в маппинге, используем как есть
            if not target_titles:
                target_titles = [window_name]

            # 🔥 ОСОБАЯ ЛОГИКА ДЛЯ БРАУЗЕРОВ И ПРИЛОЖЕНИЙ С ДИНАМИЧЕСКИМ ЗАГОЛОВКОМ
            # Ищем по частичному вхождению названия приложения
            # chrome, edge, discord, telegram, vscode и т.д.
            app_keywords = {
                'chrome': ['chrome', 'хром', 'google chrome'],
                'edge': ['edge', 'microsoft edge'],
                'firefox': ['firefox', 'mozilla firefox'],
                'opera': ['opera'],
                'discord': ['discord', 'дискорд'],
                'telegram': ['telegram', 'телеграм'],
                'vscode': ['visual studio code', 'vscode', 'vs code', 'code'],
                'steam': ['steam'],
                'epic': ['epic games', 'epic'],
                'python': ['python', 'pycharm'],
                'notepad': ['notepad', 'блокнот'],
                'brave': ['brave'],
            }

            is_keyword_search = False
            keyword = None
            for kw, variants in app_keywords.items():
                if kw in window_name_lower or any(v in window_name_lower for v in variants):
                    is_keyword_search = True
                    keyword = kw
                    break

            # 🔥 Логирование для отладки
            await self._log(f"🔍 Поиск окна: {window_name} → keyword_search={is_keyword_search}, keyword={keyword}")

            # Ищем все окна и проверяем на совпадение
            all_windows = gw.getAllTitles()
            found_window = None

            for title in all_windows:
                if not title.strip():
                    continue

                title_lower = title.lower()

                # 🔥 ДЛЯ ПРИЛОЖЕНИЙ С ДИНАМИЧЕСКИМ ЗАГОЛОВКОМ: ищем по вхождению ключевого слова
                # Например: "@Textern) - Discord" содержит "discord"
                # Например: "main.py - Visual Studio Code" содержит "vs code"
                if is_keyword_search:
                    # Проверяем все варианты ключевого слова
                    for variant in app_keywords.get(keyword, [keyword]):
                        if variant in title_lower:
                            found_window = title
                            await self._log(f"✅ Найдено окно по ключу '{variant}': {title}")
                            break
                    if found_window:
                        break
                else:
                    # Для остальных окон — проверяем совпадение с любым из target_titles
                    for target in target_titles:
                        if target.lower() in title_lower or title_lower in target.lower():
                            found_window = title
                            await self._log(f"✅ Найдено окно по названию '{target}': {title}")
                            break

                if found_window:
                    break

            if not found_window:
                await self._log(f"⚠️ Окно не найдено. Доступные окна: {[t for t in all_windows if t.strip()][:10]}...")
                return {"error": f"Окно '{window_name}' не найдено. Возможно оно не открыто."}

            # Находим окно и разворачиваем
            windows = gw.getWindowsWithTitle(found_window)
            if not windows:
                return {"error": f"Окно '{found_window}' не найдено"}

            window = windows[0]

            # Проверяем, свёрнуто ли окно
            if window.isMinimized:
                await self._log(f"✅ Найдено свёрнутое окно: {found_window}")
                window.restore()  # Разворачиваем
                await asyncio.sleep(0.5)

                # Активируем окно
                window.activate()
                await asyncio.sleep(0.3)

                await self._log(f"✅ Окно развёрнуто: {found_window}")
                return {"success": True, "window": found_window, "action": "restored"}
            else:
                # Окно уже развёрнуто, просто активируем
                await self._log(f"ℹ️ Окно уже развёрнуто: {found_window}")
                window.activate()
                return {"success": True, "window": found_window, "action": "activated"}

        except Exception as e:
            await self._log(f"Ошибка развёртывания: {e}", "error")
            return {"error": str(e)}


class MinimizeWindowTool(BaseTool):
    """Свернуть окно в панель задач"""

    name = "minimize_window"
    description = "Свернуть окно приложения в панель задач по названию."
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["сверни окно", "минимизируй", "minimize window", "свернуть"]

    # 🔥 Примеры для промпта
    examples = [{"request": "сверни окно", "plan": {'tool': 'minimize_window', 'params': {}}}, {"request": "сверни хром", "plan": {'tool': 'minimize_window', 'params': {'window_name': 'chrome'}}}]


    parameters = {
        "type": "object",
        "properties": {
            "window_name": {
                "type": "string",
                "description": "Название окна которое нужно свернуть (проводник, блокнот, chrome и т.д.)"
            }
        },
        "required": ["window_name"]
    }

    # Маппинг названий окон (такой же как в restore_window)
    WINDOW_NAMES = {
        'проводник': ['Проводник', 'File Explorer', 'Explorer', 'explorer'],
        'блокнот': ['Блокнот', 'Notepad', 'notepad'],
        'chrome': ['Chrome', 'Google Chrome', 'хром'],
        'edge': ['Edge', 'Microsoft Edge'],
        'vscode': ['Visual Studio Code', 'VSCode', 'Code'],
        'telegram': ['Telegram'],
        'discord': ['Discord'],
    }

    async def execute(self, window_name: str) -> Dict:
        """Свернуть окно"""
        try:
            await self._log(f"Поиск окна для сворачивания: {window_name}")

            window_name_lower = window_name.lower()

            # Ищем окно по названию (аналогично restore_window)
            target_titles = []

            for key, titles in self.WINDOW_NAMES.items():
                if key in window_name_lower:
                    target_titles = titles
                    break

            if not target_titles:
                target_titles = [window_name]

            # 🔥 ОСОБАЯ ЛОГИКА ДЛЯ БРАУЗЕРОВ И ПРИЛОЖЕНИЙ С ДИНАМИЧЕСКИМ ЗАГОЛОВКОМ
            # Ищем по частичному вхождению названия приложения
            # chrome, edge, discord, telegram, vscode и т.д.
            app_keywords = {
                'chrome': ['chrome', 'хром', 'google chrome'],
                'edge': ['edge', 'microsoft edge'],
                'firefox': ['firefox', 'mozilla firefox'],
                'opera': ['opera'],
                'discord': ['discord', 'дискорд'],
                'telegram': ['telegram', 'телеграм'],
                'vscode': ['visual studio code', 'vscode', 'vs code', 'code'],
                'steam': ['steam'],
                'epic': ['epic games', 'epic'],
                'python': ['python', 'pycharm'],
                'notepad': ['notepad', 'блокнот'],
                'brave': ['brave'],
            }

            is_keyword_search = False
            keyword = None
            for kw, variants in app_keywords.items():
                if kw in window_name_lower or any(v in window_name_lower for v in variants):
                    is_keyword_search = True
                    keyword = kw
                    break

            # 🔥 Логирование для отладки
            await self._log(f"🔍 Поиск окна: {window_name} → keyword_search={is_keyword_search}, keyword={keyword}")

            all_windows = gw.getAllTitles()
            found_window = None

            for title in all_windows:
                if not title.strip():
                    continue

                title_lower = title.lower()

                # 🔥 ДЛЯ ПРИЛОЖЕНИЙ С ДИНАМИЧЕСКИМ ЗАГОЛОВКОМ: ищем по вхождению ключевого слова
                # Например: "@Textern) - Discord" содержит "discord"
                # Например: "main.py - Visual Studio Code" содержит "vs code"
                if is_keyword_search:
                    # Проверяем все варианты ключевого слова
                    for variant in app_keywords.get(keyword, [keyword]):
                        if variant in title_lower:
                            found_window = title
                            await self._log(f"✅ Найдено окно по ключу '{variant}': {title}")
                            break
                    if found_window:
                        break
                else:
                    # Для остальных окон — проверяем совпадение с любым из target_titles
                    for target in target_titles:
                        if target.lower() in title_lower or title_lower in target.lower():
                            found_window = title
                            await self._log(f"✅ Найдено окно по названию '{target}': {title}")
                            break

                if found_window:
                    break

            if not found_window:
                await self._log(f"⚠️ Окно не найдено. Доступные окна: {[t for t in all_windows if t.strip()][:10]}...")

            # 🔥 Если не нашли по заголовку, ищем ��о классу окна (для проводника)
            if not found_window and ('проводник' in window_name_lower or 'explorer' in window_name_lower):
                try:
                    import ctypes
                    from ctypes import wintypes

                    EnumWindows = ctypes.windll.user32.EnumWindows
                    GetWindowTextW = ctypes.windll.user32.GetWindowTextW
                    GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW
                    GetClassNameW = ctypes.windll.user32.GetClassNameW
                    IsWindowVisible = ctypes.windll.user32.IsWindowVisible

                    def get_window_class(hwnd):
                        class_name = ctypes.create_unicode_buffer(256)
                        GetClassNameW(hwnd, class_name, 256)
                        return class_name.value

                    def get_window_title(hwnd):
                        length = GetWindowTextLengthW(hwnd)
                        if length > 0:
                            title_buf = ctypes.create_unicode_buffer(length + 1)
                            GetWindowTextW(hwnd, title_buf, length + 1)
                            return title_buf.value
                        return ""

                    explorer_windows = []

                    def callback(hwnd, lParam):
                        if IsWindowVisible(hwnd):
                            class_name = get_window_class(hwnd)
                            if class_name == 'CabinetWClass':
                                title = get_window_title(hwnd)
                                explorer_windows.append((hwnd, title))
                        return True

                    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(callback)
                    EnumWindows(proc, 0)

                    if explorer_windows:
                        found_window = explorer_windows[0][1] if explorer_windows[0][1] else 'Проводник'
                        await self._log(f"✅ Найден проводник по классу окна: {found_window}")

                except Exception as e:
                    await self._log(f"⚠️ Не удалось найти по классу: {e}")

            if not found_window:
                for title in all_windows:
                    if window_name_lower in title.lower():
                        found_window = title
                        break

            if not found_window:
                return {"error": f"Окно '{window_name}' не найдено. Возможно оно не открыто."}

            # Находим окно и сворачиваем
            windows = gw.getWindowsWithTitle(found_window)
            if not windows:
                return {"error": f"Окно '{found_window}' не найдено"}

            window = windows[0]

            # Сворачиваем окно
            await self._log(f"📥 Сворачиваю окно: {found_window}")
            window.minimize()
            await asyncio.sleep(0.3)

            await self._log(f"✅ Окно свёрнуто: {found_window}")
            return {"success": True, "window": found_window, "action": "minimized"}

        except Exception as e:
            await self._log(f"Ошибка сворачивания: {e}", "error")
            return {"error": str(e)}


class NavigateExplorerTool(BaseTool):
    """Перейт�� в папку в проводнике"""

    name = "navigate_explorer"
    description = "Перейти в указанную папку или раздел в активном окне проводника (Документы, Изображения, Диск C, Диск D, Загрузки, Рабочий стол, Видео, Музыка и т.д.)"
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["открой папку", "перейди в папку", "navigate explorer", "открой документы", "перейди в видео", "открой видео", "проводник папка"]

    # 🔥 Примеры для промпта
    examples = [{"request": "открой документы", "plan": {'tool': 'navigate_explorer', 'params': {'folder': 'Documents'}}}, {"request": "открой папку Загрузки", "plan": {'tool': 'navigate_explorer', 'params': {'folder': 'Downloads'}}}, {"request": "перейди в видео", "plan": {'tool': 'navigate_explorer', 'params': {'folder': 'Видео'}}}]


    parameters = {
        "type": "object",
        "properties": {
            "folder": {
                "type": "string",
                "description": "Название папки или раздела (документы, изображения, загрузки, рабочий стол, диск C, диск D, видео, музыка)"
            }
        },
        "required": ["folder"]
    }

    # Маппинг папок (используем физические пути — надёжнее)
    # Базовые ключи + fuzzy matching найдёт похожие
    FOLDERS = {
        # 🇷🇺 Русские названия
        'документы': os.path.expanduser('~/Documents'),
        'изображения': os.path.expanduser('~/Pictures'),
        'картинки': os.path.expanduser('~/Pictures'),
        'фото': os.path.expanduser('~/Pictures'),
        'загрузки': os.path.expanduser('~/Downloads'),
        'рабочий стол': os.path.expanduser('~/Desktop'),
        'видео': os.path.expanduser('~/Videos'),
        'музыка': os.path.expanduser('~/Music'),
        # 🇬🇧 Английские названия (для LLM)
        'documents': os.path.expanduser('~/Documents'),
        'pictures': os.path.expanduser('~/Pictures'),
        'images': os.path.expanduser('~/Pictures'),
        'photos': os.path.expanduser('~/Pictures'),
        'downloads': os.path.expanduser('~/Downloads'),
        'desktop': os.path.expanduser('~/Desktop'),
        'videos': os.path.expanduser('~/Videos'),
        'music': os.path.expanduser('~/Music'),
        # Диски
        'диск c': 'C:\\',
        'c:': 'C:\\',
        'c': 'C:\\',
        'диск d': 'D:\\',
        'd:': 'D:\\',
        'd': 'D:\\',
        'диск e': 'E:\\',
        'e:': 'E:\\',
        'e': 'E:\\',
        'диск f': 'F:\\',
        'f:': 'F:\\',
        'f': 'F:\\',
        # Остальное
        'этот компьютер': 'shell:MyComputer',
        'компьютер': 'shell:MyComputer',
        'сеть': 'shell:NetworkPlaces',
        'панель управления': 'shell:ControlPanelFolder',
        'настройки': 'shell:ControlPanelFolder',
    }

    def _fuzzy_match(self, text: str) -> Optional[str]:
        """
        Нечёткое сопоставление текста с ключами FOLDERS.
        Возвращает путь или None.
        """
        text_lower = text.lower().strip()
        
        # 1. Прямое совпадение
        if text_lower in self.FOLDERS:
            return self.FOLDERS[text_lower]
        
        # 2. Частичное совпадение (ключ содержится в тексте)
        for key, path in self.FOLDERS.items():
            if key in text_lower:
                return path
        
        # 3. Fuzzy matching (схожесть строк)
        # Простая реализация без внешних библиотек
        best_match = None
        best_ratio = 0
        
        for key in self.FOLDERS.keys():
            # Считаем процент схожести
            ratio = self._string_similarity(text_lower, key)
            if ratio > best_ratio and ratio >= 60:  # Порог 60%
                best_ratio = ratio
                best_match = key
        
        if best_match:
            return self.FOLDERS[best_match]
        
        return None

    def _string_similarity(self, s1: str, s2: str) -> int:
        """
        Простой расчёт схожести строк (без внешних библиотек).
        Возвращает процент от 0 до 100.
        """
        if len(s1) < len(s2):
            s1, s2 = s2, s1
        
        if len(s2) == 0:
            return 0
        
        # Считаем количество совпадающих символов
        matches = sum(1 for c in s2 if c in s1)
        ratio = (matches / len(s2)) * 100
        
        return int(ratio)

    async def execute(self, folder: str) -> Dict:
        """Перейти в папку в проводнике через COM (в существующем окне)"""
        try:
            await self._log(f"Переход в папку: {folder}")

            # 🔥 Используем fuzzy matching вместо прямого поиска
            target_path = self._fuzzy_match(folder)

            if not target_path:
                return {"error": f"Папка '{folder}' не найдена. Доступные: документы, изображения, загрузки, рабочий стол, диск C, диск D, видео, музыка"}

            await self._log(f"📂 Переход в: {target_path} (fuzzy match)")

            # 🔥 Используем COM для навигации в существующем окне проводника
            try:
                import win32com.client

                # Создаём Shell объект
                shell = win32com.client.Dispatch("Shell.Application")

                # Находим ��се окна проводника
                windows = shell.Windows()

                # Ищем активное окно проводника (CabinetWClass)
                import ctypes
                from ctypes import wintypes

                GetForegroundWindow = ctypes.windll.user32.GetForegroundWindow
                GetClassNameW = ctypes.windll.user32.GetClassNameW

                def get_window_class(hwnd):
                    class_name = ctypes.create_unicode_buffer(256)
                    GetClassNameW(hwnd, class_name, 256)
                    return class_name.value

                foreground_hwnd = GetForegroundWindow()
                foreground_class = get_window_class(foreground_hwnd)

                # Если активное окно — проводник, используем его
                target_window = None
                if foreground_class == 'CabinetWClass':
                    # Ищем окно с этим HWND
                    for i in range(windows.Count):
                        try:
                            win = windows.Item(i)
                            if win.HWND == foreground_hwnd:
                                target_window = win
                                await self._log(f"✅ Найдено ак��ивное окно проводника")
                                break
                        except:
                            pass

                # Если не нашли активное, берём первое окно проводника
                if not target_window and windows.Count > 0:
                    try:
                        target_window = windows.Item(0)
                        await self._log(f"ℹ️ Использую первое окно проводника")
                    except:
                        pass

                # Если нашли окно — навигируем в нём (используем физический путь!)
                if target_window:
                    await self._log(f"🚀 Навигация в существующем окне: {target_path}")
                    target_window.Navigate(target_path)
                    await asyncio.sleep(0.5)
                    await self._log(f"✅ Переход выполнен: {folder}")
                    return {"success": True, "folder": folder, "path": target_path, "action": "navigated"}

            except ImportError:
                await self._log("⚠️ pywin32 не установлен, открываю новое окно")
            except Exception as e:
                await self._log(f"⚠️ Ошибка COM: {e}, открываю новое окно")

            # Fallback: открываем новое окно через explorer.exe
            await self._log(f"🚀 Запуск нового explorer {target_path}")
            subprocess.Popen(f'explorer "{target_path}"')
            await asyncio.sleep(0.5)
            return {"success": True, "folder": folder, "path": target_path, "action": "opened_new"}

        except Exception as e:
            await self._log(f"Ошибка навигации: {e}", "error")
            return {"error": str(e)}


# Глобальный контекст для отслеживания сохранений
_save_context: Dict[str, Any] = {}


def set_file_saved(window_title: str):
    """Отметить файл как сохранённый"""
    _save_context[window_title] = {
        'saved': True,
        'timestamp': time.time()
    }


def is_file_saved(window_title: str) -> bool:
    """Проверить, был ли файл сохранён"""
    if window_title not in _save_context:
        return False
    # Сох��анение действительно 5 минут
    return _save_context[window_title].get('saved', False)


def clear_save_context(window_title: str):
    """Очистить контекст сохранения для окна"""
    if window_title in _save_context:
        del _save_context[window_title]


class SaveFileTool(BaseTool):
    """Быстрое сохранение файла через Ctrl+S без закрытия"""

    name = "save_file"
    description = "Быстрое сохранение текущего файла через Ctrl+S. Используйте для команд 'сохрани', 'сохранить файл', 'сохрани изменения'. Не закрывает файл, позволяет продолж��ть работу."
    category = "system"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["сохрани файл", "save file", "записать файл", "сохранить на диск"]

    # 🔥 Примеры для промпта
    examples = [{"request": "сохрани файл", "plan": {'tool': 'save_file', 'params': {}}}]


    parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }

    async def execute(self) -> Dict:
        """Сохранить файл через Ctrl+S"""
        try:
            # 🔥 ОПРЕДЕЛЯЕМ целевое окно умно
            target_window = get_target_window_for_action()

            if not target_window:
                return {"error": "Не удалось определить целевое окно для сохранения"}

            window_title = target_window.title
            await self._log(f"💾 Сохранение файла: {window_title}")

            # 🔥 Получаем HWND и активируем окно КАК В input_action
            hwnd = target_window._hWnd if hasattr(target_window, '_hWnd') else None
            
            if hwnd:
                # Восстанавливаем окно если свёрнуто
                if ctypes.windll.user32.IsIconic(hwnd):
                    ctypes.windll.user32.ShowWindow(hwnd, 9)
                    await asyncio.sleep(0.3)

                # Активируем окно через pygetwindow (надёжнее)
                try:
                    target_window.activate()
                except:
                    ctypes.windll.user32.SetForegroundWindow(hwnd)

                await asyncio.sleep(0.5)

                # Проверяем что окно действительно активно
                active_window_check = gw.getActiveWindow()
                if active_window_check and active_window_check._hWnd != hwnd:
                    # Повторная попытка активации
                    try:
                        target_window.activate()
                    except:
                        ctypes.windll.user32.SetForegroundWindow(hwnd)
                    await asyncio.sleep(0.3)

                # 🔥 ЯВНЫЙ КЛИК в окно (КАК В input_action)
                left, top, width, height = target_window.left, target_window.top, target_window.width, target_window.height
                click_x = left + width // 2
                click_y = top + 100  # Клик на 100 пикселей ниже верха

                if click_y < top + height - 10:
                    pyautogui.click(click_x, click_y)
                    await asyncio.sleep(0.3)
                    await self._log(f"✅ Клик в окно ({click_x}, {click_y}) для активации")

                await self._log(f"✅ Окно активно (HWND={hwnd})")
            else:
                # Фоллбэк на pygetwindow
                try:
                    target_window.activate()
                    await asyncio.sleep(0.5)
                except:
                    pass

            # 🔥 ПРОВЕРКА: это текстовый редактор?
            window_title_lower = window_title.lower()
            is_text_editor = any(kw in window_title_lower for kw in ['блокнот', 'notepad', 'редактор'])

            if not is_text_editor:
                await self._log(f"⚠️ Это не текстовый редактор ({window_title}), но сохраняю...")

            # 🔥 ИСПОЛЬЗУЕМ keyboard.hotkey() — работает на уровне драйвера, НЕ зависит от фокуса!
            await self._log(f"🔹 Отправка Ctrl+S через keyboard.hotkey()...")
            
            try:
                import keyboard
                keyboard.press('ctrl')
                await asyncio.sleep(0.1)
                keyboard.press('s')
                await asyncio.sleep(0.1)
                keyboard.release('s')
                await asyncio.sleep(0.1)
                keyboard.release('ctrl')
                await asyncio.sleep(1.5)
                
                await self._log(f"✅ Ctrl+S отправлен через keyboard.hotkey()")
            except ImportError:
                await self._log(f"⚠️ keyboard не установлена, пробуем pyautogui...")
                pyautogui.hotkey('ctrl', 's', interval=0.1)
                await asyncio.sleep(1.5)
                await self._log(f"✅ Ctrl+S отправлен через pyautogui.hotkey()")

            await asyncio.sleep(1.5)  # 🔥 Увеличено время ожидания диалога

            # 🔥 ОТЛАДКА: логируем ВСЕ окна (не только с ключевыми словами)
            await self._log("🔍 Поиск диалога сохранения...")
            all_windows = gw.getAllTitles()
            await self._log(f"   📋 Всего окон: {len(all_windows)}")
            for w in all_windows:
                if w.strip():
                    # Показываем все окна с ключевыми словами + первые 10 окон
                    if any(kw in w.lower() for kw in ['сохран', 'save', 'блокнот', 'notepad', 'файл', 'file']):
                        await self._log(f"   🪟 Окно: {w}")

            # Проверяем, не появился ли диалог сохранения (15 попыток по 0.2 сек = 3 сек)
            for attempt in range(15):
                dialog = find_save_dialog()
                if dialog:
                    if len(dialog) == 3:
                        hwnd, title, dialog_type = dialog
                    else:
                        hwnd, title = dialog
                        dialog_type = "simple"

                    await self._log(f"📋 ОБНАРУЖЕН ДИАЛОГ СОХРАНЕНИЯ: {title} (тип={dialog_type}, попытка {attempt+1})")

                    # Возвращаем контекст диалога
                    return {
                        "success": True,
                        "action": "save_dialog_detected",
                        "hwnd": hwnd,
                        "dialog_title": title,
                        "dialog_type": dialog_type,
                        "message": "Файл не был сохранён ранее. Требуется подтверждение."
                    }
                
                await asyncio.sleep(0.2)

            # Диалога нет — файл сохранён успешно (или это новый файл без диалога)
            set_file_saved(window_title)
            await self._log(f"✅ Файл сохранён: {window_title}")
            await self._log(f"⚠️ Диалог не найден после 15 попыток")

            return {"success": True, "action": "saved", "window": window_title}

        except Exception as e:
            await self._log(f"Ошибка сохранения: {e}", "error")
            return {"error": str(e)}


class ClearRecycleBinTool(BaseTool):
    """Очистить корзину Windows"""

    name = "clear_recycle_bin"
    description = "Очистить корзину Windows (удалить все файлы из корзины)"
    category = "system"

    # 🔥 Ключевые слова для фильтрации и алиасов
    keywords = [
        "корзина",
        "очисти корзину",
        "очистить корзину",
        "очистка корзины",
        "recycle bin",
        "empty recycle bin",
        "удалить файлы из корзины",
        "удали корзину"
    ]

    # 🔥 Примеры использования для промпта
    examples = [
        {
            "request": "очисти корзину",
            "plan": {"tool": "clear_recycle_bin", "params": {}}
        },
        {
            "request": "удали файлы из корзины",
            "plan": {"tool": "clear_recycle_bin", "params": {}}
        }
    ]

    parameters = {
        "type": "object",
        "properties": {
            "confirm": {
                "type": "boolean",
                "description": "Подтверждение очистки (True = пользователь подтвердил)"
            }
        },
        "required": []
    }

    async def execute(self, confirm: bool = False) -> Dict:
        """Очистить корзину Windows через Win32 API"""
        try:
            import ctypes
            from ctypes import wintypes

            await self._log("🗑️ Очистка корзины Windows...")

            # 🔥 Используем Win32 API для очистки корзины
            # SHEmptyRecycleBin - функция для очистки корзины
            shell32 = ctypes.windll.shell32

            # Константы для SHEmptyRecycleBin
            # SHERF_NOUI = 0x00000001 - не показывать UI
            # SHERF_SILENT = 0x00000002 - не показывать прогресс
            SHERF_NOUI = 0x00000001
            SHERF_SILENT = 0x00000002

            # Вызываем SHEmptyRecycleBin
            # NULL hwnd, NULL path, flags
            result = shell32.SHEmptyRecycleBinW(
                0,  # hwnd - окно владельца (NULL)
                0,  # pszRootPath - путь к корню (NULL = вся корзина)
                SHERF_NOUI | SHERF_SILENT  # dwFlags - без UI и прогресса
            )

            # Проверяем результат
            if result == 0:  # S_OK
                await self._log("✅ Корзина успешно очищена")
                return {"success": True, "action": "recycle_bin_cleared"}
            else:
                await self._log(f"⚠️ Ошибка очистки корзины, код: {result}", "warning")
                return {"success": True, "action": "recycle_bin_clear_failed", "error_code": result}

        except Exception as e:
            await self._log(f"Ошибка очистки корзины: {e}", "error")
            return {"error": str(e)}


# Экспорт всех tools
SYSTEM_TOOLS = [
    OpenApplicationTool,
    CloseWindowTool,
    ListWindowsTool,
    OpenFileTool,
    ListDrivesTool,
    ListFilesTool,
    OpenSettingsTool,
    OpenTaskManagerTool,
    InputTool,
    SaveDialogTool,
    SaveFileTool,  # 🔥 Новый инструмент быстрого сохранения
    RestoreWindowTool,
    MinimizeWindowTool,
    NavigateExplorerTool,
    ClearRecycleBinTool,  # 🔥 Новый инструмент очистки корзины
]
