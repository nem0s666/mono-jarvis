"""
MONO Jarvis v3.0 - Indexer Tools
Поиск файлов, мониторинг железа
"""
import os
import sqlite3
import psutil
import asyncio
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from tools.base import BaseTool


class SearchFilesTool(BaseTool):
    """Поиск файлов по системе"""

    name = "search_files"
    description = "Поиск файлов по имени, расширению или пути"
    category = "indexer"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["поиск файлов", "search files", "найди файл", "поиск", "где файл", "file search"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "найди файл", "plan": {"tool": "search_files", "params": {"query": ""}}},
        {"request": "поиск файлов", "plan": {"tool": "search_files", "params": {"query": ""}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Поисковый запрос (имя файла, расширение, часть пути)"
            },
            "extensions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Фильтр по расширениям: ['.exe', '.py', '.txt']"
            },
            "drive": {
                "type": "string",
                "description": "Диск для поиска: 'C', 'D', 'all'"
            },
            "limit": {
                "type": "integer",
                "description": "Максимум результатов (по умолчанию 20)"
            }
        },
        "required": ["query"]
    }
    
    async def execute(
        self,
        query: str,
        extensions: Optional[List[str]] = None,
        drive: str = "all",
        limit: int = 50
    ) -> Dict:
        """Поиск файлов"""
        try:
            results = []
            query_lower = query.lower()
            
            # 🔥 НОРМАЛИЗАЦИЯ: убираем пробелы и подчеркивания для сравнения
            query_normalized = query_lower.replace(' ', '').replace('_', '')

            # Диски для поиска
            drives = []
            if drive == "all":
                drives = [f"{d}:\\" for d in 'CDEFGH' if os.path.exists(f"{d}:\\")]
            else:
                drives = [f"{drive}:\\"]

            await self._log(f"🔍 Поиск: '{query}' (нормализовано: '{query_normalized}')")

            # Поиск
            for d in drives:
                if len(results) >= limit:
                    break

                try:
                    searched_folders = 0
                    for root, dirs, files in os.walk(d, topdown=True):
                        if len(results) >= limit:
                            break

                        # Пропуск системных папок
                        dirs[:] = [d for d in dirs if d not in ['Windows', 'Program Files', '$Recycle.Bin', 'System Volume Information']]
                        searched_folders += 1

                        for file in files:
                            file_lower = file.lower()
                            file_name_no_ext = os.path.splitext(file_lower)[0]
                            file_normalized = file_name_no_ext.replace(' ', '').replace('_', '')

                            # 🔥 ПРОВЕРКА 1: Точное совпадение
                            if query_lower in file_lower:
                                # Проверка расширения
                                if extensions:
                                    file_ext = os.path.splitext(file)[1].lower()
                                    if file_ext not in extensions:
                                        continue

                                full_path = os.path.join(root, file)
                                results.append({
                                    "name": file,
                                    "path": full_path,
                                    "size": os.path.getsize(full_path) if os.path.exists(full_path) else 0,
                                    "modified": datetime.fromtimestamp(os.path.getmtime(full_path)).isoformat() if os.path.exists(full_path) else None
                                })
                                continue

                            # 🔥 ПРОВЕРКА 2: Нормализованное совпадение
                            if query_normalized in file_normalized:
                                if extensions:
                                    file_ext = os.path.splitext(file)[1].lower()
                                    if file_ext not in extensions:
                                        continue

                                full_path = os.path.join(root, file)
                                results.append({
                                    "name": file,
                                    "path": full_path,
                                    "size": os.path.getsize(full_path) if os.path.exists(full_path) else 0,
                                    "modified": datetime.fromtimestamp(os.path.getmtime(full_path)).isoformat() if os.path.exists(full_path) else None
                                })

                    await self._log(f"   Проверено папок на {d}: {searched_folders}")

                except PermissionError:
                    continue
                except Exception as e:
                    await self._log(f"Ошибка при поиске в {d}: {e}", "warning")

            await self._log(f"✅ Найдено {len(results)} файлов")

            return {
                "success": True,
                "count": len(results),
                "files": results[:limit],
                "query": query
            }

        except Exception as e:
            await self._log(f"Ошибка поиска: {e}", "error")
            return {"error": str(e)}


