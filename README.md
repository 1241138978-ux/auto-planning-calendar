# 自动规划日历

![CI](https://github.com/1241138978-ux/auto-planning-calendar/actions/workflows/ci.yml/badge.svg)

一个在终端里使用的本地日历工具：用一句自然语言添加事件，查看日程、搜索、删除、导出 `.ics`，还可以查找每天的空白时段。项目使用 Python 和 `uv` 开发，数据保存在本机 SQLite 中，不需要联网或 API Key。

## 项目背景与目标

日常学习里经常需要记下“明天下午3点开会”“这周五交报告”这样的安排。打开日历应用记录步骤比较多，这个项目希望把添加日程压缩成一条命令，同时保留查看、搜索、删除和导出日历等常用功能，适合习惯使用终端的学生和开发者。

## 功能

- 用自然语言添加事件，例如 `apcal add "明天下午3点 项目组会"`
- 在描述中直接写时长，例如 `2小时`、`半小时`、`1小时30分钟`；也可以用 `--duration` 覆盖
- 按全部、今天或未来 7 天查看事件
- 按标题关键词搜索事件
- 按 ID 修改或删除事件
- 导出标准 `.ics` 文件，可导入其他日历软件
- 从 `.ics` 文件导入事件
- 按日期查找满足时长的空闲时段
- 按空闲时段自动把事件安排到当天最早的可安排时间
- 支持 `--json` 输出机器可读结果
- 可选使用兼容 OpenAI 接口的大模型解析更复杂的自然语言（需要自行配置，默认离线规则）

## 支持的自然语言格式

日期部分支持：

- `今天`、`明天`、`后天`、`大后天`
- `2026-12-25`、`2026/12/25`
- `12月25日`、`12月25号`（没写年份时，如果日期已经过去会使用下一年）
- `周五`、`本周五`、`下周一`、`下下周一` 等星期表达
- `3天后`、`2周后` 等相对日期
- `下个月5号`、`下月5日`
- `今晚8点`、`明晚8点`、`明早9点`（会分别按晚上、晚上、早上理解）

时间部分支持：

- `下午3点`、`上午9点半`、`晚上8点15分`
- `14:30`、`9:00`

时长部分支持：

- `2小时`、`1.5小时`、`半小时`、`1个半小时`
- `45分钟`、`1小时30分钟`

没有写日期时默认使用今天。时间必须写明，只写“明天 开会”会提示解析失败。时间段和时长表达式后面的文字会作为事件标题。事件默认持续 60 分钟；如果描述里写了时长，就使用描述中的时长，`--duration` 或 `-d` 可以覆盖描述中的时长。

## 安装与运行

环境要求：Python 3.12 及以上版本，以及 [uv](https://docs.astral.sh/uv/)。

从源码运行：

```bash
git clone https://github.com/1241138978-ux/auto-planning-calendar.git
cd auto-planning-calendar
uv sync
uv run apcal --help
```

`apcal` 的数据库默认保存在 `~/.auto_planning_calendar/calendar.db`。可以用全局选项 `--db` 或环境变量 `APCAL_DB` 指定其他路径：

```bash
uv run apcal --db ./my-calendar.db list
APCAL_DB=./my-calendar.db uv run apcal list
```

### 构建与安装

```bash
uv build
```

构建结果位于 `dist/`，包含 Wheel 和 sdist。可以在独立虚拟环境中安装 Wheel：

```bash
uv venv /tmp/apcal-venv
uv pip install --python /tmp/apcal-venv/bin/python dist/auto_planning_calendar-0.1.0-py3-none-any.whl
/tmp/apcal-venv/bin/apcal --help
```

### Docker 运行

```bash
docker build -t auto-planning-calendar:0.1.0 .
docker run --rm auto-planning-calendar:0.1.0 --help
docker run --rm -v "$PWD/calendar-data:/data" auto-planning-calendar:0.1.0 add "2026-12-25 15:00 项目组会"
docker run --rm -v "$PWD/calendar-data:/data" auto-planning-calendar:0.1.0 list
```

镜像中默认的数据库路径是 `/data/calendar.db`，通过把宿主机的 `calendar-data` 目录挂载到 `/data` 来保存数据。镜像只安装运行时依赖，测试仍在本地或 CI 中执行。

## 使用示例

### 添加和查看事件

```bash
uv run apcal add "2026-12-25 15:00 项目组会"
uv run apcal add "2026-12-26 10:00 交报告 30分钟"
uv run apcal list
```

输出示例：

```text
已添加事件 #1：项目组会
时间：2026-12-25 15:00 - 2026-12-25 16:00
已添加事件 #2：交报告
时间：2026-12-26 10:00 - 2026-12-26 10:30
```

`list` 会按开始时间排序，并显示事件 ID、时间和标题。可以用 `list --today` 或 `list --week` 缩小范围。

### 修改事件

```bash
uv run apcal edit 1 "2026-12-27 09:30 项目复盘 90分钟"
```

输出示例：

```text
已更新事件 #1：项目复盘
时间：2026-12-27 09:30 - 2026-12-27 11:00
```

### 搜索和删除

```bash
uv run apcal search 项目
uv run apcal delete 1
```

### 查找空闲时段

```bash
uv run apcal free --date 2026-12-25 --start 09:00 --end 18:00 --duration 120
```

该命令会在 `09:00` 到 `18:00` 之间查找不与其他事件重叠、且长度不少于 120 分钟的空闲时段。没有传入 `--date` 时默认查询今天。

### 自动安排事件

```bash
uv run apcal plan "项目复盘" --date 2026-12-25 --start 09:00 --end 18:00 --duration 60
```

`plan` 会使用和 `free` 相同的空闲时段计算，把事件直接添加到当天最早一个满足时长的空闲时段。没有空闲时段时会提示失败并返回非零状态码。

输出示例：

```text
已安排事件 #3：项目复盘
时间：2026-12-25 09:00 - 2026-12-25 10:00
```

### 导出日历文件

```bash
uv run apcal export calendar.ics
```

导出文件使用 iCalendar 格式，包含所有事件。测试和演示可以使用 `--db` 指向临时数据库，避免影响本机默认数据。

### 导入日历文件

```bash
uv run apcal import calendar.ics
```

`import` 会读取 iCalendar 文件中的 `VEVENT`，提取 `SUMMARY`、`DTSTART` 和 `DTEND` 并保存到本地数据库。解析器支持折行、只有日期的全天事件、带 `TZID` 的时间（按本机时间处理）和以 `Z` 结尾的 UTC 时间（转换为本机时间）；缺少标题、缺少开始时间或时间不合法的事件会被跳过。

### JSON 输出

所有命令都支持在子命令前加全局选项 `--json`，输出标准 JSON，方便脚本处理：

```bash
uv run apcal --json list
uv run apcal --json add "2026-12-25 15:00 项目组会 90分钟"
uv run apcal --json free --date 2026-12-25 --start 09:00 --end 18:00 --duration 60
```

事件对象的字段为 `id`、`title`、`start`、`end`，时间使用 ISO 格式；`free` 返回包含 `start`、`end`、`minutes` 的数组；`delete` 返回 `id` 和 `deleted`；`export` 返回 `count` 和 `path`；`import` 返回 `imported` 和 `path`。

### 可选的大模型解析

默认使用本地规则解析日期时间，不需要联网。如果希望处理更自由的说法，可以配置兼容 OpenAI Chat Completions 接口的服务，并在 `add` 或 `edit` 时加 `--llm`：

```bash
export APCAL_LLM_API_KEY=你的密钥
export APCAL_LLM_BASE_URL=https://api.openai.com/v1
export APCAL_LLM_MODEL=gpt-4o-mini

uv run apcal add --llm "下个月第三个周五下午两点半 开组会 1个半小时"
```

`APCAL_LLM_API_KEY` 是唯一必须设置的环境变量，`APCAL_LLM_BASE_URL` 和 `APCAL_LLM_MODEL` 可以按所用服务修改。密钥只由本地程序发送到配置的接口，不会写入仓库；没有设置密钥时，`--llm` 会提示失败，其他命令仍可离线使用。测试中使用 Mock 响应，不依赖真实大模型服务。

## 开发与测试

```bash
uv sync --frozen
uv run pytest
uv run pytest --cov=auto_planning_calendar --cov-branch --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run pre-commit install
uv run pre-commit run --all-files
```

测试覆盖解析器、SQLite 存储、事件服务、`.ics` 导出、CLI 命令和可选的大模型解析，不依赖真实网络。默认日期时间解析采用本地规则；`--llm` 模式使用可配置的大模型接口，测试通过 Mock 响应验证，不调用真实服务。

持续集成配置在 [.github/workflows/ci.yml](.github/workflows/ci.yml)：推送到 `main` 或向 `main` 提交 Pull Request 时，会运行 pytest、覆盖率、Ruff、pre-commit，执行 `uv build` 上传 `auto-planning-calendar-package` Artifact，并构建 Docker 镜像后在容器里做一次 add/list 验证。

## 项目结构

```text
auto-planning-calendar/
├── .github/workflows/ci.yml
├── .pre-commit-config.yaml
├── Dockerfile
├── .dockerignore
├── LICENSE
├── README.md
├── pyproject.toml
├── uv.lock
├── src/auto_planning_calendar/
│   ├── __init__.py
│   ├── __main__.py
│   ├── models.py       # Event 数据模型
│   ├── storage.py      # SQLite 存储
│   ├── parser.py       # 自然语言日期时间解析
│   ├── service.py      # 日历业务逻辑
│   ├── ical.py         # iCalendar 导出
│   ├── llm.py          # 可选的大模型解析
│   └── cli.py          # Typer 命令行入口
└── tests/
    ├── test_parser.py
    ├── test_storage.py
    ├── test_service.py
    ├── test_ical.py
    ├── test_llm.py
    └── test_cli.py
```

## 已知限制

- 只支持上面列出的简单中文日期时间表达，不支持“下个月第三个周三”等复杂说法。
- 不支持重复事件、提醒通知和多时区；事件按本机时间保存。
- `free` 和 `plan` 命令只在一个指定日期的时间窗内查找空闲时段，不跨天搜索；`plan` 总是选择当天最早的空闲时段。
- 导出的 `.ics` 使用本地浮动时间，适合个人查看和导入，不针对复杂日历客户端做兼容性适配。
- `.ics` 导入只读取 `VEVENT` 的 `SUMMARY`、`DTSTART` 和 `DTEND`，不处理重复规则、提醒、附件等复杂 iCalendar 属性。
- `--llm` 依赖外部模型服务，缺少 API Key 时不可用；模型返回结果仍需解析器校验，不能保证完全符合预期。

## 许可证

本项目使用 MIT 许可证，见 [LICENSE](LICENSE)。
