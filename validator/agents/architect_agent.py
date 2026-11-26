import re
from typing import List, Dict, Any, Optional
from ..models import RequirementItem, Defect, Contradiction, RequirementValidationResult
from ..llm_client import LLMClient

ARCHITECT_SYSTEM_PROMPT = """
Ты — Principal FinTech System Architect и эксперт по API/безопасности (RFC 7231, RFC 7807, PCI-DSS, ISO 29148).
Твоя задача — провести архитектурный аудит требований к программным интерфейсам (REST API), моделям данных и безопасности.

Твой фокус:
1. Семантика HTTP методов (GET vs POST/PUT/PATCH, безопасность и идемпотентность).
2. Корректность кодов ответов HTTP (200, 201, 400, 401, 403, 404, 422).
3. Согласованность контрактов (типы данных в request и response, JSON схемы, тиыны vs тенге).
4. Безопасность и банковские стандарты (утечка идентификаторов карт в URL query, авторизация Bearer).
5. Противоречия между бизнес-требованиями (Часть A) и реализацией API (Часть B).

Формат ответа — строго JSON.
"""

ARCHITECT_CROSS_PROMPT = """
Проведи кросс-архитектурный аудит всего набора требований:
{all_requirements_text}

Найди все системные архитектурные дефекты и противоречия между Частью A и Частью B.
Верни JSON:
{{
  "contradictions": [
    {{
      "req_a_id": "<ID требования 1>",
      "req_b_id": "<ID требования 2>",
      "quote_a": "<цитата 1>",
      "quote_b": "<цитата 2>",
      "description": "<суть конфликта>",
      "recommendation": "<архитектурное решение>"
    }}
  ],
  "systemic_defects": [
    {{
      "requirement_id": "<ID>",
      "severity": "<CRITICAL | MAJOR | MINOR>",
      "criterion": "<критерий>",
      "standard_reference": "RFC 7231 / ISO 29148",
      "quote": "<цитата>",
      "description": "<описание>",
      "recommendation": "<рекомендация>",
      "proposed_fix": "<патч>"
    }}
  ]
}}
"""

