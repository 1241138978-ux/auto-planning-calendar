"""Command line interface for the automatic planning calendar."""

from __future__ import annotations

import os
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from .models import Event
from .parser import ParseError
from .service import CalendarService
from .storage import EventStore

app = typer.Typer(help="自动规划日历：基于自然语言输入的本地命令行日历")
console = Console()


def _default_db_path() -> Path:
    env_path = os.environ.get("APCAL_DB")
    if env_path:
        return Path(env_path).expanduser()
    return Path.home() / ".auto_planning_calendar" / "calendar.db"


@app.callback()
def main_callback(
    ctx: typer.Context,
    db: Path | None = typer.Option(
        None,
        "--db",
        envvar="APCAL_DB",
        help="SQLite 数据库路径（默认 ~/.auto_planning_calendar/calendar.db）",
    ),
) -> None:
    """Set up the database path shared by all commands."""
    ctx.obj = db or _default_db_path()


def _service(ctx: typer.Context) -> CalendarService:
    return CalendarService(EventStore(ctx.obj))


def _print_events(events: list[Event]) -> None:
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


@app.command()
def add(
    ctx: typer.Context,
    text: str = typer.Argument(
        ..., help="自然语言事件描述，例如：明天下午3点 项目组会"
    ),
    duration: int = typer.Option(60, "--duration", "-d", help="事件时长（分钟）"),
) -> None:
    """Add an event from a natural-language description."""
    try:
        event = _service(ctx).add_from_text(text, duration)
    except (ParseError, ValueError) as exc:
        console.print(f"[red]添加失败：{exc}[/red]")
        raise typer.Exit(code=1) from exc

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
    _print_events(_service(ctx).list_events(scope))


@app.command()
def search(
    ctx: typer.Context,
    keyword: str = typer.Argument(..., help="标题中包含的关键词"),
) -> None:
    """Search events by title keyword."""
    _print_events(_service(ctx).search(keyword))


@app.command()
def delete(
    ctx: typer.Context,
    event_id: int = typer.Argument(..., metavar="ID", help="要删除的事件 ID"),
) -> None:
    """Delete an event by id."""
    if _service(ctx).delete(event_id):
        console.print(f"[green]已删除事件 #{event_id}[/green]")
    else:
        console.print(f"[red]没有找到事件 #{event_id}[/red]")
        raise typer.Exit(code=1)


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

    console.print(f"[green]已导出 {count} 个事件到 {output}[/green]")


def main() -> None:
    """Run the Typer application."""
    app()


if __name__ == "__main__":
    main()
