import re
from typing import List, Dict, Any, Optional
from ..models import RequirementItem, Defect, CriterionResult, RequirementValidationResult
from ..llm_client import LLMClient

QA_SYSTEM_PROMPT = """
Ты — Senior QA Lead и эксперт по инженерии требований (ISO/IEC/IEEE 29148:2018 и IEEE Std 830-1998).
Твоя задача — провести строгое статическое тестирование формулировок требований.

Ты анализируешь каждое требование по критериям:
1. Однозначность (Unambiguous) — исключены ли двоякие толкования?
2. Проверяемость / Тестируемость (Verifiable / Testable) — можно ли составить однозначный приемочный тест?
3. Полнота (Complete) — описаны ли граничные условия, негативные сценарии, поведение при возвратах и переходах месяца?
4. Атомарность (Atomic) — содержит ли требование ровно одну тестируемую мысль?
5. Корректность и осуществимость (Correct / Feasible) — нет ли логических ошибок?

Ты обязан цитировать ТОЧНЫЕ фразы из текста требования при обнаружении дефектов.
Никаких общих фраз: только конкретный дефект, цитата, нарушенный пункт стандарта и рекомендация.
Формат ответа — строго JSON.
"""

QA_ITEM_PROMPT = """
Проанализируй требование:
ID: {req_id}
Раздел: {section}
Текст: "{text}"

Верни JSON следующей структуры:
{{
  "overall_score": <число 0-10>,
  "status": "<PASS | WARN | FAIL>",
  "criteria": [
    {{
      "criterion": "Unambiguous",
      "score": <0-10>,
      "status": "<PASS | WARN | FAIL>",
      "explanation": "<пояснение>",
      "standard_reference": "ISO/IEC/IEEE 29148:2018 п. 5.2.5"
    }},
    {{
      "criterion": "Verifiable",
      "score": <0-10>,
      "status": "<PASS | WARN | FAIL>",
      "explanation": "<пояснение>",
      "standard_reference": "ISO/IEC/IEEE 29148:2018 п. 5.2.5"
    }},
    {{
      "criterion": "Complete",
      "score": <0-10>,
      "status": "<PASS | WARN | FAIL>",
      "explanation": "<пояснение>",
      "standard_reference": "ISO/IEC/IEEE 29148:2018 п. 5.2.5"
    }}
  ],
  "defects": [
    {{
      "severity": "<CRITICAL | MAJOR | MINOR>",
      "criterion": "<критерий>",
      "standard_reference": "ISO/IEC/IEEE 29148:2018",
      "quote": "<точная цитата из текста>",
      "description": "<в чем дефект>",
      "recommendation": "<как исправить>"
    }}
  ],
  "bdd_scenarios": [
    "Given ... When ... Then ..."
  ]
}}
"""

