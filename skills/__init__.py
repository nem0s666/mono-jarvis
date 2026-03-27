"""
MONO Jarvis v3.0 - Skills
Высокоуровневые навыки (комбинации tools)

Skills — это сложные действия, которые комбинируют несколько tools:
- CodeAnalyzer → анализ кода на экране
- WebResearch → поиск и анализ информации
- DocumentProcessor → обработка документов
"""

from skills.code_analyzer import CodeAnalysisSkill
from skills.web_research import WebResearchSkill
from skills.document_processor import DocumentProcessorSkill

# Экспорт всех скиллов
SKILLS = [
    CodeAnalysisSkill,
    WebResearchSkill,
    DocumentProcessorSkill,
]

# Быстрый доступ
CODE_ANALYZER = CodeAnalysisSkill()
WEB_RESEARCH = WebResearchSkill()
DOCUMENT_PROCESSOR = DocumentProcessorSkill()

__all__ = [
    'SKILLS',
    'CODE_ANALYZER',
    'WEB_RESEARCH',
    'DOCUMENT_PROCESSOR',
    'CodeAnalysisSkill',
    'WebResearchSkill',
    'DocumentProcessorSkill',
]
