"""
MONO Jarvis v3.0 - Long-term Memory with RAG
SQLite + Vector Embeddings для долговременной памяти
"""
import asyncio
import sqlite3
import json
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any
from loguru import logger

try:
    from sentence_transformers import SentenceTransformer
    
    EMBEDDING_AVAILABLE = True
except ImportError:
    EMBEDDING_AVAILABLE = False
    logger.warning("⚠️ sentence-transformers не установлен: pip install sentence-transformers")


class MemoryDatabase:
    """
    База данных долговременной памяти.
    
    Хранит:
    • Разговоры (вопросы → ответы)
    • Предпочтения пользователя
    • Контакты и связи
    • Проекты и файлы
    • Паттерны поведения
    """
    
    def __init__(self, db_path: str = "data/memory/long_term_memory.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Модель эмбеддингов
        self.embedding_model = None
        
        self._init_db()
        self._init_embedding_model()
        
        logger.info("💾 MemoryDatabase инициализирована")
    
    def _init_db(self):
        """Инициализация таблиц"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Разговоры
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP,
                user_input TEXT,
                jarvis_response TEXT,
                context TEXT,
                embedding BLOB,
                importance REAL DEFAULT 0.0
            )
        """)
        
        # Предпочтения пользователя
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE,
                value TEXT,
                category TEXT,
                updated_at TIMESTAMP
            )
        """)
        
        # Контакты
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                aliases TEXT,
                platform TEXT,
                notes TEXT,
                last_contact TIMESTAMP
            )
        """)
        
        # Проекты
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                path TEXT,
                description TEXT,
                language TEXT,
                last_accessed TIMESTAMP
            )
        """)
        
        # Паттерны (часто используемые команды)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trigger_phrase TEXT,
                action TEXT,
                frequency INTEGER DEFAULT 1,
                last_used TIMESTAMP
            )
        """)
        
        # Индексы для быстрого поиска
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_conversations_timestamp ON conversations(timestamp)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_preferences_key ON preferences(key)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_contacts_name ON contacts(name)")
        
        conn.commit()
        conn.close()
    
    def _init_embedding_model(self):
        """Инициализация модели эмбеддингов (OFFLINE режим)"""
        if not EMBEDDING_AVAILABLE:
            logger.warning("⚠️ Embeddings недоступны, поиск будет работать по ключевым словам")
            return

        try:
            logger.info("📥 Загрузка embedding модели (all-MiniLM-L6-v2)...")
            # 🔥 OFFLINE режим - не стучимся в интернет при каждом запуске
            self.embedding_model = SentenceTransformer(
                'all-MiniLM-L6-v2',
                local_files_only=True  # Используем только локальную кэшированную модель
            )
            logger.info("✅ Embedding модель готова")
        except Exception as e:
            logger.error(f"❌ Ошибка загрузки embedding модели: {e}")
            logger.warning("💡 Модель не скачана. Первый запуск будет без local_files_only=True")
            self.embedding_model = None
    
    def _get_embedding(self, text: str) -> Optional[bytes]:
        """Получить эмбеддинг текста"""
        if not self.embedding_model:
            return None
        
        try:
            embedding = self.embedding_model.encode(text)
            return embedding.tobytes()
        except Exception as e:
            logger.debug(f"⚠️ Ошибка эмбеддинга: {e}")
            return None
    
    def add_conversation(self, user_input: str, jarvis_response: str, context: Dict = None, importance: float = 0.0):
        """Добавить разговор в память"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Создаём эмбеддинг
        embedding = self._get_embedding(f"{user_input} {jarvis_response}")
        
        cursor.execute("""
            INSERT INTO conversations (timestamp, user_input, jarvis_response, context, embedding, importance)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(),
            user_input,
            jarvis_response,
            json.dumps(context) if context else None,
            embedding,
            importance
        ))
        
        conn.commit()
        conn.close()
        
        logger.debug(f"💬 Разговор сохранён (важность: {importance})")
    
    def search_conversations(self, query: str, limit: int = 5) -> List[Dict]:
        """
        Поиск разговоров по запросу.
        
        Если есть эмбеддинги — векторный поиск.
        Если нет — поиск по ключевым словам.
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if self.embedding_model and self._get_embedding(query) is not None:
            # Векторный поиск (через косинусное сходство)
            query_embedding = self._get_embedding(query)
            
            # Упрощённый поиск — загружаем все и считаем сходство
            cursor.execute("SELECT id, user_input, jarvis_response, context, importance FROM conversations ORDER BY importance DESC LIMIT ?", (limit * 2,))
            
            results = []
            for row in cursor.fetchall():
                # Здесь можно добавить расчёт косинусного сходства
                results.append({
                    "id": row["id"],
                    "user_input": row["user_input"],
                    "jarvis_response": row["jarvis_response"],
                    "context": json.loads(row["context"]) if row["context"] else None,
                    "importance": row["importance"],
                    "relevance": 0.0  # Placeholder для similarity score
                })
            
            # Сортируем по важности (пока без настоящего similarity)
            results.sort(key=lambda x: x["importance"], reverse=True)
            conn.close()
            return results[:limit]
        else:
            # Поиск по ключевым словам
            query_words = query.lower().split()
            
            cursor.execute("SELECT id, user_input, jarvis_response, context, importance FROM conversations")
            
            results = []
            for row in cursor.fetchall():
                text = f"{row['user_input']} {row['jarvis_response']}".lower()
                score = sum(1 for word in query_words if word in text)
                
                if score > 0:
                    results.append({
                        "id": row["id"],
                        "user_input": row["user_input"],
                        "jarvis_response": row["jarvis_response"],
                        "context": json.loads(row["context"]) if row["context"] else None,
                        "importance": row["importance"],
                        "relevance": score
                    })
            
            results.sort(key=lambda x: x["relevance"], reverse=True)
            conn.close()
            return results[:limit]
    
    def set_preference(self, key: str, value: Any, category: str = "general"):
        """Установить предпочтение"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO preferences (key, value, category, updated_at)
            VALUES (?, ?, ?, ?)
        """, (key, json.dumps(value), category, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        
        logger.debug(f"⚙️ Предпочтение сохранено: {key} = {value}")
    
    def get_preference(self, key: str, default: Any = None) -> Any:
        """Получить предпочтение"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT value FROM preferences WHERE key = ?", (key,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return json.loads(row[0])
        return default
    
    def add_contact(self, name: str, aliases: List[str] = None, platform: str = "telegram", notes: str = ""):
        """Добавить контакт"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO contacts (name, aliases, platform, notes, last_contact)
            VALUES (?, ?, ?, ?, ?)
        """, (name, json.dumps(aliases or []), platform, notes, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        
        logger.debug(f"📇 Контакт добавлен: {name}")
    
    def find_contact(self, name: str) -> Optional[Dict]:
        """Найти контакт по имени (fuzzy search)"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM contacts")
        
        from fuzzywuzzy import fuzz
        
        name_lower = name.lower()
        best_match = None
        best_score = 0
        
        for row in cursor.fetchall():
            # Проверка по имени
            score = fuzz.partial_ratio(name_lower, row["name"].lower())
            
            # Проверка по алиасам
            aliases = json.loads(row["aliases"]) if row["aliases"] else []
            for alias in aliases:
                alias_score = fuzz.partial_ratio(name_lower, alias.lower())
                score = max(score, alias_score)
            
            if score > best_score and score > 60:
                best_score = score
                best_match = {
                    "id": row["id"],
                    "name": row["name"],
                    "aliases": aliases,
                    "platform": row["platform"],
                    "notes": row["notes"],
                    "last_contact": row["last_contact"]
                }
        
        conn.close()
        return best_match
    
    def add_project(self, name: str, path: str, description: str = "", language: str = ""):
        """Добавить проект"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO projects (name, path, description, language, last_accessed)
            VALUES (?, ?, ?, ?, ?)
        """, (name, path, description, language, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        
        logger.debug(f"📁 Проект сохранён: {name}")
    
    def get_projects(self) -> List[Dict]:
        """Получить все проекты"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM projects ORDER BY last_accessed DESC")
        
        projects = [
            {
                "id": row["id"],
                "name": row["name"],
                "path": row["path"],
                "description": row["description"],
                "language": row["language"],
                "last_accessed": row["last_accessed"]
            }
            for row in cursor.fetchall()
        ]
        
        conn.close()
        return projects
    
    def add_pattern(self, trigger_phrase: str, action: str):
        """Добавить паттерн (часто используемую команду)"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO patterns (trigger_phrase, action, frequency, last_used)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(trigger_phrase) DO UPDATE SET
                frequency = frequency + 1,
                last_used = excluded.last_used
        """, (trigger_phrase, action, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    def get_frequent_patterns(self, limit: int = 10) -> List[Dict]:
        """Получить частые паттерны"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM patterns ORDER BY frequency DESC LIMIT ?", (limit,))
        
        patterns = [
            {
                "id": row["id"],
                "trigger": row["trigger_phrase"],
                "action": row["action"],
                "frequency": row["frequency"],
                "last_used": row["last_used"]
            }
            for row in cursor.fetchall()
        ]
        
        conn.close()
        return patterns
    
    def get_memory_summary(self) -> Dict:
        """Получить сводку памяти"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        summary = {}
        
        cursor.execute("SELECT COUNT(*) FROM conversations")
        summary["conversations"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM preferences")
        summary["preferences"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM contacts")
        summary["contacts"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM projects")
        summary["projects"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM patterns")
        summary["patterns"] = cursor.fetchone()[0]
        
        conn.close()
        return summary


# Глобальная база памяти
memory_db: Optional[MemoryDatabase] = None


def init_memory_db() -> MemoryDatabase:
    """Инициализировать базу памяти"""
    global memory_db
    memory_db = MemoryDatabase()
    return memory_db


def get_memory_db() -> Optional[MemoryDatabase]:
    """Получить базу памяти"""
    return memory_db
