"""
MONO Jarvis v3.0 - Vision Tools (Multimodal)
Инструменты для работы с изображениями и экраном
"""
from typing import Dict, Any
from tools.base import BaseTool


class DescribeScreenTool(BaseTool):
    """Описать что на экране"""

    name = "describe_screen"
    description = "Описать что сейчас на экране (объекты, приложения, контент)"
    category = "vision"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["что на экране", "опиши экран", "describe screen", "скриншот описание"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "что на экране", "plan": {"tool": "describe_screen", "params": {}}},
        {"request": "опиши экран", "plan": {"tool": "describe_screen", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "detail": {
                "type": "string",
                "description": "Уровень детализации: 'brief', 'normal', 'detailed'"
            }
        },
        "required": []
    }
    
    async def execute(self, detail: str = "normal") -> Dict:
        """Описать экран"""
        try:
            from vision.multimodal import get_multimodal_vision
            
            vision = get_multimodal_vision()
            if not vision:
                return {"error": "Vision не инициализирован"}
            
            description = await vision.describe_screen()
            
            return {
                "success": True,
                "type": "screen_description",
                "description": description,
                "detail": detail
            }
            
        except Exception as e:
            return {"error": f"Ошибка описания: {e}"}


class FindTextOnScreenTool(BaseTool):
    """Найти текст на экране"""

    name = "find_text_on_screen"
    description = "Найти и прочитать текст на экране (OCR)"
    category = "vision"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["найди текст", "прочитай текст", "ocr", "распознай текст", "текст на экране"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "найди текст на экране", "plan": {"tool": "find_text_on_screen", "params": {}}},
        {"request": "прочитай текст", "plan": {"tool": "find_text_on_screen", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "search_query": {
                "type": "string",
                "description": "Что найти в тексте (опционально)"
            }
        },
        "required": []
    }
    
    async def execute(self, search_query: str = None) -> Dict:
        """Найти текст"""
        try:
            from vision.multimodal import get_multimodal_vision
            
            vision = get_multimodal_vision()
            if not vision:
                return {"error": "Vision не инициализирован"}
            
            image = await vision.take_screenshot()
            query = search_query or "Прочитай весь текст"
            
            result = await vision.process_image_request(query, image)
            
            return result
            
        except Exception as e:
            return {"error": f"Ошибка OCR: {e}"}


class AnalyzeImageTool(BaseTool):
    """Анализировать изображение/экран"""

    name = "analyze_image"
    description = "Проанализировать изображение или экран (объекты, сцены, действия)"
    category = "vision"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["анализируй изображение", "analyze image", "что на картинке", "анализ экрана"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "анализируй изображение", "plan": {"tool": "analyze_image", "params": {"query": "что на изображении"}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Что нужно найти или проанализировать"
            },
            "region": {
                "type": "string",
                "description": "Область: 'full', 'active'"
            }
        },
        "required": ["query"]
    }
    
    async def execute(self, query: str, region: str = "full") -> Dict:
        """Анализировать изображение"""
        try:
            from vision.multimodal import get_multimodal_vision
            
            vision = get_multimodal_vision()
            if not vision:
                return {"error": "Vision не инициализирован"}
            
            image = await vision.take_screenshot(region)
            result = await vision.process_image_request(query, image)
            
            return result
            
        except Exception as e:
            return {"error": f"Ошибка анализа: {e}"}


class ScreenshotTool(BaseTool):
    """Сделать скриншот"""

    name = "take_screenshot"
    description = "Сделать скриншот экрана и сохранить"
    category = "vision"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["скриншот", "снимок экрана", "screenshot", "сделай скриншот"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "сделай скриншот", "plan": {"tool": "take_screenshot", "params": {}}},
        {"request": "снимок экрана", "plan": {"tool": "take_screenshot", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "region": {
                "type": "string",
                "description": "Область: 'full', 'active'"
            },
            "save_path": {
                "type": "string",
                "description": "Путь для сохранения (опционально)"
            }
        },
        "required": []
    }
    
    async def execute(self, region: str = "full", save_path: str = None) -> Dict:
        """Сделать скриншот"""
        try:
            import pyautogui
            from pathlib import Path
            
            if region == "active":
                import pygetwindow as gw
                window = gw.getActiveWindow()
                if window:
                    image = pyautogui.screenshot(region=(window.left, window.top, window.width, window.height))
                else:
                    image = pyautogui.screenshot()
            else:
                image = pyautogui.screenshot()
            
            # Сохранение
            if save_path:
                image.save(save_path)
                return {
                    "success": True,
                    "type": "screenshot",
                    "path": save_path
                }
            else:
                # Сохранить в data/screenshots
                screenshots_dir = Path("data/screenshots")
                screenshots_dir.mkdir(parents=True, exist_ok=True)
                
                import datetime
                timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"screenshot_{timestamp}.png"
                filepath = screenshots_dir / filename
                
                image.save(filepath)
                
                return {
                    "success": True,
                    "type": "screenshot",
                    "path": str(filepath)
                }
            
        except Exception as e:
            return {"error": f"Ошибка скриншота: {e}"}


# Экспорт всех vision tools
VISION_TOOLS = [
    DescribeScreenTool,
    FindTextOnScreenTool,
    AnalyzeImageTool,
    ScreenshotTool,
]
