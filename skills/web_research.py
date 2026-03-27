"""
MONO Jarvis v3.0 - Web Research Skill
Поиск и анализ информации в интернете
"""
import asyncio
from typing import Dict, Optional, List
from tools.base import BaseTool


class WebResearchSkill(BaseTool):
    """Поиск и краткий пересказ информации из интернета"""

    name = "web_research"
    description = "Найти информацию в интернете и сделать краткую выжимку (анализ нескольких источников)"
    category = "skill"

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Поисковый запрос или тема для исследования"
            },
            "sources": {
                "type": "integer",
                "description": "Количество источников для анализа (1-5, по умолчанию 3)",
                "default": 3
            },
            "language": {
                "type": "string",
                "description": "Язык результатов: 'ru' или 'en'",
                "default": "ru"
            }
        },
        "required": ["query"]
    }

    async def execute(
        self,
        query: str,
        sources: int = 3,
        language: str = "ru"
    ) -> Dict:
        """Исследование темы в интернете"""
        try:
            await self._log(f"🔍 Исследование: {query}")
            await self._log(f"📊 Источников: {sources}, Язык: {language}")

            # 1. Поиск в Google
            await self._log("🔎 Поиск в Google...")
            search_result = await self._call_tool(
                "browser_search",
                query=query,
                num_results=sources,
                lang=language
            )

            if search_result.get("error"):
                return {"error": f"Поиск не удался: {search_result.get('error')}"}

            results = search_result.get("results", [])
            if not results:
                return {"error": "Ничего не найдено"}

            await self._log(f"✅ Найдено {len(results)} результатов")

            # 2. Посещение каждого источника и сбор информации
            collected_content = []
            
            for i, result in enumerate(results[:sources], 1):
                url = result.get("url")
                title = result.get("title", "Без названия")
                
                await self._log(f"📄 Источник {i}/{sources}: {title}")
                await self._log(f"   URL: {url}")

                try:
                    # Посещение страницы
                    scrape_result = await self._call_tool(
                        "browser_scrape",
                        url=url,
                        extract="main_content"
                    )

                    if scrape_result.get("success"):
                        content = scrape_result.get("content", "")
                        if content and len(content) > 100:
                            collected_content.append({
                                "title": title,
                                "url": url,
                                "content": content[:1000]  # Первые 1000 символов
                            })
                            await self._log(f"   ✅ Контент получен ({len(content)} символов)")
                        else:
                            await self._log(f"   ⚠️ Мало контента")
                    else:
                        await self._log(f"   ⚠️ Ошибка: {scrape_result.get('error')}")
                
                except Exception as e:
                    await self._log(f"   ❌ Ошибка источника: {e}")
                    continue

            if not collected_content:
                return {"error": "Не удалось получить контент из источников"}

            # 3. Анализ и выжимка через LLM
            await self._log("🧠 Анализ информации через LLM...")

            sources_text = "\n\n".join([
                f"Источник: {s['title']}\nURL: {s['url']}\n\n{s['content']}"
                for s in collected_content
            ])

            analysis_prompt = f"""Ты — исследовательский ассистент. Проанализируй информацию и сделай краткую выжимку.

Запрос пользователя: {query}

ИСТОЧНИКИ:
{sources_text}

ЗАДАНИЕ:
1. Краткий ответ на запрос (2-3 предложения)
2. Основные факты (маркированный список)
3. Источники (ссылки)

Язык ответа: {"русский" if language == "ru" else "English"}
"""

            from agent.planner import get_agent
            agent = get_agent()
            
            llm_result = await agent.plan(analysis_prompt, use_tools=False)
            
            summary = llm_result.get("response", llm_result.get("text", str(llm_result)))

            return {
                "success": True,
                "query": query,
                "sources_analyzed": len(collected_content),
                "summary": summary,
                "sources": collected_content
            }

        except Exception as e:
            await self._log(f"❌ Ошибка исследования: {e}", "error")
            return {"error": str(e)}
