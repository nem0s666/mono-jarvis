"""
MONO Jarvis v3.0 - Web Tools
Автономная работа в браузере через Playwright
Поиск информации, скачивание файлов, автоматизация
"""
import asyncio
import os
from pathlib import Path
from typing import Dict, Any, Optional, List
from loguru import logger
from tools.base import BaseTool

# Глобальный браузер (ленивая инициализация)
_browser_instance = None
_browser_context = None


async def get_browser(config: Dict):
    """Получение браузера (ленивая инициализация)"""
    global _browser_instance, _browser_context
    
    if _browser_instance is not None:
        return _browser_instance, _browser_context
    
    try:
        from playwright.async_api import async_playwright
        
        web_config = config.get('web', {})
        headless = web_config.get('headless', True)
        browser_type = web_config.get('browser', 'chromium')
        
        # Запуск playwright
        p = await async_playwright().start()
        
        # Выбор браузера
        if browser_type == 'firefox':
            _browser_instance = await p.firefox.launch(headless=headless)
        elif browser_type == 'webkit':
            _browser_instance = await p.webkit.launch(headless=headless)
        else:
            _browser_instance = await p.chromium.launch(headless=headless)
        
        # Контекст
        _browser_context = await _browser_instance.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        )

        return _browser_instance, _browser_context

    except ImportError:
        logger.warning("⚠️ Playwright не установлен: pip install playwright && playwright install")
        return None, None
    except Exception as e:
        logger.error(f"❌ Ошибка запуска браузера: {e}")
        return None, None


class BrowserNavigateTool(BaseTool):
    """Перейти на URL"""

    name = "browser_navigate"
    description = "Перейти на веб-сайт по URL"
    category = "web"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["открой сайт", "browser navigate", "перейди на сайт", "навигация", "открой url", "перейти по ссылке"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "открой сайт youtube.com", "plan": {"tool": "browser_navigate", "params": {"url": "https://youtube.com"}}},
        {"request": "перейди на сайт", "plan": {"tool": "browser_navigate", "params": {"url": ""}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL для перехода (https://...)"
            },
            "wait_for": {
                "type": "string",
                "description": "Ждать загрузки элемента (CSS селектор, опционально)"
            }
        },
        "required": ["url"]
    }
    
    async def execute(self, url: str, wait_for: Optional[str] = None) -> Dict:
        """Перейти на URL"""
        try:
            browser, context = await get_browser(self.config)
            
            if not browser:
                return {"error": "Браузер не доступен"}
            
            page = await context.new_page()
            
            # Переход
            await page.goto(url, wait_until='networkidle', timeout=30000)
            
            # Ожидание элемента
            if wait_for:
                await page.wait_for_selector(wait_for, timeout=5000)
            
            # Заголовок страницы
            title = await page.title()
            
            await self._log(f"Переход: {url[:100]}")
            
            return {
                "success": True,
                "url": url,
                "title": title,
                "page": page  # Сохраняем для следующих операций
            }
            
        except Exception as e:
            await self._log(f"Ошибка навигации: {e}", "error")
            return {"error": str(e)}


class BrowserScrapeTool(BaseTool):
    """Спарсить контент страницы"""

    name = "browser_scrape"
    description = "Получить контент с веб-страницы (текст, ссылки, заголовки)"
    category = "web"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["скопируй сайт", "browser scrape", "получи контент", "парсинг", "извлеки текст", "scrape website"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "скопируй сайт", "plan": {"tool": "browser_scrape", "params": {}}},
        {"request": "получи контент со страницы", "plan": {"tool": "browser_scrape", "params": {"extract": "text"}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL страницы (или использовать текущую)"
            },
            "selector": {
                "type": "string",
                "description": "CSS селектор для извлечения (опционально)"
            },
            "extract": {
                "type": "string",
                "description": "Что извлечь: 'text', 'html', 'links', 'images', 'all'"
            }
        },
        "required": []
    }
    
    async def execute(
        self,
        url: Optional[str] = None,
        selector: Optional[str] = None,
        extract: str = "text"
    ) -> Dict:
        """Спарсить контент"""
        try:
            browser, context = await get_browser(self.config)
            
            if not browser:
                return {"error": "Браузер не доступен"}
            
            # Если нет страницы, создаём новую
            if not context.pages:
                page = await context.new_page()
                if url:
                    await page.goto(url, wait_until='networkidle', timeout=30000)
                else:
                    return {"error": "Нет активной страницы и URL"}
            else:
                page = context.pages[-1]
            
            result = {}
            
            # Извлечение
            if extract in ["text", "all"]:
                if selector:
                    element = await page.query_selector(selector)
                    result["text"] = await element.inner_text() if element else ""
                else:
                    result["text"] = await page.content()
            
            if extract in ["links", "all"]:
                links = await page.evaluate("""() => {
                    return Array.from(document.querySelectorAll('a')).map(a => ({
                        text: a.innerText,
                        href: a.href
                    }))
                }""")
                result["links"] = links[:50]  # Максимум 50 ссылок
            
            if extract in ["images", "all"]:
                images = await page.evaluate("""() => {
                    return Array.from(document.querySelectorAll('img')).map(img => ({
                        src: img.src,
                        alt: img.alt
                    }))
                }""")
                result["images"] = images[:50]
            
            await self._log(f"Контент получен: {len(result.get('text', ''))} символов")
            
            return {
                "success": True,
                "url": page.url,
                "content": result
            }
            
        except Exception as e:
            await self._log(f"Ошибка парсинга: {e}", "error")
            return {"error": str(e)}


