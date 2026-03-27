# tracking modifications
_file_modified_context: dict = {}

def set_file_modified(title: str):
    # Нормализуем заголовок (убираем звёздочку несохранённого файла)
    normalized_title = title.lstrip('*').strip()
    _file_modified_context[normalized_title] = True

def is_file_modified(title: str) -> bool:
    # Нормализуем заголовок (убираем звёздочку несохранённого файла)
    normalized_title = title.lstrip('*').strip()
    return _file_modified_context.get(normalized_title, False)
