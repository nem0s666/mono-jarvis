"""
MONO Jarvis v3.0 - Indexer Service
Фоновое сканирование файлов и мониторинг железа
SQLite база данных для долговременной памяти
"""
import asyncio
import os
import sqlite3
import json
import psutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any
from loguru import logger


class IndexerDatabase:
    """База данных индексатора"""
    
    def __init__(self, db_path: str = "data/indexer.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """Инициализация БД"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Файлы
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT UNIQUE,
                name TEXT,
                extension TEXT,
                size INTEGER,
                modified TIMESTAMP,
                indexed_at TIMESTAMP
            )
        """)
        
        # Приложения (.exe)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                path TEXT UNIQUE,
                publisher TEXT,
                version TEXT,
                indexed_at TIMESTAMP
            )
        """)
        
        # Проекты (папки с кодом)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                path TEXT UNIQUE,
                language TEXT,
                files_count INTEGER,
                indexed_at TIMESTAMP
            )
        """)
        
        # Железо (история)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS hardware_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP,
                cpu_usage REAL,
                ram_usage REAL,
                gpu_usage REAL,
                temps TEXT
            )
        """)
        
        conn.commit()
        conn.close()
    
    def add_file(self, path: str, name: str, extension: str, size: int, modified: datetime):
        """Добавить файл"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO files (path, name, extension, size, modified, indexed_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (path, name, extension, size, modified.isoformat(), datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    def add_application(self, name: str, path: str, publisher: str = "", version: str = ""):
        """Добавить приложение"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO applications (name, path, publisher, version, indexed_at)
            VALUES (?, ?, ?, ?, ?)
        """, (name, path, publisher, version, datetime.now().isoformat()))

        conn.commit()
        conn.close()
    
    def save_applications(self, apps: List[Dict]):
        """Сохранить список приложений"""
        for app in apps:
            self.add_application(
                name=app.get('name', ''),
                path=app.get('path', ''),
                publisher=app.get('publisher', ''),
                version=app.get('version', '')
            )
    
    def add_project(self, name: str, path: str, language: str, files_count: int):
        """Добавить проект"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO projects (name, path, language, files_count, indexed_at)
            VALUES (?, ?, ?, ?, ?)
        """, (name, path, language, files_count, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
    
    def add_hardware_log(self, cpu: float, ram: float, gpu: float, temps: Dict):
        """Добавить лог железа"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO hardware_history (timestamp, cpu_usage, ram_usage, gpu_usage, temps)
            VALUES (?, ?, ?, ?, ?)
        """, (datetime.now().isoformat(), cpu, ram, gpu, json.dumps(temps)))
        
        conn.commit()
        conn.close()
    
    def search_files(self, query: str, limit: int = 50) -> List[Dict]:
        """Поиск файлов"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT path, name, extension, size, modified FROM files
            WHERE name LIKE ? OR path LIKE ?
            LIMIT ?
        """, (f"%{query}%", f"%{query}%", limit))
        
        results = [
            {"path": row[0], "name": row[1], "extension": row[2], "size": row[3], "modified": row[4]}
            for row in cursor.fetchall()
        ]
        
        conn.close()
        return results
    
    def get_applications(self) -> List[Dict]:
        """Получить все приложения"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT name, path, publisher, version FROM applications")

        results = [
            {"name": row[0], "path": row[1], "publisher": row[2], "version": row[3]}
            for row in cursor.fetchall()
        ]

        conn.close()
        return results
    
    def find_application(self, name_query: str, limit: int = 10) -> List[Dict]:
        """Найти приложение по имени (fuzzy search через LIKE)"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 🔥 Нормализуем запрос — убираем пробелы для сравнения
        query_normalized = name_query.lower().replace(' ', '').replace('_', '')
        
        # 🔥 Поиск по нескольким паттернам
        patterns = [
            f"%{name_query}%",  # Точное вхождение
            f"%{name_query.lower()}%",  # Нижний регистр
            f"%{name_query.title()}%",  # Заглавные буквы
        ]
        
        # 🔥 SQL запрос с несколькими условиями
        cursor.execute("""
            SELECT name, path, publisher, version FROM applications
            WHERE name LIKE ? OR name LIKE ? OR name LIKE ?
            LIMIT ?
        """, (patterns[0], patterns[1], patterns[2], limit))
        
        results = [
            {"name": row[0], "path": row[1], "publisher": row[2], "version": row[3]}
            for row in cursor.fetchall()
        ]
        
        # 🔥 Fuzzy matching в Python (если SQL не нашёл точного совпадения)
        if not results:
            cursor.execute("SELECT name, path, publisher, version FROM applications")
            all_apps = [
                {"name": row[0], "path": row[1], "publisher": row[2], "version": row[3]}
                for row in cursor.fetchall()
            ]
            
            # 🔥 Сравниваем нормализованные имена
            for app in all_apps:
                app_name_normalized = app['name'].lower().replace(' ', '').replace('_', '')
                if query_normalized in app_name_normalized or app_name_normalized in query_normalized:
                    results.append(app)
                    if len(results) >= limit:
                        break
        
        conn.close()
        return results

    def get_projects(self) -> List[Dict]:
        """Получить все проекты"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT name, path, language, files_count FROM projects")
        
        results = [
            {"name": row[0], "path": row[1], "language": row[2], "files_count": row[3]}
            for row in cursor.fetchall()
        ]
        
        conn.close()
        return results