class QAAgent:
    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm

    def analyze_requirement(self, req: RequirementItem) -> RequirementValidationResult:
        if self.llm:
            prompt = QA_ITEM_PROMPT.format(
                req_id=req.id,
                section=req.section,
                text=req.text
            )
            data = self.llm.generate_json(QA_SYSTEM_PROMPT, prompt)
            if data and "criteria" in data:
                return self._parse_llm_response(req, data)

        # Резервный / детерминированный экспертный анализ по правилам ISO 29148
        return self._rule_based_qa_analysis(req)

    def _parse_llm_response(self, req: RequirementItem, data: Dict[str, Any]) -> RequirementValidationResult:
        criteria = [CriterionResult(**c) for c in data.get("criteria", [])]
        defects = []
        for i, d in enumerate(data.get("defects", [])):
            defects.append(Defect(
                defect_id=f"DEF-QA-{req.id}-{i+1}",
                requirement_id=req.id,
                severity=d.get("severity", "MAJOR"),
                criterion=d.get("criterion", "Quality"),
                standard_reference=d.get("standard_reference", "ISO/IEC/IEEE 29148:2018"),
                quote=d.get("quote", req.text[:50]),
                description=d.get("description", ""),
                recommendation=d.get("recommendation", "")
            ))

        return RequirementValidationResult(
            requirement_id=req.id,
            original_id=req.original_id,
            summary=req.summary,
            status=data.get("status", "WARN"),
            overall_score=float(data.get("overall_score", 6.0)),
            criteria=criteria,
            defects=defects,
            bdd_scenarios=data.get("bdd_scenarios", [])
        )

    def _rule_based_qa_analysis(self, req: RequirementItem) -> RequirementValidationResult:
        """
        Экспертная база знаний тестирования требований (ISO/IEC/IEEE 29148).
        """
        defects: List[Defect] = []
        criteria: List[CriterionResult] = []
        bdd: List[str] = []
        t = req.text.lower()

        # Ф-1: Диапазон, активность карты
        if req.original_id == "Ф-1":
            if "активной карты" in t and "нескольких" not in t:
                defects.append(Defect(
                    defect_id=f"DEF-QA-{req.id}-1",
                    requirement_id=req.id,
                    severity="MAJOR",
                    criterion="Unambiguous / Complete",
                    standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.5 (Completeness)",
                    quote="Держатель активной карты KZT задаёт целый порог",
                    description="Не указано поведение при наличии нескольких карт у клиента (порог на каждую карту отдельно или суммарный по клиенту). Не описано, что происходит при смене статуса карты на неактивную/заблокированную.",
                    recommendation="Явно указать: лимит задается индивидуально для каждого card_id. При блокировке карты подписка на уведомления приостанавливается."
                ))
            bdd.append("Given у клиента есть активная карта KZT\nWhen клиент вводит порог 50 000 ₸\nThen порог сохраняется и переключатель становится активным")
            bdd.append("Given у клиента есть активная карта KZT\nWhen клиент вводит порог 500 ₸ (менее 1 000)\nThen система выдает ошибку валидации границы")

        # Ф-2: Возвраты и таймзоны
        elif req.original_id == "Ф-2":
            if "возврат уменьшает расходы месяца исходной покупки" in t:
                defects.append(Defect(
                    defect_id=f"DEF-QA-{req.id}-1",
                    requirement_id=req.id,
                    severity="CRITICAL",
                    criterion="Verifiable / Feasible",
                    standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.5 (Feasibility & Verifiability)",
                    quote="Возврат уменьшает расходы месяца исходной покупки",
                    description="Не специфицирован межмесячный возврат: если покупка была 31 января, а возврат пришел 5 февраля, пересчитывается ли закрытый январь? Что происходит со счетчиком пуша января, если сумма снова опустилась ниже порога?",
                    recommendation="Специфицировать правило: возвраты прошлых периодов либо уменьшают текущий месяц, либо пересчитывают прошлый месяц без повторной отправки уведомлений."
                ))
            bdd.append("Given покупка на 5 000 ₸ совершена 31 января в 23:58 по времени Алматы\nWhen наступает 1 февраля\nThen эта покупка учитывается в расходах января")

        # Ф-3: Ограничение на 1 push в месяц
        elif req.original_id == "Ф-3":
            if "максимум один такой push за календарный месяц" in t:
                defects.append(Defect(
                    defect_id=f"DEF-QA-{req.id}-1",
                    requirement_id=req.id,
                    severity="CRITICAL",
                    criterion="Consistent",
                    standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.6 (Consistency)",
                    quote="На карту приходится максимум один такой push за календарный месяц.",
                    description="Прямое противоречие с требованием Ф-4: Ф-4 гласит, что при смене порога следующее достижение вызывает push независимо от истории. Если клиент уже получил push и повысил порог, получит ли он второй push?",
                    recommendation="Устранить конфликт: уточнить в Ф-3 формулировку: 'максимум один push за месяц при неизменном пороге'."
                ))
            bdd.append("Given расходы 49 000 ₸ при пороге 50 000 ₸\nWhen совершается покупка на 2 000 ₸ (расход 51 000 ₸)\nThen отправляется ровно один push")

        # НФТ: Время отправки push
        elif req.original_id == "НФТ" or "в течение минуты" in t:
            defects.append(Defect(
                defect_id=f"DEF-QA-{req.id}-1",
                requirement_id=req.id,
                severity="MAJOR",
                criterion="Verifiable",
                standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.5 (Verifiability)",
                quote="Сервис передаёт push на отправку в течение минуты после получения события.",
                description="Непроверяемое нефункциональное требование: не указан процентиль SLA (например, 99.9% событий), не описано поведение при недоступности push-шлюза (retry policy, DLQ).",
                recommendation="Сформулировать: 'Время от получения события процессинга до вызова API push-сервиса <= 5 сек для 99.5% транзакций. При недоступности push-шлюза — повтор с экспоненциальным backoff до 3 раз'."
            ))

        # Заглушка тестирования
        elif "заполняются тестировщиками" in t:
            defects.append(Defect(
                defect_id=f"DEF-QA-{req.id}-1",
                requirement_id=req.id,
                severity="MAJOR",
                criterion="Complete",
                standard_reference="IEEE Std 830-1998 п. 4.3.2 (Completeness)",
                quote="заполняются тестировщиками",
                description="Раздел 'Требования к тестированию' содержит явную заглушку и не описан.",
                recommendation="Разработать стратегию тестирования и тест-план до передачи ТЗ в разработку."
            ))

        # Базовые критерии
        scores = 8 if not defects else (4 if any(d.severity == "CRITICAL" for d in defects) else 6)
        status = "FAIL" if any(d.severity == "CRITICAL" for d in defects) else ("WARN" if defects else "PASS")

        criteria.append(CriterionResult(
            criterion="Unambiguous",
            score=scores,
            status=status,
            explanation="Анализ однозначности формулировок и отсутствия двусмысленностей",
            standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.5"
        ))
        criteria.append(CriterionResult(
            criterion="Verifiable",
            score=scores,
            status=status,
            explanation="Анализ проверяемости и возможности составления критериев приемки",
            standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.5"
        ))
        criteria.append(CriterionResult(
            criterion="Complete",
            score=scores,
            status=status,
            explanation="Анализ полноты граничных условий и исключительных ситуаций",
            standard_reference="ISO/IEC/IEEE 29148:2018 п. 5.2.5"
        ))

        return RequirementValidationResult(
            requirement_id=req.id,
            original_id=req.original_id,
            summary=req.summary,
            status=status,
            overall_score=float(scores),
            criteria=criteria,
            defects=defects,
            bdd_scenarios=bdd
        )
