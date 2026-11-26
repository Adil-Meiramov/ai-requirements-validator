import os
import sys
import argparse
import json
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from validator.config import load_config
from validator.loader import load_document
from validator.extractor import extract_requirements
from validator.llm_client import LLMClient
from validator.agents.qa_agent import QAAgent
from validator.agents.architect_agent import ArchitectAgent
from validator.agents.judge_agent import JudgeAgent
from validator.generator.reporter import MarkdownReporter, HTMLReporter

console = Console()

def main():
    parser = argparse.ArgumentParser(
        description="SpecGuard AI — Мультиагентный валидатор требований для FinTech и банковских систем",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    parser.add_argument("input_path", nargs="?", default="docs/requirements.md", help="Путь к исходному файлу требований (.md, .txt, .pdf)")
    parser.add_argument("output_path", nargs="?", default="reports/requirements_validation_report.md", help="Путь для сохранения отчёта Markdown (.md)")
    parser.add_argument("--html", default=None, help="Путь для сохранения интерактивного HTML отчёта")
    parser.add_argument("--json", default=None, help="Путь для сохранения машиночитаемого JSON отчёта")

    args = parser.parse_args()

    input_file = Path(args.input_path)
    output_file = Path(args.output_path)

    console.print(Panel.fit(
        "[bold cyan]🛡️ SpecGuard AI — FinTech Requirements Quality Gate[/bold cyan]\n"
        "[dim]Статическая верификация ТЗ по стандартам ISO/IEC/IEEE 29148:2018 и IEEE 830-1998[/dim]",
        border_style="cyan"
    ))

    if not input_file.exists():
        console.print(f"[bold red]Ошибка:[/bold red] Файл требований не найден: {input_file}")
        sys.exit(1)

    # 1. Загрузка конфигурации
    config = load_config()
    primary_client = LLMClient(config.primary_llm) if config.primary_llm.api_key else None
    sec_client = LLMClient(config.secondary_llm) if (config.dual_model_enabled and config.secondary_llm.api_key) else primary_client

    console.print(f"[green]✔[/green] Конфигурация загружена: Модель [bold]{config.primary_llm.model}[/bold] (режим Dual-Agent Consensus: [bold]{'Включен' if config.dual_model_enabled else 'Выключен'}[/bold])")

    # 2. Загрузка и чтение документа
    console.print(f"[green]✔[/green] Чтение документа: [bold]{input_file}[/bold]")
    doc_text = load_document(str(input_file))

    # 3. Декомпозиция и нарезка требований
    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        task1 = progress.add_task("[cyan]Нарезка требований и привязка цитат...", total=None)
        req_items = extract_requirements(doc_text)
        progress.update(task1, completed=True)

    console.print(f"[green]✔[/green] Выделено [bold]{len(req_items)}[/bold] требований для валидации")

    # 4. Мультиагентный аудит
    qa_agent = QAAgent(llm=primary_client)
    architect_agent = ArchitectAgent(llm=sec_client)
    judge_agent = JudgeAgent(config=config)

    qa_results = []
    arch_defects = []

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), console=console) as progress:
        task2 = progress.add_task("[yellow]Аудит QA Lead (ISO 29148 / Тестируемость)...", total=len(req_items))
        for r in req_items:
            res = qa_agent.analyze_requirement(r)
            qa_results.append(res)
            # Архитектурный анализ элемента
            arch_def = architect_agent.analyze_requirement(r)
            arch_defects.extend(arch_def)
            progress.advance(task2)

        task3 = progress.add_task("[magenta]Кросс-аудит Архитектора (REST API, PCI DSS, Конфликты)...", total=None)
        contradictions, systemic_defects = architect_agent.analyze_cross_specification(req_items)
        progress.update(task3, completed=True)

        task4 = progress.add_task("[cyan]Синтез отчёта и расчёт индекса RQI (Агент-Судья)...", total=None)
        full_report = judge_agent.synthesize_report(
            doc_name=input_file.name,
            registry=req_items,
            qa_results=qa_results,
            arch_defects=arch_defects,
            contradictions=contradictions,
            systemic_defects=systemic_defects
        )
        progress.update(task4, completed=True)

    # 5. Вывод кратких результатов в консоль
    s = full_report.summary
    table = Table(title="Сводка валидации спецификации", border_style="cyan")
    table.add_column("Метрика", style="bold")
    table.add_column("Значение", style="green")

    table.add_row("Всего требований", str(s.total_requirements))
    table.add_row("Требований без замечаний (PASS)", str(s.passed_requirements))
    table.add_row("С предупреждениями (WARN)", str(s.warning_requirements))
    table.add_row("С критическими ошибками (FAIL)", f"[red]{s.failed_requirements}[/red]")
    table.add_row("Всего дефектов", str(s.total_defects))
    table.add_row("Критических дефектов (CRITICAL)", f"[red]{s.critical_defects}[/red]")
    rqi_style = "red" if s.rqi_score < 60 else "green"
    table.add_row("Индекс качества требований (RQI)", f"[{rqi_style}]{s.rqi_score}%[/{rqi_style}]")
    table.add_row("Итоговый вердикт", f"{s.verdict}")
    console.print(table)

    # 6. Генерация и сохранение отчётов
    output_file.parent.mkdir(parents=True, exist_ok=True)
    md_content = MarkdownReporter.generate(full_report)
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(md_content)
    console.print(f"[bold green]✔ Отчёт Markdown сохранён:[/bold green] [underline]{output_file}[/underline]")

    # HTML отчёт
    html_target = Path(args.html) if args.html else output_file.with_suffix(".html")
    html_target.parent.mkdir(parents=True, exist_ok=True)
    html_content = HTMLReporter.generate(full_report)
    with open(html_target, "w", encoding="utf-8") as f:
        f.write(html_content)
    console.print(f"[bold green]✔ Интерактивный HTML дашборд сохранён:[/bold green] [underline]{html_target}[/underline]")

    # JSON отчёт (если указан)
    if args.json:
        json_target = Path(args.json)
        json_target.parent.mkdir(parents=True, exist_ok=True)
        with open(json_target, "w", encoding="utf-8") as f:
            json.dump(full_report.model_dump(), f, ensure_ascii=False, indent=2)
        console.print(f"[bold green]✔ Машиночитаемый JSON сохранён:[/bold green] [underline]{json_target}[/underline]")

    console.print("\n[bold cyan]Готово! Анализ требований успешно завершен.[/bold cyan]")

if __name__ == "__main__":
    main()
