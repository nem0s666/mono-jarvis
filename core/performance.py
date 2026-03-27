"""
MONO Jarvis v3.0 - Performance Monitor
Умный мониторинг ресурсов с гистерезисом и усреднением
"""
import asyncio
import psutil
import time
from typing import Dict, List, Optional
from collections import deque
from loguru import logger


class PerformanceMonitor:
    """
    Монитор производительности с умными паузами.
    
    Особенности:
    • Гистерезис (5-10 сек задержка перед изменением режима)
    • Усреднение показателей (скользящее среднее)
    • Автоматическая приостановка задач
    """
    
    def __init__(self, config: Dict):
        self.config = config
        
        # Лимиты из конфига
        opt_config = config.get('optimization', {}).get('resource_limits', {})
        self.max_ram_mb = opt_config.get('max_ram_mb', 2048)
        self.max_gpu_memory_mb = opt_config.get('max_gpu_memory_mb', 3072)
        self.max_cpu_percent = opt_config.get('max_cpu_percent', 80)
        
        perf_config = config.get('performance', {})
        self.max_gpu_percent = perf_config.get('max_gpu_percent', 90)
        self.pause_on_high_load = perf_config.get('pause_on_high_load', True)
        
        # Гистерезис (настройки)
        self.hysteresis_seconds = perf_config.get('hysteresis_seconds', 10)
        self.average_window = perf_config.get('average_window', 5)  # 5 замеров
        
        # Скользящие средние
        self.cpu_history: deque = deque(maxlen=self.average_window)
        self.ram_history: deque = deque(maxlen=self.average_window)
        self.gpu_history: deque = deque(maxlen=self.average_window)
        
        # Состояние
        self.high_load_start: Optional[float] = None
        self.current_mode = "normal"  # "normal" или "power_save"
        self.last_mode_change: float = 0
        
        # Задачи
        self.paused_tasks: List[str] = []
        
        logger.info("⚡ PerformanceMonitor инициализирован")
    
    def _get_cpu_usage(self) -> float:
        """Получить CPU usage (усреднённый)"""
        cpu = psutil.cpu_percent(interval=0.5)
        self.cpu_history.append(cpu)
        
        if len(self.cpu_history) >= self.average_window:
            return sum(self.cpu_history) / len(self.cpu_history)
        return cpu
    
    def _get_ram_usage_mb(self) -> float:
        """Получить RAM usage (усреднённый)"""
        mem = psutil.virtual_memory()
        ram_mb = (mem.total - mem.available) / (1024 * 1024)
        self.ram_history.append(ram_mb)
        
        if len(self.ram_history) >= self.average_window:
            return sum(self.ram_history) / len(self.ram_history)
        return ram_mb
    
    def _get_gpu_usage(self) -> float:
        """
        Получить GPU usage.
        Примечание: psutil не поддерживает GPU, нужен nvidia-ml-py для NVIDIA
        """
        # Пытаемся получить через nvidia-ml-py
        try:
            from pynvml import nvmlInit, nvmlDeviceGetHandleByIndex, nvmlDeviceGetUtilizationRates, nvmlShutdown
            nvmlInit()
            handle = nvmlDeviceGetHandleByIndex(0)
            gpu = nvmlDeviceGetUtilizationRates(handle).gpu
            nvmlShutdown()

            self.gpu_history.append(gpu)

            if len(self.gpu_history) >= self.average_window:
                return sum(self.gpu_history) / len(self.gpu_history)
            return gpu

        except ImportError:
            logger.debug("⚠️ nvidia-ml-py не установлен, GPU мониторинг недоступен")
            return 0
        except Exception as e:
            logger.debug(f"⚠️ Ошибка GPU мониторинга: {e}")
            return 0
    
    def check_load(self) -> Dict:
        """
        Проверить нагрузку и вернуть состояние.
        
        Returns:
            {
                "mode": "normal" | "power_save",
                "cpu": float,
                "ram": float,
                "gpu": float,
                "paused_tasks": List[str],
                "reason": str (если mode changed)
            }
        """
        cpu = self._get_cpu_usage()
        ram = self._get_ram_usage_mb()
        gpu = self._get_gpu_usage()
        
        # Проверка на высокую нагрузку
        is_high_load = (
            cpu > self.max_cpu_percent or
            ram > self.max_ram_mb * 1024 or  # psutil в байтах
            gpu > self.max_gpu_percent
        )
        
        current_time = time.time()
        result = {
            "mode": self.current_mode,
            "cpu": cpu,
            "ram": ram / 1024,  # MB
            "gpu": gpu,
            "paused_tasks": self.paused_tasks.copy(),
            "reason": ""
        }
        
        # Логика с гистерезисом
        if is_high_load:
            # Начало высокой нагрузки
            if self.high_load_start is None:
                self.high_load_start = current_time
                logger.info(f"⚠️ Высокая нагрузка обнаружена: CPU {cpu:.1f}%, RAM {ram/1024:.1f}MB, GPU {gpu:.1f}%")
            
            # Проверка длительности (гистерезис)
            load_duration = current_time - self.high_load_start
            
            if load_duration >= self.hysteresis_seconds:
                # Пора переключаться в power_save
                if self.current_mode == "normal" and self.pause_on_high_load:
                    self.current_mode = "power_save"
                    self.last_mode_change = current_time
                    result["mode"] = "power_save"
                    result["reason"] = f"Высокая нагрузка {load_duration:.1f}сек"
                    
                    logger.warning("🐢 Переключение в режим экономии (power_save)")
                    logger.warning(f"   CPU: {cpu:.1f}% (лимит {self.max_cpu_percent}%)")
                    logger.warning(f"   RAM: {ram/1024:.1f}MB (лимит {self.max_ram_mb}MB)")
                    logger.warning(f"   GPU: {gpu:.1f}% (лимит {self.max_gpu_percent}%)")
        
        else:
            # Нагрузка упала
            self.high_load_start = None
            
            # Проверка можно ли вернуться в normal
            if self.current_mode == "power_save":
                time_in_save = current_time - self.last_mode_change
                
                # Ждём немного перед возвратом (гистерезис)
                if time_in_save >= self.hysteresis_seconds:
                    self.current_mode = "normal"
                    result["mode"] = "normal"
                    result["reason"] = f"Нагрузка упала, прошло {time_in_save:.1f}сек"
                    
                    logger.info("✅ Возврат в нормальный режим (normal)")
                    
                    # Возвращаем задачи
                    if self.paused_tasks:
                        logger.info(f"🔄 Возвращаем задачи: {', '.join(self.paused_tasks)}")
                        self.paused_tasks.clear()
        
        return result
    
    def pause_task(self, task_name: str):
        """Приостановить задачу"""
        if task_name not in self.paused_tasks:
            self.paused_tasks.append(task_name)
            logger.info(f"⏸️ Приостановлена задача: {task_name}")
    
    def resume_task(self, task_name: str):
        """Возобновить задачу"""
        if task_name in self.paused_tasks:
            self.paused_tasks.remove(task_name)
            logger.info(f"▶️ Возобновлена задача: {task_name}")
    
    def is_task_paused(self, task_name: str) -> bool:
        """Проверить приостановлена ли задача"""
        return task_name in self.paused_tasks
    
    def should_run_task(self, task_name: str, priority: str = "normal") -> bool:
        """
        Should task run based on mode and priority.
        
        Args:
            task_name: Name of the task
            priority: "critical", "normal", or "low"
        
        Returns:
            True if task should run
        """
        # Критические задачи всегда выполняются
        if priority == "critical":
            return True
        
        # В нормальном режиме все задачи выполняются
        if self.current_mode == "normal":
            return True
        
        # В power_save: низкий приоритет приостанавливается
        if priority == "low":
            self.pause_task(task_name)
            return False
        
        return True
    
    def get_status(self) -> Dict:
        """Получить полный статус"""
        load = self.check_load()
        
        return {
            "mode": self.current_mode,
            "cpu_percent": load["cpu"],
            "ram_mb": load["ram"],
            "gpu_percent": load["gpu"],
            "paused_tasks": self.paused_tasks,
            "high_load_timer": time.time() - self.high_load_start if self.high_load_start else 0,
            "limits": {
                "max_cpu": self.max_cpu_percent,
                "max_ram": self.max_ram_mb,
                "max_gpu": self.max_gpu_percent
            }
        }


# Глобальный монитор
performance_monitor: Optional[PerformanceMonitor] = None


def init_performance_monitor(config: Dict) -> PerformanceMonitor:
    """Инициализировать монитор"""
    global performance_monitor
    performance_monitor = PerformanceMonitor(config)
    return performance_monitor


def get_performance_monitor() -> Optional[PerformanceMonitor]:
    """Получить монитор"""
    return performance_monitor