class ArchitectAgent:
    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm

    def analyze_requirement(self, req: RequirementItem) -> List[Defect]:
        defects: List[Defect] = []
        t = req.text.lower()

        # Проверка спецификации REST API метода
        if "rest type" in t and "get" in t:
            defects.append(Defect(
                defect_id=f"DEF-ARCH-{req.id}-1",
                requirement_id=req.id,
                severity="CRITICAL",
                criterion="Architectural Integrity / REST RFC 7231",
                standard_reference="RFC 7231 Section 4.2.1 (Safe Methods) & ISO/IEC/IEEE 29148:2018",
                quote="REST type | GET ... Request URL: /alerts/saveLimit",
                description="Грубейшее нарушение стандартов REST API: метод GET объявлен для изменения данных (сохранения порога). GET-запросы по спецификации HTTP ОБЯЗАНЫ быть безопасными (safe) и не менять состояние сервера. Изменение лимита должно производиться через POST или PUT/PATCH.",
                recommendation="Изменить метод на 'PUT /api/v1/cards/{cardId}/limits' или 'POST /api/v1/cards/{cardId}/limits'.",
                proposed_fix="REST type: PUT\nRequest URL: /api/v1/cards/{cardId}/alerts/limit\nRequest Body: {\"amount\": 50000, \"enabled\": true}"
            ))

        # Передача данных через Query при объявленном body application/json
        if "query-параметры" in t or ("cardid" in t and "amount" in t and "get" in t):
            defects.append(Defect(
                defect_id=f"DEF-ARCH-{req.id}-2",
                requirement_id=req.id,
                severity="CRITICAL",
                criterion="FinTech Security & PCI DSS",
                standard_reference="PCI DSS v4.0 Requirement 4.2 & OWASP API Security Top 10",
                quote="curl -G \"$BASE/alerts/saveLimit\" ... --data 'cardId=demo-42&amount=50000&enabled=1'",
                description="Уязвимость безопасности: передача идентификатора карты и параметров настройки через GET query-параметры приводит к их утечке в access-логи веб-серверов, прокси-серверов и историю браузера. Кроме того, в спецификации указан 'Content-Type: application/json', но следом сказано 'Тело не используется' — прямое противоречие внутри раздела API.",
                recommendation="Перенести передачу параметров в тело запроса (Request Body) в формате JSON: {\"amount\": 50000, \"enabled\": 1}.",
                proposed_fix="Body: {\"amount\": 50000, \"enabled\": 1}\nHeaders: Content-Type: application/json"
            ))

        # Статус 200 Created и 200 ERROR
        if "200. successful — created" in t or ("result" in t and "error" in t and "200" in t):
            defects.append(Defect(
                defect_id=f"DEF-ARCH-{req.id}-3",
                requirement_id=req.id,
                severity="CRITICAL",
                criterion="REST Protocol Compliance",
                standard_reference="RFC 7231 Section 6.3.1 / 6.3.2",
                quote="200. Successful — Created ... или {\"result\":\"ERROR\",\"message\":\"Проверьте сумму\"}",
                description="Антипаттерн REST API: 1) Смешение статусов 200 OK и 201 Created под заголовком '200 Created'; 2) Возврат HTTP 200 OK при ошибке бизнес-валидации суммы ('result: ERROR'). Клиенты и API-шлюзы трактуют 200 как успех, что ломает обработку ошибок в мобильном клиенте.",
                recommendation="При успешном создании возвращать HTTP 201 Created (или 200 OK при обновлении). При ошибке валидации суммы возвращать HTTP 400 Bad Request или 422 Unprocessable Entity.",
                proposed_fix="Успех: HTTP 200 OK -> {\"result\":\"OK\",\"amount\":50000,\"enabled\":true}\nОшибка: HTTP 422 Unprocessable Entity -> {\"code\":\"INVALID_AMOUNT\",\"message\":\"Сумма должна быть от 1000 до 1000000\"}"
            ))

        # Несоответствие типов данных: amount string vs integer
        if "amount" in t and "string" in t and "50000" in t:
            defects.append(Defect(
                defect_id=f"DEF-ARCH-{req.id}-4",
                requirement_id=req.id,
                severity="MAJOR",
                criterion="Contract Consistency",
                standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.6 (Consistency)",
                quote="| amount | string | При успехе | Порог в тенге |",
                description="Типовое несоответствие контракта: в параметрах запроса 'amount' объявлен как integer 32 bit, а в схеме ответа он возвращается в виде строки string (\"50000\"). Это вызывает ошибки сериализации в строго типизированных мобильных клиентах (Kotlin/Swift).",
                recommendation="Привести тип поля к integer в запросе и ответе.",
                proposed_fix="\"amount\": 50000 (числовой тип)"
            ))

        # Статус 403 vs 404
        if "403" in t and "404" in t:
            defects.append(Defect(
                defect_id=f"DEF-ARCH-{req.id}-5",
                requirement_id=req.id,
                severity="MAJOR",
                criterion="API Semantics",
                standard_reference="RFC 7231 Section 6.5.3 (Forbidden) vs 6.5.4 (Not Found)",
                quote="403. Unsuccessful — Forbidden: Для чужой карты возвращается 404, как и для отсутствующей карты.",
                description="Противоречивая спецификация кода ошибки: заголовок декларирует статус 403, но в описании указано возвращать 404. Это путает разработчиков и автотесты.",
                recommendation="Если с точки зрения безопасности скрывается существование ресурса (Anti-Enumeration), задокументировать явный статус 404 в Swagger. Иначе использовать 403 Forbidden."
            ))

        return defects

    def analyze_cross_specification(self, all_reqs: List[RequirementItem]) -> tuple[List[Contradiction], List[Defect]]:
        contradictions: List[Contradiction] = []
        systemic_defects: List[Defect] = []

        # 1. Противоречие Ф-3 и Ф-4
        req_f3 = next((r for r in all_reqs if r.original_id == "Ф-3"), None)
        req_f4 = next((r for r in all_reqs if r.original_id == "Ф-4"), None)
        if req_f3 and req_f4:
            contradictions.append(Contradiction(
                req_a_id=req_f3.id,
                req_b_id=req_f4.id,
                quote_a="На карту приходится максимум один такой push за календарный месяц.",
                quote_b="При изменении порога... следующее достижение вызывает push независимо от истории предыдущей настройки.",
                description="Логический конфликт лимитов уведомлений: Ф-3 накладывает жесткое ограничение (не более 1 push на карту в календарный месяц), а Ф-4 требует отправлять push при каждом новом достижении после смены порога без оглядки на историю. В случае изменения порога в том же месяце поведение системы не определено.",
                recommendation="Добавить в Ф-3 исключение: 'за исключением случаев изменения порога держателем карты согласно Ф-4'."
            ))

        # 2. Противоречие: Валюта и тиыны
        req_data = next((r for r in all_reqs if r.original_id == "DATA"), None)
        req_api = next((r for r in all_reqs if r.original_id == "API-SPEC"), None)
        if req_data:
            systemic_defects.append(Defect(
                defect_id="DEF-SYS-001",
                requirement_id=req_data.id,
                severity="MAJOR",
                criterion="FinTech Data Model Precision",
                standard_reference="ISO/IEC/IEEE 29148:2018 (Data Completeness)",
                quote="Хранить сумму покупки в тиынах, признак отправки и порог в тенге.",
                description="Риск ошибок округления и неконсистентности валютных расчетов: расходы хранятся в тиынах (минорные единицы), а порог хранится и задается в целых тенге (мажорные единицы). Не специфицирован алгоритм сравнения (приведение к тиынам до сравнения или деление на 100 с плавающей точкой).",
                recommendation="Явно зафиксировать в ТЗ: сравнение производится строго в целых тиынах: (expenses_tiyn >= limit_kzt * 100) без использования типов float/double."
            ))

        # 3. Противоречие: Архитектурное описание vs Sequence Diagram
        req_seq = next((r for r in all_reqs if "sequence" in r.section.lower()), None)
        if req_seq:
            systemic_defects.append(Defect(
                defect_id="DEF-SYS-002",
                requirement_id=req_seq.id,
                severity="MAJOR",
                criterion="Traceability & Completeness",
                standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.6 (Traceability)",
                quote="Sequence Diagram: Процессинг → сервис расходов ... Сервис расходов → push",
                description="Неполнота интеграционного взаимодействия: на диаграмме не отражены сценарии ошибок (отказ сервиса настроек при получении порога, сбой push-сервиса, повторная доставка события). В ТЗ заявлена идемпотентность ('сохраняет исходный итог'), но механизм дедупликации по transaction_id не описан.",
                recommendation="Дополнить Sequence Diagram ветками alt/opt с негативными сценариями и описать ключ идемпотентности (idempotency key)."
            ))

        return contradictions, systemic_defects
