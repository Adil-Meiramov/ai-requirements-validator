import re
from typing import List
from .models import RequirementItem

def extract_requirements(doc_text: str) -> List[RequirementItem]:
    """
    Разбирает текст ТЗ на атомарные требования с привязкой к разделам и цитатам.
    Поддерживает как явную нумерацию (Ф-1, Ф-2, пункты списков), так и неструктурированные блоки.
    """
    items: List[RequirementItem] = []
    current_section = "Введение"
    lines = doc_text.splitlines()
    
    i = 0
    item_counter = 1

    # Регулярные выражения для поиска заголовков и разделов
    header_pattern = re.compile(r'^(#{1,4})\s+(.+)$')
    # Маркеры явных требований: "Ф-1.", "1.", "* **Ф-1.**", etc.
    explicit_req_pattern = re.compile(r'^\s*[\*\-]?\s*\**([Ф\w\-]+[\.\)]?)\**\s*(.+)$')

    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        # Проверка на заголовок раздела
        h_match = header_pattern.match(line)
        if h_match:
            current_section = h_match.group(2).strip()
            i += 1
            continue

        # Специальная обработка явных функциональных требований (* **Ф-1.** ...)
        f_match = re.match(r'^\s*[\*\-]?\s*\**([ФF]\-?\d+[\.\:]?)\**\s*(.+)$', line, re.IGNORECASE)
        if f_match:
            orig_id = f_match.group(1).rstrip('.:')
            text = f_match.group(2).strip()
            
            # Если текст продолжается на следующих строках
            j = i + 1
            while j < len(lines) and lines[j].strip() and not lines[j].strip().startswith(('*', '-', '#')):
                text += " " + lines[j].strip()
                j += 1
            i = j

            req_id = f"REQ-{item_counter:03d}"
            item_counter += 1
            items.append(RequirementItem(
                id=req_id,
                original_id=orig_id,
                section=current_section,
                text=text,
                summary=text[:100] + ("..." if len(text) > 100 else ""),
                req_type="functional"
            ))
            continue

        # Обработка нефункциональных требований, требований к данным, интеграции
        if any(keyword in current_section.lower() for keyword in ["нефункциональные", "данным", "интеграции", "дизайн", "bpmn", "sequence", "тестированию"]):
            # Собираем блок текста раздела
            block_lines = [line]
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith('#'):
                if lines[j].strip():
                    block_lines.append(lines[j].strip())
                j += 1
            i = j
            block_text = " ".join(block_lines)

            req_id = f"REQ-{item_counter:03d}"
            item_counter += 1
            
            req_type = "non_functional" if "нефункциональные" in current_section.lower() else \
                       "data_model" if "данным" in current_section.lower() else \
                       "process" if any(k in current_section.lower() for k in ["bpmn", "sequence", "дизайн"]) else \
                       "testing" if "тестированию" in current_section.lower() else "integration"

            orig_label = "НФТ" if req_type == "non_functional" else \
                         "DATA" if req_type == "data_model" else \
                         "INT" if req_type == "integration" else None

            items.append(RequirementItem(
                id=req_id,
                original_id=orig_label,
                section=current_section,
                text=block_text,
                summary=f"[{current_section}] {block_text[:80]}...",
                req_type=req_type
            ))
            continue

        # Обработка REST API параметров и логики
        if "rest" in current_section.lower() or "параметры" in current_section.lower() or "логика" in current_section.lower() or "ответ" in current_section.lower() or "статусы" in current_section.lower():
            # Если это нумерованный пункт логики
            num_match = re.match(r'^(\d+)[\.\)]\s+(.+)$', line)
            if num_match:
                orig_id = f"API-LOGIC-{num_match.group(1)}"
                text = num_match.group(2).strip()
                req_id = f"REQ-{item_counter:03d}"
                item_counter += 1
                items.append(RequirementItem(
                    id=req_id,
                    original_id=orig_id,
                    section=current_section,
                    text=text,
                    summary=f"Логика API: {text[:80]}",
                    req_type="api_contract"
                ))
                i += 1
                continue

            # Если это блок описания метода или схемы
            if any(k in line.lower() for k in ["rest type", "request url", "curl", "content-type", "request body", "query-параметры"]):
                block_lines = [line]
                j = i + 1
                while j < len(lines) and not lines[j].strip().startswith('#') and j - i < 15:
                    if lines[j].strip():
                        block_lines.append(lines[j].strip())
                    j += 1
                i = j
                block_text = "\n".join(block_lines)
                req_id = f"REQ-{item_counter:03d}"
                item_counter += 1
                items.append(RequirementItem(
                    id=req_id,
                    original_id="API-SPEC",
                    section=current_section,
                    text=block_text,
                    summary=f"Спецификация API: {line[:60]}",
                    req_type="api_contract"
                ))
                continue

        # Если строка содержит статус код типа "200. Successful" или "403."
        status_match = re.match(r'^\**(\d{3})\.?\**\s*(.*)$', line)
        if status_match and "статус" in current_section.lower():
            code = status_match.group(1)
            desc = status_match.group(2)
            # Захватим пример ответа json
            block_lines = [line]
            j = i + 1
            while j < len(lines) and not re.match(r'^\**(\d{3})\.?\**', lines[j].strip()) and not lines[j].strip().startswith('#'):
                if lines[j].strip():
                    block_lines.append(lines[j].strip())
                j += 1
            i = j
            block_text = "\n".join(block_lines)
            req_id = f"REQ-{item_counter:03d}"
            item_counter += 1
            items.append(RequirementItem(
                id=req_id,
                original_id=f"HTTP-{code}",
                section=current_section,
                text=block_text,
                summary=f"HTTP Статус {code}: {desc[:60]}",
                req_type="api_contract"
            ))
            continue

        i += 1

    # Если документ специфичный и эвристика дала мало элементов, нарезаем по абзацам
    if len(items) < 3:
        paragraphs = [p.strip() for p in doc_text.split("\n\n") if len(p.strip()) > 30 and not p.strip().startswith('#')]
        for idx, p in enumerate(paragraphs):
            items.append(RequirementItem(
                id=f"REQ-{idx+1:03d}",
                original_id=f"P-{idx+1}",
                section="Общие требования",
                text=p,
                summary=p[:80] + "...",
                req_type="functional"
            ))

    return items
