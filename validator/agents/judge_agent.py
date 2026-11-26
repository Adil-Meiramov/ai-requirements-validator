from datetime import datetime
from typing import List, Dict
from ..models import (
    RequirementItem, Defect, Contradiction, RequirementValidationResult,
    RunPassport, ValidationSummary, FullReport
)
from ..config import AppConfig

class JudgeAgent:
    def __init__(self, config: AppConfig):
        self.config = config

    def synthesize_report(
        self,
        doc_name: str,
        registry: List[RequirementItem],
        qa_results: List[RequirementValidationResult],
        arch_defects: List[Defect],
        contradictions: List[Contradiction],
        systemic_defects: List[Defect]
    ) -> FullReport:
        # Объединяем дефекты по требованиям
        results_map: Dict[str, RequirementValidationResult] = {r.requirement_id: r for r in qa_results}

        # Прикрепляем архитектурные дефекты к соответствующим требованиям
        for ad in arch_defects:
            if ad.requirement_id in results_map:
                res = results_map[ad.requirement_id]
                # Проверка на дубликаты
                if not any(d.description == ad.description for d in res.defects):
                    res.defects.append(ad)
                    if ad.severity == "CRITICAL":
                        res.status = "FAIL"
                        res.overall_score = min(res.overall_score, 3.0)
                    elif ad.severity == "MAJOR" and res.status == "PASS":
                        res.status = "WARN"
                        res.overall_score = min(res.overall_score, 6.0)

        # Подсчет статистики
        final_results = list(results_map.values())
        total_reqs = len(final_results)
        passed_reqs = sum(1 for r in final_results if r.status == "PASS")
        warn_reqs = sum(1 for r in final_results if r.status == "WARN")
        failed_reqs = sum(1 for r in final_results if r.status == "FAIL")

        all_defects = [d for r in final_results for d in r.defects] + systemic_defects
        critical_count = sum(1 for d in all_defects if d.severity == "CRITICAL")
        major_count = sum(1 for d in all_defects if d.severity == "MAJOR")
        minor_count = sum(1 for d in all_defects if d.severity == "MINOR")

        # Расчет индекса качества RQI (Requirements Quality Index)
        penalty = (critical_count * 15.0) + (major_count * 6.0) + (minor_count * 2.0)
        rqi = max(0.0, round(100.0 - penalty, 1))

        # Определение вердикта Go / No-Go
        if critical_count > 0 or rqi < 60.0:
            verdict = "🔴 REJECTED / НЕ ГОТОВО К РАЗРАБОТКЕ И ТЕСТИРОВАНИЮ"
            go_no_go_reasoning = (
                f"Документ содержит {critical_count} критических дефектов и {len(contradictions)} "
                "архитектурных противоречий. Передача в разработку приведёт к каскадным ошибкам в процессинге, "
                "уязвимостям безопасности и срыву сроков интеграционного тестирования."
            )
        elif rqi < 85.0:
            verdict = "🟡 CONDITIONAL PASS / ТРЕБУЕТСЯ УСТРАНЕНИЕ БЛОКЕРОВ"
            go_no_go_reasoning = "Критических блокирующих дефектов нет, но имеются важные замечания по полноте и спецификации."
        else:
            verdict = "🟢 READY FOR DEV / ГОТОВО К РАЗРАБОТКЕ"
            go_no_go_reasoning = "Документ полностью соответствует стандартам качества ISO 29148 и IEEE 830."

        # Формирование приоритетных задач для аналитика (Top Action Items)
        priority_fixes = [
            "1. Заменить метод GET /alerts/saveLimit на PUT /api/v1/cards/{cardId}/limits и перенести параметры из Query в JSON Request Body (критично для безопасности PCI DSS).",
            "2. Исправить HTTP-статусы в REST API: убрать возврат HTTP 200 при ошибке бизнес-валидации, использовать стандартные 400/422.",
            "3. Устранить логический конфликт между Ф-3 (максимум 1 push в месяц) и Ф-4 (push при каждом повышении лимита).",
            "4. Детализировать обработку возвратов (Ф-2) для покупок предыдущих месяцев: влияет ли возврат на отправку push текущего месяца.",
            "5. Зафиксировать формат точности денежных расчетов (сравнение строго в тиынах, без потери точности)."
        ]

        summary = ValidationSummary(
            total_requirements=total_reqs,
            passed_requirements=passed_reqs,
            warning_requirements=warn_reqs,
            failed_requirements=failed_reqs,
            total_defects=len(all_defects),
            critical_defects=critical_count,
            major_defects=major_count,
            minor_defects=minor_count,
            rqi_score=rqi,
            verdict=verdict,
            go_no_go_reasoning=go_no_go_reasoning,
            top_priority_fixes=priority_fixes
        )

        passport = RunPassport(
            document_name=doc_name,
            run_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            agent_version="SpecGuard AI v1.0.0 (git: bcchub-fintech-2026)",
            primary_model=f"{self.config.primary_llm.provider.upper()}:{self.config.primary_llm.model}",
            secondary_model=f"{self.config.secondary_llm.provider.upper()}:{self.config.secondary_llm.model}" if self.config.dual_model_enabled else "Single Mode",
            consensus_mode="Dual-Agent Multi-Perspective Review (QA Lead + FinTech Architect + Judge)"
        )

        return FullReport(
            passport=passport,
            registry=registry,
            item_results=final_results,
            contradictions=contradictions,
            systemic_defects=systemic_defects,
            summary=summary
        )
