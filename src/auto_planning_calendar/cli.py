"""Command line interface for the automatic planning calendar."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, time
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from .llm import LLMParser
from .models import Event
from .parser import ParseError
from .service import CalendarService
from .storage import EventStore

app = typer.Typer(help="自动规划日历：基于自然语言输入的本地命令行日历")
console = Console()
DEFAULT_DB_PATH = Path(
    os.environ.get(
        "APCAL_DB",
        str(Path.home() / ".auto_planning_calendar" / "calendar.db"),
    )
).expanduser()


@app.callback()
def main_callback(
    ctx: typer.Context,
    db: Path = typer.Option(
        DEFAULT_DB_PATH,
        "--db",
        envvar="APCAL_DB",
        help="SQLite 数据库路径（默认 ~/.auto_planning_calendar/calendar.db）",
    ),
    json_output: bool = typer.Option(False, "--json", help="以 JSON 格式输出结果"),
) -> None:
    """Set up the shared options for all commands."""
    ctx.obj = {"db": db, "json": json_output}


def _service(ctx: typer.Context, use_llm: bool = False) -> CalendarService:
    store = EventStore(ctx.obj["db"])
    if use_llm:
        return CalendarService(store, parse_func=LLMParser().parse_event_text)
    return CalendarService(store)


def _json_mode(ctx: typer.Context) -> bool:
    return bool(ctx.obj["json"])


def _event_dict(event: Event) -> dict[str, object]:
    return {
        "id": event.id,
        "title": event.title,
        "start": event.start.isoformat(timespec="minutes"),
        "end": event.end.isoformat(timespec="minutes"),
    }


def _emit_json(data: object) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


def _print_events(ctx: typer.Context, events: list[Event]) -> None:
    if _json_mode(ctx):
        _emit_json([_event_dict(event) for event in events])
        return

    if not events:
        console.print("没有找到事件")
        return

    table = Table(title="日历事件")
    table.add_column("ID", justify="right")
    table.add_column("时间")
    table.add_column("标题")
    for event in events:
        table.add_row(
            str(event.id),
            f"{event.start:%Y-%m-%d %H:%M} - {event.end:%H:%M}",
            event.title,
        )
    console.print(table)


def _parse_day_window(
    date_text: str | None, start: str, end: str
) -> tuple[date, time, time]:
    day = datetime.strptime(date_text, "%Y-%m-%d").date() if date_text else None
    work_start = datetime.strptime(start, "%H:%M").time()
    work_end = datetime.strptime(end, "%H:%M").time()
    return day or datetime.now().date(), work_start, work_end


@app.command()
def add(
    ctx: typer.Context,
    text: str = typer.Argument(
        ..., help="自然语言事件描述，例如：明天下午3点 项目组会"
    ),
    duration: int | None = typer.Option(
        None,
        "--duration",
        "-d",
        help="覆盖文本中的时长（分钟）；未指定时使用文本时长或默认 60 分钟",
    ),
    llm: bool = typer.Option(
        False, "--llm", help="使用大模型解析描述（需要设置 APCAL_LLM_API_KEY）"
    ),
) -> None:
    """Add an event from a natural-language description."""
    try:
        event = _service(ctx, use_llm=llm).add_from_text(text, duration)
    except (ParseError, ValueError) as exc:
        console.print(f"[red]添加失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if _json_mode(ctx):
        _emit_json(_event_dict(event))
        return

    console.print(f"[green]已添加事件 #{event.id}：{event.title}[/green]")
    console.print(f"时间：{event.start:%Y-%m-%d %H:%M} - {event.end:%Y-%m-%d %H:%M}")


@app.command("list")
def list_events(
    ctx: typer.Context,
    today: bool = typer.Option(False, "--today", help="只显示今天的事件"),
    week: bool = typer.Option(False, "--week", help="显示未来 7 天的事件"),
) -> None:
    """List all events, today's events, or events in the next seven days."""
    if today and week:
        console.print("[red]--today 和 --week 不能同时使用[/red]")
        raise typer.Exit(code=2)

    scope = "today" if today else "week" if week else "all"
    _print_events(ctx, _service(ctx).list_events(scope))


@app.command()
def search(
    ctx: typer.Context,
    keyword: str = typer.Argument(..., help="标题中包含的关键词"),
) -> None:
    """Search events by title keyword."""
    _print_events(ctx, _service(ctx).search(keyword))


@app.command()
def delete(
    ctx: typer.Context,
    event_id: int = typer.Argument(..., metavar="ID", help="要删除的事件 ID"),
) -> None:
    """Delete an event by id."""
    if _service(ctx).delete(event_id):
        if _json_mode(ctx):
            _emit_json({"id": event_id, "deleted": True})
            return
        console.print(f"[green]已删除事件 #{event_id}[/green]")
    else:
        console.print(f"[red]没有找到事件 #{event_id}[/red]")
        raise typer.Exit(code=1)


