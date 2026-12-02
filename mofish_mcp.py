# -*- coding: utf-8 -*-
"""
摸鱼神器 MCP 服务器
-------------------
让支持 MCP 的 AI 客户端直接控制本机的摸鱼便利贴。

控制链路:
    AI 客户端 --MCP stdio--> mofish_mcp.py --HTTP(127.0.0.1 + Bearer Token)--> 摸鱼便利贴

安全:
  - 只连接回环地址 127.0.0.1, 不对外开放
  - 令牌由便利贴启动时随机生成, 保存在本机 moyu_control.json
  - 便利贴未运行时给出明确错误, 不会尝试启动/联网/执行任意命令
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP


def _control_file() -> Path:
    """优先用 MCP 配置里的环境变量, 否则按脚本目录/桌面顺序找"""
    env = os.environ.get("MOFISH_CONTROL_FILE")
    if env:
        return Path(env)
    here = Path(__file__).resolve().with_name("moyu_control.json")
    desktop = Path.home() / "Desktop" / "moyu_control.json"
    for p in (here, desktop):
        if p.exists():
            return p
    return here


def _rpc(method: str, params: dict[str, Any] | None = None) -> Any:
    path = _control_file()
    if not path.exists():
        raise RuntimeError(
            "摸鱼便利贴未运行, 或控制文件不存在。请先双击桌面「摸鱼便利贴.exe」, "
            f"然后确认 {path} 已生成。"
        )
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        raise RuntimeError(f"无法读取控制文件 {path}: {e}") from e

    host = str(info.get("host", "127.0.0.1"))
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise RuntimeError(f"拒绝连接非回环地址: {host}")
    port = int(info["port"])
    token = str(info["token"])
    url = f"http://{host}:{port}/rpc"
    body = json.dumps({"method": method, "params": params or {}}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Authorization": "Bearer " + token,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"控制接口 HTTP {e.code}: {e.read().decode('utf-8', 'ignore')}") from e
    except Exception as e:
        raise RuntimeError(f"无法连接摸鱼便利贴: {e}") from e
    if not data.get("ok"):
        err = data.get("error") or {}
        raise RuntimeError(str(err.get("message", err)))
    return data.get("result")


mcp = FastMCP(
    "mofish-desk",
    instructions=(
        "控制本机「摸鱼神器」桌面便利贴。可以开始/暂停/继续/结束摸鱼, "
        "查询状态与统计, 显示/隐藏窗口, 黑屏/唤醒, 修改工资和上下班时间等设置。"
    ),
)


@mcp.tool()
def mofish_status() -> dict:
    """获取便利贴当前状态: 是否在摸鱼/暂停/黑屏、当前收入、今日/本月统计、设置、窗口位置。"""
    return _rpc("get_status")


@mcp.tool()
def mofish_start() -> dict:
    """开始摸鱼计时; 如果当前是暂停状态, 等价于从暂停处继续。"""
    return _rpc("start")


@mcp.tool()
def mofish_pause() -> dict:
    """暂停摸鱼计时, 金额冻结, 开始按钮会变成「摸鱼继续」。"""
    return _rpc("pause")


@mcp.tool()
def mofish_resume() -> dict:
    """从暂停处继续摸鱼计时, 已累计时间不清零。"""
    return _rpc("resume")


@mcp.tool()
def mofish_end() -> dict:
    """结束当天这一轮摸鱼: 收入计入今日/本月统计, 当前显示清零。"""
    return _rpc("end")


@mcp.tool()
def mofish_show() -> dict:
    """显示便利贴并唤醒真实内容。"""
    return _rpc("show")


@mcp.tool()
def mofish_hide() -> dict:
    """隐藏便利贴窗口, 托盘图标和计时继续保留。"""
    return _rpc("hide")


@mcp.tool()
def mofish_black_screen() -> dict:
    """把便利贴切成黑屏隐身状态。"""
    return _rpc("black_screen")


@mcp.tool()
def mofish_wake() -> dict:
    """唤醒黑屏, 显示真实内容。"""
    return _rpc("wake")


@mcp.tool()
def mofish_open_settings() -> dict:
    """打开便利贴内嵌的设置面板。"""
    return _rpc("open_settings")


@mcp.tool()
def mofish_open_stats() -> dict:
    """打开内嵌统计面板, 查看今日、本月、累计和每日历史收入。"""
    return _rpc("open_stats")


@mcp.tool()
def mofish_get_settings() -> dict:
    """读取当前工资、上下班时间、每周天数、黑屏透明度、置顶、开机自启和下班自动停止开关。"""
    return _rpc("get_settings")


@mcp.tool()
def mofish_get_stats() -> dict:
    """获取今日和本月已入账的摸鱼收入。"""
    return _rpc("get_stats")


@mcp.tool()
def mofish_update_settings(
    salary: float | None = None,
    start: str | None = None,
    end: str | None = None,
    days: int | None = None,
    black_transparency: int | None = None,
    always_on_top: bool | None = None,
    auto_start: bool | None = None,
    auto_end: bool | None = None,
) -> dict:
    """
    修改便利贴设置并立即生效。

    参数:
        salary: 月薪(元), 0 ~ 99999999
        start: 上班时间, 格式 HH:mm, 如 09:00
        end: 下班时间, 格式 HH:mm, 如 18:00; 早于上班时间视为跨零点
        days: 每周工作天数, 1 ~ 7
        black_transparency: 黑屏透明度, 0=纯黑, 90=几乎全透
        always_on_top: 是否始终保持窗口置顶; False 时允许其他窗口遮挡
        auto_start: 是否随 Windows 登录自动启动; False 时移除开机自启项
        auto_end: 到达下班时间是否自动停止计时
    """
    params: dict[str, Any] = {}
    for key, value in (
        ("salary", salary),
        ("start", start),
        ("end", end),
        ("days", days),
        ("black_transparency", black_transparency),
        ("always_on_top", always_on_top),
        ("auto_start", auto_start),
        ("auto_end", auto_end),
    ):
        if value is not None:
            params[key] = value
    if not params:
        raise ValueError("至少提供一个要修改的设置项")
    return _rpc("update_settings", params)


@mcp.tool()
def mofish_set_window(
    x: int | None = None,
    y: int | None = None,
    width: int | None = None,
    height: int | None = None,
) -> dict:
    """移动或缩放便利贴窗口; 宽度 220~4000, 高度 160~4000。"""
    params = {
        key: value
        for key, value in (("x", x), ("y", y), ("width", width), ("height", height))
        if value is not None
    }
    if not params:
        raise ValueError("至少提供一个窗口参数")
    return _rpc("set_window", params)


@mcp.tool()
def mofish_reset_display() -> dict:
    """清零当前显示(纯重置, 不抹掉已入账统计)。"""
    return _rpc("reset_display")


@mcp.tool()
def mofish_restart() -> dict:
    """保存当前统计和进度后重启摸鱼便利贴。"""
    return _rpc("restart")


@mcp.tool()
def mofish_quit() -> dict:
    """退出摸鱼便利贴; 退出前会自动保存统计和当前进度。"""
    return _rpc("quit")


if __name__ == "__main__":
    mcp.run(transport="stdio")
