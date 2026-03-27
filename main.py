"""
MONO Jarvis v3.0 - Autonomous AI Agent
Единый режим: Голос + Текст
"""
import asyncio
import sys
import yaml
from pathlib import Path
from loguru import logger

# Настройка кодировки UTF-8 для Windows console
if sys.platform == 'win32':
    import os
    os.system('chcp 65001 > nul')
    sys.stdout.reconfigure(encoding='utf-8')

# 🔥 НАСТРОЙКА ЛОГГЕРА — каждый запуск = новый файл
logger.remove()

# Лог в консоль
logger.add(
    sys.stderr,
    format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level="INFO",
    colorize=True
)

# 🔥 Лог в файл с датой и временем запуска
from datetime import datetime
run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
log_filename = f"data/logs/jarvis_{run_timestamp}.log"

# Создаём директорию для логов
Path("data/logs").mkdir(parents=True, exist_ok=True)

logger.add(
    log_filename,
    rotation="10 MB",      # Новый файл если размер > 10MB
    retention="30 days",   # Хранить 30 дней
    compression="zip",     # Сжимать старые логи в zip
    level="DEBUG",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}"
)

logger.info(f"📝 Логирование в файл: {log_filename}")


async def main():
    """Основная функция — ЕДИНЫЙ РЕЖИМ: Голос + Текст"""
    logger.info("🚀 MONO Jarvis v3.0 - Autonomous AI Agent")
    logger.info("=" * 60)

    # 🔥 ЕДИНЫЙ РЕЖИМ: Голос + Текст (всегда включен)
    voice_mode = True

    # Загрузка конфигурации
    config_path = Path("config/config.yaml")
    if not config_path.exists():
        logger.error(f"❌ Конфигурация не найдена: {config_path}")
        return

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    logger.info("✅ Конфигурация загружена")

    # Создание директорий
    Path("data/logs").mkdir(parents=True, exist_ok=True)
    Path("data/memory").mkdir(parents=True, exist_ok=True)
    Path("data/downloads").mkdir(parents=True, exist_ok=True)

    # Инициализация МОНИТОРА ПРОИЗВОДИТЕЛЬНОСТИ
    from core.performance import init_performance_monitor
    perf_monitor = init_performance_monitor(config)
    logger.info("⚡ PerformanceMonitor инициализирован")
    logger.info(f"   Лимиты: CPU {perf_monitor.max_cpu_percent}%, RAM {perf_monitor.max_ram_mb}MB, GPU {perf_monitor.max_gpu_percent}%")
    logger.info(f"   Гистерезис: {perf_monitor.hysteresis_seconds} сек")
    logger.info(f"   Усреднение: {perf_monitor.average_window} замеров")

    # Инициализация МЕНЕДЖЕРА БЕЗОПАСНОСТИ
    from core.safety import init_safety_manager
    safety_manager = init_safety_manager(config)
    logger.info("🔒 SafetyManager инициализирован")
    logger.info(f"   Подтверждение: {'требуется' if safety_manager.require_confirmation else 'не требуется'}")

    # Инициализация ПАМЯТИ И RAG
    from brain.memory_db import init_memory_db
    from brain.rag_context import init_rag_context
    from brain.auto_learning import init_auto_learner

    memory = init_memory_db()
    rag = init_rag_context(memory)
    auto = init_auto_learner(memory, rag)

    memory_summary = memory.get_memory_summary()
    logger.info("💾 MemoryDatabase инициализирована")
    logger.info(f"   Разговоров: {memory_summary['conversations']}")
    logger.info(f"   Предпочтений: {memory_summary['preferences']}")
    logger.info(f"   Контактов: {memory_summary['contacts']}")
    logger.info(f"   Проектов: {memory_summary['projects']}")

    logger.info("🧠 RAGContextManager инициализирован")
    logger.info("🧠 AutoMemoryLearner инициализирован")

    # Запуск фонового авто-забывания (раз в 24 часа) — в ОТДЕЛЬНОМ потоке
    decay_task = None
    if auto:
        async def auto_decay_loop():
            while True:
                await asyncio.sleep(86400)  # 24 часа
                await auto.run_decay()
        
        # Запускаем в отдельном event loop через ThreadPoolExecutor
        import concurrent.futures
        def run_decay_loop():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(auto_decay_loop())
        
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        decay_task = asyncio.get_event_loop().run_in_executor(executor, run_decay_loop)
        logger.info("🕰️ Авто-забывание запущено (в отдельном потоке)")
    else:
        logger.info("🕰️ Авто-забывание отключено")

    # Инициализация МУЛЬТИМОДАЛЬНОГО ЗРЕНИЯ
    from vision.multimodal import init_multimodal_vision

    vision = init_multimodal_vision(config)
    logger.info("👁️ MultimodalVision инициализирован")
    logger.info(f"   Moondream: ✅ (через Ollama: {vision.moondream_model_name})")
    logger.info(f"   LLaVA: {'✅' if vision.llava_available else '⚠️ Требуется настройка'}")
    logger.info(f"   OCR: ✅ Tesseract")

    # Инициализация агента
    from agent.planner import AgentPlanner
    from tools.base import ToolManager

    agent = AgentPlanner(config)

    # Контекст агента
    agent_context = {
        "config": config,
        "memory": memory,
        "tools": {},
        "perf_monitor": perf_monitor,
        "safety_manager": safety_manager
    }

    # Автоматическое обнаружение tools
    tool_manager = ToolManager(agent_context)
    tool_manager.discover_tools("tools")

    # Регистрация всех tools в агенте
    from agent.planner import Tool as AgentTool

    for tool_name, tool in tool_manager.tools.items():
        agent_tool = AgentTool(
            name=tool.name,
            description=tool.description,
            parameters=tool.parameters,
            function=tool.execute,
            keywords=getattr(tool, 'keywords', []),  # 🔥 Передаём keywords
            examples=getattr(tool, 'examples', [])   # 🔥 Передаём examples
        )
        agent.register_tool(agent_tool)

    # Подключение RAG к агенту
    agent.set_rag_context(rag)

    logger.info(f"✅ Зарегистрировано {len(agent.tools)} tools")

    # Список доступных tools
    logger.info("📦 Доступные tools:")
    categories = {}
    for tool_info in tool_manager.list_tools():
        cat = tool_info['category']
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(tool_info['name'])

    for cat, tools in sorted(categories.items()):
        logger.info(f"  • {cat}: {', '.join(tools)}")

    # Запуск индексатора (фон) — в ОТДЕЛЬНОМ потоке
    indexer_task = None
    if config.get('indexer', {}).get('enabled', True):
        from indexer.service import start_indexer
        
        # Запускаем в отдельном event loop через ThreadPoolExecutor
        import concurrent.futures
        def run_indexer():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            indexer = start_indexer(config)
            loop.run_until_complete(indexer.start())
        
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        indexer_task = asyncio.get_event_loop().run_in_executor(executor, run_indexer)
        logger.info("🔄 Indexer запущен (в отдельном потоке)")
    else:
        logger.info("⚠️ Indexer отключен")

    # ============================================
    # 🔥 ПЕРЕМЕННЫЕ КОНТЕКСТА (должны быть объявлены ДО handle_command)
    # ============================================
    conversation_history = []
    MAX_HISTORY = 10  # Храним последние 10 сообщений
    save_dialog_context = None  # {'hwnd': int, 'dialog_title': str, 'dialog_type': str}
    confirm_dialog_context = None  # {'hwnd': int, 'dialog_title': str} для подтверждения замены
    waiting_for_filename = False  # Флаг: ждём имя файла от пользователя

    # ============================================
    # 🔥 ЕДИНАЯ ФУНКЦИЯ ОБРАБОТКИ КОМАНД (для обоих режимов)
    # ============================================
    async def handle_command(user_input: str, voice_manager=None, is_voice: bool = False):
        """
        Полная обработка команды — ИДЕНТИЧНО для текстового и голосового режимов.
        Включает: диалоги сохранения, подтверждения, ввод имени файла, и т.д.

        Args:
            user_input: Текст команды (уже без wake word для голосового режима)
            voice_manager: VoiceManager для голосового режима
            is_voice: True для голосового, False для текстового
        """
        nonlocal conversation_history, save_dialog_context, confirm_dialog_context, waiting_for_filename

        result = None
        
        # 🔥 ПРОВЕРКА: ждём ли имя файла?
        if waiting_for_filename:
            filename = user_input.strip()
            logger.info(f"📝 Получено имя файла: {filename}")

            save_tool = agent.get_tool('save_dialog')
            if save_tool and save_dialog_context:
                result = await save_tool.execute(
                    action='type_filename',
                    filename=filename,
                    hwnd=save_dialog_context['hwnd']
                )
                logger.info(f"📋 Результат ввода имени: {result}")
                logger.info(f"✅ Имя файла введено: {filename}")

                waiting_for_filename = False

                if voice_manager and is_voice:
                    await voice_manager.speak(f"Имя файла введено. Теперь скажите: сохранить")

                save_dialog_context = {
                    'hwnd': save_dialog_context['hwnd'],
                    'dialog_title': save_dialog_context.get('dialog_title', 'Сохранение'),
                    'dialog_type': 'common'
                }
                return result
            else:
                logger.error("❌ save_dialog не найден или нет контекста")
                waiting_for_filename = False

        # 🔥 ПРОВЕРКА: активен ли диалог подтверждения замены?
        if confirm_dialog_context:
            input_lower = user_input.lower()
            confirm_action = None

            if input_lower in ['да', 'yes', 'y', 'замени', 'заменить']:
                confirm_action = 'yes'
            elif input_lower in ['нет', 'no', 'n', 'не сохранять', 'отмена']:
                confirm_action = 'no'

            if confirm_action:
                logger.info(f"⚠️ Активно подтверждение замены, выполняю: action={confirm_action}")
                save_tool = agent.get_tool('save_dialog')
                if save_tool:
                    save_params = {'hwnd': confirm_dialog_context['hwnd'], 'action': confirm_action}
                    logger.info(f"🔧 Выполняю save_dialog (подтверждение): {save_params}")
                    result = await save_tool.execute(**save_params)
                    logger.info(f"📋 Результат save_dialog: {result}")
                    confirm_dialog_context = None
                    logger.info("⚠️ Контекст подтверждения сброшен")
                    
                    if voice_manager and is_voice:
                        await voice_manager.speak("✅ Выполнено")
                    
                    return result
                else:
                    logger.error("❌ Инструмент save_dialog не найден")
                    return {'error': 'Инструмент save_dialog не найден'}
            else:
                logger.info(f"ℹ️ Команда не для подтверждения, передаю агенту")

        # 🔥 ПРОВЕРКА: активен ли диалог сохранения?
        if result is None and save_dialog_context:
            input_lower = user_input.lower()

            # Команды для ввода имени файла
            filename_match = None
            if 'в поле' in input_lower and ('имя файла' in input_lower or 'имени файла' in input_lower):
                import re
                match = re.search(r'(напиши|введи|введи\s+текст)\s+(.+?)(\s*$)', input_lower)
                if match:
                    filename_match = match.group(2).strip()
                else:
                    match = re.search(r'напиши\s+(.+?)(\s*$)', input_lower)
                    if match:
                        filename_match = match.group(1).strip()

            # Команды "сохранить", "не сохранять", "отмена"
            save_action = None
            if input_lower in ['сохранить', 'сохрани', 'сохраняй']:
                save_action = 'save'
            elif input_lower in ['не сохранять', 'не сохраняй', 'не сохранять файл']:
                save_action = 'dont_save'
            elif input_lower in ['отмена', 'отмени', 'cancel']:
                save_action = 'cancel'

            if filename_match or save_action:
                logger.info(f"💾 Активен диалог сохранения, выполняю команду: filename={filename_match}, action={save_action}")
                save_tool = agent.get_tool('save_dialog')
                if save_tool:
                    save_params = {'hwnd': save_dialog_context['hwnd']}
                    if filename_match:
                        save_params['action'] = 'type_filename'
                        save_params['filename'] = filename_match
                    elif save_action:
                        save_params['action'] = save_action

                    logger.info(f"🔧 Выполняю save_dialog: {save_params}")
                    result = await save_tool.execute(**save_params)
                    logger.info(f"📋 Результат save_dialog: {result}")

                    if isinstance(result, dict):
                        # 🔥 Если был простой диалог и нажали "Сохранить" — проверяем, открылся ли "Сохранение как"
                        if save_action == 'save' and save_dialog_context.get('dialog_type') == 'simple':
                            await asyncio.sleep(1)
                            import pygetwindow as gw
                            all_windows = gw.getAllTitles()
                            dialog_opened = False

                            for win_title in all_windows:
                                if 'Сохранение' in win_title or 'Save As' in win_title:
                                    save_dialogs = gw.getWindowsWithTitle(win_title)
                                    if save_dialogs:
                                        save_dlg = save_dialogs[0]
                                        save_hwnd = save_dlg._hWnd
                                        from tools.system import get_child_windows, get_window_class
                                        child_wins = get_child_windows(save_hwnd)
                                        has_edit = any(get_window_class(ch) == 'Edit' for ch in child_wins)

                                        if has_edit and save_hwnd != save_dialog_context['hwnd']:
                                            logger.info(f"📝 Открылся диалог 'Сохранение как': {win_title}")
                                            save_dialog_context = {
                                                'hwnd': save_hwnd,
                                                'dialog_title': win_title,
                                                'dialog_type': 'common'
                                            }
                                            waiting_for_filename = True
                                            logger.info(f"📝 {win_title}: Какое имя файла хотите?")
                                            if voice_manager and is_voice:
                                                await voice_manager.speak(f"Введите имя файла")
                                            dialog_opened = True
                                            break

                            if dialog_opened:
                                return result

                        # Проверяем другие сценарии
                        if result.get('action') == 'dialog_pending':
                            logger.info("⚠️ Диалог не закрылся — проверяю окно подтверждения...")
                            import pygetwindow as gw
                            all_windows = gw.getAllTitles()
                            confirm_found = False
                            for win_title in all_windows:
                                if any(kw in win_title for kw in ['Подтверждение', 'Confirm', 'Заменить файл', 'Replace']):
                                    confirm_dialog = gw.getWindowsWithTitle(win_title)[0]
                                    logger.info(f"✅ Найдено окно подтверждения: {win_title}")
                                    confirm_dialog_context = {
                                        'hwnd': confirm_dialog._hWnd,
                                        'dialog_title': win_title
                                    }
                                    logger.info(f"⚠️ {win_title}: Файл уже существует!")
                                    if voice_manager and is_voice:
                                        await voice_manager.speak("Файл уже существует. Заменить?")
                                    save_dialog_context = None
                                    confirm_found = True
                                    break

                            if not confirm_found:
                                logger.info("⚠️ Диалог не закрылся, ожидаю действия...")
                                if voice_manager and is_voice:
                                    await voice_manager.speak("Диалог не закрылся")
                                return result

                        elif result.get('action') == 'confirm_replace_detected':
                            confirm_dialog_context = {
                                'hwnd': result.get('hwnd'),
                                'dialog_title': result.get('dialog_title')
                            }
                            logger.info(f"⚠️ {result.get('dialog_title')}: Файл уже существует!")
                            if voice_manager and is_voice:
                                await voice_manager.speak("Файл уже существует. Заменить?")
                            save_dialog_context = None
                            return result

                        elif result.get('success'):
                            pass

                    if save_action and not filename_match and not waiting_for_filename:
                        save_dialog_context = None
                        logger.info("💾 Контекст диалога сброшен")

                    if filename_match:
                        logger.info(f"✅ Имя файла введено: {filename_match}")
                        if voice_manager and is_voice:
                            await voice_manager.speak(f"Имя файла введено. Теперь скажите: сохранить")
                        return result
                else:
                    logger.error("❌ Инструмент save_dialog не найден")
                    result = {'error': 'Инструмент save_dialog не найден'}
            else:
                # 🔥 ЛЮБОЙ текст (кроме команд) → имя файла
                if input_lower not in ['сохранить', 'сохрани', 'save', 'отмена', 'cancel', 'esc', 'не сохранять', 'не сохраняй', 'да', 'нет']:
                    filename = user_input.strip()
                    logger.info(f"📝 Ввод имени файла: {filename}")
                    save_tool = agent.get_tool('save_dialog')
                    if save_tool:
                        result = await save_tool.execute(
                            action='type_filename',
                            filename=filename,
                            hwnd=save_dialog_context['hwnd']
                        )
                        logger.info(f"📋 Результат save_dialog: {result}")
                        logger.info(f"✅ Имя файла введено: {filename}")
                        if voice_manager and is_voice:
                            await voice_manager.speak(f"Имя файла введено. Теперь скажите: сохранить")
                        return result

                elif input_lower in ['сохранить', 'сохрани', 'save']:
                    logger.info(f"💾 Нажатие кнопки 'Сохранить'")
                    save_tool = agent.get_tool('save_dialog')
                    if save_tool:
                        result = await save_tool.execute(
                            action='save',
                            hwnd=save_dialog_context['hwnd']
                        )
                        logger.info(f"📋 Результат save_dialog: {result}")

                        if isinstance(result, dict) and result.get('action') == 'confirm_dialog_detected':
                            confirm_dialog_context = {
                                'hwnd': result.get('hwnd'),
                                'dialog_title': result.get('dialog_title'),
                            }
                            logger.info(f"💾 Сохранён контекст подтверждения: {confirm_dialog_context}")
                            logger.info(f"⚠️ {result.get('dialog_title')}: Файл уже существует.")
                            if voice_manager and is_voice:
                                await voice_manager.speak("Файл уже существует. Заменить?")
                            save_dialog_context = None
                            save_dialog_context = confirm_dialog_context
                            return result
                        elif isinstance(result, dict) and result.get('success'):
                            logger.info("✅ Файл сохранён!")
                            if voice_manager and is_voice:
                                await voice_manager.speak("Файл сохранён")
                            save_dialog_context = None
                            return result

                elif input_lower in ['отмена', 'cancel', 'esc', 'не сохранять', 'не сохраняй']:
                    logger.info(f"💾 Отмена сохранения")
                    save_tool = agent.get_tool('save_dialog')
                    if save_tool:
                        result = await save_tool.execute(
                            action='cancel' if 'отмена' in input_lower or 'cancel' in input_lower or 'esc' in input_lower else 'dont_save',
                            hwnd=save_dialog_context['hwnd']
                        )
                        logger.info(f"📋 Результат save_dialog: {result}")
                        logger.info(f"✅ Сохранение отменено!")
                        if voice_manager and is_voice:
                            await voice_manager.speak("Сохранение отменено")
                        save_dialog_context = None
                        return result

        # 🔥 ПРОВЕРКА: команда "сохрани" без активного диалога → используем save_file
        if result is None and not save_dialog_context:
            input_lower = user_input.lower()
            if input_lower in ['сохрани', 'сохранить', 'сохрани изменения', 'сохрани файл', 'сохранить файл']:
                logger.info(f"💾 Команда сохранения, использую save_file...")
                save_file_tool = agent.get_tool('save_file')
                if save_file_tool:
                    result = await save_file_tool.execute()
                    logger.info(f"📋 Результат save_file: {result}")

                    if isinstance(result, dict) and result.get('action') == 'save_dialog_detected':
                        save_dialog_context = {
                            'hwnd': result.get('hwnd'),
                            'dialog_title': result.get('dialog_title'),
                            'dialog_type': result.get('dialog_type', 'simple')
                        }
                        logger.info(f"💾 Сохранён контекст диалога: {save_dialog_context}")

                        dialog_type = result.get('dialog_type', 'simple')
                        logger.info(f"💾 {result.get('dialog_title')}: Обнаружен диалог сохранения.")

                        if dialog_type == 'common' or dialog_type == 'explorer':
                            logger.info(f"   📝 Это диалог 'Сохранение как' (с полем имени файла).")
                            logger.info(f"   💬 Как назвать файл? (например: тест, readme, script.py)")
                            if voice_manager and is_voice:
                                await voice_manager.speak("Как назвать файл?")
                        else:
                            logger.info(f"   Скажите: 'сохранить', 'не сохранять' или 'отмена'")
                            if voice_manager and is_voice:
                                await voice_manager.speak("Сохранить файл?")
                        return result
                    elif isinstance(result, dict) and result.get('success'):
                        logger.info("✅ Файл сохранён через Ctrl+S")
                        if voice_manager and is_voice:
                            await voice_manager.speak("Файл сохранён")
                        result = {'success': True, 'comment': 'Файл сохранён'}
                        return result
                else:
                    logger.error("❌ Инструмент save_file не найден")

        # 🔥 Если нет активного диалога или команда не для него — используем process_user_command
        if result is None:
            result = await process_user_command(user_input, voice_manager=voice_manager, is_voice=is_voice)
            logger.info(f"📋 Результат агента: {result}")

        # 🔥 Добавляем в историю диалога
        conversation_history.append({"role": "user", "content": user_input})
        if isinstance(result, dict) and result.get('comment'):
            conversation_history.append({"role": "assistant", "content": result['comment']})
        elif isinstance(result, dict) and result.get('success'):
            conversation_history.append({"role": "assistant", "content": "Выполнено"})
        else:
            conversation_history.append({"role": "assistant", "content": str(result)})

        # Ограничиваем историю
        if len(conversation_history) > MAX_HISTORY:
            conversation_history = conversation_history[-MAX_HISTORY:]

        # ========================================
        # ПРОВЕРКА: требуется ли действие с диалогом сохранения?
        # ========================================
        if isinstance(result, dict) and result.get('success') and 'results' in result:
            logger.info(f"🔍 Проверяю результаты на наличие диалога сохранения...")
            for step_res in result['results']:
                if isinstance(step_res, dict) and step_res.get('action') == 'save_dialog_detected':
                    dialog_detected = True
                    dialog_info = step_res
                    logger.info(f"💾 ОБНАРУЖЕН ДИАЛОГ СОХРАНЕНИЯ: {step_res}")
                    
                    save_dialog_context = {
                        'hwnd': step_res.get('hwnd'),
                        'dialog_title': step_res.get('dialog_title'),
                        'dialog_type': step_res.get('dialog_type', 'simple')
                    }

                    dialog_type = step_res.get('dialog_type', 'simple')
                    logger.info(f"💾 {step_res.get('dialog_title')}: Обнаружен диалог сохранения.")

                    if dialog_type == 'common' or dialog_type == 'explorer':
                        logger.info(f"   📝 Это диалог 'Сохранение как' (с полем имени файла).")
                        logger.info(f"   💬 Как назвать файл?")
                        if voice_manager and is_voice:
                            await voice_manager.speak("Как назвать файл?")
                    else:
                        logger.info(f"   Скажите: 'сохранить', 'не сохранять' или 'отмена'")
                        if voice_manager and is_voice:
                            await voice_manager.speak("Сохранить?")
                    break

                # 🔥 ПРОВЕРКА: второе окно (подтверждение замены)
                if isinstance(step_res, dict) and step_res.get('action') == 'confirm_replace_detected':
                    confirm_dialog_context = {
                        'hwnd': step_res.get('hwnd'),
                        'dialog_title': step_res.get('dialog_title')
                    }
                    logger.info(f"⚠️ ОБНАРУЖЕНО ПОДТВЕРЖДЕНИЕ ЗАМЕНЫ: {step_res}")
                    logger.info(f"⚠️ {step_res.get('dialog_title')}: Файл уже существует!")
                    if voice_manager and is_voice:
                        await voice_manager.speak("Файл уже существует. Заменить?")
                    break

                # 🔥 ПРОВЕРКА: диалог "Сохранение как" (с полем имени файла)
                if isinstance(step_res, dict) and step_res.get('action') == 'save_as_dialog_detected':
                    save_as_info = step_res
                    logger.info(f"📝 ОБНАРУЖЕН ДИАЛОГ 'СОХРАНЕНИЕ КАК': {step_res}")
                    save_dialog_context = {
                        'hwnd': step_res.get('hwnd'),
                        'dialog_title': step_res.get('dialog_title'),
                        'dialog_type': 'common'
                    }
                    waiting_for_filename = True
                    logger.info(f"📝 {step_res.get('dialog_title')}: Какое имя файла хотите?")
                    if voice_manager and is_voice:
                        await voice_manager.speak("Введите имя файла")
                    break

        return result

    # ============================================
    # process_user_command — теперь только для планирования
    # ============================================
    async def process_user_command(text: str, voice_manager=None, is_voice: bool = False):
        """
        Отправка команды агенту для планирования.
        """
        logger.info(f"{'🎤 Голосовая' if is_voice else '⌨️ Текстовая'} команда: {text}")
        
        # 🔥 СПЕЦИАЛЬНЫЕ КОМАНДЫ — обрабатываем напрямую
        text_lower = text.lower().strip()
        
        # Команда: обнови список приложений
        if text_lower in ['обнови список приложений', 'обнови приложения', 'сканируй приложения']:
            logger.info("🔄 Сканирование приложений...")
            if voice_manager and is_voice:
                await voice_manager.speak("Сканирую приложения, это займёт несколько секунд")
            
            from indexer.service import IndexerService
            from indexer.app_scanner import APP_SCANNER
            
            # 🔥 Сканируем напрямую через сканер
            apps = APP_SCANNER.scan_all()
            
            # 🔥 Сохраняем в БД
            from indexer.service import IndexerDatabase
            db = IndexerDatabase()
            db.save_applications(apps)
            
            msg = f"✅ Найдено {len(apps)} приложений"
            logger.info(msg)
            if voice_manager and is_voice:
                await voice_manager.speak(msg)
            
            return {'success': True, 'message': msg}
        
        # Команда: какие приложения есть
        if text_lower in ['какие приложения есть', 'покажи приложения', 'список приложений']:
            logger.info("📋 Показываю приложения...")
            
            from indexer.service import IndexerDatabase
            db = IndexerDatabase()
            apps = db.get_applications()
            
            if apps:
                msg = f"📊 Найдено {len(apps)} приложений:\n"
                # Показываем первые 10
                for i, app in enumerate(apps[:10]):
                    msg += f"  {i+1}. {app['name']} ({app['path']})\n"
                if len(apps) > 10:
                    msg += f"  ... и ещё {len(apps) - 10}"
            else:
                msg = "⚠️ Список приложений пуст. Скажите: 'обнови список приложений'"
            
            logger.info(msg)
            if voice_manager and is_voice:
                await voice_manager.speak(msg[:100])  # Ограничиваем длину
            
            return {'success': True, 'apps': apps}

        # Команда: очисти список приложений
        if text_lower in ['очисти список приложений', 'очисти приложения', 'сбрось приложения']:
            logger.info("🗑️ Очистка базы приложений...")
            
            from indexer.service import IndexerDatabase
            import sqlite3
            
            db = IndexerDatabase()
            conn = sqlite3.connect(db.db_path)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM applications")
            conn.commit()
            count = cursor.rowcount
            conn.close()
            
            msg = f"✅ Удалено {count} приложений из базы"
            logger.info(msg)
            if voice_manager and is_voice:
                await voice_manager.speak(msg)
            
            return {'success': True, 'message': msg}

        # Команда: найди приложение
        if text_lower.startswith('найди приложение ') or text_lower.startswith('покажи приложение '):
            # Извлекаем название
            parts = text_lower.split()
            query = ' '.join(parts[2:])  # Всё после "найди приложение"
            
            # 🔥 Применяем русские алиасы
            from indexer.app_scanner import ApplicationScanner
            scanner = ApplicationScanner()
            if query in scanner.RU_ALIASES:
                query = scanner.RU_ALIASES[query]
            
            logger.info(f"🔍 Поиск приложения: {query}")
            
            from indexer.service import IndexerDatabase
            db = IndexerDatabase()
            apps = db.find_application(query, limit=5)
            
            if apps:
                msg = f"✅ Найдено {len(apps)} приложений:\n"
                for i, app in enumerate(apps):
                    msg += f"  {i+1}. {app['name']}\n     {app['path']}\n"
            else:
                msg = f"⚠️ Приложение '{query}' не найдено"
            
            logger.info(msg)
            if voice_manager and is_voice:
                await voice_manager.speak(msg[:100])
            
            return {'success': True, 'apps': apps}

        # Команда: открой приложение (прямая, без LLM)
        if text_lower.startswith('открой ') and not text_lower.startswith('открой файл'):
            # Извлекаем название
            parts = text_lower.split()
            if len(parts) > 1:
                app_name = ' '.join(parts[1:])  # Всё после "открой"

                # 🔥 Применяем русские алиасы
                from indexer.app_scanner import ApplicationScanner
                scanner = ApplicationScanner()
                if app_name in scanner.RU_ALIASES:
                    app_name = scanner.RU_ALIASES[app_name]

                logger.info(f"🚀 Открытие приложения: {app_name}")

                # 🔥 Ищем в базе данных indexer'а (там теперь все приложения включая системные)
                from indexer.service import IndexerDatabase
                db = IndexerDatabase()
                apps = db.find_application(app_name, limit=1)

                if apps:
                    app_path = apps[0]['path']
                    import subprocess
                    subprocess.Popen(app_path)
                    
                    # 🔥 Сохраняем заголовок окна для последующих действий
                    await asyncio.sleep(1)  # Ждём появления окна
                    import pygetwindow as gw
                    from tools.system import set_last_window
                    
                    # Ищем окно по названию приложения
                    windows = gw.getWindowsWithTitle(apps[0]['name'])
                    if not windows:
                        # Пробуем по названию exe
                        exe_name = os.path.basename(app_path).replace('.exe', '')
                        windows = gw.getWindowsWithTitle(exe_name.title())
                    if not windows:
                        # Пробуем "Блокнот" для notepad
                        if 'notepad' in app_path.lower():
                            windows = gw.getWindowsWithTitle('Блокнот')
                            if not windows:
                                windows = gw.getWindowsWithTitle('Notepad')
                    
                    if windows:
                        set_last_window(windows[0].title)
                        logger.info(f"🪟 Окно сохранено: {windows[0].title}")
                    
                    msg = f"✅ Открываю {apps[0]['name']}"
                    logger.info(msg)
                    if voice_manager and is_voice:
                        await voice_manager.speak(msg)
                    return {'success': True, 'message': msg}
                else:
                    msg = f"⚠️ Приложение '{app_name}' не найдено. Попробуйте: 'обнови список приложений'"
                    logger.info(msg)
                    if voice_manager and is_voice:
                        await voice_manager.speak(msg)
                    return {'success': False, 'error': msg}

        # Отправляем команду агенту
        result = await agent.process_request(text)
        return result

    # ============================================
    # ГОЛОСОВОЕ УПРАВЛЕНИЕ (только если выбрано)
    # ============================================
    voice_manager = None
    voice_task = None

    if voice_mode and config.get('audio', {}).get('stt', {}).get('engine') == 'vosk':
        from audio.voice_manager import VoiceManager
        voice_manager = VoiceManager(config)

        async def on_voice_command(text: str):
            """
            Обработка голосовой команды — ИДЕНТИЧНО текстовому режиму.
            Проходит через ту же логику: диалоги, подтверждения, и т.д.
            """
            logger.info(f"🎤 Голосовая команда: {text}")
            
            # 🔥 ИСПОЛЬЗУЕМ ЕДИНУЮ ФУНКЦИЮ ОБРАБОТКИ (как в текстовом режиме)
            await handle_command(text, voice_manager=voice_manager, is_voice=True)

        voice_manager.set_command_callback(on_voice_command)
        voice_task = asyncio.create_task(voice_manager.start_listening())
        logger.info("🎤 Голосовое управление активно")
        logger.info(f"   Wake words: {', '.join(voice_manager.wake_keywords)}")
        logger.info("   💡 Скажите 'Моно' затем команду")
    elif voice_mode:
        logger.warning("⚠️ Голосовой режим выбран, но Vosk не настроен")
        logger.info("💡 Запускаю в текстовом режиме")
    else:
        logger.info("⚠️ Голосовое управление ОТКЛЮЧЕНО")
        logger.info("💡 Текстовый ввод активен")

    # Информация о режиме
    logger.info("=" * 60)
    if voice_mode:
        logger.info("🎯 РЕЖИМ: Голос + Текст")
        logger.info("  • Голос: скажите 'Моно' → команда")
        logger.info("  • Текст: пишите в консоли")
    else:
        logger.info("🎯 РЕЖИМ: Только Текст")
        logger.info("  • Пишите команды в консоли")
    logger.info("  • Выход: 'exit' или 'выход'")
    logger.info("=" * 60)
    logger.info("✅ MONO Jarvis v3.0 готов к работе!")

    # Приветствие
    if voice_manager:
        await voice_manager.speak("Привет! Я MONO, к вашим услугам!")
    else:
        logger.info("🔊 Jarvis: Привет! Я MONO, к вашим услугам!")

    # ============================================
    # 🔥 ПРОГРЕВ МОДЕЛИ (реалистичный запрос с фильтрацией tools)
    # ============================================
    logger.info("🔥 Прогрев LLM...")
    try:
        # 🔥 Прогрев с реалистичным запросом (как реальные команды пользователя)
        await agent.plan("открой блокнот", use_backup_model=False)
        logger.info("✅ Прогрев завершён")
    except Exception as e:
        logger.warning(f"⚠️ Прогрев не удался: {e}")

    # ============================================
    # ГЛАВНЫЙ ЦИКЛ
    # ============================================
    while True:
        try:
            user_input = input("> ").strip()

            if not user_input:
                continue

            if user_input.lower() in ["exit", "quit", "выход"]:
                logger.info(f"👋 Пользователь ввёл команду выхода: {user_input}")
                logger.info("👋 Остановка...")
                break

            # Обработка текстовой команды — ИСПОЛЬЗУЕМ ЕДИНУЮ ФУНКЦИЮ
            logger.info(f"⌨️ Текстовая команда: {user_input}")

            # 🔥 ИСПОЛЬЗУЕМ handle_command() — ИДЕНТИЧНО голосовому режиму
            await handle_command(user_input, voice_manager=None, is_voice=False)

        except KeyboardInterrupt:
            logger.info(f"\n👋 Остановка по команде пользователя")
            break
        except EOFError:
            logger.info(f"\n👋 Получен EOF (конец ввода)")
            break
        except Exception as e:
            # 🔥 Не показываем пустые ошибки
            if str(e).strip():
                logger.error(f"❌ Ошибка: {e}", exc_info=True)
            else:
                logger.debug(f"⚠️ Пустое исключение: {type(e).__name__}")

    # ============================================
    # 🔥 КОРРЕКТНАЯ ОСТАНОВКА СЕРВИСОВ
    # ============================================
    logger.info("⏹️ Остановка сервисов...")

    # Голос
    if voice_manager:
        try:
            voice_manager.stop_listening()
            logger.debug("🎤 VoiceManager остановлен")
        except Exception as e:
            logger.debug(f"⚠️ Остановка VoiceManager: {e}")
        
        if voice_task:
            voice_task.cancel()
            try:
                await asyncio.wait_for(voice_task, timeout=2.0)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass
            except Exception:
                pass

    # Indexer
    if indexer_task:
        try:
            indexer_task.cancel()
            await asyncio.wait_for(indexer_task, timeout=2.0)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
        except Exception:
            pass

    logger.info("👋 До встречи!")
    
    # 🔥 ПРИНУДИТЕЛЬНЫЙ ВЫХОД - чтобы консоль вернула управление
    import sys
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    try:
        # === ЗАПУСК В ЕДИНОМ РЕЖИМЕ: Голос + Текст ===
        asyncio.run(main())

    except KeyboardInterrupt:
        logger.info("\n👋 До встречи!")
    except Exception as e:
        logger.error(f"💥 Критическая ошибка: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        sys.exit(1)
