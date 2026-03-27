"""
MONO Jarvis v3.0 - Vision Tools
OCR, скриншоты, анализ экрана
"""
import asyncio
import tempfile
import os
from pathlib import Path
from typing import Dict, Any, Optional, List
from PIL import Image
import pyautogui
from tools.base import BaseTool


class ScreenshotTool(BaseTool):
    """Сделать скриншот"""
    
    name = "take_screenshot"
    description = "Сделать скриншот экрана или активной области"
    category = "vision"
    
    parameters = {
        "type": "object",
        "properties": {
            "region": {
                "type": "string",
                "description": "Область: 'full' (весь экран), 'active' (активное окно)"
            },
            "save_path": {
                "type": "string",
                "description": "Путь для сохранения (опционально)"
            }
        },
        "required": []
    }
    
    async def execute(self, region: str = "full", save_path: Optional[str] = None) -> Dict:
        """Сделать скриншот"""
        try:
            if region == "active":
                # Активное окно
                window = pyautogui.getActiveWindow()
                if window:
                    screenshot = pyautogui.screenshot(region=(window.left, window.top, window.width, window.height))
                else:
                    screenshot = pyautogui.screenshot()
            else:
                # Весь экран
                screenshot = pyautogui.screenshot()
            
            # Сохранение
            if save_path:
                screenshot.save(save_path)
                await self._log(f"Скриншот сохранён: {save_path}")
                return {"success": True, "path": save_path}
            else:
                # Временный файл
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
                    temp_path = f.name
                    screenshot.save(temp_path)
                
                await self._log(f"Скриншот сделан: {temp_path}")
                return {"success": True, "path": temp_path, "size": screenshot.size}
                
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class OCRTool(BaseTool):
    """Распознать текст на экране (OCR)"""

    name = "ocr_screen"
    description = "Распознать текст на экране или в изображении"
    category = "vision"
    critical = False

    # 🔥 Ключевые слова для фильтрации
    keywords = ["распознай текст", "ocr", "прочитай текст", "распознать текст", "текст на экране", "ocr screen"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "распознай текст", "plan": {"tool": "ocr_screen", "params": {}}},
        {"request": "прочитай текст с экрана", "plan": {"tool": "ocr_screen", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Источник: 'screen' (текущий экран), 'active' (активное окно), 'file' (файл)"
            },
            "file_path": {
                "type": "string",
                "description": "Путь к файлу (если source='file')"
            },
            "language": {
                "type": "string",
                "description": "Язык: 'ru', 'en', 'ru+en'"
            }
        },
        "required": []
    }
    
    async def execute(
        self,
        source: str = "screen",
        file_path: Optional[str] = None,
        language: str = "ru+en"
    ) -> Dict:
        """OCR распознавание"""
        try:
            # Получить изображение
            if source == "file" and file_path:
                if not os.path.exists(file_path):
                    return {"error": f"Файл не найден: {file_path}"}
                image = Image.open(file_path)
            elif source == "active":
                window = pyautogui.getActiveWindow()
                if window:
                    image = pyautogui.screenshot(region=(window.left, window.top, window.width, window.height))
                else:
                    image = pyautogui.screenshot()
            else:
                image = pyautogui.screenshot()
            
            # OCR
            langs = language.split('+')
            
            # EasyOCR (предпочтительно)
            try:
                import easyocr
                reader = easyocr.Reader(langs, gpu=True)
                result = reader.readtext(image)
                
                text = '\n'.join([r[1] for r in result])
                confidence = sum([r[2] for r in result]) / len(result) if result else 0
                
                await self._log(f"OCR: {len(result)} строк, точность {confidence:.2f}")
                
                return {
                    "success": True,
                    "text": text,
                    "confidence": confidence,
                    "blocks": len(result)
                }
                
            except ImportError:
                # Tesseract fallback
                import pytesseract
                lang_code = 'rus+eng' if 'ru' in langs else 'eng'
                text = pytesseract.image_to_string(image, lang=lang_code)
                
                await self._log(f"OCR (Tesseract): {len(text)} символов")
                
                return {
                    "success": True,
                    "text": text.strip(),
                    "engine": "tesseract"
                }
            
        except Exception as e:
            await self._log(f"Ошибка OCR: {e}", "error")
            return {"error": str(e)}