class BrowserDownloadTool(BaseTool):
    """Скачать файл"""

    name = "browser_download"
    description = "Скачать файл с веб-сайта"
    category = "web"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["скачай файл", "browser download", "загрузить файл", "download", "скачать из интернета"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "скачай файл", "plan": {"tool": "browser_download", "params": {"url": ""}}},
        {"request": "загрузи файл с сайта", "plan": {"tool": "browser_download", "params": {"url": ""}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL для скачивания"
            },
            "save_path": {
                "type": "string",
                "description": "Путь для сохранения (опционально)"
            }
        },
        "required": ["url"]
    }
    
    async def execute(self, url: str, save_path: Optional[str] = None) -> Dict:
        """Скачать файл"""
        try:
            browser, context = await get_browser(self.config)
            
            if not browser:
                return {"error": "Браузер не доступен"}
            
            # Путь для загрузок
            if not save_path:
                download_dir = Path("data/downloads")
                download_dir.mkdir(parents=True, exist_ok=True)
                save_path = str(download_dir)
            
            # Настройка загрузок
            page = await context.new_page()
            
            # Скачивание
            async with page.expect_download() as download_info:
                await page.goto(url, timeout=30000)
                # Авто-клик если это прямая ссылка на файл
                await page.click('body')
            
            download = await download_info.value
            file_path = os.path.join(save_path, download.suggested_filename)
            await download.save_as(file_path)
            
            await self._log(f"Файл скачан: {file_path}")
            
            return {
                "success": True,
                "url": url,
                "path": file_path,
                "filename": download.suggested_filename
            }
            
        except Exception as e:
            await self._log(f"Ошибка загрузки: {e}", "error")
            return {"error": str(e)}


class BrowserSearchTool(BaseTool):
    """Поиск в Google"""

    name = "browser_search"
    description = "Найти информацию в Google"
    category = "web"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["поиск в интернете", "browser search", "найди в google", "поиск", "гугл поиск", "google search"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "найди в google", "plan": {"tool": "browser_search", "params": {"query": ""}}},
        {"request": "поиск в интернете", "plan": {"tool": "browser_search", "params": {"query": ""}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Поисковый запрос"
            },
            "results": {
                "type": "integer",
                "description": "Количество результатов (по умолчанию 5)"
            }
        },
        "required": ["query"]
    }
    
    async def execute(self, query: str, results: int = 5) -> Dict:
        """Поиск в Google"""
        try:
            browser, context = await get_browser(self.config)
            
            if not browser:
                return {"error": "Браузер не доступен"}
            
            page = await context.new_page()
            
            # Поиск
            search_url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
            await page.goto(search_url, wait_until='networkidle', timeout=30000)
            
            # Извлечение результатов
            search_results = await page.evaluate("""(limit) => {
                return Array.from(document.querySelectorAll('div.g')).slice(0, limit).map(div => ({
                    title: div.querySelector('h3')?.innerText || '',
                    url: div.querySelector('a')?.href || '',
                    snippet: div.querySelector('.VwiC3b')?.innerText || ''
                }))
            }""", results)
            
            await self._log(f"Найдено результатов: {len(search_results)}")
            
            return {
                "success": True,
                "query": query,
                "count": len(search_results),
                "results": search_results
            }
            
        except Exception as e:
            await self._log(f"Ошибка поиска: {e}", "error")
            return {"error": str(e)}


# Экспорт всех tools
WEB_TOOLS = [
    BrowserNavigateTool,
    BrowserScrapeTool,
    BrowserDownloadTool,
    BrowserSearchTool,
]
