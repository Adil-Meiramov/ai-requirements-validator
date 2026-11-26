from typing import List
from ..models import FullReport

class MarkdownReporter:
    @staticmethod
    def generate(report: FullReport) -> str:
        p = report.passport
        s = report.summary

        lines: List[str] = []

        # 1. Заголовок
        lines.append("# Отчёт о статической проверке требований (Requirements Validation Report)")
        lines.append("> **Платформа:** SpecGuard AI (FinTech Requirements Quality Gate)")
        lines.append("> **Стандарты проверки:** ISO/IEC/IEEE 29148:2018, IEEE Std 830-1998, RFC 7231, PCI-DSS v4.0\n")

        # 2. Паспорт прогона
        lines.append("## 1. Паспорт прогона")
        lines.append("| Параметр | Значение |")
        lines.append("| :--- | :--- |")
        lines.append(f"| **Название документа** | `{p.document_name}` |")
        lines.append(f"| **Дата и время проверки** | `{p.run_date}` |")
        lines.append(f"| **Версия агента** | `{p.agent_version}` |")
        lines.append(f"| **Основная модель (Primary LLM)** | `{p.primary_model}` |")
        lines.append(f"| **Вторая модель (Secondary LLM)** | `{p.secondary_model}` |")
        lines.append(f"| **Архитектура валидатора** | `{p.consensus_mode}` |\n")

        # 3. Как агент нарезал требования
        lines.append("## 2. Реестр требований (Декомпозиция спецификации)")
        lines.append("В соответствии с разделом 6 ТЗ, агент выделил атомарные требования и сопоставил их с разделами исходного документа.\n")
        lines.append("| ID в отчёте | ID в документе | Раздел документа | Краткая формулировка / Цитата |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for req in report.registry:
            orig = req.original_id if req.original_id else "— (присвоен агентом)"
            summary_clean = req.summary.replace("\n", " ").replace("|", "\\|")
            lines.append(f"| **{req.id}** | `{orig}` | {req.section} | {summary_clean} |")
        lines.append("")

        # 4. Проверка каждого требования
        lines.append("## 3. Детальная проверка каждого требования")
        lines.append("Оценка каждого требования по критериям ISO/IEC/IEEE 29148:2018 (однозначность, проверяемость, полнота, корректность, осуществимость).\n")

        for res in report.item_results:
            orig_str = f" (`{res.original_id}`)" if res.original_id else ""
            status_emoji = "🟢 PASS" if res.status == "PASS" else ("🟡 WARN" if res.status == "WARN" else "🔴 FAIL")
            
            lines.append(f"### {res.requirement_id}{orig_str} — {status_emoji} (Оценка: {res.overall_score}/10)")
            lines.append(f"**Краткая суть:** {res.summary}\n")

            if res.criteria:
                lines.append("| Критерий качества | Статус | Балл | Обоснование | Стандарт |")
                lines.append("| :--- | :--- | :--- | :--- | :--- |")
                for c in res.criteria:
                    c_emoji = "PASS" if c.status == "PASS" else ("WARN" if c.status == "WARN" else "FAIL")
                    lines.append(f"| {c.criterion} | {c_emoji} | {c.score}/10 | {c.explanation} | {c.standard_reference} |")
                lines.append("")

            if res.defects:
                lines.append("#### Обнаруженные дефекты:")
                for d in res.defects:
                    sev_badge = "🔴 CRITICAL" if d.severity == "CRITICAL" else ("🟠 MAJOR" if d.severity == "MAJOR" else "🟡 MINOR")
                    lines.append(f"- **[{sev_badge}] {d.criterion}** ({d.standard_reference})")
                    lines.append(f"  - **Цитата:** > *\"{d.quote}\"*")
                    lines.append(f"  - **Описание дефекта:** {d.description}")
                    lines.append(f"  - **Рекомендация по исправлению:** {d.recommendation}")
                    if d.proposed_fix:
                        lines.append(f"  - **Предложенный патч (Auto-Fix):**\n```diff\n+ {d.proposed_fix}\n```")
                lines.append("")

            if res.bdd_scenarios:
                lines.append("#### Сгенерированные BDD / Gherkin тест-кейсы:")
                for bdd in res.bdd_scenarios:
                    lines.append("```gherkin")
                    lines.append(bdd)
                    lines.append("```")
                lines.append("")

            lines.append("---\n")

        # 5. Проверка всего набора требований
        lines.append("## 4. Проверка всего набора требований (Cross-Specification Audit)")
        lines.append("Анализ целостности спецификации в целом, выявление взаимных противоречий между разделами и системных архитектурных рисков.\n")

        if report.contradictions:
            lines.append("### 4.1. Матрица взаимных противоречий (Contradiction Matrix)")
            lines.append("| Требование A | Требование B | Суть конфликта | Рекомендация по согласованию |")
            lines.append("| :--- | :--- | :--- | :--- |")
            for cnt in report.contradictions:
                lines.append(f"| **{cnt.req_a_id}**<br>*\"{cnt.quote_a}\"* | **{cnt.req_b_id}**<br>*\"{cnt.quote_b}\"* | {cnt.description} | {cnt.recommendation} |")
            lines.append("")

        if report.systemic_defects:
            lines.append("### 4.2. Системные и архитектурные дефекты спецификации")
            for sd in report.systemic_defects:
                sev_badge = "🔴 CRITICAL" if sd.severity == "CRITICAL" else ("🟠 MAJOR" if sd.severity == "MAJOR" else "🟡 MINOR")
                lines.append(f"- **[{sev_badge}] {sd.criterion}** ({sd.standard_reference})")
                lines.append(f"  - **Привязка к тексту:** > *\"{sd.quote}\"*")
                lines.append(f"  - **Суть риска:** {sd.description}")
                lines.append(f"  - **Рекомендация:** {sd.recommendation}\n")

        # 6. Сводка
        lines.append("## 5. Сводка результатов проверки")
        lines.append(f"- **Всего выделено требований:** `{s.total_requirements}`")
        lines.append(f"- **Требований без замечаний (PASS):** `{s.passed_requirements}`")
        lines.append(f"- **Требований с предупреждениями (WARN):** `{s.warning_requirements}`")
        lines.append(f"- **Требований с критическими дефектами (FAIL):** `{s.failed_requirements}`")
        lines.append(f"- **Суммарно обнаружено дефектов:** `{s.total_defects}`")
        lines.append(f"  - 🔴 Критических (Critical): `{s.critical_defects}`")
        lines.append(f"  - 🟠 Существенных (Major): `{s.major_defects}`")
        lines.append(f"  - 🟡 Незначительных (Minor): `{s.minor_defects}`")
        lines.append(f"- **Индекс качества требований (Requirements Quality Index, RQI):** `{s.rqi_score}%`\n")

        # 7. Итог
        lines.append("## 6. Итоговый вердикт (Go / No-Go Decision)")
        lines.append(f"### Вердикт: {s.verdict}\n")
        lines.append(f"**Обоснование:** {s.go_no_go_reasoning}\n")

        lines.append("### Что исправить в первую очередь (Top Priority Action Items):")
        for fix in s.top_priority_fixes:
            lines.append(f"- {fix}")
        lines.append("\n---\n*Отчёт сформирован автоматически мультиагентным комплексом SpecGuard AI.*")

        return "\n".join(lines)


class HTMLReporter:
    @staticmethod
    def generate(report: FullReport) -> str:
        """
        Генерирует автономный интерактивный HTML-дашборд с адаптивной версткой.
        """
        p = report.passport
        s = report.summary

        rqi_color = "#ef4444" if s.rqi_score < 60 else ("#f59e0b" if s.rqi_score < 85 else "#10b981")
        verdict_badge_class = "danger" if s.critical_defects > 0 else "success"

        html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SpecGuard AI — Отчёт о проверке требований: {p.document_name}</title>
    <style>
        :root {{
            --bg: #0f172a;
            --card-bg: #1e293b;
            --text: #f8fafc;
            --text-muted: #94a3b8;
            --accent: #3b82f6;
            --danger: #ef4444;
            --warning: #f59e0b;
            --success: #10b981;
            --border: #334155;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: var(--bg);
            color: var(--text);
            margin: 0;
            padding: 24px;
            line-height: 1.5;
        }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        header {{
            display: flex; justify-content: space-between; align-items: center;
            border-bottom: 1px solid var(--border); padding-bottom: 20px; margin-bottom: 24px;
        }}
        h1 {{ margin: 0 0 8px 0; font-size: 24px; }}
        .subtitle {{ color: var(--text-muted); font-size: 14px; }}
        .badge {{
            padding: 4px 12px; border-radius: 9999px; font-weight: bold; font-size: 12px; display: inline-block;
        }}
        .badge-danger {{ background: rgba(239, 68, 68, 0.2); color: var(--danger); border: 1px solid var(--danger); }}
        .badge-warning {{ background: rgba(245, 158, 11, 0.2); color: var(--warning); border: 1px solid var(--warning); }}
        .badge-success {{ background: rgba(16, 185, 129, 0.2); color: var(--success); border: 1px solid var(--success); }}
        .stats-grid {{
            display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px;
        }}
        .stat-card {{
            background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; padding: 16px;
        }}
        .stat-val {{ font-size: 28px; font-weight: bold; margin-top: 4px; }}
        .card {{
            background: var(--card-bg); border: 1px solid var(--border); border-radius: 8px; padding: 20px; margin-bottom: 24px;
        }}
        table {{
            width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 14px;
        }}
        th, td {{
            text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border);
        }}
        th {{ background: rgba(255, 255, 255, 0.05); color: var(--text-muted); }}
        .quote {{
            background: rgba(0, 0, 0, 0.3); border-left: 3px solid var(--accent); padding: 8px 12px; margin: 8px 0; font-style: italic; color: #cbd5e1;
        }}
        .diff {{
            background: #092e20; color: #4ade80; padding: 8px 12px; border-radius: 4px; font-family: monospace; font-size: 13px; margin: 6px 0;
        }}
        .btn {{
            background: var(--accent); color: white; border: none; padding: 8px 16px; border-radius: 6px; cursor: pointer; font-weight: 500;
        }}
        @media print {{
            body {{ background: white; color: black; }}
            .card, .stat-card {{ border: 1px solid #ccc; background: white; color: black; }}
            .quote {{ background: #f1f5f9; color: black; border-left-color: #0284c7; }}
            .btn {{ display: none; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1>🛡️ SpecGuard AI — Отчёт валидации требований</h1>
                <div class="subtitle">Документ: <strong>{p.document_name}</strong> | Дата: {p.run_date} | Версия: {p.agent_version}</div>
            </div>
            <div>
                <button class="btn" onclick="window.print()">🖨️ Экспорт в PDF</button>
            </div>
        </header>

        <div class="stats-grid">
            <div class="stat-card">
                <div class="subtitle">Индекс качества (RQI)</div>
                <div class="stat-val" style="color: {rqi_color}">{s.rqi_score}%</div>
            </div>
            <div class="stat-card">
                <div class="subtitle">Всего требований</div>
                <div class="stat-val">{s.total_requirements}</div>
            </div>
            <div class="stat-card">
                <div class="subtitle">Критических дефектов</div>
                <div class="stat-val" style="color: var(--danger)">{s.critical_defects}</div>
            </div>
            <div class="stat-card">
                <div class="subtitle">Итоговый вердикт</div>
                <div style="margin-top: 8px;"><span class="badge badge-{verdict_badge_class}">{s.verdict}</span></div>
            </div>
        </div>

        <div class="card">
            <h2>🚨 Приоритетные действия (Top Action Items)</h2>
            <p style="color: #cbd5e1;">{s.go_no_go_reasoning}</p>
            <ul>
                {"".join(f"<li>{fix}</li>" for fix in s.top_priority_fixes)}
            </ul>
        </div>

        <div class="card">
            <h2>⚔️ Матрица взаимных противоречий (Cross-Spec Contradictions)</h2>
            <table>
                <thead>
                    <tr><th>Требование A</th><th>Требование B</th><th>Суть противоречия</th><th>Рекомендация</th></tr>
                </thead>
                <tbody>
                    {"".join(f"<tr><td><b>{c.req_a_id}</b><div class='quote'>{c.quote_a}</div></td><td><b>{c.req_b_id}</b><div class='quote'>{c.quote_b}</div></td><td>{c.description}</td><td>{c.recommendation}</td></tr>" for c in report.contradictions)}
                </tbody>
            </table>
        </div>

        <div class="card">
            <h2>📋 Детальный реестр требований и выявленные дефекты</h2>
            <table>
                <thead>
                    <tr><th>ID</th><th>Исходный ID</th><th>Раздел</th><th>Статус</th><th>Оценка</th><th>Дефекты и рекомендации</th></tr>
                </thead>
                <tbody>
                    {"".join(f"<tr><td><b>{r.requirement_id}</b></td><td><code>{r.original_id or '—'}</code></td><td>{r.summary}</td><td><span class='badge badge-{'success' if r.status=='PASS' else ('warning' if r.status=='WARN' else 'danger')}'>{r.status}</span></td><td>{r.overall_score}/10</td><td>" + 
                    "".join(f"<div style='margin-bottom:8px;'><span class='badge badge-{'danger' if d.severity=='CRITICAL' else 'warning'}'>{d.severity}</span> <b>{d.criterion}</b>: {d.description}<div class='quote'>«{d.quote}»</div>" + (f"<div class='diff'>Auto-Fix: {d.proposed_fix}</div>" if d.proposed_fix else "") + "</div>" for d in r.defects) + 
                    "</td></tr>" for r in report.item_results)}
                </tbody>
            </table>
        </div>
    </div>
</body>
</html>
"""
        return html
