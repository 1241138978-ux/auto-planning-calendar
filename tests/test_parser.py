from datetime import datetime

import pytest

from auto_planning_calendar.parser import ParseError, parse_event_text

NOW = datetime(2026, 12, 22, 10, 0)  # Tuesday


def parse(text: str):
    return parse_event_text(text, NOW)


def test_relative_day_and_afternoon_period():
    event = parse("明天下午3点 项目组会")

    assert event.title == "项目组会"
    assert event.start == datetime(2026, 12, 23, 15, 0)


def test_absolute_date_with_colon_time():
    event = parse("2026-12-25 14:30 交报告")

    assert event.title == "交报告"
    assert event.start == datetime(2026, 12, 25, 14, 30)


def test_month_day_and_chinese_half_hour():
    event = parse("12月25日 上午9点半 开会")

    assert event.title == "开会"
    assert event.start == datetime(2026, 12, 25, 9, 30)


def test_evening_time_with_minutes():
    event = parse("后天晚上8点15分 看电影")

    assert event.title == "看电影"
    assert event.start == datetime(2026, 12, 24, 20, 15)


def test_no_date_uses_today():
    event = parse("下午4点 取快递")

    assert event.title == "取快递"
    assert event.start == datetime(2026, 12, 22, 16, 0)


def test_next_week_weekday():
    event = parse("下周一 10:00 例会")

    assert event.title == "例会"
    assert event.start == datetime(2026, 12, 28, 10, 0)


def test_current_week_weekday():
    event = parse("本周一 10:00 例会")

    assert event.title == "例会"
    assert event.start == datetime(2026, 12, 21, 10, 0)


def test_month_day_in_past_rolls_to_next_year():
    event = parse("01月01日 09:00 元旦")

    assert event.title == "元旦"
    assert event.start == datetime(2027, 1, 1, 9, 0)


def test_days_ahead_expression():
    event = parse("3天后 10:00 开会")

    assert event.title == "开会"
    assert event.start == datetime(2026, 12, 25, 10, 0)


def test_weeks_ahead_expression():
    event = parse("2周后 9:00 例会")

    assert event.title == "例会"
    assert event.start == datetime(2027, 1, 5, 9, 0)


def test_next_month_day_expression():
    event = parse("下个月5号 10:00 交报告")

    assert event.title == "交报告"
    assert event.start == datetime(2027, 1, 5, 10, 0)


def test_next_next_week_weekday():
    event = parse("下下周一 10:00 例会")

    assert event.title == "例会"
    assert event.start == datetime(2027, 1, 4, 10, 0)


def test_tonight_uses_evening_period():
    event = parse("今晚8点 写作业")

    assert event.title == "写作业"
    assert event.start == datetime(2026, 12, 22, 20, 0)


def test_tomorrow_evening_uses_evening_period():
    event = parse("明晚8点 看电影")

    assert event.title == "看电影"
    assert event.start == datetime(2026, 12, 23, 20, 0)


def test_tomorrow_morning_uses_morning_period():
    event = parse("明早9点 跑步")

    assert event.title == "跑步"
    assert event.start == datetime(2026, 12, 23, 9, 0)


def test_invalid_next_month_day_raises():
    with pytest.raises(ParseError):
        parse("下个月32号 10:00 测试")


def test_midnight_period():
    event = parse("明天凌晨12点 备份")

    assert event.title == "备份"
    assert event.start == datetime(2026, 12, 23, 0, 0)


def test_bare_weekday_keeps_coming_occurrence():
    event = parse("周五 9:00 周会")

    assert event.title == "周会"
    assert event.start == datetime(2026, 12, 25, 9, 0)


def test_total_time_uses_24_hour_clock():
    event = parse("2026-12-25 14:00 测试")

    assert event.start == datetime(2026, 12, 25, 14, 0)


def test_title_can_contain_spaces_and_punctuation():
    event = parse("明天下午3点 和老师讨论项目")

    assert event.title == "和老师讨论项目"
    assert event.start == datetime(2026, 12, 23, 15, 0)


@pytest.mark.parametrize(
    ("text", "duration"),
    [
        ("明天下午3点 项目组会 2小时", 120),
        ("明天下午3点 项目组会 1.5小时", 90),
        ("明天下午3点 项目组会 半小时", 30),
        ("明天下午3点 项目组会 1个半小时", 90),
        ("明天下午3点 项目组会 45分钟", 45),
        ("明天下午3点 项目组会 1小时30分钟", 90),
    ],
)
def test_duration_from_text(text, duration):
    event = parse(text)

    assert event.title == "项目组会"
    assert event.duration_minutes == duration


def test_no_duration_in_text_means_none():
    event = parse("明天下午3点 项目组会")

    assert event.duration_minutes is None


def test_zero_duration_raises():
    with pytest.raises(ParseError, match="时长"):
        parse("明天下午3点 项目组会 0分钟")


@pytest.mark.parametrize(
    "text",
    ["明天 开会", "下午3点", "", "   "],
)
def test_invalid_date_or_time_raises(text):
    with pytest.raises(ParseError):
        parse(text)


@pytest.mark.parametrize(
    "text",
    ["2026-02-30 10:00 测试", "2026-13-01 10:00 测试", "明天 25:00 测试"],
)
def test_invalid_calendar_values_raise(text):
    with pytest.raises(ParseError):
        parse(text)


def test_title_is_required():
    with pytest.raises(ParseError, match="标题"):
        parse("明天下午3点")
