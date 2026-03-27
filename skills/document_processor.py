"""
MONO Jarvis v3.0 - Document Processing Skill
Обработка документов: чтение, анализ, извлечение информации
"""
import asyncio
import os
from typing import Dict, Optional, List
from tools.base import BaseTool


class DocumentProcessorSkill(BaseTool):
    """Обработка документов: чтение PDF, TXT, анализ содержимого"""

    name = "process_document"
    description = "Обработать документ: прочитать, проанализировать, извлечь информацию (поддерживает TXT, PY, JS, MD, etc.)"
    category = "skill"

    parameters = {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "Путь к файлу или 'последний' для последнего открытого"
            },
            "action": {
                "type": "string",
                "description": "Действие: 'summarize' (кратко), 'extract_key_points' (главное), 'find_in_file' (найти в файле)",
                "enum": ["summarize", "extract_key_points", "find_in_file"]
            },
            "query": {
                "type": "string",
                "description": "Запрос для поиска (для action='find_in_file')"
            }
        },
        "required": ["file_path", "action"]
    }

    async def execute(
        self,
        file_path: str,
        action: str = "summarize",
        query: Optional[str] = None
    ) -> Dict:
        """Обработка документа"""
        try:
            await self._log(f"📄 Обработка документа: {file_path}")
            await self._log(f"   Действие: {action}")

            # 1. Чтение файла
            if file_path.lower() in ["последний", "last", "recent"]:
                # Поиск последнего открытого файла
                await self._log("🔍 Поиск последнего открытого файла...")
                
                from indexer.service import IndexerDatabase
                db = IndexerDatabase()
                
                # Получаем последние файлы
                files = db.search_files("", limit=10)
                
                if not files:
                    return {"error": "Не найдено последних файлов"}
                
                # Ищем текстовый файл
                text_extensions = ['.txt', '.py', '.js', '.md', '.json', '.yaml', '.yml']
                for f in files:
                    ext = os.path.splitext(f['path'])[1].lower()
                    if ext in text_extensions:
                        file_path = f['path']
                        await self._log(f"✅ Найден: {file_path}")
                        break
                else:
                    return {"error": "Не найдено текстовых файлов"}

            # Проверка существования
            if not os.path.exists(file_path):
                return {"error": f"Файл не найден: {file_path}"}

            # Чтение содержимого
            await self._log("📖 Чтение файла...")
            
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except UnicodeDecodeError:
                with open(file_path, 'r', encoding='cp1251') as f:
                    content = f.read()

            if not content:
                return {"error": "Файл пуст"}

            await self._log(f"✅ Прочитано {len(content)} символов")

            # 2. Обработка в зависимости от действия
            if action == "find_in_file" and query:
                # Поиск в файле
                await self._log(f"🔍 Поиск: {query}")
                
                lines = content.split('\n')
                matches = []
                
                for i, line in enumerate(lines, 1):
                    if query.lower() in line.lower():
                        matches.append(f"Строка {i}: {line.strip()}")
                        if len(matches) >= 10:  # Максимум 10 совпадений
                            break
                
                if not matches:
                    return {"success": True, "found": False, "message": "Ничего не найдено"}
                
                return {
                    "success": True,
                    "found": True,
                    "query": query,
                    "matches": matches,
                    "total_matches": len(matches)
                }

            # Анализ через LLM
            await self._log("🧠 Анализ через LLM...")

            prompts = {
                "summarize": f"Сделай краткую выжимку этого документа (основные идеи, 3-5 пунктов):\n\n```{content[:4000]}```",
                "extract_key_points": f"Извлеки ключевые моменты из этого документа (факты, идеи, выводы):\n\n```{content[:4000]}```"
            }

            prompt = prompts.get(action, prompts["summarize"])
            
            from agent.planner import get_agent
            agent = get_agent()
            
            llm_result = await agent.plan(prompt, use_tools=False)
            
            analysis = llm_result.get("response", llm_result.get("text", str(llm_result)))

            return {
                "success": True,
                "file": file_path,
                "action": action,
                "content_preview": content[:200] + "..." if len(content) > 200 else content,
                "analysis": analysis
            }

        except Exception as e:
            await self._log(f"❌ Ошибка обработки: {e}", "error")
            return {"error": str(e)}