class IndexerService:
    """Фоновый сервис индексации"""

    def __init__(self, config: Dict):
        self.config = config
        self.db = IndexerDatabase()
        self.running = False

        # Импорт performance monitor
        from core.performance import get_performance_monitor
        self.perf_monitor = get_performance_monitor()

        # Пути для сканирования
        indexer_config = config.get('indexer', {})
        self.paths_to_scan = indexer_config.get('paths', ['C:\\', 'D:\\'])
        self.exclude_dirs = indexer_config.get('exclude', ['Windows', 'Program Files', '$Recycle.Bin'])
        self.extensions = indexer_config.get('extensions', ['.exe', '.py', '.js', '.cpp', '.cs', '.java'])

        logger.info("📂 IndexerService инициализирован")
        
        # 🔥 Автосканирование приложений при старте (в фоне)
        self._scan_apps_on_start()
    
    def _scan_apps_on_start(self):
        """Автосканирование приложений при старте (в отдельном потоке)"""
        import threading
        
        def scan():
            try:
                import asyncio
                asyncio.run(self.scan_applications())
            except Exception as e:
                logger.debug(f"⚠️ Автосканирование приложений: {e}")
        
        # 🔥 Запускаем в фоне (не блокируем старт)
        thread = threading.Thread(target=scan, daemon=True)
        thread.start()
        logger.info("🔄 Автосканирование приложений запущено (в фоне)")
    
    async def start(self):
        """Запуск фонового сервиса"""
        self.running = True
        
        logger.info("🔄 Запуск фонового индексатора...")
        
        # Фоновые задачи
        tasks = [
            self._file_scanner_loop(),
            self._hardware_monitor_loop()
        ]
        
        await asyncio.gather(*tasks)
    
    def stop(self):
        """Остановка сервиса"""
        self.running = False
        logger.info("⏹️ IndexerService остановлен")

    async def scan_applications(self):
        """Сканирование системы на наличие приложений"""
        from indexer.app_scanner import APP_SCANNER

        logger.info("🔍 Сканирование приложений...")

        try:
            # 🔥 Сканируем систему
            apps = APP_SCANNER.scan_all()

            # 🔥 Сохраняем в БД
            self.db.save_applications(apps)

            logger.info(f"✅ Найдено {len(apps)} приложений")
            return {"success": True, "count": len(apps)}

        except Exception as e:
            logger.error(f"❌ Ошибка сканирования приложений: {e}")
            return {"error": str(e)}

    async def _file_scanner_loop(self):
        """Фоновое сканирование файлов (с умными паузами)"""
        scan_interval = self.config.get('indexer', {}).get('scan_interval', 3600)  # 🔥 Увеличено с 300 до 3600 (1 час)

        while self.running:
            try:
                # Проверка производительности
                if self.perf_monitor:
                    if not self.perf_monitor.should_run_task("file_scanner", priority="low"):
                        logger.debug("⏸️ File scanner приостановлен (power_save mode)")
                        await asyncio.sleep(60)  # 🔥 Увеличено с 30 до 60
                        continue

                logger.info("🔍 Сканирование файлов...")
                await self._scan_files()

                await asyncio.sleep(scan_interval)

            except asyncio.CancelledError:
                logger.info("⏹️ Сканирование файлов остановлено (отмена)")
                break
            except Exception as e:
                logger.error(f"❌ Ошибка сканирования: {e}")
                await asyncio.sleep(120)  # 🔥 Увеличено с 60 до 120
    
    async def _scan_files(self):
        """Сканирование файлов (с проверкой нагрузки CPU)"""
        files_count = 0
        apps_count = 0
        projects_found = set()
        cpu_check_counter = 0  # 🔥 Счётчик для проверки CPU

        for drive in self.paths_to_scan:
            if not os.path.exists(drive):
                continue

            try:
                for root, dirs, files in os.walk(drive, topdown=True):
                    if not self.running:
                        break

                    # 🔥 ПРОВЕРКА CPU каждые 100 файлов
                    cpu_check_counter += 1
                    if cpu_check_counter >= 100:
                        cpu_check_counter = 0
                        if self.perf_monitor:
                            cpu_usage = self.perf_monitor._get_cpu_usage()  # 🔥 Исправлено на _get_cpu_usage()
                            if cpu_usage > 70:  # 🔥 Пауза при CPU > 70%
                                logger.debug(f"⏸️ Индексация приостановлена (CPU {cpu_usage:.1f}%)")
                                await asyncio.sleep(2)  # 🔥 Пауза 2 секунды

                    # Пропуск системных папок
                    dirs[:] = [d for d in dirs if d not in self.exclude_dirs]

                    for file in files:
                        try:
                            full_path = os.path.join(root, file)
                            name, ext = os.path.splitext(file)

                            # Индексация по расширению
                            if ext.lower() in self.extensions:
                                stat = os.stat(full_path)

                                self.db.add_file(
                                    path=full_path,
                                    name=file,
                                    extension=ext,
                                    size=stat.st_size,
                                    modified=datetime.fromtimestamp(stat.st_mtime)
                                )

                                files_count += 1

                                # Приложения
                                if ext.lower() == '.exe':
                                    self.db.add_application(
                                        name=name,
                                        path=full_path
                                    )
                                    apps_count += 1

                            # Поиск проектов (папки с кодом)
                            if any(ext.lower() in ['.py', '.js', '.cpp'] for ext in self.extensions):
                                project_path = root
                                if project_path not in projects_found:
                                    # Подсчёт файлов
                                    project_files = sum(1 for f in os.listdir(project_path) if f.endswith(tuple(self.extensions)))

                                    if project_files > 0:
                                        self.db.add_project(
                                            name=os.path.basename(project_path),
                                            path=project_path,
                                            language=self._detect_language(project_path),
                                            files_count=project_files
                                        )
                                        projects_found.add(project_path)
                        
                        except (PermissionError, FileNotFoundError):
                            continue
                        except Exception as e:
                            logger.debug(f"⚠️ Ошибка файла {full_path}: {e}")
                
            except Exception as e:
                logger.error(f"❌ Ошибка сканирования {drive}: {e}")
        
        logger.info(f"✅ Просканировано: {files_count} файлов, {apps_count} приложений, {len(projects_found)} проектов")
    
    async def _hardware_monitor_loop(self):
        """Мониторинг железа"""
        monitor_interval = self.config.get('indexer', {}).get('hardware_monitor', {}).get('interval', 10)
        
        while self.running:
            try:
                # CPU
                cpu_percent = psutil.cpu_percent(interval=1)
                
                # RAM
                mem = psutil.virtual_memory()
                ram_percent = mem.percent
                
                # GPU (через psutil - ограниченно)
                gpu_percent = 0  # Требуется pynvml для NVIDIA
                
                # Температуры (требуется additional libs)
                temps = {"note": "Требуется дополнительная библиотека"}
                
                # Лог
                self.db.add_hardware_log(cpu_percent, ram_percent, gpu_percent, temps)
                
                # Проверка на высокую нагрузку
                if cpu_percent > 80 or ram_percent > 80:
                    logger.warning(f"⚠️ Высокая нагрузка: CPU {cpu_percent}%, RAM {ram_percent}%")
                
                await asyncio.sleep(monitor_interval)
                
            except Exception as e:
                logger.error(f"❌ Ошибка мониторинга: {e}")
                await asyncio.sleep(60)
    
    def _detect_language(self, path: str) -> str:
        """Определить язык проекта"""
        extensions = {
            '.py': 'Python',
            '.js': 'JavaScript',
            '.ts': 'TypeScript',
            '.cpp': 'C++',
            '.cs': 'C#',
            '.java': 'Java',
            '.go': 'Go',
            '.rs': 'Rust'
        }
        
        try:
            files = os.listdir(path)
            
            for ext, lang in extensions.items():
                if any(f.endswith(ext) for f in files):
                    return lang
        except:
            pass
        
        return 'Unknown'


# Глобальный сервис
indexer_service: Optional[IndexerService] = None


def start_indexer(config: Dict):
    """Запустить индексатор"""
    global indexer_service
    indexer_service = IndexerService(config)
    return indexer_service


def get_indexer() -> Optional[IndexerService]:
    """Получить индексатор"""
    return indexer_service
