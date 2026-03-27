"""
MONO Jarvis v3.0 - Multimodal Vision System
Moondream через Ollama + OCR + Умное переключение
"""
import asyncio
import tempfile
import os
import base64
import requests
from pathlib import Path
from typing import Dict, Any, Optional, List
from PIL import Image
import pyautogui
from loguru import logger


class MultimodalVision:
    """
    Мультимодальное зрение для Jarvis.
    🔥 Moondream через Ollama (не грузит VRAM напрямую)

    Поддерживает:
    • OCR (текст) — Tesseract
    • Moondream через Ollama — простое понимание (объекты, сцены)
    • Умное переключение — по нагрузке GPU
    """

    def __init__(self, config: Dict):
        self.config = config

        # 🔥 Используем Ollama для Moondream (не загружаем модель напрямую)
        self.ollama_url = config.get('llm', {}).get('base_url', 'http://127.0.0.1:11434')
        self.moondream_model_name = 'moondream-fast'  # 🔥 Оптимизированная модель (num_ctx 1024)
        self.llava_available = False  # 🔥 LLaVA пока не используется

        # Настройки
        self.vram_threshold_moondream = 2.0  # GB
        self.gpu_threshold = 50  # %

        # Очередь
        self.request_queue = asyncio.Queue()
        self.queue_processor = None

        logger.info("👁️ MultimodalVision инициализирован (Moondream-fast через Ollama)")

    def _compress_image(self, image: Image.Image, max_size: int = 720, quality: int = 70) -> bytes:
        """
        Сжать изображение для быстрой передачи в Ollama.
        🔥 Оптимизация: уменьшаем размер до 720p и сохраняем в JPG
        """
        # Resize если больше max_size
        width, height = image.size
        if width > max_size or height > max_size:
            ratio = min(max_size / width, max_size / height)
            new_size = (int(width * ratio), int(height * ratio))
            image = image.resize(new_size, Image.Resampling.LANCZOS)

        # Сохраняем в JPG с сжатием
        import io
        buffer = io.BytesIO()
        image.save(buffer, format='JPEG', quality=quality, optimize=True)
        return buffer.getvalue()

    async def _call_moondream_ollama(self, image: Image.Image, query: str) -> str:
        """
        Вызвать Moondream через Ollama API.
        🔥 Не грузит VRAM напрямую - Ollama сама управляет памятью
        """
        try:
            # 🔥 Сжимаем изображение для быстрой передачи
            compressed_bytes = self._compress_image(image)
            img_base64 = base64.b64encode(compressed_bytes).decode('utf-8')

            # Запрос к Ollama
            response = requests.post(
                f'{self.ollama_url}/api/generate',
                json={
                    "model": self.moondream_model_name,
                    "prompt": query,
                    "images": [img_base64],
                    "stream": False
                },
                timeout=60
            )

            result = response.json()
            return result.get('response', 'Не удалось получить ответ')

        except requests.exceptions.ConnectionError:
            logger.error("❌ Ollama не доступна. Убедитесь что запущена: ollama serve")
            return "Ollama не доступна"
        except Exception as e:
            logger.error(f"❌ Ошибка Moondream: {e}")
            return f"Ошибка: {e}"
    
    async def get_gpu_info(self) -> Dict:
        """Получить информацию о GPU"""
        try:
            import psutil
            from pynvml import nvmlInit, nvmlDeviceGetHandleByIndex, nvmlDeviceGetUtilizationRates, nvmlDeviceGetMemoryInfo, nvmlShutdown

            nvmlInit()
            handle = nvmlDeviceGetHandleByIndex(0)

            gpu_load = nvmlDeviceGetUtilizationRates(handle).gpu
            vram_total = nvmlDeviceGetMemoryInfo(handle).total / (1024**3)
            vram_used = nvmlDeviceGetMemoryInfo(handle).used / (1024**3)
            vram_free = vram_total - vram_used

            nvmlShutdown()

            return {
                "load": gpu_load,
                "vram_total": vram_total,
                "vram_used": vram_used,
                "vram_free": vram_free
            }

        except ImportError:
            logger.warning("⚠️ nvidia-ml-py не установлен, использую оценку")
            return {
                "load": 0,
                "vram_total": 6,
                "vram_used": 2.5,
                "vram_free": 3.5
            }
        except Exception as e:
            logger.debug(f"⚠️ Ошибка GPU info: {e}")
            return {
                "load": 0,
                "vram_total": 6,
                "vram_used": 2.5,
                "vram_free": 3.5
            }
    
    async def process_image_request(self, query: str, image: Optional[Image.Image] = None) -> Dict:
        """
        Обработать запрос к изображению с умным переключением.
        
        Args:
            query: Запрос пользователя
            image: Изображение (если None — сделать скриншот)
        
        Returns:
            Результат анализа
        """
        # Если нет изображения — сделать скриншот
        if image is None:
            image = pyautogui.screenshot()
        
        # Получить информацию о GPU
        gpu_info = await self.get_gpu_info()
        vram_free = gpu_info["vram_free"]
        gpu_load = gpu_info["load"]
        
        logger.info(f"📊 GPU: {gpu_load}% загрузка, {vram_free:.1f}GB свободно")
        
        # 1. OCR для текста
        if any(word in query.lower() for word in ["текст", "прочитай", "напиши", "слова"]):
            logger.info("📝 OCR запрос")
            return await self._ocr_query(image, query)
        
        # 2. Moondream для простых вопросов
        if any(word in query.lower() for word in ["что", "где", "кто", "опиши", "видишь"]):
            if vram_free >= self.vram_threshold_moondream:
                logger.info("👁️ Moondream запрос (простой)")
                return await self._moondream_query(query, image)
            else:
                logger.warning(f"⚠️ Недостаточно VRAM для Moondream ({vram_free:.1f}GB < {self.vram_threshold_moondream}GB)")
                # Fallback на OCR + анализ окон
                logger.info("🔄 Fallback на OCR + анализ окон")
                return await self._fallback_screen_analysis(image, query)

        # 3. LLaVA для сложных вопросов
        if any(word in query.lower() for word in ["почему", "как", "анализ", "детали", "объясни"]):
            if vram_free >= self.vram_threshold_llava and gpu_load < self.gpu_threshold:
                logger.info("🧠 LLaVA запрос (сложный)")
                return await self._llava_query(query, image)
            else:
                logger.warning(f"⚠️ GPU занят, ставлю в очередь")
                return await self._queue_request(query, image)

        # 4. По умолчанию — Moondream или fallback
        if vram_free >= self.vram_threshold_moondream:
            return await self._moondream_query(query, image)
        else:
            # Fallback на OCR + анализ окон вместо очереди для быстрых запросов
            logger.info("🔄 Fallback на OCR + анализ окон (VRAM недостаточно)")
            return await self._fallback_screen_analysis(image, query)
    
    async def _ocr_query(self, image: Image.Image, query: str) -> Dict:
        """OCR распознавание текста"""
        try:
            import pytesseract
            
            # Распознавание
            text = pytesseract.image_to_string(image, lang='rus+eng')
            
            # Если есть конкретный вопрос о тексте
            if "найди" in query.lower():
                # Поиск по тексту
                search_terms = query.lower().replace("найди", "").strip().split()
                found = [term for term in search_terms if term in text.lower()]
                
                return {
                    "success": True,
                    "type": "ocr",
                    "text": text[:500],
                    "found": found if found else None,
                    "full_text": text
                }
            
            return {
                "success": True,
                "type": "ocr",
                "text": text.strip()[:1000]
            }
            
        except Exception as e:
            logger.error(f"❌ OCR ошибка: {e}")
            return {"error": f"OCR не удался: {e}"}

    async def _fallback_screen_analysis(self, image: Image.Image, query: str) -> Dict:
        """
        Fallback анализ экрана когда VRAM недостаточно для Moondream.
        Использует OCR + анализ открытых окон.
        """
        try:
            # 1. Получаем список открытых окон
            windows_info = self._get_windows_info()
            
            # 2. Делаем OCR для распознавания текста
            ocr_result = await self._ocr_query(image, "распознай текст")
            ocr_text = ocr_result.get('text', '')
            
            # 3. Формируем ответ
            description_parts = []
            
            if windows_info:
                description_parts.append(f"Открытые приложения: {windows_info}")
            
            if ocr_text:
                # Берём первые 2-3 строки для краткости
                lines = ocr_text.strip().split('\n')[:3]
                visible_text = '\n'.join(lines)
                if visible_text:
                    description_parts.append(f"Текст на экране: {visible_text}")
            
            if description_parts:
                description = '\n'.join(description_parts)
            else:
                description = "Не удалось получить информацию об экране"
            
            logger.info(f"✅ Fallback анализ: {description[:100]}...")
            
            return {
                "success": True,
                "type": "fallback",
                "description": description,
                "detail": "brief"
            }
            
        except Exception as e:
            logger.error(f"❌ Fallback ошибка: {e}")
            return {"error": f"Fallback не удался: {e}"}

    async def _moondream_query(self, query: str, image: Image.Image) -> Dict:
        """
        Moondream запрос через Ollama.
        🔥 Не грузит VRAM напрямую - Ollama сама управляет памятью
        """
        try:
            # 🔥 Вызываем Moondream через Ollama API
            answer = await self._call_moondream_ollama(image, query)

            # Если ответ на английском — переводим через LLM
            if self._is_english(answer):
                logger.info(f"🌐 Ответ на английском, перевожу...")
                translated = await self._translate_to_russian(answer)
                if translated:
                    answer = translated

            # Если ответ слишком общий, пробуем OCR + анализ окон
            if self._is_too_generic(answer):
                logger.info(f"⚠️ Ответ слишком общий, пробую OCR + анализ окон...")
                ocr_result = await self._ocr_query(image, "найди названия программ")
                windows_info = self._get_windows_info()

                # Формируем улучшенный ответ
                enhanced_answer = answer
                if windows_info:
                    enhanced_answer += f"\n\nОткрытые приложения: {windows_info}"
                if ocr_result.get('text'):
                    enhanced_answer += f"\n\nРаспознанный текст: {ocr_result['text'][:300]}"
                answer = enhanced_answer

            logger.info(f"✅ Moondream ответ: {answer[:100]}...")

            return {
                "success": True,
                "type": "moondream",
                "answer": answer,
                "model": "Moondream (Ollama)"
            }

        except Exception as e:
            logger.error(f"❌ Moondream ошибка: {e}")
            return {"error": f"Moondream не удался: {e}"}

    def _get_windows_info(self) -> str:
        """Получить информацию об открытых окнах через Win32 API"""
        try:
            import pygetwindow as gw
            windows = gw.getAllTitles()
            
            logger.info(f"🔍 Найдено окон: {len(windows)}")
            
            # Фильтруем пустые и системные окна
            visible_apps = []
            exclude_keywords = ['Программный', 'Microsoft', 'Windows', 'Host', 'CTF', '', 'NVIDIA', 'Realtek']
            
            for w in windows:
                if w.strip() and not any(kw in w for kw in exclude_keywords):
                    visible_apps.append(w.strip())
                    logger.info(f"   Окно: {w.strip()}")
            
            if visible_apps:
                result = ", ".join(visible_apps[:10])  # Максимум 10 окон
                logger.info(f"✅ Открытые приложения: {result}")
                return result
            logger.warning("⚠️ Нет видимых окон")
            return ""
        except Exception as e:
            logger.warning(f"⚠️ Ошибка получения окон: {e}")
            return ""
    
    def _is_too_generic(self, text: str) -> bool:
        """Проверка, слишком ли общий ответ (без названий приложений)"""
        # Ключевые слова приложений, которые должны быть в ответе
        app_keywords = [
            'vs code', 'visual studio', 'discord', 'chrome', 'firefox', 'edge',
            'браузер', 'терминал', 'команд', 'powershell', 'cmd', 'notepad', 'блокнот',
            'explorer', 'проводник', 'telegram', 'slack', 'skype', 'zoom',
            'photoshop', 'blender', 'unity', 'pycharm', 'intellij', 'webstorm',
            'obs', 'stream', 'twitch', 'youtube', 'spotify', 'steam',
            'word', 'excel', 'powerpoint', 'outlook', 'onenote',
            'pdf', 'reader', 'calculator', 'калькулятор', 'settings', 'настройк',
            'task manager', 'диспетчер задач', 'file', 'файл', 'folder', 'папк'
        ]
        text_lower = text.lower()
        # Если нет ни одного ключевого слова — ответ слишком общий
        return not any(kw in text_lower for kw in app_keywords)
    
    def _is_english(self, text: str) -> bool:
        """Проверка, на английском ли текст"""
        # Простая эвристика: если есть русские буквы — не английский
        russian_chars = set('абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ')
        return not any(c in russian_chars for c in text)
    
    async def _translate_to_russian(self, text: str) -> str:
        """Перевод текста на русский через Ollama"""
        try:
            from openai import AsyncOpenAI
            import httpx
            
            client = AsyncOpenAI(
                base_url="http://127.0.0.1:11434/v1",
                api_key="ollama",
                http_client=httpx.AsyncClient(limits=httpx.Limits(max_keepalive_connections=5, max_connections=10), timeout=httpx.Timeout(30.0))
            )
            
            response = await client.chat.completions.create(
                model="qwen2.5-coder:3b",
                messages=[
                    {"role": "system", "content": "Переводи текст на русский язык. Коротко, без объяснений."},
                    {"role": "user", "content": f"Переведи на русский: {text}"}
                ],
                max_tokens=200
            )
            
            translation = response.choices[0].message.content.strip()
            logger.info(f"✅ Перевод: {translation[:100]}...")
            return translation
            
        except Exception as e:
            logger.warning(f"⚠️ Ошибка перевода: {e}")
            return text  # Возвращаем оригинал
    
    async def _llava_query(self, query: str, image: Image.Image) -> Dict:
        """
        LLaVA 7B запрос (через локальный сервер или облако).
        
        Примечание: LLaVA требует больше VRAM, поэтому
        вызывается только когда GPU свободен.
        """
        try:
            # Сохранение во временный файл
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
                temp_path = f.name
                image.save(temp_path)
            
            # Попытка локального LLaVA (если есть)
            if hasattr(self, 'llava_local') and self.llava_local:
                answer = await self._llava_local_query(query, temp_path)
            else:
                # Fallback на облако или эмуляцию
                answer = await self._llava_cloud_query(query, temp_path)
            
            # Удаление временного файла
            os.unlink(temp_path)
            
            logger.info(f"✅ LLaVA ответ: {answer[:100]}...")
            
            return {
                "success": True,
                "type": "llava",
                "answer": answer,
                "model": "LLaVA 7B"
            }
            
        except Exception as e:
            logger.error(f"❌ LLaVA ошибка: {e}")
            return {"error": f"LLaVA не удался: {e}"}
    
    async def _llava_local_query(self, query: str, image_path: str) -> str:
        """Локальный LLaVA (если установлен)"""
        # Здесь код для локального LLaVA
        # Требует установки llava package
        return "LLaVA локально не настроен"
    
    async def _llava_cloud_query(self, query: str, image_path: str) -> str:
        """
        Облачный LLaVA (бесплатные альтернативы).
        
        Можно использовать:
        • Hugging Face Spaces
        • Replicate API
        • Свой сервер
        """
        # Эмуляция для примера
        return f"LLaVA анализ: {query} (требуется настройка облачного API)"
    
    async def _queue_request(self, query: str, image: Image.Image) -> Dict:
        """Поставить запрос в очередь"""
        try:
            logger.info("⏳ Запрос в очереди...")
            
            # Добавить в очередь
            await self.request_queue.put({
                "query": query,
                "image": image,
                "timestamp": asyncio.get_event_loop().time()
            })
            
            # Запустить обработчик если не запущен
            if self.queue_processor is None or self.queue_processor.done():
                self.queue_processor = asyncio.create_task(self._process_queue())
            
            # Ждать выполнения
            result = await self.request_queue.get()
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Ошибка очереди: {e}")
            return {"error": f"Очередь не удалась: {e}"}
    
    async def _process_queue(self):
        """Обработчик очереди"""
        while True:
            try:
                # Проверка GPU
                gpu_info = await self.get_gpu_info()
                
                if gpu_info["vram_free"] >= self.vram_threshold_llava and gpu_info["load"] < self.gpu_threshold:
                    # GPU свободен — обрабатываем
                    request = await asyncio.wait_for(
                        self.request_queue.get(),
                        timeout=1.0
                    )
                    
                    result = await self._llava_query(request["query"], request["image"])
                    
                    # Вернуть результат
                    self.request_queue.task_done()
                    
                    # Сохранить результат для возврата
                    self.last_queue_result = result
                    
                else:
                    await asyncio.sleep(5)  # Проверить через 5 сек
                    
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"❌ Ошибка обработчика очереди: {e}")
                await asyncio.sleep(10)
    
    async def take_screenshot(self, region: str = "full") -> Image.Image:
        """Сделать скриншот"""
        if region == "active":
            # Активное окно
            import pygetwindow as gw
            window = gw.getActiveWindow()
            if window:
                return pyautogui.screenshot(region=(window.left, window.top, window.width, window.height))
        
        # Весь экран
        return pyautogui.screenshot()
    
    async def describe_screen(self) -> str:
        """Описать что на экране"""
        image = await self.take_screenshot()
        result = await self.process_image_request("Что на экране?", image)

        if result.get("success"):
            # Приоритет: description (fallback) > answer (Moondream/LLaVA) > text (OCR)
            return result.get("description", result.get("answer", result.get("text", "Не удалось описать")))
        else:
            return f"Ошибка: {result.get('error', 'Неизвестно')}"


# Глобальный vision
multimodal_vision: Optional[MultimodalVision] = None


def init_multimodal_vision(config: Dict) -> MultimodalVision:
    """Инициализировать мультимодальное зрение"""
    global multimodal_vision
    multimodal_vision = MultimodalVision(config)
    return multimodal_vision


def get_multimodal_vision() -> Optional[MultimodalVision]:
    """Получить мультимодальное зрение"""
    return multimodal_vision
