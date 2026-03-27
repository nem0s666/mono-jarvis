"""
MONO Jarvis v3.0 - Application Scanner
Сканирование установленных приложений и игр
"""
import os
import re
from pathlib import Path
from typing import Dict, List, Optional
from loguru import logger

try:
    import winreg
    WINREG_AVAILABLE = True
except ImportError:
    WINREG_AVAILABLE = False
    logger.warning("⚠️ winreg недоступен (только Windows)")

try:
    import winshell
    WINSHELL_AVAILABLE = True
except ImportError:
    WINSHELL_AVAILABLE = False
    logger.warning("⚠️ winshell не установлен: pip install winshell")


class ApplicationScanner:
    """Сканер приложений"""
    
    # 🔥 ЧЁРНЫЙ СПИСОК — не индексировать (только имена файлов)
    BLACKLIST_NAMES = [
        'uninstall', 'setup', 'installer', 'update', 'updater',
        'msiexec', 'rundll32', 'cmd', 'powershell', 'pwsh',
        'dll', 'sys', 'drv',
        # 🔥 Redist компоненты (мусор)
        'directx', 'dotnet', 'dotnetfx', 'vcredist', 'javasetup',
        # 🔥 Компоненты
        'skypeserver', 'ocpubmgr', 'lync',
        # 🔥 Лаунчеры (не приложения)
        'steamwebhelper', 'discordupdate', 'epicgameslauncher',
    ]
    
    # 🔥 РУССКИЕ АЛИАСЫ (для поиска)
    RU_ALIASES = {
        'дискорд': 'discord',
        'диск': 'discord',
        'телега': 'telegram',
        'телеграм': 'telegram',
        'стим': 'steam',
        'хром': 'chrome',
        'браузер': 'chrome',
        'питон': 'python',
        'пайтон': 'python',
        'винрар': 'winrar',
        'блендер': 'blender',
        'обс': 'obs',
        'фл студио': 'fl studio',
        'капкат': 'capcut',
        'роблокс': 'roblox',
        'танки': 'мир танков',
        'леста': 'lesta',
    }
    
    # 🔥 ПАПККИ ДЛЯ ИСКЛЮЧЕНИЯ (полный путь)
    EXCLUDE_FOLDERS = [
        'windows\\winsxs',
        'program files\\windowsapps',
        'programdata\\package cache',
        'programdata\\microsoft\\visualstudio',
        'microsoft visual studio',
        'windows kits',
        'microsoft edge\\application',
        'microsoft edgecore',
        'microsoft edgewebview',
        'nvidia corporation\\downloader',
        '$recycle.bin',
        'system volume information',
        'perflogs',
        '\\temp\\',
        '\\tmp\\',
    ]
    
    # 🔥 БЕЛЫЙ СПИСОК — индексировать всегда (пользовательские приложения)
    WHITELIST = [
        'chrome', 'firefox', 'edge', 'opera', 'brave',
        'discord', 'telegram', 'whatsapp', 'skype', 'teams',
        'notepad', 'vscode', 'sublime', 'atom', 'cursor',
        'steamapps', # Игры Steam
        # 🔥 Игры
        'roblox', 'valorant', 'fortnite', 'minecraft', 'beamng',
        # 🔥 Приложения
        'photoshop', 'illustrator', 'premiere', 'after effects',
        'blender', 'unity', 'unreal', 'godot',
        'spotify', 'vlc', 'mpc', 'foobar',
        'winrar', '7-zip', '7zip',
        'obs', 'streamlabs',
        'epic games', 'steam', 'origin', 'uplay',
        'fl studio', 'ableton', 'cubase',
        'capcut', 'davinci',
        # 🔥 Системные приложения Windows
        'notepad', 'calc', 'explorer', 'taskmgr', 'cmd', 'powershell',
        'mspaint', 'snippingtool', 'calculator', 'wordpad',
    ]
    
    def __init__(self):
        self.apps_found = []
    
    def _should_exclude_path(self, path: str) -> bool:
        """Проверить, нужно ли исключить путь"""
        path_lower = path.lower()
        
        for exclude in self.EXCLUDE_FOLDERS:
            if exclude in path_lower:
                return True
        
        return False
    
    def _should_skip(self, name: str, path: str = "") -> bool:
        """Проверить, нужно ли пропускать приложение"""
        name_lower = name.lower()
        path_lower = path.lower() if path else ""
        
        # 🔥 Проверяем путь на исключение
        if self._should_exclude_path(path_lower):
            return True
        
        # 🔥 Белый список — всегда индексируем
        for wl in self.WHITELIST:
            if wl in name_lower or wl in path_lower:
                return False
        
        # 🔥 Чёрный список имён — пропускаем
        for bl in self.BLACKLIST_NAMES:
            if bl in name_lower:
                return True
        
        # 🔥 Пропускаем системные приложения Microsoft
        if 'microsoft' in path_lower and 'office' in path_lower:
            return True
        
        # 🔥 Пропускаем всё в Program Files кроме белого списка
        if 'program files' in path_lower:
            # Если нет в белом списке — пропускаем
            return True
        
        # Всё остальное индексируем
        return False
    
    def _normalize_name(self, name: str) -> str:
        """Нормализовать имя приложения"""
        # Убираем .exe, версии, лишние пробелы
        name = re.sub(r'\.exe$', '', name, flags=re.IGNORECASE)
        name = re.sub(r'\s*\([^)]*\)', '', name)  # (x64), (32-bit)
        name = re.sub(r'\s*\[.*?\]', '', name)  # [Portable]
        name = re.sub(r'\s+', ' ', name).strip()
        return name
    
    def scan_registry(self) -> List[Dict]:
        """Сканирование реестра Windows"""
        if not WINREG_AVAILABLE:
            logger.warning("⚠️ winreg недоступен")
            return []
        
        apps = []
        
        # 🔥 Разделы реестра для 64-битных и 32-битных программ
        reg_paths = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        ]
        
        for hkey, subkey in reg_paths:
            try:
                with winreg.OpenKey(hkey, subkey) as key:
                    i = 0
                    while True:
                        try:
                            app_name = winreg.EnumKey(key, i)
                            
                            with winreg.OpenKey(key, app_name) as subkey2:
                                try:
                                    path, _ = winreg.QueryValueEx(subkey2, "")
                                    if path and path.lower().endswith('.exe') and os.path.exists(path):
                                        # Получаем издателя и версию (если есть)
                                        try:
                                            publisher, _ = winreg.QueryValueEx(subkey2, "Publisher")
                                        except:
                                            publisher = ""
                                        
                                        try:
                                            version, _ = winreg.QueryValueEx(subkey2, "ProductVersion")
                                        except:
                                            version = ""
                                        
                                        normalized_name = self._normalize_name(app_name)
                                        
                                        # 🔥 Если это Update.exe — ищем основной .exe рядом
                                        if 'update.exe' in path.lower():
                                            # Ищем основную папку приложения
                                            base_folder = os.path.dirname(path)
                                            # 🔥 Сначала пробуем найти по имени приложения
                                            app_exe = os.path.join(base_folder, normalized_name + '.exe')
                                            if os.path.exists(app_exe):
                                                path = app_exe
                                            else:
                                                # Ищем любой .exe кроме update/installer
                                                for f in os.listdir(base_folder):
                                                    if f.lower().endswith('.exe') and 'update' not in f.lower() and 'installer' not in f.lower():
                                                        # Нашли основной .exe
                                                        path = os.path.join(base_folder, f)
                                                        break
                                        
                                        if not self._should_skip(normalized_name, path):
                                            apps.append({
                                                "name": normalized_name,
                                                "path": path,
                                                "publisher": publisher,
                                                "version": version,
                                                "source": "registry"
                                            })
                                except WindowsError:
                                    pass
                            
                            i += 1
                        except WindowsError:
                            break
            except FileNotFoundError:
                continue
        
        logger.info(f"✅ Реестр: найдено {len(apps)} приложений")
        return apps
    
    def scan_shortcuts(self) -> List[Dict]:
        """Сканирование ярлыков (.lnk)"""
        apps = []
        
        # 🔥 Пути к меню "Пуск" и рабочему столу
        shortcuts_paths = []
        
        # Пробуем winshell если доступен
        try:
            import winshell
            shortcuts_paths.extend([
                os.path.join(winshell.folder('startmenu'), 'Programs'),
                os.path.join(winshell.folder('common startmenu'), 'Programs'),
                os.path.join(winshell.folder('desktop')),
            ])
        except Exception as e:
            # Fallback на ручные пути
            appdata = os.environ.get('APPDATA', '')
            programdata = os.environ.get('PROGRAMDATA', '')
            userprofile = os.environ.get('USERPROFILE', '')
            
            if appdata:
                shortcuts_paths.append(os.path.join(appdata, 'Microsoft', 'Windows', 'Start Menu', 'Programs'))
            if programdata:
                shortcuts_paths.append(os.path.join(programdata, 'Microsoft', 'Windows', 'Start Menu', 'Programs'))
            if userprofile:
                shortcuts_paths.append(os.path.join(userprofile, 'Desktop'))
        
        # 🔥 Сканируем ярлыки
        try:
            from win32com.client import Dispatch
            
            for folder in shortcuts_paths:
                if not os.path.exists(folder):
                    continue

                for root, dirs, files in os.walk(folder):
                    for file in files:
                        if file.endswith('.lnk'):
                            try:
                                shortcut_path = os.path.join(root, file)
                                shell = Dispatch("WScript.Shell")
                                shortcut = shell.CreateShortCut(shortcut_path)
                                target = shortcut.Targetpath

                                if target and target.lower().endswith('.exe') and os.path.exists(target):
                                    app_name = os.path.splitext(file)[0]
                                    normalized_name = self._normalize_name(app_name)
                                    
                                    # 🔥 Если это Update.exe — ищем основной .exe рядом
                                    if 'update.exe' in target.lower():
                                        # Ищем основную папку приложения
                                        base_folder = os.path.dirname(target)
                                        for f in os.listdir(base_folder):
                                            if f.lower().endswith('.exe') and 'update' not in f.lower() and 'installer' not in f.lower():
                                                # Нашли основной .exe
                                                target = os.path.join(base_folder, f)
                                                break
                                    
                                    if not self._should_skip(normalized_name, target):
                                        apps.append({
                                            "name": normalized_name,
                                            "path": target,
                                            "publisher": "",
                                            "version": "",
                                            "source": "shortcut"
                                        })
                            except Exception as e:
                                continue
        except Exception as e:
            logger.debug(f"⚠️ Ошибка сканирования ярлыков: {e}")

        logger.info(f"✅ Ярлыки: найдено {len(apps)} приложений")
        return apps
    
    def scan_system_apps(self) -> List[Dict]:
        """Сканирование системных приложений Windows (System32)"""
        apps = []
        system32_path = r"C:\Windows\System32"

        if not os.path.exists(system32_path):
            return apps

        # 🔥 Список системных приложений для индексации
        system_apps = {
            'notepad.exe': 'Блокнот',
            'calc.exe': 'Калькулятор',
            'explorer.exe': 'Проводник',
            'taskmgr.exe': 'Диспетчер задач',
            'cmd.exe': 'Командная строка',
            'powershell.exe': 'PowerShell',
            'mspaint.exe': 'Paint',
            'wordpad.exe': 'WordPad',
            'snippingtool.exe': 'Ножницы',
            'osk.exe': 'Экранная клавиатура',
            'magnify.exe': 'Лупа',
            'narrator.exe': 'Экранный диктор',
        }

        for exe_name, display_name in system_apps.items():
            exe_path = os.path.join(system32_path, exe_name)
            if os.path.exists(exe_path):
                apps.append({
                    "name": display_name,
                    "path": exe_path,
                    "publisher": "Microsoft Windows",
                    "version": "",
                    "source": "system32"
                })

        logger.info(f"✅ Системные приложения: найдено {len(apps)} приложений")
        return apps

    def scan_steam_games(self) -> List[Dict]:
        """Сканирование игр Steam"""
        apps = []
        
        # 🔥 Steam хранит библиотеки в steamapps/libraryfolders.vdf
        steam_paths = [
            r"C:\Program Files (x86)\Steam\steamapps",
            os.path.expandvars(r"%PROGRAMFILES(X86)%\Steam\steamapps"),
        ]
        
        # 🔥 Ищем установки Steam на других дисках
        for letter in 'DEFGHIJKLMNOPQRSTUVWXYZ':
            drive_path = f"{letter}:\\Steam\\steamapps"
            if os.path.exists(drive_path):
                steam_paths.append(drive_path)
        
        for steam_path in steam_paths:
            if not os.path.exists(steam_path):
                continue
            
            try:
                # 🔥 Читаем libraryfolders.vdf для поиска всех библиотек
                library_file = os.path.join(steam_path, "libraryfolders.vdf")
                if os.path.exists(library_file):
                    # Парсим VDF (упрощённо)
                    with open(library_file, 'r', encoding='utf-8') as f:
                        content = f.read()
                        # Ищем пути к библиотекам
                        for match in re.finditer(r'"path"\s*"([^"]+)"', content):
                            lib_path = match.group(1)
                            steamapps_path = os.path.join(lib_path, "steamapps")
                            if os.path.exists(steamapps_path):
                                steam_paths.append(steamapps_path)
            except:
                pass
            
            # 🔥 Ищем игры (appmanifest_*.acf)
            for appmanifest in Path(steam_path).glob("appmanifest_*.acf"):
                try:
                    with open(appmanifest, 'r', encoding='utf-8') as f:
                        content = f.read()
                        
                        # Парсим ACF файл
                        name_match = re.search(r'"name"\s*"([^"]+)"', content)
                        installdir_match = re.search(r'"installdir"\s*"([^"]+)"', content)
                        
                        if name_match:
                            game_name = name_match.group(1)
                            game_dir = installdir_match.group(1) if installdir_match else ""
                            
                            # 🔥 Ищем .exe файл игры
                            game_exe = ""
                            if game_dir:
                                game_path = os.path.join(steam_path, "common", game_dir)
                                if os.path.exists(game_path):
                                    for exe in Path(game_path).glob("*.exe"):
                                        if not self._should_skip(exe.name):
                                            game_exe = str(exe)
                                            break
                            
                            if game_exe:
                                if not self._should_skip(game_name, game_exe):
                                    apps.append({
                                        "name": self._normalize_name(game_name),
                                    "path": game_exe,
                                    "publisher": "Steam",
                                    "version": "",
                                    "source": "steam"
                                })
                except:
                    continue
        
        logger.info(f"✅ Steam: найдено {len(apps)} игр")
        return apps
    
    def scan_program_files(self) -> List[Dict]:
        """Сканирование Program Files (медленно, используем как fallback)"""
        apps = []
        
        folders = [
            os.environ.get('PROGRAMFILES', 'C:\\Program Files'),
            os.environ.get('PROGRAMFILES(X86)', 'C:\\Program Files (x86)'),
            os.path.expanduser('~\\AppData\\Local\\Programs'),
        ]
        
        for folder in folders:
            if not os.path.exists(folder):
                continue
            
            try:
                for root, dirs, files in os.walk(folder):
                    # 🔥 Пропускаем глубокие папки (оптимизация)
                    depth = root.count(os.sep) - folder.count(os.sep)
                    if depth > 3:
                        continue
                    
                    for file in files:
                        if file.lower().endswith('.exe'):
                            exe_path = os.path.join(root, file)
                            
                            # 🔥 Проверяем путь на исключение
                            if self._should_exclude_path(exe_path):
                                continue
                            
                            # 🔥 Проверяем чёрный список
                            if self._should_skip(file, exe_path):
                                continue
                            
                            # 🔥 Проверяем что это не системный файл
                            if folder in exe_path and 'Windows' not in exe_path:
                                apps.append({
                                    "name": self._normalize_name(file),
                                    "path": exe_path,
                                    "publisher": "",
                                    "version": "",
                                    "source": "program_files"
                                })
            except PermissionError:
                continue
        
        logger.info(f"✅ Program Files: найдено {len(apps)} приложений")
        return apps
    
    def scan_all(self) -> List[Dict]:
        """Полное сканирование системы"""
        all_apps = []

        # 🔥 ПРИОРИТЕТЫ: быстро → медленно
        # 1. Реестр
        all_apps.extend(self.scan_registry())

        # 2. Ярлыки
        all_apps.extend(self.scan_shortcuts())

        # 3. Системные приложения Windows (System32)
        all_apps.extend(self.scan_system_apps())

        # 4. Steam игры
        all_apps.extend(self.scan_steam_games())

        # 🔥 Дедупликация по пути
        seen_paths = set()
        unique_apps = []
        for app in all_apps:
            if app['path'] not in seen_paths:
                seen_paths.add(app['path'])
                unique_apps.append(app)
        
        logger.info(f"📊 Всего найдено: {len(unique_apps)} уникальных приложений")
        return unique_apps


# Экспорт
APP_SCANNER = ApplicationScanner()
