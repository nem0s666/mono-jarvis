"""
MONO Jarvis v3.0 - Code Analysis Skill
Анализ кода на экране (ошибки, объяснение, оптимизация)
"""
import asyncio
from typing import Dict, Any, Optional
from tools.base import BaseTool


class CodeAnalysisSkill(BaseTool):
    """Анализ кода на экране"""

    name = "analyze_code_on_screen"
    description = "Анализировать код на экране: найти ошибки, объяснить что делает код, предложить оптимизацию"
    category = "skill"

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Действие: 'find_error' (найти ошибку), 'explain' (объяснить), 'optimize' (оптимизировать)",
                "enum": ["find_error", "explain", "optimize"]
            },
            "language": {
                "type": "string",
                "description": "Язык программирования (опционально): python, javascript, cpp, java, etc."
            }
        },
        "required": ["action"]
    }

    async def execute(self, action: str = "find_error", language: Optional[str] = None) -> Dict:
        """Анализ кода"""
        try:
            await self._log(f"🔍 Анализ кода: {action}")

            # 1. Скриншот активного окна
            await self._log("📸 Делаю скриншот...")
            screenshot_result = await self._call_tool("take_screenshot", region="active")

            if screenshot_result.get("error"):
                return {"error": f"Не удалось сделать скриншот: {screenshot_result.get('error')}"}

            screenshot_path = screenshot_result.get("path")
            await self._log(f"✅ Скриншот: {screenshot_path}")

            # 2. OCR (распознавание текста)
            await self._log("📝 Распознаю текст...")
            ocr_result = await self._call_tool("ocr_screen", source="file", file_path=screenshot_path)

            if ocr_result.get("error"):
                return {"error": f"OCR не распознал текст: {ocr_result.get('error')}"}

            code_text = ocr_result.get("text", "")
            await self._log(f"✅ Распознано {len(code_text)} символов")

            if not code_text or len(code_text) < 10:
                return {"error": "Не удалось распознать код на экране"}

            # 3. Анализ через LLM
            await self._log("🧠 Анализирую код через LLM...")
            
            prompts = {
                "find_error": f"Найди ошибки в этом коде. Если ошибок нет, скажи об этом.\n\nКод:\n```{language or ''}\n{code_text}\n```",
                "explain": f"Объясни простыми словами, что делает этот код:\n\nКод:\n```{language or ''}\n{code_text}\n```",
                "optimize": f"Предложи оптимизацию этого кода (производительность, читаемость, best practices):\n\nКод:\n```{language or ''}\n{code_text}\n```"
            }

            prompt = prompts.get(action, prompts["explain"])
            
            from agent.planner import get_agent
            agent = get_agent()
            
            llm_result = await agent.plan(prompt, use_tools=False)
            
            analysis = llm_result.get("response", llm_result.get("text", str(llm_result)))

            return {
                "success": True,
                "action": action,
                "code": code_text[:500] + "..." if len(code_text) > 500 else code_text,
                "analysis": analysis,
                "screenshot_path": screenshot_path
            }

        except Exception as e:
            await self._log(f"❌ Ошибка анализа: {e}", "error")
            return {"error": str(e)}
