"""
MONO Jarvis v3.0 - Voice Manager
Голосовое управление: STT (Vosk) + TTS (edge-tts) + Wake Word
"""
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional, Callable, AsyncIterator
from loguru import logger

try:
    import pyaudio
    from vosk import Model, KaldiRecognizer
    
    VOSK_AVAILABLE = True
except ImportError as e:
    VOSK_AVAILABLE = False
    logger.warning(f"⚠️ Vosk не установлен: {e}")

try:
    import edge_tts
    import pygame
    
    TTS_AVAILABLE = True
except ImportError as e:
    TTS_AVAILABLE = False
    logger.warning(f"⚠️ edge-tts или pygame не установлены: {e}")


class VoiceManager:
    """
    Менеджер голосового управления.
    STT (Vosk) + TTS (edge-tts) + Wake Word Detection
    """
    
    def __init__(self, config: dict):
        self.config = config
        self.model: Optional[Model] = None
        self.recognizer: Optional[KaldiRecognizer] = None
        self.audio: Optional[pyaudio.PyAudio] = None
        self.stream = None
        
        # Настройки
        stt_config = config.get('audio', {}).get('stt', {})
        self.sample_rate = stt_config.get('sample_rate', 16000)
        self.model_path = stt_config.get('model_path', 'model')
        
        tts_config = config.get('audio', {}).get('tts', {})
        self.tts_voice = tts_config.get('voice', {}).get('ru', 'ru-RU-SvetlanaNeural')
        self.tts_rate = tts_config.get('rate', 165)
        
        # Wake word
        wake_config = config.get('wake_word', {})
        self.wake_word_enabled = wake_config.get('enabled', True)
        self.wake_keywords = wake_config.get('keywords', ['моно', 'джарвис', 'помощник'])
        self.wake_sensitivity = wake_config.get('sensitivity', 0.7)
        
        # Состояние
        self.is_listening = False
        self.is_awake = False  # Активирован ли wake word
        self.last_wake_time = 0

        # Диалог сохранения (для обработки команд "сохранить"/"не сохранять")
        self.save_dialog_pending = False
        self.save_dialog_hwnd = None

        # Callbacks
        self.on_wake_word: Optional[Callable] = None
        self.on_command: Optional[Callable] = None
        
        # Инициализация
        if VOSK_AVAILABLE:
            self._init_vosk()
        
        if TTS_AVAILABLE:
            pygame.mixer.init()
        
        logger.info("🎤 VoiceManager инициализирован")
    
    def _init_vosk(self):
        """Инициализация Vosk STT"""
        try:
            model_full_path = Path(self.model_path)
            
            if not model_full_path.exists():
                logger.error(f"❌ Модель Vosk не найдена: {model_full_path}")
                logger.error("Скачайте: https://alphacephei.com/vosk/models")
                logger.error("Распакуйте в: model/")
                return
            
            logger.info(f"📥 Загрузка Vosk модели: {model_full_path}")
            self.model = Model(str(model_full_path))
            self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
            
            self.audio = pyaudio.PyAudio()
            
            logger.info("✅ Vosk готов")
            
        except Exception as e:
            logger.error(f"❌ Ошибка Vosk: {e}")
    
    async def start_listening(self):
        """Запуск прослушивания (асинхронный цикл в отдельном потоке)"""
        if not VOSK_AVAILABLE:
            logger.error("❌ Vosk не доступен")
            return

        if not self.recognizer:
            logger.error("❌ Vosk не инициализирован")
            return

        self.is_listening = True
        logger.info("🎤 Слушаю команды...")

        # Запуск в отдельном потоке
        import threading

        # Создаём главный loop для этого потока
        loop = None

        def run_listening():
            nonlocal loop
            try:
                # Создаём event loop для потока
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

                # Открытие потока
                self.stream = self.audio.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=self.sample_rate,
                    input=True,
                    frames_per_buffer=4000
                )

                self.stream.start_stream()
                logger.info(f"✅ Поток открыт. Слушаю...")

                # Цикл прослушивания
                count = 0
                while self.is_listening:
                    try:
                        data = self.stream.read(4000, exception_on_overflow=False)
                        count += 1

                        # Лог каждые 100 циклов
                        if count % 100 == 0:
                            logger.debug(f"📊 Цикл {count}, данных: {len(data)} байт")

                        if self.recognizer.AcceptWaveform(data):
                            result = json.loads(self.recognizer.Result())
                            text = result.get('text', '').strip()

                            if text:
                                logger.info(f"👂 Распознано: {text}")
                                # Выполняем обработку команды в ЭТОМ loop
                                if self.on_command:
                                    loop.run_until_complete(self._process_command(text))

                        # Частичное распознавание (обрабатываем только если есть wake word)
                        if self.wake_word_enabled:
                            partial_result = json.loads(self.recognizer.PartialResult())
                            partial_text = partial_result.get('text', '').strip()

                            if partial_text:
                                loop.run_until_complete(self._check_wake_word(partial_text))

                    except Exception as e:
                        logger.error(f"⚠️ Ошибка в потоке: {e}")

            except Exception as e:
                logger.error(f"❌ Ошибка прослушивания: {e}")

            finally:
                if loop:
                    loop.close()
                self.stop_listening()

        # Запуск потока
        thread = threading.Thread(target=run_listening, daemon=True)
        thread.start()

        # Ждём пока поток работает
        while self.is_listening and thread.is_alive():
            await asyncio.sleep(1)
    
    def stop_listening(self):
        """Остановка прослушивания (гарантированно закрывает поток)"""
        self.is_listening = False
        self.is_awake = False

        if self.stream:
            try:
                self.stream.stop_stream()
                self.stream.close()
            except Exception:
                pass
            self.stream = None

        # 🔥 Принудительно закрываем PyAudio
        if self.audio:
            try:
                self.audio.terminate()
            except Exception:
                pass
            self.audio = None

        logger.info("⏹️ Прослушивание остановлено")
    
    async def _check_wake_word(self, text: str):
        """Проверка wake word"""
        if not self.wake_word_enabled:
            return
        
        text_lower = text.lower()
        
        for keyword in self.wake_keywords:
            if keyword in text_lower:
                # Активация
                if not self.is_awake:
                    self.is_awake = True
                    logger.info(f"🔔 Wake word: {keyword}")
                    
                    # Озвучка активации
                    await self.speak("Да, сэр?")
                    
                    if self.on_wake_word:
                        await self.on_wake_word()
                
                return
        
        # Если долго не было wake word, сброс
        if self.is_awake:
            import time
            if time.time() - self.last_wake_time > 30:  # 30 секунд таймаут
                self.is_awake = False
    
    async def _process_command(self, text: str):
        """
        Обработка команды: удаляет wake word и передаёт чистую команду.
        ВАЖНО: Команда должна обрабатываться ТАК ЖЕ, как в текстовом режиме.
        """
        logger.info(f"👤 Вы (сырое): {text}")
        logger.info(f"📊 Состояние: is_awake={self.is_awake}, save_dialog_pending={self.save_dialog_pending}")

        # 🔥 ШАГ 1: Удаляем wake word из команды (ВСЕГДА)
        clean_text = text.strip()
        if self.wake_word_enabled:
            original_text = clean_text
            for kw in self.wake_keywords:
                # Удаляем keyword и лишние пробелы
                clean_text = re.sub(r'\b' + re.escape(kw) + r'\b', '', clean_text, flags=re.IGNORECASE)
            # Удаляем лишние пробелы
            clean_text = ' '.join(clean_text.split())
            
            if clean_text != original_text:
                logger.info(f"🧹 Wake word удалён: '{text}' → '{clean_text}'")
        
        # 🔥 ШАГ 2: Проверяем, нужно ли игнорировать команду (нет wake word и не активирован)
        if self.wake_word_enabled and not self.is_awake and not self.save_dialog_pending:
            has_wake = any(kw in text.lower() for kw in self.wake_keywords)

            if not has_wake:
                # Команда без wake word — игнорируем
                logger.debug(f"⚠️ Игнорирую (нет wake word): {text}")
                return

            # Активация после wake word
            self.is_awake = True
            self.last_wake_time = __import__('time').time()
            logger.info(f"✅ Wake word активирован")

            if self.on_wake_word:
                await self.on_wake_word()

        # 🔥 ШАГ 3: Если диалог сохранения активен — всё равно передаём команду (уже без wake word)
        if self.save_dialog_pending:
            logger.info(f"💾 Диалог сохранения активен — передаю команду: '{clean_text}'")
            self.is_awake = True
            self.last_wake_time = __import__('time').time()

        # 🔥 ШАГ 4: Передаём ЧИСТУЮ команду (как если бы пользователь ввёл её в консоли)
        if self.on_command:
            try:
                logger.info(f"🎤 Передаю команду в main.py: '{clean_text}'")
                await self.on_command(clean_text)
                logger.info(f"✅ Callback on_command завершён")
            except Exception as e:
                logger.error(f"❌ Ошибка callback: {e}", exc_info=True)
        else:
            logger.warning("⚠️ on_command callback не установлен!")

        # Сброс активации через 30 сек
        self.last_wake_time = __import__('time').time()
    
    async def speak(self, text: str):
        """Озвучка текста (TTS)"""
        if not TTS_AVAILABLE:
            logger.warning(f"⚠️ TTS не доступен: {text}")
            return

        try:
            logger.info(f"🔊 Jarvis: {text[:100]}...")

            # Проверка pygame
            if not pygame.mixer.get_init():
                logger.warning("⚠️ pygame.mixer не инициализирован, пытаюсь инициализировать...")
                pygame.mixer.init()

            # Генерация речи
            communicate = edge_tts.Communicate(
                text=text,
                voice=self.tts_voice,
                rate=f"+{self.tts_rate - 100}%"
            )

            # Сохранение во временный файл
            import tempfile
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as f:
                temp_path = f.name

            logger.debug(f"💾 Сохранение TTS в: {temp_path}")
            await communicate.save(temp_path)
            logger.debug(f"✅ TTS сохранён, размер: {os.path.getsize(temp_path)} байт")

            # Воспроизведение
            logger.debug("▶️ Начало воспроизведения...")
            sound = pygame.mixer.Sound(temp_path)
            sound.play()

            while pygame.mixer.get_busy():
                await asyncio.sleep(0.1)

            logger.debug("✅ Воспроизведение завершено")

            # Удаление
            os.unlink(temp_path)

        except Exception as e:
            logger.error(f"❌ Ошибка TTS: {e}", exc_info=True)
    
    def set_wake_word_callback(self, callback: Callable):
        """Callback при активации wake word"""
        self.on_wake_word = callback
    
    def set_command_callback(self, callback: Callable):
        """Callback при получении команды"""
        self.on_command = callback

    def set_save_dialog_pending(self, hwnd: int):
        """Установить флаг ожидания диалога сохранения"""
        self.save_dialog_pending = True
        self.save_dialog_hwnd = hwnd
        logger.debug(f"💾 Диалог сохранения ожидает (HWND={hwnd})")

    def clear_save_dialog_pending(self):
        """Сбросить флаг диалога сохранения"""
        self.save_dialog_pending = False
        self.save_dialog_hwnd = None


class VoiceInput:
    """
    Альтернатива input() — голосовой ввод.
    Ждёт команду и возвращает текст.
    """
    
    def __init__(self, voice_manager: VoiceManager):
        self.vm = voice_manager
        self.command_result = None
        self.event = asyncio.Event()
    
    async def _on_command(self, text: str):
        """Обработка команды"""
        self.command_result = text
        self.event.set()
    
    async def get_command(self, timeout: float = 30.0) -> Optional[str]:
        """Получить команду (ждёт голосовой ввод)"""
        self.command_result = None
        self.event.clear()
        
        # Временная подписка
        self.vm.set_command_callback(self._on_command)
        
        try:
            await asyncio.wait_for(self.event.wait(), timeout=timeout)
            return self.command_result
        except asyncio.TimeoutError:
            logger.warning("⏰ Таймаут голосового ввода")
            return None
        finally:
            self.vm.set_command_callback(None)
