# 🔒 SECURITY CHECKLIST для MONO Jarvis v3.0

## Перед публикацией на GitHub

### ✅ 1. Конфигурационные файлы

- [x] `config/config.yaml` - Проверить, что нет реальных API ключей
- [ ] `.env` - **НЕ ДОЛЖЕН БЫТЬ В GIT!** (добавлен в .gitignore)
- [x] `.env.example` - Шаблон для пользователей (пустые значения)

### ✅ 2. Telegram настройки

В `config/config.yaml`:
```yaml
telegram:
  enabled: false
  api_id: ""  # ✅ Пусто (пользователь заполнит сам)
  api_hash: ""  # ✅ Пусто
  phone: "+"  # ✅ Пусто
```

**Где получить:**
- https://my.telegram.org → API development tools

### ✅ 3. Логи и базы данных

В `.gitignore` добавлены:
- `data/logs/*.log` - Логи могут содержать личную информацию
- `data/*.db` - Базы данных с контактами, предпочтениями
- `*.session` - Сессии Telegram
- `*.session-journal` - Журналы сессий

### ✅ 4. Пароли и токены

**Проверьте, что в коде нет:**
- ❌ Паролей в явном виде
- ❌ API ключей (кроме публичных типа "ollama")
- ❌ Личных токенов
- ❌ Номеров телефонов
- ❌ Email адресов

### ✅ 5. .gitignore

Проверьте, что в `.gitignore` есть:
```
.env
config/config.local.yaml
*.session
*.db
data/logs/
data/downloads/
__pycache__/
```

### ✅ 6. Файлы для проверки

| Файл | Статус | Примечание |
|------|--------|------------|
| `config/config.yaml` | ✅ Безопасен | Пустые значения |
| `.env` | ❌ Не в git | В .gitignore |
| `.env.example` | ✅ Безопасен | Шаблон |
| `data/*.db` | ❌ Не в git | В .gitignore |
| `data/logs/*.log` | ❌ Не в git | В .gitignore |
| `*.session` | ❌ Не в git | В .gitignore |

### ✅ 7. Что можно публиковать

**МОЖНО:**
- ✅ Исходный код (`.py` файлы)
- ✅ Конфигурацию с пустыми значениями
- ✅ Документацию (README, docs)
- ✅ `.gitignore`, `requirements.txt`
- ✅ Примеры (`.env.example`)

**НЕЛЬЗЯ:**
- ❌ `.env` с реальными ключами
- ❌ Логи (`data/logs/`)
- ❌ Базы данных (`data/*.db`)
- ❌ Сессии Telegram (`*.session`)
- ❌ Личные данные в коде

### ✅ 8. Команды для проверки

```bash
# Найти возможные утечки
grep -r "api_key.*=" --include="*.py" .
grep -r "password.*=" --include="*.py" .
grep -r "token.*=" --include="*.py" .
grep -r "SECRET" --include="*.py" .

# Проверить .gitignore
git check-ignore -v data/logs/
git check-ignore -v .env
```

### ✅ 9. Безопасные API ключи

В коде используются:
- `api_key: "ollama"` - ✅ Публичный (для Ollama)
- Другие ключи - ❌ Должны быть в `.env`

### ✅ 10. Перед коммитом

```bash
# 1. Проверить статус
git status

# 2. Убедиться, что нет лишних файлов
# (не должно быть .env, *.db, *.log, *.session)

# 3. Сделать коммит
git add .
git commit -m "🔒 Security check passed"

# 4. Проверить перед push
git log --stat
```

---

## 📋 Итог

**Проект готов к публикации!**

✅ Все секреты в `.env` (в .gitignore)
✅ Логи и БД исключены
✅ Конфигурация безопасна
✅ `.env.example` создан

**Следующий шаг:**
```bash
git add .
git commit -m "🚀 Ready for GitHub"
git push origin main
```