@app.command()
def edit(
    ctx: typer.Context,
    event_id: int = typer.Argument(..., metavar="ID", help="要修改的事件 ID"),
    text: str = typer.Argument(
        ..., help="新的自然语言事件描述，例如：明天下午3点 项目复盘 2小时"
    ),
    duration: int | None = typer.Option(
        None,
        "--duration",
        "-d",
        help="覆盖文本中的时长（分钟）；未指定时使用文本时长或默认 60 分钟",
    ),
    llm: bool = typer.Option(
        False, "--llm", help="使用大模型解析描述（需要设置 APCAL_LLM_API_KEY）"
    ),
) -> None:
    """Replace an existing event using a new description."""
    try:
        event = _service(ctx, use_llm=llm).edit_from_text(event_id, text, duration)
    except (ParseError, ValueError) as exc:
        console.print(f"[red]修改失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if event is None:
        console.print(f"[red]没有找到事件 #{event_id}[/red]")
        raise typer.Exit(code=1)

    if _json_mode(ctx):
        _emit_json(_event_dict(event))
        return

    console.print(f"[green]已更新事件 #{event.id}：{event.title}[/green]")
    console.print(f"时间：{event.start:%Y-%m-%d %H:%M} - {event.end:%Y-%m-%d %H:%M}")


@app.command()
def export(
    ctx: typer.Context,
    output: Path = typer.Argument(..., help="输出的 .ics 文件路径"),
) -> None:
    """Export all events to an iCalendar file."""
    try:
        count = _service(ctx).export_ics(output)
    except OSError as exc:
        console.print(f"[red]导出失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if _json_mode(ctx):
        _emit_json({"count": count, "path": str(output)})
        return

    console.print(f"[green]已导出 {count} 个事件到 {output}[/green]")


@app.command("import")
def import_ics(
    ctx: typer.Context,
    input_file: Path = typer.Argument(..., help="要导入的 .ics 文件路径"),
) -> None:
    """Import events from an iCalendar file."""
    try:
        count = _service(ctx).import_ics(input_file)
    except (OSError, UnicodeError) as exc:
        console.print(f"[red]导入失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if _json_mode(ctx):
        _emit_json({"imported": count, "path": str(input_file)})
        return

    console.print(f"[green]已导入 {count} 个事件[/green]")


@app.command()
def plan(
    ctx: typer.Context,
    title: str = typer.Argument(..., help="要安排的事件标题"),
    date_text: str | None = typer.Option(
        None, "--date", help="日期，格式 YYYY-MM-DD，默认今天"
    ),
    start: str = typer.Option("09:00", "--start", help="可安排时段的开始时间"),
    end: str = typer.Option("18:00", "--end", help="可安排时段的结束时间"),
    duration: int = typer.Option(60, "--duration", "-d", help="需要的时长（分钟）"),
) -> None:
    """Add an event in the earliest free slot of a day."""
    try:
        day, work_start, work_end = _parse_day_window(date_text, start, end)
    except ValueError as exc:
        console.print(
            "[red]日期或时间格式错误，示例：--date 2026-12-25 --start 09:00 --end 18:00[/red]"
        )
        raise typer.Exit(code=1) from exc

    try:
        event = _service(ctx).plan_event(title, day, work_start, work_end, duration)
    except ValueError as exc:
        console.print(f"[red]规划失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if event is None:
        console.print("没有找到满足时长要求的空闲时段")
        raise typer.Exit(code=1)

    if _json_mode(ctx):
        _emit_json(_event_dict(event))
        return

    console.print(f"[green]已安排事件 #{event.id}：{event.title}[/green]")
    console.print(f"时间：{event.start:%Y-%m-%d %H:%M} - {event.end:%Y-%m-%d %H:%M}")


@app.command()
def free(
    ctx: typer.Context,
    date_text: str | None = typer.Option(
        None, "--date", help="日期，格式 YYYY-MM-DD，默认今天"
    ),
    start: str = typer.Option("09:00", "--start", help="可安排时段的开始时间"),
    end: str = typer.Option("18:00", "--end", help="可安排时段的结束时间"),
    duration: int = typer.Option(60, "--duration", "-d", help="需要的时长（分钟）"),
) -> None:
    """Find free time slots for a day."""
    try:
        day, work_start, work_end = _parse_day_window(date_text, start, end)
    except ValueError as exc:
        console.print(
            "[red]日期或时间格式错误，示例：--date 2026-12-25 --start 09:00 --end 18:00[/red]"
        )
        raise typer.Exit(code=1) from exc

    try:
        slots = _service(ctx).free_slots(day, work_start, work_end, duration)
    except ValueError as exc:
        console.print(f"[red]查询失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if not slots:
        if _json_mode(ctx):
            _emit_json([])
            return
        console.print("没有找到满足时长要求的空闲时段")
        return

    if _json_mode(ctx):
        _emit_json(
            [
                {
                    "start": slot_start.isoformat(timespec="minutes"),
                    "end": slot_end.isoformat(timespec="minutes"),
                    "minutes": int((slot_end - slot_start).total_seconds() // 60),
                }
                for slot_start, slot_end in slots
            ]
        )
        return

    table = Table(title=f"空闲时段（至少 {duration} 分钟）")
    table.add_column("开始")
    table.add_column("结束")
    table.add_column("时长")
    for slot_start, slot_end in slots:
        minutes = int((slot_end - slot_start).total_seconds() // 60)
        table.add_row(
            f"{slot_start:%Y-%m-%d %H:%M}",
            f"{slot_end:%H:%M}",
            f"{minutes} 分钟",
        )
    console.print(table)


def main() -> None:
    """Run the Typer application."""
    app()