class GetHardwareInfoTool(BaseTool):
    """Информация о железе"""

    name = "get_hardware_info"
    description = "Получить информацию о железе (CPU, GPU, RAM, диски)"
    category = "indexer"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["железо", "hardware info", "характеристики пк", "инфо о железе", "компьютер", "cpu gpu ram"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "покажи характеристики пк", "plan": {"tool": "get_hardware_info", "params": {}}},
        {"request": "информация о железе", "plan": {"tool": "get_hardware_info", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {
            "component": {
                "type": "string",
                "description": "Компонент: 'all', 'cpu', 'gpu', 'ram', 'disk', 'temps'"
            }
        },
        "required": []
    }
    
    async def execute(self, component: str = "all") -> Dict:
        """Информация о железе"""
        try:
            info = {}
            
            if component in ["all", "cpu"]:
                info["cpu"] = {
                    "name": psutil.cpu_freq().current if psutil.cpu_freq() else "N/A",
                    "cores": psutil.cpu_count(logical=False),
                    "threads": psutil.cpu_count(logical=True),
                    "usage": psutil.cpu_percent(interval=1)
                }
            
            if component in ["all", "ram"]:
                mem = psutil.virtual_memory()
                info["ram"] = {
                    "total": f"{mem.total / (1024**3):.1f} GB",
                    "available": f"{mem.available / (1024**3):.1f} GB",
                    "usage": f"{mem.percent}%"
                }
            
            if component in ["all", "disk"]:
                disks = []
                for partition in psutil.disk_partitions():
                    try:
                        usage = psutil.disk_usage(partition.mountpoint)
                        disks.append({
                            "device": partition.device,
                            "mountpoint": partition.mountpoint,
                            "total": f"{usage.total / (1024**3):.1f} GB",
                            "used": f"{usage.used / (1024**3):.1f} GB",
                            "free": f"{usage.free / (1024**3):.1f} GB",
                            "usage": f"{usage.percent}%"
                        })
                    except:
                        continue
                info["disk"] = disks
            
            if component in ["all", "gpu"]:
                # GPU через psutil (ограниченная информация)
                try:
                    import subprocess
                    result = subprocess.run(['wmic', 'path', 'win32_VideoController', 'get', 'name'], 
                                          capture_output=True, text=True)
                    gpu_name = result.stdout.strip().split('\n')[1] if result.stdout else "N/A"
                    info["gpu"] = {"name": gpu_name.strip()}
                except:
                    info["gpu"] = {"name": "N/A"}
            
            if component in ["all", "temps"]:
                # Температуры (требует wmi или pypsm)
                info["temps"] = {"note": "Требуется дополнительная библиотека"}
            
            await self._log(f"Информация о железе получена")
            return info
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


class GetSystemInfoTool(BaseTool):
    """Общая информация о системе"""

    name = "get_system_info"
    description = "Получить общую информацию о системе (OS, версия, uptime)"
    category = "indexer"

    # 🔥 Ключевые слова для фильтрации
    keywords = ["система", "system info", "информация о системе", "ос", "windows info", "uptime"]

    # 🔥 Примеры для промпта
    examples = [
        {"request": "информация о системе", "plan": {"tool": "get_system_info", "params": {}}},
        {"request": "покажи систему", "plan": {"tool": "get_system_info", "params": {}}},
    ]

    parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }
    
    async def execute(self) -> Dict:
        """Информация о системе"""
        try:
            import platform
            
            boot_time = datetime.fromtimestamp(psutil.boot_time())
            uptime = datetime.now() - boot_time
            
            info = {
                "os": platform.system(),
                "os_version": platform.version(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "python_version": platform.python_version(),
                "boot_time": boot_time.isoformat(),
                "uptime": str(uptime).split('.')[0]
            }
            
            await self._log(f"Информация о системе получена")
            return info
            
        except Exception as e:
            await self._log(f"Ошибка: {e}", "error")
            return {"error": str(e)}


# Экспорт всех tools
INDEXER_TOOLS = [
    SearchFilesTool,
    GetHardwareInfoTool,
    GetSystemInfoTool,
]
