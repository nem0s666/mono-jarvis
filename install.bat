@echo off
chcp 65001 >nul
echo ========================================
echo 🚀 MONO Jarvis v3.0 - Установка
echo ========================================
echo.

:: Проверка Python
echo [1/6] Проверка Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Python не найден! Установите Python 3.12+
    echo https://www.python.org/downloads/
    pause
    exit /b 1
)
echo ✅ Python найден

:: Установка зависимостей
echo.
echo [2/6] Установка зависимостей...
echo Это может занять несколько минут...
pip install -r requirements.txt
if errorlevel 1 (
    echo ❌ Ошибка установки зависимостей!
    pause
    exit /b 1
)
echo ✅ Зависимости установлены

:: Установка Playwright
echo.
echo [3/6] Установка браузеров Playwright...
playwright install
echo ✅ Playwright установлен

:: Проверка Ollama
echo.
echo [4/6] Проверка Ollama...
where ollama >nul 2>&1
if errorlevel 1 (
    echo ⚠️ Ollama не найден!
    echo Установите: https://ollama.ai
    echo Или модели не будут работать
) else (
    echo ✅ Ollama найден
    echo.
    echo [5/6] Загрузка AI моделей...
    ollama pull qwen2.5-coder:3b
    ollama pull moondream:latest
    echo ✅ Модели загружены
)

:: Проверка Vosk
echo.
echo [6/6] Проверка модели Vosk...
if exist "model\am\am-data-00000-of-00001" (
    echo ✅ Модель Vosk найдена
) else (
    echo ⚠️ Модель Vosk не найдена!
    echo Скачайте: https://alphacephei.com/vosk/models
    echo Выберите: vosk-model-small-ru-0.22
    echo Распакуйте в папку: model/
)

echo.
echo ========================================
echo ✅ Установка завершена!
echo ========================================
echo.
echo 📚 Следующие шаги:
echo 1. Настройте config/config.yaml
echo 2. Скачайте модель Vosk (если не скачали)
echo 3. Запустите: python main.py
echo.
pause
