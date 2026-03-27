# 🚀 БЫСТРЫЙ СТАРТ — MONO Jarvis v3.0

## 1️⃣ Установка (3 команды)

```bash
# 1. Клонирование
git clone https://github.com/YOUR_USERNAME/mono-jarvis.git
cd mono-jarvis

# 2. Установка (автоматически)
install.bat        # Windows
./install.sh       # Linux/Mac

# 3. Запуск
python main.py
```

---

## 2️⃣ Настройка (1 файл)

Откройте `config/config.yaml`:

```yaml
# Голосовое управление
wake_word:
  enabled: true  # Включить wake word
  keywords: ["моно", "джарвис", "помощник"]

# Telegram (опционально)
telegram:
  enabled: false  # true если хотите использовать
  api_id: ""      # получите на my.telegram.org
  api_hash: ""
  phone: ""
```

---

## 3️⃣ Первое использование

### Голосовые команды:
1. Скажите: **"Моно"**
2. Дождитесь: **"Да, сэр?"**
3. Назовите команду: **"открой блокнот"**

### Текстовые команды:
Просто пишите в консоль:
```
> открой блокнот
> напиши туда привет
> сохрани
```

---

## 📋 Примеры команд

### Приложения
```
"открой блокнот"
"запусти стим"
"открой проводник"
```

### Окна
```
"что у меня открыто?"
"закрой это"
"сверни хром"
"разверни дискорд"
```

### Vision
```
"сделай скриншот"
"прочитай текст на экране"
```

### Web
```
"найди информацию про Python"
"открой ютуб"
```

---

## ❓ Если что-то не работает

### Jarvis не слышит
→ Проверьте микрофон
→ Скачайте модель Vosk: https://alphacephei.com/vosk/models

### Jarvis не говорит
→ Проверьте динамики
→ `pip install edge-tts`

### Ошибка "Модель не найдена"
```bash
ollama pull qwen2.5-coder:3b
ollama pull moondream:latest
```

### Playwright ошибка
```bash
playwright install
```

---

## 📚 Полная документация

- `README.md` — подробная инструкция
- `SECURITY_CHECKLIST.md` — безопасность
- `GITHUB_PUBLISHING.md` — для разработчиков

---

## 💡 Советы

### Быстрый запуск
```bash
python main.py
```

### Тихий режим (без голоса)
В `config/config.yaml`:
```yaml
wake_word:
  enabled: false
```

### Быстрая модель (для слабых ПК)
```bash
ollama pull qwen2.5-coder:1.5b
```

В `config/config.yaml`:
```yaml
llm:
  primary_model: "qwen2.5-coder:1.5b"
```

---

**Готово!** 🎉

**Вопросы?** Откройте Issue на GitHub!
