# tracking saves
_save_context: dict = {}

def set_file_saved(window_title: str):
    """Отметить файл как сохранённый"""
    # Нормализуем заголовок (убираем звёздочку несохранённого файла)
    normalized_title = window_title.lstrip('*').strip()
    _save_context[normalized_title] = {
        'saved': True,
        'timestamp': __import__('time').time()
    }

def is_file_saved(window_title: str) -> bool:
    """Проверить, был ли файл сохранён"""
    # Нормализуем заголовок (убираем звёздочку несохранённого файла)
    normalized_title = window_title.lstrip('*').strip()
    if normalized_title not in _save_context:
        return False
    return _save_context[normalized_title].get('saved', False)

def clear_save_context(window_title: str):
    """Очистить контекст сохранения"""
    normalized_title = window_title.lstrip('*').strip()
    if normalized_title in _save_context:
        del _save_context[normalized_title]
