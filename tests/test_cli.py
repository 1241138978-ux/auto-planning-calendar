import json
import runpy
import sys

import pytest
from typer.testing import CliRunner

from auto_planning_calendar.cli import app
from auto_planning_calendar.llm import LLMParser

runner = CliRunner()


def invoke(db, *args, env=None):
    return runner.invoke(app, ["--db", str(db), *args], env=env)


def invoke_json(db, *args):
    return runner.invoke(app, ["--db", str(db), "--json", *args])


def test_add_and_list_event(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "add", "2030-01-02 10:00 项目组会")

    assert result.exit_code == 0
    assert "已添加事件 #1" in result.output
    assert "项目组会" in result.output

    result = invoke(db, "list")

    assert result.exit_code == 0
    assert "项目组会" in result.output
    assert "2030-01-02 10:00" in result.output


def test_add_supports_duration_option(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "add", "2030-01-02 10:00 项目组会", "--duration", "90")

    assert result.exit_code == 0
    assert "2030-01-02 10:00 - 2030-01-02 11:30" in result.output


def test_add_uses_duration_from_description(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "add", "2030-01-02 10:00 项目组会 2小时")

    assert result.exit_code == 0
    assert "2030-01-02 10:00 - 2030-01-02 12:00" in result.output


def test_duration_option_overrides_description(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(
        db,
        "add",
        "2030-01-02 10:00 项目组会 2小时",
        "--duration",
        "30",
    )

    assert result.exit_code == 0
    assert "2030-01-02 10:00 - 2030-01-02 10:30" in result.output


def test_add_reports_parse_failure(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "add", "明天 项目组会")

    assert result.exit_code == 1
    assert "添加失败" in result.output


def test_add_reports_invalid_duration(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "add", "2030-01-02 10:00 项目组会", "--duration", "0")

    assert result.exit_code == 1
    assert "时长" in result.output


def test_list_today_and_week_flags(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "今天 10:00 今日事件")
    invoke(db, "add", "明天 10:00 明日事件")

    today_result = invoke(db, "list", "--today")
    week_result = invoke(db, "list", "--week")

    assert today_result.exit_code == 0
    assert "今日事件" in today_result.output
    assert "明日事件" not in today_result.output
    assert "今日事件" in week_result.output
    assert "明日事件" in week_result.output


def test_list_rejects_conflicting_flags(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "list", "--today", "--week")

    assert result.exit_code == 2
    assert "不能同时使用" in result.output


def test_search_and_delete_event(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 项目组会")
    invoke(db, "add", "2030-01-03 10:00 读书")

    search_result = invoke(db, "search", "项目")
    delete_result = invoke(db, "delete", "1")
    list_result = invoke(db, "list")

    assert search_result.exit_code == 0
    assert "项目组会" in search_result.output
    assert "读书" not in search_result.output
    assert delete_result.exit_code == 0
    assert "已删除事件 #1" in delete_result.output
    assert "项目组会" not in list_result.output
    assert "读书" in list_result.output


def test_delete_missing_event_fails(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "delete", "99")

    assert result.exit_code == 1
    assert "没有找到事件" in result.output


def test_edit_event_replaces_title_and_time(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 项目组会")

    result = invoke(db, "edit", "1", "2030-01-03 11:00 项目复盘 90分钟")

    assert result.exit_code == 0
    assert "已更新事件 #1" in result.output
    assert "项目复盘" in result.output
    assert "2030-01-03 11:00 - 2030-01-03 12:30" in result.output
    assert "项目组会" not in invoke(db, "list").output


def test_edit_missing_event_fails(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "edit", "99", "2030-01-03 11:00 项目复盘")

    assert result.exit_code == 1
    assert "没有找到事件" in result.output


def test_edit_reports_parse_failure(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 项目组会")

    result = invoke(db, "edit", "1", "明天 项目复盘")

    assert result.exit_code == 1
    assert "修改失败" in result.output


def test_export_writes_ics_file(tmp_path):
    db = tmp_path / "calendar.db"
    output = tmp_path / "calendar.ics"
    invoke(db, "add", "2030-01-02 10:00 项目组会")

    result = invoke(db, "export", str(output))

    assert result.exit_code == 0
    assert "已导出 1 个事件" in result.output
    assert "BEGIN:VCALENDAR" in output.read_text(encoding="utf-8")


def test_database_path_can_come_from_environment(tmp_path):
    db = tmp_path / "from-env.db"

    result = runner.invoke(
        app, ["add", "2030-01-02 10:00 环境变量事件"], env={"APCAL_DB": str(db)}
    )

    assert result.exit_code == 0
    assert db.exists()


def test_free_command_lists_available_slots(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 会议")

    result = invoke(
        db,
        "free",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 0
    assert "09:00" in result.output
    assert "11:00" in result.output


def test_free_command_reports_no_slots(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 09:00 占满上午", "--duration", "180")

    result = invoke(
        db,
        "free",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 0
    assert "没有找到" in result.output


def test_free_command_rejects_invalid_date(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "free", "--date", "2030/01/02")

    assert result.exit_code == 1
    assert "格式错误" in result.output


def test_free_command_rejects_invalid_window(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "free", "--start", "18:00", "--end", "09:00")

    assert result.exit_code == 1
    assert "查询失败" in result.output


def test_plan_command_adds_event_to_earliest_free_slot(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 已有会议")

    result = invoke(
        db,
        "plan",
        "新会议",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 0
    assert "已安排事件 #2：新会议" in result.output
    assert "2030-01-02 09:00 - 2030-01-02 10:00" in result.output
    list_output = invoke(db, "list").output
    assert "已有会议" in list_output
    assert "新会议" in list_output


def test_plan_command_reports_when_no_slot(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 09:00 占满上午", "--duration", "180")

    result = invoke(
        db,
        "plan",
        "新会议",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 1
    assert "没有找到" in result.output


def test_plan_command_rejects_invalid_date(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "plan", "新会议", "--date", "2030/01/02")

    assert result.exit_code == 1
    assert "格式错误" in result.output


def test_plan_command_rejects_invalid_window(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "plan", "新会议", "--start", "18:00", "--end", "09:00")

    assert result.exit_code == 1
    assert "规划失败" in result.output


def test_list_without_events_prints_message(tmp_path):
    result = invoke(tmp_path / "empty.db", "list")

    assert result.exit_code == 0
    assert "没有找到事件" in result.output


def test_export_reports_os_error(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 项目组会")
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")

    result = invoke(db, "export", str(blocker / "out.ics"))

    assert result.exit_code == 1
    assert "导出失败" in result.output


def test_module_entrypoint(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys,
        "argv",
        ["apcal", "--db", str(tmp_path / "main.db"), "list"],
    )

    with pytest.raises(SystemExit) as exc_info:
        runpy.run_module("auto_planning_calendar", run_name="__main__")

    assert exc_info.value.code == 0


def test_json_add_and_list(tmp_path):
    db = tmp_path / "calendar.db"

    add_result = invoke_json(db, "add", "2030-01-02 10:00 项目组会 90分钟")
    list_result = invoke_json(db, "list")

    assert add_result.exit_code == 0
    expected = {
        "id": 1,
        "title": "项目组会",
        "start": "2030-01-02T10:00",
        "end": "2030-01-02T11:30",
    }
    assert json.loads(add_result.output) == expected
    assert json.loads(list_result.output) == [expected]


def test_json_search_and_delete(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 项目组会")
    invoke(db, "add", "2030-01-03 10:00 读书")

    search_result = invoke_json(db, "search", "项目")
    delete_result = invoke_json(db, "delete", "1")

    assert [item["title"] for item in json.loads(search_result.output)] == ["项目组会"]
    assert json.loads(delete_result.output) == {"id": 1, "deleted": True}


def test_json_edit(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 项目组会")

    result = invoke_json(db, "edit", "1", "2030-01-03 11:00 项目复盘 90分钟")

    assert result.exit_code == 0
    assert json.loads(result.output) == {
        "id": 1,
        "title": "项目复盘",
        "start": "2030-01-03T11:00",
        "end": "2030-01-03T12:30",
    }


def test_json_free(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 已有会议")

    result = invoke_json(
        db,
        "free",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 0
    assert json.loads(result.output) == [
        {
            "start": "2030-01-02T09:00",
            "end": "2030-01-02T10:00",
            "minutes": 60,
        },
        {
            "start": "2030-01-02T11:00",
            "end": "2030-01-02T12:00",
            "minutes": 60,
        },
    ]


def test_json_free_without_slots(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 09:00 占满上午", "--duration", "180")

    result = invoke_json(
        db,
        "free",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 0
    assert json.loads(result.output) == []


def test_json_plan(tmp_path):
    db = tmp_path / "calendar.db"
    invoke(db, "add", "2030-01-02 10:00 已有会议")

    result = invoke_json(
        db,
        "plan",
        "新会议",
        "--date",
        "2030-01-02",
        "--start",
        "09:00",
        "--end",
        "12:00",
        "--duration",
        "60",
    )

    assert result.exit_code == 0
    assert json.loads(result.output) == {
        "id": 2,
        "title": "新会议",
        "start": "2030-01-02T09:00",
        "end": "2030-01-02T10:00",
    }


def test_json_export(tmp_path):
    db = tmp_path / "calendar.db"
    output = tmp_path / "calendar.ics"
    invoke(db, "add", "2030-01-02 10:00 项目组会")

    result = invoke_json(db, "export", str(output))

    assert result.exit_code == 0
    assert json.loads(result.output) == {"count": 1, "path": str(output)}


def test_import_command(tmp_path):
    db = tmp_path / "calendar.db"
    ics_file = tmp_path / "calendar.ics"
    ics_file.write_text(
        """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20300102T100000
DTEND:20300102T110000
SUMMARY:导入会议
END:VEVENT
END:VCALENDAR
""",
        encoding="utf-8",
    )

    result = invoke(db, "import", str(ics_file))

    assert result.exit_code == 0
    assert "已导入 1 个事件" in result.output
    assert "导入会议" in invoke(db, "list").output


def test_import_command_json(tmp_path):
    db = tmp_path / "calendar.db"
    ics_file = tmp_path / "calendar.ics"
    ics_file.write_text(
        """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20300102T100000
DTEND:20300102T110000
SUMMARY:导入会议
END:VEVENT
END:VCALENDAR
""",
        encoding="utf-8",
    )

    result = invoke_json(db, "import", str(ics_file))

    assert result.exit_code == 0
    assert json.loads(result.output) == {
        "imported": 1,
        "path": str(ics_file),
    }


def test_import_command_missing_file(tmp_path):
    db = tmp_path / "calendar.db"

    result = invoke(db, "import", str(tmp_path / "missing.ics"))

    assert result.exit_code == 1
    assert "导入失败" in result.output


def test_add_with_llm_uses_mock_response(monkeypatch, tmp_path):
    monkeypatch.setenv("APCAL_LLM_API_KEY", "test-key")
    monkeypatch.setattr(
        LLMParser,
        "_chat",
        lambda self, messages: json.dumps(
            {
                "title": "大模型会议",
                "start": "2030-01-02T10:00",
                "duration_minutes": 90,
            }
        ),
    )
    db = tmp_path / "llm.db"

    result = invoke(db, "add", "下个月第三个周五下午两点半开组会", "--llm")

    assert result.exit_code == 0
    assert "大模型会议" in result.output
    assert "2030-01-02 10:00 - 2030-01-02 11:30" in result.output


def test_add_with_llm_requires_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("APCAL_LLM_API_KEY", raising=False)
    db = tmp_path / "llm.db"

    result = invoke(db, "add", "下个月第三个周五下午两点半开组会", "--llm")

    assert result.exit_code == 1
    assert "添加失败" in result.output
    assert "APCAL_LLM_API_KEY" in result.output


def test_edit_with_llm_uses_mock_response(monkeypatch, tmp_path):
    monkeypatch.setenv("APCAL_LLM_API_KEY", "test-key")
    monkeypatch.setattr(
        LLMParser,
        "_chat",
        lambda self, messages: json.dumps(
            {
                "title": "大模型更新",
                "start": "2030-01-03T11:00",
                "duration_minutes": 60,
            }
        ),
    )
    db = tmp_path / "llm.db"
    invoke(db, "add", "2030-01-02 10:00 原事件")

    result = invoke(db, "edit", "1", "改成别的安排", "--llm")

    assert result.exit_code == 0
    assert "已更新事件 #1" in result.output
    assert "大模型更新" in result.output