class FindTextOnScreenTool(BaseTool):
    """Найти текст на экране"""
    
    name = "find_text_on_screen"
    description = "Найти конкретный текст на экране"
    category = "vision"
    
    parameters = {
        "type": "object",
        "properties": {
            "search_text": {
                "type": "string",
                "description": "Текст для поиска"
            }
        },
        "required": ["search_text"]
    }
    
    async def execute(self, search_text: str) -> Dict:
        """Найти текст на экране"""
        try:
            # Сделать скриншот
            screenshot = pyautogui.screenshot()
            
            # OCR
            import easyocr
            reader = easyocr.Reader(['ru', 'en'], gpu=True)
            result = reader.readtext(screenshot)
            
            # Поиск
            search_lower = search_text.lower()
            found = []
            
            for i, (bbox, text, confidence) in enumerate(result):
                if search_lower in text.lower():
                    found.append({
                        "text": text,
                        "confidence": confidence,
                        "bbox": bbox,
                        "index": i
                    })
            
            if found:
                await self._log(f"Найдено {len(found)} совпадений")
                return {
                    "success": True,
                    "found": True,
                    "matches": found,
                    "count": len(found)
                }
            else:
                await self._log(f"Текст не найден: {search_text}")
                return {
                    "success": True,
                    "found": False,
                    "search_text": search_text
                }
                
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class GetActiveWindowInfoTool(BaseTool):
    """Информация об активном окне"""

    name = "get_active_window_info"
    description = "Получить информацию об активном окне (название, размер, позиция)"
    category = "vision"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["информация об окне", "активное окно", "window info", "какое окно активно", "текущее окно"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "какое окно активно", "plan": {"tool": "get_active_window_info", "params": {}}},
        {"request": "информация об окне", "plan": {"tool": "get_active_window_info", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }
    
    async def execute(self) -> Dict:
        """Информация об окне"""
        try:
            import pygetwindow as gw
            
            window = gw.getActiveWindow()
            
            if not window:
                return {"error": "Нет активного окна"}
            
            info = {
                "title": window.title,
                "left": window.left,
                "top": window.top,
                "width": window.width,
                "height": window.height,
                "is_maximized": window.isMaximized,
                "is_minimized": window.isMinimized
            }
            
            await self._log(f"Активное окно: {window.title}")
            return info
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class ReadActiveWindowTextTool(BaseTool):
    """Прочитать текст из активного окна"""
    # 🔥 Ключевые слова для фильтрации
    keywords = ["скриншот", "снимок экрана", "screenshot", "сделай скриншот"]

    # 🔥 Примеры для промпта
    examples = [{"request": "сделай скриншот", "plan": {'tool': 'take_screenshot', 'params': {}}}]


    name = "read_active_window_text"
    description = "Прочитать текст из активного окна с помощью OCR"
    category = "vision"
    # 🔥 Ключевые слова для фильтрации
    keywords = ["распознай текст", "ocr", "прочитай текст", "распознать текст"]

    # 🔥 Примеры для промпта
    examples = [{"request": "распознай текст", "plan": {'tool': 'ocr_screen', 'params': {}}}, {"request": "прочитай текст с экрана", "plan": {'tool': 'ocr_screen', 'params': {}}}]


    parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }

    async def execute(self) -> Dict:
        """Прочитать текст из активного окна"""
        try:
            import pyautogui
            from PIL import Image

            # Делаем скриншот активного окна
            window = pyautogui.getActiveWindow()
            if not window:
                return {"error": "Нет активного окна"}

            # Скриншот области окна
            screenshot = pyautogui.screenshot(
                region=(window.left, window.top, window.width, window.height)
            )

            # OCR распознавание
            try:
                import easyocr
                reader = easyocr.Reader(['ru', 'en'], gpu=True)
                result = reader.readtext(screenshot)
                text = '\n'.join([r[1] for r in result])
                
                if text:
                    await self._log(f"Распознано {len(text)} символов")
                    return {"success": True, "text": text, "window": window.title}
                else:
                    return {"success": True, "text": "", "window": window.title, "message": "Текст не найден"}
                    
            except Exception as e:
                await self._log(f"OCR ошибка: {e}", "error")
                return {"error": f"OCR ошибка: {e}"}

        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


# Экспорт всех tools
VISION_TOOLS = [
    ScreenshotTool,
    OCRTool,
    FindTextOnScreenTool,
    GetActiveWindowInfoTool,
    ReadActiveWindowTextTool,
]
