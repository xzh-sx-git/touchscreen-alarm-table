#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
昆仑触摸屏报警表生成器 — 图形界面 v3
依赖: PySide6, generate_baojin_xml.py (同目录)
"""

import os, sys
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QLabel, QLineEdit, QPushButton, QSpinBox,
    QCheckBox, QTextEdit, QStatusBar, QFileDialog,
    QDialog, QDialogButtonBox, QRadioButton,
    QListWidget, QListWidgetItem, QMessageBox,
    QTabWidget, QFrame, QScrollArea, QSizePolicy,
    QToolButton, QComboBox, QProgressBar, QStyle,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QMenu,
)
from PySide6.QtCore import (
    Qt, QThread, Signal, QTimer, QSize, QByteArray, QEvent,
)
from PySide6.QtGui import (
    QFont, QColor, QTextCursor, QPalette, QKeySequence, QShortcut,
)

from generate_baojin_xml import (
    GenerationConfig, GenerationJob, find_file, find_alarm_headers,
    parse_axis_info, analyze_alarm_header, file_fingerprint,
)
from project_settings import ProjectSettings


APP_VERSION = "3.0"


# ═══════════════════════════════════════════════════════════════
# 帮助文档
# ═══════════════════════════════════════════════════════════════

HELP_CONTENT = {
    "快速入门": """
<h2>一键检查并生成</h2>

<ol>
<li><b>提供项目或文件</b> — 可拖入项目文件夹、Alarm*.h、iodefine.h、XML，
    也可点击"浏览..."；高级选项中的手动路径始终可用。</li>
<li><b>检查并生成</b> — 程序先检查输入和变更；如有冲突，会集中显示供确认。
    点击“应用选择并继续生成”后直接写入，不需要再次确认。</li>
<li><b>查看结果</b> — 完成状态、变更和问题直接显示在主界面，需要时可打开输出目录。</li>
</ol>

<p><b>提示：</b>最近项目会按项目恢复手动路径、输出位置、轴数和高级设置；
失效路径会明确标注，不会静默删除。也可在高级选项使用<b>"仅检测"</b>模式。</p>
""",

    "功能说明": """
<h2>主界面参数</h2>

<table>
<tr><td><b>项目根目录</b></td><td>你的嵌入式项目根目录，程序会在此目录下递归搜索 alarm*.h 和 iodefine.h</td></tr>
<tr><td><b>报警头文件</b></td><td>报警宏定义文件，定义了报警的等级、字偏移、位偏移等</td></tr>
<tr><td><b>iodefine.h</b></td><td>IO 定义文件，包含轴名称枚举（AxisNum），用于生成中文报警描述</td></tr>
<tr><td><b>输出文件</b></td><td>生成的 XML 文件保存路径，默认在项目目录下</td></tr>
<tr><td><b>最近项目</b></td><td>恢复每个项目自己的路径和生成参数；失效路径保留并标注</td></tr>
</table>

<h2>模式说明</h2>

<table>
<tr><td><b>检查并生成 / 更新</b></td><td>先检查输入和变更，确认不确定项后直接写入 XML</td></tr>
<tr><td><b>仅检测</b></td><td>只诊断 Alarm.h 的正确性（地址冲突、越界等），不生成任何文件</td></tr>
</table>
""",

    "使用场景": """
<h2>场景 1：第一次使用（项目没有旧 XML）</h2>
<p>拖入或浏览选择项目目录 → 检查并生成。程序会创建 baojin.xml。</p>

<h2>场景 2：代码改了报警宏，需要更新 XML</h2>
<p>选择已有 XML 后程序默认使用合并更新 → 检查并更新。<br>
程序会自动：</p>
<ul>
<li>更新已有报警的描述（如宏名变了）</li>
<li>添加新增的报警</li>
<li>保留旧 XML 中已废弃但在用的报警（孤儿条目）</li>
<li>保留 XML 中的非报警内容（配置项等）</li>
<li>自动忽略厂商 XML 中字段全空的预留报警模板，不再中断生成</li>
<li>重新连续编号报警 ID，并优先保留已有变量的多语言 ID</li>
<li>校验通过后原子替换文件，失败时保留原文件</li>
</ul>

<h2>场景 3：只想检查 Alarm.h 是否正确</h2>
<p>点击"仅检测"按钮 — 程序会扫描所有报警宏，检查地址冲突、越界等问题，不生成文件。</p>

<h2>场景 4：只想看看会生成什么，不修改文件</h2>
<p>命令行可使用 <code>--dry-run</code> 只查看变更；桌面界面默认采用更简洁的检查并生成流程。</p>
""",

    "地址对照": """
<h2>地址计算公式</h2>
<p style='font-size:15px;'><b>addr = 390 + ((level − 1) × 4 + word) × 2</b></p>

<h2>五级地址速查表</h2>
<table border='1' cellpadding='8' cellspacing='0' style='border-collapse:collapse; text-align:center; width:100%;'>
<tr style='background:#f0f4ff;'><th>Level</th><th>Word 0</th><th>Word 1</th><th>Word 2</th><th>Word 3</th></tr>
<tr><td><b>1 级</b></td><td>390</td><td>392</td><td>394</td><td>396</td></tr>
<tr style='background:#fafafa;'><td><b>2 级</b></td><td>398</td><td>400</td><td>402</td><td>404</td></tr>
<tr><td><b>3 级</b></td><td>406</td><td>408</td><td>410</td><td>412</td></tr>
<tr style='background:#fafafa;'><td><b>4 级</b></td><td>414</td><td>416</td><td>418</td><td>420</td></tr>
<tr><td><b>5 级</b></td><td>422</td><td>424</td><td>426</td><td>428</td></tr>
</table>

<h2>宏格式</h2>
<p style='font-family:Consolas,monospace; background:#f5f5f5; padding:8px; border-radius:4px;'>
#define ALMx_NAME &nbsp; level, word, bit
</p>

<h2>计算示例</h2>
<table border='1' cellpadding='6' cellspacing='0' style='border-collapse:collapse; width:100%;'>
<tr style='background:#f0f4ff;'><th>宏</th><th>参数</th><th>计算</th><th>地址</th></tr>
<tr>
  <td style='font-family:Consolas;'>ALM2_door</td>
  <td>2, 0, 12</td>
  <td style='font-family:Consolas;'>390 + ((2-1)×4 + 0)×2</td>
  <td><b>398</b></td>
</tr>
<tr style='background:#fafafa;'>
  <td style='font-family:Consolas;'>ALM3_Scram</td>
  <td>3, 3, 1</td>
  <td style='font-family:Consolas;'>390 + ((3-1)×4 + 3)×2</td>
  <td><b>412</b></td>
</tr>
<tr>
  <td style='font-family:Consolas;'>ALM5_DataErr</td>
  <td>5, 0, 0</td>
  <td style='font-family:Consolas;'>390 + ((5-1)×4 + 0)×2</td>
  <td><b>422</b></td>
</tr>
</table>

<p style='color:#888; margin-top:12px;'>每个 Word 占用 2 个连续 Modbus 寄存器（共 32 bit），覆盖 Modbus 地址 390~429。</p>
""",

    "常见问题": """
<h2>Q: 提示"未找到报警头文件"怎么办？</h2>
<p>说明项目目录选错了，或者目录结构和脚本预期不一致。<br>
解决方法：</p>
<ul>
<li>确认项目目录下存在 alarm*.h 文件（可能在子目录中）</li>
<li>或在高级选项中手动指定文件路径</li>
</ul>

<h2>Q: 轴数显示不对？</h2>
<p>展开高级选项，手动修改"轴数"即可。没有 iodefine.h 时默认 16 轴。</p>

<h2>Q: 什么是"孤儿条目"？</h2>
<p>旧 XML 里有，但是当前 Alarm.h 代码中找不到对应宏定义的报警条目。<br>
合并模式下默认全部保留，确保不会误删。</p>

<h2>Q: 点击生成后弹出了"地址冲突"窗口？</h2>
<p>说明 Alarm.h 中多个宏算出了相同 Modbus 地址。<br>
程序会在一个批量窗口集中列出全部冲突，可逐项选择或一键套用；关闭窗口会取消本次执行。</p>

<h2>Q: 生成后能撤销吗？</h2>
<p>程序在覆盖前会自动备份旧文件为 baojin.xml.bak，改回原名即可恢复。</p>
""",
}


# ═══════════════════════════════════════════════════════════════
# 样式常量
# ═══════════════════════════════════════════════════════════════

CLR_PRIMARY  = "#1565C0"  # 主按钮、标题
CLR_SUCCESS  = "#2E7D32"  # 成功、OK
CLR_WARN     = "#E65100"  # 警告
CLR_ERROR    = "#C62828"  # 错误、冲突
CLR_INFO     = "#555555"  # 普通信息
CLR_GRAY     = "#999999"  # 次要文本

LOG_COLORS = {
    'info':    '#d4d4d4',  # 灰色 — 普通信息
    'success': '#66bb6a',  # 绿色 — 成功
    'warn':    '#ffa726',  # 橙色 — 警告
    'error':   '#ef5350',  # 红色 — 冲突、错误
    'header':  '#64b5f6',  # 蓝色 — 标题/分隔线
    'stat':    '#ce93d8',  # 紫色 — 统计数据
}

BTN_PRIMARY_STYLE = """
    QPushButton {
        background-color: #1565C0; color: white;
        font-weight: bold; min-height: 36px; min-width: 120px;
        font-size: 14px; border: none; border-radius: 4px;
        padding: 6px 20px;
    }
    QPushButton:hover { background-color: #1976D2; }
    QPushButton:pressed { background-color: #0D47A1; }
    QPushButton:disabled { background-color: #90CAF9; }
"""

BTN_SECONDARY_STYLE = """
    QPushButton {
        background-color: transparent; color: #1565C0;
        font-weight: bold; min-height: 36px; min-width: 80px;
        font-size: 13px; border: 1px solid #1565C0; border-radius: 4px;
        padding: 6px 16px;
    }
    QPushButton:hover { background-color: #E3F2FD; }
    QPushButton:pressed { background-color: #BBDEFB; }
    QPushButton:disabled { color: #999; border-color: #ccc; }
"""

BTN_TOOL_STYLE = """
    QPushButton {
        background: transparent; color: #666;
        min-height: 30px; min-width: 60px;
        font-size: 12px; border: 1px solid #ddd; border-radius: 3px;
        padding: 4px 12px;
    }
    QPushButton:hover { background: #f5f5f5; color: #333; }
"""

STATUS_CARD_STYLE = """
    QFrame#statusCard {
        background: #FFFFFF;
        border: 1px solid #e0e0e0;
        border-radius: 5px;
        padding: 8px;
    }
"""


def analyze_alarm_candidates(root, paths):
    """分析并排序报警头文件候选项，优先返回解析最完整的文件。"""
    details = []
    for path in paths:
        absolute = os.path.abspath(path)
        try:
            relative = os.path.relpath(absolute, root)
        except ValueError:
            relative = absolute
        detail = {
            'path': absolute,
            'relative_path': relative,
            'macros': 0,
            'skipped': 0,
            'encoding': '',
            'error': '',
        }
        try:
            summary = analyze_alarm_header(absolute)
            detail.update({
                'macros': summary.get('macros', 0),
                'skipped': summary.get('skipped', 0),
                'encoding': summary.get('encoding', ''),
            })
        except Exception as exc:
            detail['error'] = str(exc)
        depth = len(relative.replace('\\', '/').split('/'))
        detail['_score'] = (
            int(detail['macros'] > 0),
            detail['macros'],
            -detail['skipped'],
            int(os.path.basename(absolute).lower() == 'alarm.h'),
            -depth,
        )
        details.append(detail)
    details.sort(key=lambda item: item['relative_path'].casefold())
    details.sort(key=lambda item: item['_score'], reverse=True)
    for index, detail in enumerate(details):
        detail['recommended'] = index == 0 and detail['macros'] > 0
        detail.pop('_score', None)
    return details


def format_result_report(result):
    """将结构化执行结果格式化为便于归档的文本报告。"""
    lines = [
        "=" * 60,
        "  报警表处理报告",
        "=" * 60,
        f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"模式: {result.get('_run_mode') or ('检测' if result.get('_is_check') else '处理')}",
        f"状态: {'成功' if result.get('success') else '失败'}",
        f"宏数量: {result.get('macros', 0)}",
        f"结果条目: {result.get('entries', 0)}",
    ]
    if result.get('output'):
        lines.append(f"输出文件: {result['output']}")
    blank_templates = result.get('blank_alarm_templates_ignored', 0)
    if blank_templates:
        lines.append(f"旧 XML 空白预留项: {blank_templates}（已自动忽略）")
    if result.get('error'):
        lines.extend(["", "--- 错误 ---", str(result['error'])])

    changes = result.get('changes') or []
    lines.extend(["", f"--- 变更 ({len(changes)}) ---"])
    if not changes:
        lines.append("无")
    for change in changes:
        if isinstance(change, dict):
            lines.append(
                f"[{change.get('type', '')}] {change.get('var_name', '')} | "
                f"{change.get('old_desc', '')} -> {change.get('new_desc', '')}")
        else:
            lines.append(str(change))

    issues = result.get('issues') or []
    fallback = []
    if not issues:
        fallback.extend(result.get('addr_warnings', []))
        fallback.extend(result.get('overflow_warnings', []))
        fallback.extend(result.get('gap_warnings', []))
        fallback.extend(result.get('sparse_warnings', []))
        for var_name, first, second in result.get('conflict_details', []):
            fallback.append(
                f"{var_name}: {first.get('source', '?')} / {second.get('source', '?')}")
    lines.extend(["", f"--- 问题 ({len(issues) or len(fallback)}) ---"])
    if issues:
        for issue in issues:
            if isinstance(issue, dict):
                location, _, _ = MainWindow._format_issue_location(issue)
                suffix = f" | {location}" if location else ""
                lines.append(
                    f"[{issue.get('severity', '提示')}] "
                    f"{issue.get('problem', '')} | {issue.get('action', '')}{suffix}")
            else:
                lines.append(str(issue))
    else:
        lines.extend(fallback or ["无"])

    word_bits = result.get('word_bits') or {}
    lines.extend(["", f"--- 地址占用 ({len(word_bits)}) ---"])
    if not word_bits:
        lines.append("无")
    for key, bits in sorted(word_bits.items()):
        lines.append(f"{key}: {len(bits)}/32 [{', '.join(map(str, bits))}]")
    lines.append("")
    return '\n'.join(lines)


# ═══════════════════════════════════════════════════════════════
# 帮助对话框
# ═══════════════════════════════════════════════════════════════

class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("帮助 — 昆仑触摸屏报警表生成器")
        self.resize(700, 520)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()
        for title, html in HELP_CONTENT.items():
            text = QTextEdit()
            text.setReadOnly(True)
            text.setHtml(html)
            tabs.addTab(text, title)

        layout.addWidget(tabs)

        btn = QDialogButtonBox(QDialogButtonBox.Close)
        btn.rejected.connect(self.close)
        btn.accepted.connect(self.close)
        layout.addWidget(btn)


# ═══════════════════════════════════════════════════════════════
# 结果摘要弹窗
# ═══════════════════════════════════════════════════════════════

class ResultDialog(QDialog):
    """生成/检测完成后弹出的结果摘要对话框 — 简约大气风格。"""

    # 优雅配色
    C_BG      = "#FAFAFA"
    C_CARD    = "#FFFFFF"
    C_ERR     = "#DC2626"
    C_WARN    = "#D97706"
    C_OK      = "#059669"
    C_ACCENT  = "#4F46E5"
    C_HINT    = "#6366F1"   # 提示级（位间隙/低利用率）
    C_TEXT    = "#1F2937"
    C_MUTED   = "#9CA3AF"
    C_BORDER  = "#E5E7EB"

    def __init__(self, result: dict, is_check: bool = False, parent=None):
        super().__init__(parent)
        self.result = result
        self.is_check = is_check
        self.setWindowTitle("检测报告" if is_check else "生成报告")
        self.resize(780, 580)
        self.setMinimumSize(600, 400)
        self.setStyleSheet(f"QDialog {{ background:{self.C_BG}; }}")
        self._setup_ui()

    def _setup_ui(self):
        r = self.result
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(32, 24, 32, 20)

        # ---- 顶部：圆形图标 + 标题 + 副标题 ----
        severity = r.get('severity', 0)
        if severity >= 2:
            dot_color, title_text, subtitle = self.C_ERR, "检测不通过", "存在地址冲突需要修正"
        elif r.get('success') is False:
            dot_color, title_text, subtitle = self.C_ERR, "执行失败", r.get('error', '未知错误')
        elif (r.get('addr_warnings') or r.get('overflow_warnings')
              or r.get('conflicts') or r.get('conflict_decisions')):
            dot_color, title_text, subtitle = self.C_WARN, "完成", "有警告项建议检查"
        else:
            dot_color, title_text, subtitle = self.C_OK, "顺利通过", "未发现任何问题"

        top_row = QHBoxLayout()
        top_row.setSpacing(16)

        dot = QLabel()
        dot.setFixedSize(48, 48)
        dot.setStyleSheet(
            f"background:{dot_color}; border-radius:24px; "
            f"min-width:48px; min-height:48px; max-width:48px; max-height:48px;")
        dot.setAlignment(Qt.AlignCenter)
        top_row.addWidget(dot)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        tl = QLabel(title_text)
        tl.setStyleSheet(f"color:{self.C_TEXT}; font-size:20px; font-weight:bold;")
        title_col.addWidget(tl)
        sub = QLabel(subtitle)
        sub.setStyleSheet(f"color:{self.C_MUTED}; font-size:13px;")
        title_col.addWidget(sub)
        top_row.addLayout(title_col)
        top_row.addStretch()
        layout.addLayout(top_row)

        # ---- 统计徽章行 ----
        badges = QHBoxLayout()
        badges.setSpacing(12)

        if self.is_check:
            badges.addWidget(self._badge("宏", r.get('macros', 0)))
            badges.addWidget(self._badge("条目", r.get('entries', 0)))
            if r.get('conflicts', 0):
                badges.addWidget(self._badge("冲突", r.get('conflicts', 0), self.C_ERR))
            if len(r.get('addr_warnings', [])):
                badges.addWidget(self._badge("地址警告", len(r.get('addr_warnings', [])), self.C_WARN))
            if len(r.get('overflow_warnings', [])):
                badges.addWidget(self._badge("越界", len(r.get('overflow_warnings', [])), self.C_WARN))
            if len(r.get('sparse_warnings', [])):
                badges.addWidget(self._badge("低利用率", len(r.get('sparse_warnings', [])), self.C_HINT))
            if len(r.get('gap_warnings', [])):
                badges.addWidget(self._badge("位间隙", len(r.get('gap_warnings', [])), self.C_HINT))
        else:
            badges.addWidget(self._badge("总条目", r.get('entries', 0)))
            badges.addWidget(self._badge("孤儿保留", r.get('orphans_kept', 0)))
            if r.get('orphans_deleted', 0):
                badges.addWidget(self._badge("孤儿删除", r.get('orphans_deleted', 0), self.C_WARN))
            if len(r.get('addr_warnings', [])):
                badges.addWidget(self._badge("警告", len(r.get('addr_warnings', [])), self.C_WARN))
        badges.addStretch()
        layout.addLayout(badges)

        # ---- 详情列表 ----
        conflicts = r.get('conflict_details', [])
        addr_warns = r.get('addr_warnings', [])
        overflow_warns = r.get('overflow_warnings', [])
        gap_warns = r.get('gap_warnings', [])
        sparse_warns = r.get('sparse_warnings', [])

        word_bits = r.get('word_bits', {})
        has_details = (conflicts or addr_warns or overflow_warns
                       or gap_warns or sparse_warns or word_bits)
        if has_details:
            # 简洁分割
            sep = QFrame()
            sep.setFrameShape(QFrame.HLine)
            sep.setStyleSheet(f"QFrame {{ color:{self.C_BORDER}; }}")
            layout.addWidget(sep)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setStyleSheet("QScrollArea { border:none; background:transparent; }")

            detail_w = QWidget()
            detail_w.setStyleSheet(f"background:transparent;")
            detail_layout = QVBoxLayout(detail_w)
            detail_layout.setSpacing(8)
            detail_layout.setContentsMargins(0, 0, 0, 0)

            # 冲突
            for vn, a, b in (conflicts or []):
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background:{self.C_CARD}; border:1px solid {self.C_BORDER}; "
                    f"border-left:3px solid {self.C_ERR}; border-radius:4px; "
                    f"padding:10px 14px; }}")
                cl = QVBoxLayout(card)
                cl.setSpacing(4)
                cl.setContentsMargins(0, 0, 0, 0)
                hdr = QLabel(
                    f"<b style='color:{self.C_ERR};font-size:14px;'>{vn}</b>"
                    f"<span style='color:{self.C_MUTED};font-size:12px;margin-left:12px;'>"
                    f"{a.get('source','')}  ↔  {b.get('source','')}</span>")
                cl.addWidget(hdr)
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_MUTED};'>└ 选项1</span>  "
                    f"<span style='color:{self.C_TEXT};'>{a['desc']}</span>"))
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_MUTED};'>└ 选项2</span>  "
                    f"<span style='color:{self.C_TEXT};'>{b['desc']}</span>"))
                detail_layout.addWidget(card)

            # 地址警告
            for w in (addr_warns or []):
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background:{self.C_CARD}; border:1px solid {self.C_BORDER}; "
                    f"border-left:3px solid {self.C_WARN}; border-radius:4px; "
                    f"padding:8px 14px; }}")
                cl = QHBoxLayout(card)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_MUTED};font-size:11px;'>地址不一致</span>"))
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_TEXT};font-size:13px;'>{w}</span>"))
                cl.addStretch()
                detail_layout.addWidget(card)

            # 越界警告
            for w in (overflow_warns or []):
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background:{self.C_CARD}; border:1px solid {self.C_BORDER}; "
                    f"border-left:3px solid {self.C_WARN}; border-radius:4px; "
                    f"padding:8px 14px; }}")
                cl = QHBoxLayout(card)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_MUTED};font-size:11px;'>边界越界</span>"))
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_TEXT};font-size:13px;'>{w}</span>"))
                cl.addStretch()
                detail_layout.addWidget(card)

            # 低利用率 — 蓝色提示（非警告，仅建议检查）
            for w in (sparse_warns or []):
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background:{self.C_CARD}; border:1px solid {self.C_BORDER}; "
                    f"border-left:3px solid {self.C_HINT}; border-radius:4px; "
                    f"padding:6px 14px; }}")
                cl = QHBoxLayout(card)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_HINT};font-size:11px;font-weight:bold;'>低利用率</span>"))
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_MUTED};font-size:12px;'>{w}</span>"))
                cl.addStretch()
                detail_layout.addWidget(card)

            # 位间隙 — 蓝色提示（非警告，仅建议检查）
            for w in (gap_warns or []):
                card = QFrame()
                card.setStyleSheet(
                    f"QFrame {{ background:{self.C_CARD}; border:1px solid {self.C_BORDER}; "
                    f"border-left:3px solid {self.C_HINT}; border-radius:4px; "
                    f"padding:6px 14px; }}")
                cl = QHBoxLayout(card)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_HINT};font-size:11px;font-weight:bold;'>位间隙</span>"))
                cl.addWidget(QLabel(
                    f"<span style='color:{self.C_MUTED};font-size:12px;'>{w}</span>"))
                cl.addStretch()
                detail_layout.addWidget(card)

            # 位占用一览（紧凑网格）
            if word_bits:
                detail_layout.addSpacing(8)
                title_lbl = QLabel(
                    f"<span style='color:{self.C_MUTED};font-size:11px;font-weight:bold;'>"
                    f"位占用一览</span>")
                detail_layout.addWidget(title_lbl)

                # 按 Level 分组
                grouped = {}
                for key, bits in sorted(word_bits.items()):
                    lv_str, wrd_str = key.split(',')
                    lv = int(lv_str)
                    grouped.setdefault(lv, []).append((int(wrd_str), bits))

                for lv in sorted(grouped):
                    words = grouped[lv]
                    row_text = f"<b>L{lv}</b>  "
                    for wrd, bits in words:
                        idx = (lv - 1) * 4 + wrd
                        base = 390 + idx * 2
                        pct = len(bits) * 100 // 32
                        # 颜色：>75% 绿色, 25-75% 灰色, <25% 紫色
                        if pct > 75: c = self.C_OK
                        elif pct > 25: c = self.C_MUTED
                        else: c = self.C_HINT
                        row_text += (f"<span style='color:{c};margin-right:16px;'>"
                                     f"W{wrd} ({base}) {len(bits)}/32</span>")
                    lbl = QLabel(row_text)
                    lbl.setStyleSheet(f"font-size:12px; padding:2px 0;")
                    detail_layout.addWidget(lbl)

            detail_layout.addStretch()
            scroll.setWidget(detail_w)
            layout.addWidget(scroll, 1)

        # ---- 按钮栏 ----
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        if self.is_check:
            btn_export = QPushButton("导出报告 (TXT)")
            btn_export.setStyleSheet(f"""
                QPushButton {{ background:{self.C_ACCENT}; color:white; border:none;
                border-radius:4px; padding:6px 18px; font-size:13px; font-weight:bold; }}
                QPushButton:hover {{ background:#4338CA; }}
            """)
            btn_export.setToolTip("将检测报告导出为文本文件")
            btn_export.clicked.connect(self._export_txt)
            btn_row.addWidget(btn_export)

        if not self.is_check and r.get('output') and os.path.exists(r['output']):
            btn_dir = QPushButton("打开目录")
            btn_dir.setStyleSheet(f"""
                QPushButton {{ background:transparent; color:{self.C_ACCENT};
                border:1px solid {self.C_BORDER}; border-radius:4px;
                padding:6px 16px; font-size:13px; }}
                QPushButton:hover {{ background:#F3F4F6; }}
            """)
            btn_dir.clicked.connect(self._open_dir)
            btn_row.addWidget(btn_dir)

        btn_row.addStretch()
        btn_close = QPushButton("关闭")
        btn_close.setStyleSheet(f"""
            QPushButton {{ background:transparent; color:{self.C_MUTED};
            border:1px solid {self.C_BORDER}; border-radius:4px;
            padding:6px 16px; font-size:13px; }}
            QPushButton:hover {{ color:{self.C_TEXT}; border-color:{self.C_MUTED}; }}
        """)
        btn_close.clicked.connect(self.close)
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _badge(self, label: str, count: int, accent: str = None) -> QWidget:
        """简约统计徽章: [数量 标签]"""
        w = QWidget()
        lo = QHBoxLayout(w)
        lo.setSpacing(6)
        lo.setContentsMargins(0, 0, 0, 0)
        num = QLabel(str(count))
        c = accent or self.C_ACCENT
        num.setStyleSheet(f"color:{c}; font-size:28px; font-weight:600;")
        lo.addWidget(num)
        lbl = QLabel(label)
        lbl.setStyleSheet(f"color:{self.C_MUTED}; font-size:13px; padding-top:8px;")
        lo.addWidget(lbl)
        return w

    def _open_dir(self):
        r = self.result
        target = None
        if r.get('output') and os.path.exists(os.path.dirname(r['output'])):
            target = os.path.dirname(r['output'])
        if target:
            os.startfile(target)

    def _export_txt(self):
        """导出检测报告为 TXT 文件。"""
        default_name = "alarm_check_report.txt"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出检测报告", default_name,
            "文本文件 (*.txt);;所有文件 (*)")
        if not path:
            return

        r = self.result
        lines = []
        lines.append("=" * 60)
        lines.append("  报警头文件检测报告")
        lines.append("=" * 60)
        lines.append(f"  报警宏:     {r.get('macros', 0)}")
        lines.append(f"  展开条目:   {r.get('entries', 0)}")
        lines.append(f"  严重冲突:   {r.get('conflicts', 0)}")
        lines.append(f"  地址警告:   {len(r.get('addr_warnings', []))}")
        lines.append(f"  越界警告:   {len(r.get('overflow_warnings', []))}")
        lines.append(f"  位间隙:     {len(r.get('gap_warnings', []))}")
        lines.append(f"  低利用率:   {len(r.get('sparse_warnings', []))}")
        lines.append("")

        for lv, cnt in sorted((r.get('level_counts', {})).items()):
            lines.append(f"  Level {lv}: {cnt} 条")

        conflicts = r.get('conflict_details', [])
        if conflicts:
            lines.append("")
            lines.append(f"--- 地址冲突 ({len(conflicts)} 处) ---")
            for vn, a, b in conflicts:
                lines.append(f"  [{vn}]")
                lines.append(f"    [1] {a['desc']}  ({a.get('source', '')})")
                lines.append(f"    [2] {b['desc']}  ({b.get('source', '')})")

        addr_warns = r.get('addr_warnings', [])
        if addr_warns:
            lines.append("")
            lines.append(f"--- 地址不一致警告 ({len(addr_warns)} 处) ---")
            for w in addr_warns:
                lines.append(f"  {w}")

        overflow_warns = r.get('overflow_warnings', [])
        if overflow_warns:
            lines.append("")
            lines.append(f"--- 边界越界警告 ({len(overflow_warns)} 处) ---")
            for w in overflow_warns:
                lines.append(f"  {w}")

        gap_warns = r.get('gap_warnings', [])
        if gap_warns:
            lines.append("")
            lines.append(f"--- 位间隙过大 ({len(gap_warns)} 处) ---")
            for w in gap_warns:
                lines.append(f"  {w}")

        sparse_warns = r.get('sparse_warnings', [])
        if sparse_warns:
            lines.append("")
            lines.append(f"--- 低利用率警告 ({len(sparse_warns)} 处) ---")
            for w in sparse_warns:
                lines.append(f"  {w}")

        word_bits = r.get('word_bits', {})
        if word_bits:
            lines.append("")
            lines.append("--- 位占用一览 ---")
            for key, bits in sorted(word_bits.items()):
                lines.append(f"  {key}: {len(bits)}/32 bits [{','.join(str(b) for b in bits)}]")

        lines.append("")
        severity = r.get('severity', 0)
        if severity == 0:
            lines.append("结论: 检测通过")
        elif severity == 1:
            lines.append("结论: 有警告，建议检查")
        else:
            lines.append("结论: 检测不通过，存在严重冲突")

        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines))
            QMessageBox.information(self, "导出成功",
                                    f"报告已导出到:\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))


# ═══════════════════════════════════════════════════════════════
# 工作线程
# ═══════════════════════════════════════════════════════════════

class ScanThread(QThread):
    """仅做文件系统搜索；结果过期或被取消时不会更新界面。"""
    progress_signal = Signal(str, int)
    finished_signal = Signal(int, dict)

    def __init__(self, serial, root):
        super().__init__()
        self.serial = serial
        self.root = root

    def run(self):
        try:
            self.progress_signal.emit("正在搜索报警头文件...", 15)
            alarms = find_alarm_headers(self.root)
            if self.isInterruptionRequested():
                return
            self.progress_signal.emit("正在评估候选文件...", 40)
            alarm_details = analyze_alarm_candidates(self.root, alarms)
            alarms = [detail['path'] for detail in alarm_details]
            if self.isInterruptionRequested():
                return
            self.progress_signal.emit("正在搜索 iodefine.h...", 55)
            io_path = find_file(self.root, 'iodefine.h')
            if self.isInterruptionRequested():
                return
            self.progress_signal.emit("正在读取项目摘要...", 80)
            result = {
                'alarms': alarms,
                'alarm_details': alarm_details,
                'iodefine_h': io_path,
            }
            self.progress_signal.emit("项目扫描完成", 100)
            self.finished_signal.emit(self.serial, result)
        except Exception as exc:
            self.finished_signal.emit(
                self.serial, {'alarms': [], 'iodefine_h': None,
                              'error': str(exc)})

class WorkerThread(QThread):
    log_signal = Signal(str)
    progress_signal = Signal(str, int)
    conflict_signal = Signal(str, dict, dict)
    conflicts_signal = Signal(list)
    orphans_signal = Signal(dict, bool)
    finished_signal = Signal(dict)
    error_signal = Signal(str)

    def __init__(self, config: GenerationConfig,
                 conflict_choices=None, orphan_answer=None):
        super().__init__()
        self.config = config
        self._cached_conflict_choices = conflict_choices
        self._has_cached_orphan_answer = orphan_answer is not None
        self._cached_orphan_answer = orphan_answer
        self._conflict_answer = None
        self._conflicts_answer = None
        self._orphans_answer = None
        self._conflict_waiting = False
        self._conflicts_waiting = False
        self._orphans_waiting = False

    def run(self):
        try:
            self._run_impl()
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self.log_signal.emit(f"\n[ERROR] 内部异常:\n{tb}")
            self.finished_signal.emit({
                'success': False,
                'error': str(e),
            })

    def _run_impl(self):
        job = GenerationJob(self.config)
        job.on_log = lambda msg: self.log_signal.emit(msg)
        job.on_progress = lambda stage, value: self.progress_signal.emit(
            stage, int(value))
        job.is_cancelled = self.isInterruptionRequested

        def on_conflict(vn, a, b):
            self._conflict_waiting = True
            self.conflict_signal.emit(vn, a, b)
            while self._conflict_waiting:
                if self.isInterruptionRequested():
                    return 'cancel'
                self.msleep(50)
            return self._conflict_answer

        def on_conflicts(conflicts):
            if (self._cached_conflict_choices is not None and
                    len(self._cached_conflict_choices) == len(conflicts)):
                return list(self._cached_conflict_choices)
            self._conflicts_waiting = True
            self.conflicts_signal.emit(conflicts)
            while self._conflicts_waiting:
                if self.isInterruptionRequested():
                    return 'cancel'
                self.msleep(50)
            return self._conflicts_answer

        def on_orphans(orphans, prune):
            if self._has_cached_orphan_answer:
                return dict(self._cached_orphan_answer)
            self._orphans_waiting = True
            self.orphans_signal.emit(orphans, prune)
            while self._orphans_waiting:
                if self.isInterruptionRequested():
                    return {}
                self.msleep(50)
            return self._orphans_answer

        job.on_conflict = on_conflict
        job.on_conflicts = on_conflicts
        job.on_orphans = on_orphans
        result = job.run()
        self.finished_signal.emit(result)

    def resolve_conflict(self, answer: str):
        self._conflict_answer = answer
        self._conflict_waiting = False

    def resolve_conflicts(self, answers):
        self._conflicts_answer = answers
        self._conflicts_waiting = False

    def resolve_orphans(self, answer: dict):
        self._orphans_answer = answer
        self._orphans_waiting = False

    def cancel(self):
        self.requestInterruption()
        self._conflict_answer = 'cancel'
        self._conflicts_answer = 'cancel'
        self._orphans_answer = {}
        self._conflict_waiting = False
        self._conflicts_waiting = False
        self._orphans_waiting = False


# ═══════════════════════════════════════════════════════════════
# 冲突解决对话框 (增强版)
# ═══════════════════════════════════════════════════════════════

class ConflictDialog(QDialog):
    def __init__(self, var_name: str, entry_a: dict, entry_b: dict,
                 continue_text="应用选择并继续生成", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"地址冲突 — {var_name}")
        self.setMinimumWidth(550)
        self._continue_text = continue_text
        self._setup_ui(var_name, entry_a, entry_b)

    def _setup_ui(self, var_name, a, b):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # 标题
        title = QLabel(f"<b>两个报警宏映射到同一地址</b>")
        layout.addWidget(title)
        addr_label = QLabel(
            f"<span style='color:{CLR_ERROR};font-size:14px;font-weight:bold;'>{var_name}</span>")
        layout.addWidget(addr_label)

        # 选项1 — 绿色边框
        g1 = QFrame()
        g1.setStyleSheet(f"QFrame#opt1 {{ border:2px solid {CLR_SUCCESS}; border-radius:4px; padding:8px; }}")
        g1.setObjectName("opt1")
        l1 = QVBoxLayout(g1)
        l1.addWidget(QLabel(f"<b style='color:{CLR_SUCCESS}'>选项 1</b> — {a.get('source', '?')}"))
        l1.addWidget(QLabel(f"描述: {a['desc']}"))
        layout.addWidget(g1)

        # 选项2 — 红色边框
        g2 = QFrame()
        g2.setStyleSheet(f"QFrame#opt2 {{ border:2px solid {CLR_ERROR}; border-radius:4px; padding:8px; }}")
        g2.setObjectName("opt2")
        l2 = QVBoxLayout(g2)
        l2.addWidget(QLabel(f"<b style='color:{CLR_ERROR}'>选项 2</b> — {b.get('source', '?')}"))
        l2.addWidget(QLabel(f"描述: {b['desc']}"))
        layout.addWidget(g2)

        # 建议
        hint = QLabel(
            f"<span style='color:{CLR_WARN};'>建议：根本解决方法是回 Alarm.h 修正重复的 level/word/bit 定义。</span>")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # 选择
        layout.addWidget(QLabel("<b>处理方式:</b>"))
        self._rb1 = QRadioButton("保留第1条，丢弃第2条（推荐）")
        self._rb2 = QRadioButton("保留第2条，丢弃第1条")
        self._rb_skip = QRadioButton("都跳过")
        self._rb1.setChecked(True)
        for rb in [self._rb1, self._rb2, self._rb_skip]:
            layout.addWidget(rb)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok)
        btn_box.button(QDialogButtonBox.Ok).setText(self._continue_text)
        btn_box.accepted.connect(self.accept)
        layout.addWidget(btn_box)

    def result(self) -> str:
        if self._rb2.isChecked():   return 'keep_2'
        if self._rb_skip.isChecked(): return 'skip'
        return 'keep_1'


class BatchConflictDialog(QDialog):
    """一次展示并处理全部地址冲突，避免连续弹窗。"""
    def __init__(self, conflicts, continue_text="应用选择并继续生成",
                 parent=None):
        super().__init__(parent)
        self.conflicts = conflicts
        self._choices = []
        self._continue_text = continue_text
        self.setWindowTitle(f"批量处理地址冲突（{len(conflicts)} 处）")
        self.resize(900, 480)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        hint = QLabel(
            "全部冲突集中列在这里。默认保留第一条；可逐项调整，"
            "也可一键套用到所有冲突。关闭窗口会取消本次执行。")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        table = QTableWidget(len(self.conflicts), 5)
        table.setHorizontalHeaderLabels(
            ["地址", "第1条（来源 / 描述）", "第2条（来源 / 描述）",
             "处理方式", "修复建议"])
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        self._choices = []
        for row, (var_name, first, second) in enumerate(self.conflicts):
            values = [
                var_name,
                f"{first.get('source', '?')} / {first.get('desc', '')}",
                f"{second.get('source', '?')} / {second.get('desc', '')}",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                table.setItem(row, column, item)
            combo = QComboBox()
            combo.addItem("保留第1条", 'keep_1')
            combo.addItem("保留第2条", 'keep_2')
            combo.addItem("两条都跳过", 'skip')
            table.setCellWidget(row, 3, combo)
            self._choices.append(combo)
            table.setItem(row, 4, QTableWidgetItem("回 Alarm.h 修正重复地址"))
        layout.addWidget(table, 1)

        apply_row = QHBoxLayout()
        apply_row.addWidget(QLabel("全部设为："))
        for label, choice in (("保留第1条", 'keep_1'),
                              ("保留第2条", 'keep_2'),
                              ("全部跳过", 'skip')):
            button = QPushButton(label)
            button.clicked.connect(
                lambda checked=False, value=choice: self._set_all(value))
            apply_row.addWidget(button)
        apply_row.addStretch()
        layout.addLayout(apply_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(self._continue_text)
        buttons.button(QDialogButtonBox.Cancel).setText("取消本次执行")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_all(self, choice):
        for combo in self._choices:
            index = combo.findData(choice)
            combo.setCurrentIndex(index)

    def choices(self):
        return [combo.currentData() for combo in self._choices]


# ═══════════════════════════════════════════════════════════════
# 孤儿选择对话框
# ═══════════════════════════════════════════════════════════════

class OrphanDialog(QDialog):
    def __init__(self, orphans: dict, prune: bool, parent=None):
        super().__init__(parent)
        self.orphans = orphans
        self.setWindowTitle("孤儿条目处理 — 旧XML有但代码中已删除的报警")
        self.setMinimumWidth(500)
        self.setMinimumHeight(350)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            f"<b>以下 {len(self.orphans)} 条报警在旧 XML 中存在，"
            f"但当前 Alarm.h 中找不到对应定义：</b>"
        ))
        layout.addWidget(QLabel(
            "默认全选保留（推荐）。取消勾选的条目将被删除。"
        ))

        self._list = QListWidget()
        for vn, (block, desc) in sorted(self.orphans.items()):
            item = QListWidgetItem(f"{vn}  →  {desc}")
            item.setData(Qt.UserRole, vn)
            item.setCheckState(Qt.Checked)
            self._list.addItem(item)
        layout.addWidget(self._list)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("全选")
        btn_none = QPushButton("全不选")
        btn_all.clicked.connect(lambda: self._set_all(Qt.Checked))
        btn_none.clicked.connect(lambda: self._set_all(Qt.Unchecked))
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _set_all(self, state):
        for i in range(self._list.count()):
            self._list.item(i).setCheckState(state)

    def get_kept(self) -> dict:
        keep = {}
        for i in range(self._list.count()):
            item = self._list.item(i)
            if item.checkState() == Qt.Checked:
                vn = item.data(Qt.UserRole)
                keep[vn] = self.orphans[vn]
        return keep


# ═══════════════════════════════════════════════════════════════
# 可折叠面板
# ═══════════════════════════════════════════════════════════════

class CollapsiblePanel(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self._expanded = False
        self._title = title

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)

        self._btn = QToolButton()
        self._btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._btn.setText(f"▶ {title}")
        self._btn.setCheckable(True)
        self._btn.setChecked(False)
        self._btn.clicked.connect(self._toggle)
        self._outer.addWidget(self._btn)

        self._content = QWidget()
        self._content.setVisible(False)
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(20, 4, 0, 4)
        self._outer.addWidget(self._content)

    def _toggle(self):
        self._expanded = not self._expanded
        arrow = "▼" if self._expanded else "▶"
        self._btn.setText(f"{arrow} {self._title}")
        self._content.setVisible(self._expanded)

    def addWidget(self, w):
        self._content_layout.addWidget(w)

    def addLayout(self, layout):
        self._content_layout.addLayout(layout)

    def setExpanded(self, expanded: bool):
        if bool(expanded) != self._expanded:
            self._toggle()

    def isExpanded(self):
        return self._expanded


# ═══════════════════════════════════════════════════════════════
# 主窗口
# ═══════════════════════════════════════════════════════════════

class MainWindow(QMainWindow):
    def __init__(self, settings_store=None):
        super().__init__()
        self.setFont(QFont("Microsoft YaHei UI", 9))
        self.setWindowTitle("昆仑触摸屏报警表生成器")
        self.setMinimumSize(820, 620)
        self.resize(900, 700)

        self._worker = None
        self._scan_worker = None
        self._pending_scan_root = None
        self._scan_serial = 0
        self._last_result = None
        self._conflict_choices = None
        self._orphan_answer = None
        self._active_run_mode = ''
        self._detected_axis_count = 0
        self._axis_auto_text = "轴数: 等待检测..."
        self._axis_auto_color = CLR_GRAY
        self._alarm_candidates = []  # 搜索到的报警头文件列表
        self._alarm_candidate_details = []
        self._output_is_auto = True
        self._merge_is_auto = True
        self._last_auto_output = ''
        self._licensed = True
        self._loading_project = False
        self._actions_available = True
        self._active_config = None
        self._settings = settings_store or ProjectSettings()
        self._detected_iodefine_path = ''
        self._detect_timer = QTimer(self)
        self._detect_timer.setSingleShot(True)
        self._detect_timer.setInterval(250)
        self._detect_timer.timeout.connect(self._auto_detect)

        self.setAcceptDrops(True)

        self._setup_ui()
        self._setup_shortcuts()
        self._load_last_config()

    # ----------------------------------------------------------
    # UI 构建
    # ----------------------------------------------------------

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(8)
        main_layout.setContentsMargins(16, 12, 16, 10)

        # ---- 标题栏 ----
        title_row = QHBoxLayout()
        title = QLabel("<h2 style='margin:0;'>昆仑触摸屏报警表生成器</h2>")
        title_row.addWidget(title)
        # 保留该对象用于路径状态和自动化检查，但目录行已经完整展示当前项目，
        # 标题旁不再重复项目名称。
        self._lbl_current_project = QLabel("当前项目: 未选择")
        self._lbl_current_project.hide()
        title_row.addStretch()

        btn_help = QPushButton("帮助")
        btn_help.setIcon(
            self.style().standardIcon(QStyle.SP_TitleBarContextHelpButton))
        btn_help.setFixedWidth(72)
        btn_help.setToolTip("查看功能介绍、使用方法和常见问题")
        btn_help.clicked.connect(self._show_help)
        title_row.addWidget(btn_help)
        main_layout.addLayout(title_row)

        # ---- 项目目录 / 最近项目 / 拖拽 ----
        main_layout.addLayout(self._build_root_row())

        # ---- 检测状态卡片 ----
        main_layout.addWidget(self._build_status_card())

        # ---- 高级选项 ----
        self._advanced = CollapsiblePanel("高级选项")
        self._advanced.addWidget(self._build_advanced_options())
        main_layout.addWidget(self._advanced)

        # ---- 操作按钮 ----
        main_layout.addLayout(self._build_action_buttons())
        self._connect_action_state_updates()

        # ---- 结构化结果 ----
        main_layout.addWidget(self._build_result_tabs(), 1)

        # ---- 状态栏 ----
        self._status = QStatusBar()
        # 进度条
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)  # 不确定模式
        self._progress.setMaximumWidth(150)
        self._progress.setMaximumHeight(16)
        self._progress.hide()
        self._status.addWidget(self._progress)

        self._btn_cancel = QPushButton("取消")
        self._btn_cancel.setToolTip("停止当前扫描或生成；尚未写入的内容不会落盘")
        self._btn_cancel.clicked.connect(self._cancel_current_operation)
        self._btn_cancel.hide()
        self._status.addWidget(self._btn_cancel)

        self.setStatusBar(self._status)
        self._setup_drop_overlay(central)

    def _build_root_row(self):
        row = QHBoxLayout()
        lbl = QLabel("<b>项目目录</b>")
        lbl.setToolTip("选择你的嵌入式项目的根目录，程序会自动搜索 alarm*.h 和 iodefine.h")
        row.addWidget(lbl)

        self._edit_root = QLineEdit()
        self._edit_root.setPlaceholderText("选择项目目录")
        self._edit_root.textChanged.connect(self._on_root_changed)
        row.addWidget(self._edit_root, 1)

        btn = QPushButton("浏览...")
        btn.setObjectName("browseProjectButton")
        btn.clicked.connect(self._browse_root)
        row.addWidget(btn)

        self._combo_recent = QComboBox()
        self._combo_recent.setMinimumWidth(125)
        self._combo_recent.setMaximumWidth(180)
        self._combo_recent.setToolTip("最近使用的项目；路径失效的记录会保留并标注")
        self._combo_recent.currentIndexChanged.connect(self._on_recent_selected)
        row.addWidget(self._combo_recent)

        self._drop_hint = QLabel("拖入文件/目录")
        self._drop_hint.hide()
        self._drop_hint.setToolTip(
            "可将项目文件夹、Alarm*.h、iodefine.h 或 XML 拖到窗口任意位置")
        row.addWidget(self._drop_hint)
        return row

    def _setup_drop_overlay(self, central):
        self._drop_overlay = QLabel(
            "松开即可自动识别项目文件和目录", central)
        self._drop_overlay.setAlignment(Qt.AlignCenter)
        self._drop_overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._drop_overlay.setStyleSheet(
            "QLabel { color:#0D47A1; background:rgba(227,242,253,235); "
            "border:2px dashed #1976D2; border-radius:6px; "
            "font-size:18px; font-weight:bold; }")
        self._drop_overlay.setGeometry(central.rect())
        self._drop_overlay.hide()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
            self._drop_filter_installed = True

    def _set_drop_active(self, active):
        if not hasattr(self, '_drop_overlay'):
            return
        if active:
            self._drop_overlay.setGeometry(self.centralWidget().rect())
            self._drop_overlay.show()
            self._drop_overlay.raise_()
            self._drop_hint.setText("松开以导入")
            self._drop_hint.setStyleSheet(
                f"color:{CLR_PRIMARY}; font-size:11px; font-weight:bold;")
        else:
            self._drop_overlay.hide()
            self._drop_hint.setText("拖入文件/目录")
            self._drop_hint.setStyleSheet(
                "color:#78909C; font-size:11px; padding:0 2px;")

    def _build_status_card(self):
        frame = QFrame()
        frame.setObjectName("statusCard")
        frame.setStyleSheet(STATUS_CARD_STYLE)

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.addWidget(QLabel("<b>项目摘要</b>"))
        header.addStretch()
        self._lbl_input_validation = QLabel("请选择项目目录")
        self._lbl_input_validation.setStyleSheet(
            f"color:{CLR_ERROR}; font-size:12px; font-weight:bold;")
        self._lbl_input_validation.setWordWrap(False)
        header.addWidget(self._lbl_input_validation)
        layout.addLayout(header)

        content = QHBoxLayout()
        content.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(2)
        left.setContentsMargins(0, 0, 0, 0)
        alarm_caption = QLabel("报警文件")
        alarm_caption.setStyleSheet(f"color:{CLR_GRAY}; font-size:11px;")
        left.addWidget(alarm_caption)

        # -- Alarm header（含下拉框） --
        r0 = QHBoxLayout()
        self._combo_alarm = QComboBox()
        self._combo_alarm.setMinimumWidth(180)
        self._combo_alarm.setToolTip("自动搜索到的报警头文件，可手动切换")
        self._combo_alarm.currentTextChanged.connect(self._on_alarm_selected)
        self._combo_alarm.hide()
        self._lbl_alarm_path = QLabel()
        self._lbl_alarm_path.setWordWrap(False)
        r0.addWidget(self._combo_alarm, 1)
        r0.addWidget(self._lbl_alarm_path, 1)
        left.addLayout(r0)

        self._lbl_alarm_meta = QLabel("尚未检测")
        self._lbl_alarm_meta.setStyleSheet(f"color:{CLR_GRAY}; font-size:12px;")
        self._lbl_alarm_meta.setWordWrap(False)
        left.addWidget(self._lbl_alarm_meta)

        # iodefine.h 的完整路径仅用于内部状态和悬停详情。
        self._lbl_io = QLabel("iodefine.h: 等待选择项目目录...")
        self._lbl_io.hide()

        center = QVBoxLayout()
        center.setSpacing(2)
        center.setContentsMargins(0, 0, 0, 0)
        axis_caption = QLabel("轴配置")
        axis_caption.setStyleSheet(f"color:{CLR_GRAY}; font-size:11px;")
        center.addWidget(axis_caption)
        self._lbl_axis = QLabel("轴数: 等待检测...")
        center.addWidget(self._lbl_axis)
        center.addStretch()

        right = QVBoxLayout()
        right.setSpacing(2)
        right.setContentsMargins(0, 0, 0, 0)
        output_caption = QLabel("输出文件")
        output_caption.setStyleSheet(f"color:{CLR_GRAY}; font-size:11px;")
        right.addWidget(output_caption)

        # -- 输出 / 已有XML --
        r2 = QHBoxLayout()
        self._lbl_existing = QLabel("尚未选择")
        self._lbl_existing.setWordWrap(False)
        r2.addWidget(self._lbl_existing, 1)
        btn_pick_xml = QToolButton()
        btn_pick_xml.setIcon(
            self.style().standardIcon(QStyle.SP_DialogOpenButton))
        btn_pick_xml.setToolTip("选择已有 XML")
        btn_pick_xml.setAutoRaise(True)
        btn_pick_xml.clicked.connect(self._pick_xml_file)
        r2.addWidget(btn_pick_xml)
        right.addLayout(r2)

        # 输出策略保留为悬停信息，不再占用常驻界面空间。
        self._lbl_output_meta = QLabel("输出方式: --  |  备份策略: --")
        self._lbl_output_meta.hide()
        right.addStretch()

        left_widget = QWidget()
        left_widget.setLayout(left)
        right_widget = QWidget()
        right_widget.setLayout(right)
        center_widget = QWidget()
        center_widget.setLayout(center)
        content.addWidget(left_widget, 2)

        divider = QFrame()
        divider.setFrameShape(QFrame.VLine)
        divider.setStyleSheet("color:#E0E0E0;")
        content.addWidget(divider)
        content.addWidget(center_widget, 1)

        divider2 = QFrame()
        divider2.setFrameShape(QFrame.VLine)
        divider2.setStyleSheet("color:#E0E0E0;")
        content.addWidget(divider2)
        content.addWidget(right_widget, 2)
        layout.addLayout(content)

        # 最近执行结果由状态栏和结果标签页反馈，避免再次重复；保留对象
        # 以兼容执行状态更新逻辑。
        self._lbl_last_run = QLabel("最近执行: 暂无")
        self._lbl_last_run.hide()

        return frame

    def _build_mode_row(self):
        """生成/检测模式开关行。"""
        row = QHBoxLayout()
        row.setSpacing(16)

        self._chk_merge = QCheckBox("已有 XML 时合并更新（推荐）")
        self._chk_merge.setChecked(True)
        self._chk_merge.setToolTip("【推荐开启】更新已有XML，只替换报警条目。")
        self._chk_merge.toggled.connect(self._update_button_text)
        self._chk_merge.toggled.connect(self._update_output_status)
        self._chk_merge.clicked.connect(self._mark_merge_manual)
        row.addWidget(self._chk_merge)

        self._chk_dryrun = QCheckBox("仅预览（不写入文件）")
        self._chk_dryrun.setToolTip("只显示生成结果和变更报告，不修改任何文件。")
        self._chk_dryrun.toggled.connect(self._update_output_status)
        # 桌面主流程直接检查并生成；保留对象供旧配置和程序化预览兼容，
        # 不再向普通用户暴露额外步骤。
        self._chk_dryrun.setChecked(False)

        self._chk_checkonly = QCheckBox("仅检测（诊断模式，不生成文件）")
        self._chk_checkonly.setToolTip(
            "纯诊断模式：扫描 Alarm.h，检查地址冲突、越界等问题。\n"
            "不生成任何文件，仅输出诊断报告。"
        )
        self._chk_checkonly.toggled.connect(self._on_check_toggled)
        row.addWidget(self._chk_checkonly)

        row.addStretch()
        return row

    def _build_advanced_options(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(8)

        layout.addWidget(QLabel("<b>次级操作：</b>"))
        layout.addLayout(self._build_mode_row())

        layout.addWidget(QLabel("<b>手动指定文件路径（可选）：</b>"))

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Alarm.h:"))
        self._edit_alarm = QLineEdit()
        self._edit_alarm.setPlaceholderText("留空=自动检测")
        self._edit_alarm.editingFinished.connect(self._update_status_labels)
        self._edit_alarm.textChanged.connect(self._update_override_buttons)
        r1.addWidget(self._edit_alarm, 1)
        self._btn_reset_alarm = self._make_reset_button(
            "恢复自动检测报警头文件", self._reset_alarm_override)
        r1.addWidget(self._btn_reset_alarm)
        btn_a = QPushButton("浏览")
        btn_a.clicked.connect(self._browse_alarm)
        r1.addWidget(btn_a)
        layout.addLayout(r1)

        r1b = QHBoxLayout()
        r1b.addWidget(QLabel("iodefine.h:"))
        self._edit_iodefine = QLineEdit()
        self._edit_iodefine.setPlaceholderText("留空=自动检测")
        self._edit_iodefine.editingFinished.connect(self._update_status_labels)
        self._edit_iodefine.textChanged.connect(self._update_override_buttons)
        r1b.addWidget(self._edit_iodefine, 1)
        self._btn_reset_iodefine = self._make_reset_button(
            "恢复自动检测 iodefine.h", self._reset_iodefine_override)
        r1b.addWidget(self._btn_reset_iodefine)
        btn_io = QPushButton("浏览")
        btn_io.clicked.connect(self._browse_iodefine)
        r1b.addWidget(btn_io)
        layout.addLayout(r1b)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("输出文件:"))
        self._edit_output = QLineEdit()
        self._edit_output.setPlaceholderText("留空=项目目录/baojin.xml")
        self._edit_output.editingFinished.connect(self._on_output_edited)
        self._edit_output.textChanged.connect(self._update_override_buttons)
        r2.addWidget(self._edit_output, 1)
        self._btn_reset_output = self._make_reset_button(
            "恢复项目默认输出路径", self._reset_output_override)
        r2.addWidget(self._btn_reset_output)
        btn_o = QPushButton("浏览")
        btn_o.clicked.connect(self._browse_output)
        r2.addWidget(btn_o)
        layout.addLayout(r2)

        layout.addWidget(QLabel("<b>参数覆盖（留空=自动）：</b>"))
        r3 = QHBoxLayout()

        r3.addWidget(QLabel("手动轴数:"))
        self._spin_axis = QSpinBox()
        self._spin_axis.setRange(0, 256)
        self._spin_axis.setValue(0)
        self._spin_axis.setSpecialValueText("自动")
        self._spin_axis.setToolTip("手动指定轴数。0=自动检测。")
        self._spin_axis.valueChanged.connect(self._refresh_axis_status)
        r3.addWidget(self._spin_axis)

        r3.addSpacing(20)

        r3.addWidget(QLabel("多语言ID起始:"))
        self._spin_ml = QSpinBox()
        self._spin_ml.setRange(1, 99999)
        self._spin_ml.setValue(2608)
        self._spin_ml.setToolTip("报警描述在HMI多语言表中的编号起点，默认2608。")
        r3.addWidget(self._spin_ml)

        r3.addStretch()
        layout.addLayout(r3)

        # 生成选项
        layout.addWidget(QLabel("<b>生成选项：</b>"))
        r4 = QHBoxLayout()

        self._chk_nobackup = QCheckBox("不备份旧文件")
        self._chk_nobackup.setToolTip("默认会在覆盖前自动备份为 .bak 文件，勾选跳过。")
        self._chk_nobackup.toggled.connect(self._update_output_status)
        r4.addWidget(self._chk_nobackup)

        self._chk_prune = QCheckBox("清理孤儿条目")
        self._chk_prune.setToolTip("生成时逐条弹窗询问保留还是删除旧XML中的孤儿条目。")
        r4.addWidget(self._chk_prune)

        r4.addStretch()
        layout.addLayout(r4)

        self._chk_merge.toggled.connect(self._on_merge_toggled)
        self._update_override_buttons()

        return w

    def _make_reset_button(self, tooltip, callback):
        button = QToolButton()
        button.setIcon(self.style().standardIcon(QStyle.SP_BrowserReload))
        button.setToolTip(tooltip)
        button.setAutoRaise(True)
        button.setFixedSize(28, 28)
        button.clicked.connect(callback)
        return button

    def _update_override_buttons(self, *_):
        if not hasattr(self, '_btn_reset_alarm'):
            return
        self._btn_reset_alarm.setEnabled(
            bool(self._edit_alarm.text().strip()))
        self._btn_reset_iodefine.setEnabled(
            bool(self._edit_iodefine.text().strip()))
        output = self._edit_output.text().strip()
        default = self._default_output_path()
        self._btn_reset_output.setEnabled(
            bool(output) and
            (not self._output_is_auto or
             not self._paths_equal(output, default)))

    def _reset_alarm_override(self):
        self._edit_alarm.clear()
        self._update_status_labels()

    def _reset_iodefine_override(self):
        self._edit_iodefine.clear()
        self._update_status_labels()

    def _reset_output_override(self):
        self._last_auto_output = self._default_output_path()
        self._set_output_path(self._last_auto_output, True)
        self._merge_is_auto = True
        self._update_status_labels()

    def _build_result_tabs(self):
        """主结果区：普通用户先看变更/问题，日志作为兜底。"""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        search_row = QHBoxLayout()
        self._edit_result_search = QLineEdit()
        self._edit_result_search.setPlaceholderText("搜索结果...")
        self._edit_result_search.setClearButtonEnabled(True)
        self._edit_result_search.textChanged.connect(
            self._filter_current_result_table)
        search_row.addWidget(self._edit_result_search, 1)
        self._lbl_result_filter = QLabel("0/0")
        self._lbl_result_filter.setStyleSheet(
            f"color:{CLR_GRAY}; font-size:12px;")
        search_row.addWidget(self._lbl_result_filter)

        self._btn_prev_issue = QToolButton()
        self._btn_prev_issue.setIcon(
            self.style().standardIcon(QStyle.SP_ArrowUp))
        self._btn_prev_issue.setToolTip("上一问题")
        self._btn_prev_issue.setAutoRaise(True)
        self._btn_prev_issue.setEnabled(False)
        self._btn_prev_issue.clicked.connect(
            lambda: self._navigate_issue(-1))
        search_row.addWidget(self._btn_prev_issue)

        self._btn_next_issue = QToolButton()
        self._btn_next_issue.setIcon(
            self.style().standardIcon(QStyle.SP_ArrowDown))
        self._btn_next_issue.setToolTip("下一问题")
        self._btn_next_issue.setAutoRaise(True)
        self._btn_next_issue.setEnabled(False)
        self._btn_next_issue.clicked.connect(
            lambda: self._navigate_issue(1))
        search_row.addWidget(self._btn_next_issue)

        self._btn_export_report = QToolButton()
        self._btn_export_report.setIcon(
            self.style().standardIcon(QStyle.SP_DialogSaveButton))
        self._btn_export_report.setToolTip("导出当前结果报告")
        self._btn_export_report.setAutoRaise(True)
        self._btn_export_report.setEnabled(False)
        self._btn_export_report.clicked.connect(self._export_current_report)
        search_row.addWidget(self._btn_export_report)
        layout.addLayout(search_row)

        self._result_tabs = QTabWidget()

        self._changes_table = QTableWidget(0, 4)
        self._changes_table.setHorizontalHeaderLabels(
            ["类型", "变量", "原描述", "新描述"])
        self._prepare_result_table(self._changes_table)
        self._enable_result_table_actions(self._changes_table)
        self._result_tabs.addTab(self._changes_table, "变更 (0)")

        self._issues_table = QTableWidget(0, 3)
        self._issues_table.setHorizontalHeaderLabels(
            ["行号", "问题类型", "详细描述"])
        self._prepare_result_table(self._issues_table)
        self._enable_result_table_actions(self._issues_table)
        self._issues_table.cellDoubleClicked.connect(
            self._open_issue_source)
        self._result_tabs.addTab(self._issues_table, "问题 (0)")

        self._address_table = QTableWidget(0, 4)
        self._address_table.setHorizontalHeaderLabels(
            ["Level/Word", "寄存器", "占用", "Bit"])
        self._prepare_result_table(self._address_table)
        self._enable_result_table_actions(self._address_table)
        self._result_tabs.addTab(self._address_table, "地址占用 (0)")

        self._log_view = self._build_log_area()
        self._result_tabs.addTab(self._log_view, "详细日志")
        self._result_tabs.currentChanged.connect(
            self._on_result_tab_changed)
        layout.addWidget(self._result_tabs)
        self._on_result_tab_changed()
        return container

    @staticmethod
    def _prepare_result_table(table):
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        table.setSortingEnabled(True)

    def _enable_result_table_actions(self, table):
        table.setContextMenuPolicy(Qt.CustomContextMenu)
        table.customContextMenuRequested.connect(
            lambda pos, current=table: self._show_result_context_menu(
                current, pos))
        shortcut = QShortcut(QKeySequence.Copy, table)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(
            lambda current=table: self._copy_table_rows(current))
        if not hasattr(self, '_result_shortcuts'):
            self._result_shortcuts = []
        self._result_shortcuts.append(shortcut)

    def _current_result_table(self):
        tables = {
            0: self._changes_table,
            1: self._issues_table,
            2: self._address_table,
        }
        return tables.get(self._result_tabs.currentIndex())

    def _on_result_tab_changed(self, *_):
        table = self._current_result_table()
        self._edit_result_search.setEnabled(table is not None)
        if table is None:
            self._lbl_result_filter.hide()
        self._filter_current_result_table(
            self._edit_result_search.text() if table is not None else '')
        self._update_issue_navigation()

    def _filter_current_result_table(self, text):
        table = self._current_result_table()
        if table is None:
            self._lbl_result_filter.setText("--")
            self._lbl_result_filter.hide()
            return
        query = text.strip().casefold()
        visible = 0
        for row in range(table.rowCount()):
            values = []
            for column in range(table.columnCount()):
                item = table.item(row, column)
                values.append(item.text() if item else '')
            matched = not query or query in ' '.join(values).casefold()
            table.setRowHidden(row, not matched)
            if matched:
                visible += 1
        self._lbl_result_filter.setText(f"{visible}/{table.rowCount()}")
        self._lbl_result_filter.setVisible(bool(query))
        self._update_issue_navigation()

    def _update_issue_navigation(self):
        if not hasattr(self, '_btn_prev_issue'):
            return
        available = any(
            not self._issues_table.isRowHidden(row)
            for row in range(self._issues_table.rowCount()))
        self._btn_prev_issue.setEnabled(available)
        self._btn_next_issue.setEnabled(available)

    def _navigate_issue(self, direction):
        self._result_tabs.setCurrentIndex(1)
        rows = [
            row for row in range(self._issues_table.rowCount())
            if not self._issues_table.isRowHidden(row)
        ]
        if not rows:
            return
        current = self._issues_table.currentRow()
        if current not in rows:
            target = rows[0] if direction > 0 else rows[-1]
        else:
            index = rows.index(current)
            target = rows[(index + direction) % len(rows)]
        self._issues_table.selectRow(target)
        item = self._issues_table.item(target, 0)
        if item:
            self._issues_table.scrollToItem(
                item, QAbstractItemView.PositionAtCenter)

    def _export_current_report(self):
        result = self._last_result
        if not result:
            return
        root = self._edit_root.text().strip() or os.getcwd()
        default = os.path.join(root, 'alarm_result_report.txt')
        path, _ = QFileDialog.getSaveFileName(
            self, "导出当前报告", default,
            "文本文件 (*.txt);;所有文件 (*)")
        if not path:
            return
        try:
            with open(path, 'w', encoding='utf-8-sig', newline='\n') as handle:
                handle.write(format_result_report(result))
            self._status.showMessage(f"报告已导出: {path}")
        except OSError as exc:
            QMessageBox.critical(self, "导出失败", str(exc))

    def _show_result_context_menu(self, table, pos):
        item = table.itemAt(pos)
        if item is None:
            return
        menu = QMenu(table)
        copy_cell = menu.addAction("复制单元格")
        copy_rows = menu.addAction("复制选中行")
        open_source = None
        if table is self._issues_table:
            location_item = table.item(item.row(), 4)
            if location_item and location_item.data(Qt.UserRole):
                menu.addSeparator()
                open_source = menu.addAction("打开源文件")
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen is copy_cell:
            QApplication.clipboard().setText(item.text())
        elif chosen is copy_rows:
            self._copy_table_rows(table)
        elif open_source is not None and chosen is open_source:
            self._open_issue_source(item.row(), 4)

    @staticmethod
    def _copy_table_rows(table):
        rows = sorted({index.row() for index in table.selectedIndexes()})
        if not rows and table.currentRow() >= 0:
            rows = [table.currentRow()]
        if not rows:
            return
        lines = []
        for row in rows:
            values = []
            for column in range(table.columnCount()):
                item = table.item(row, column)
                values.append(item.text() if item else '')
            lines.append('\t'.join(values))
        QApplication.clipboard().setText('\n'.join(lines))

    def _setup_shortcuts(self):
        self._shortcuts = []
        bindings = (
            ("Ctrl+O", self._browse_root),
            ("F5", self._run_primary_shortcut),
            ("Ctrl+F", self._focus_result_search),
            ("F8", lambda: self._navigate_issue(1)),
            ("Shift+F8", lambda: self._navigate_issue(-1)),
            ("Ctrl+E", self._export_current_report),
            ("Esc", self._cancel_current_operation),
        )
        for sequence, callback in bindings:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

    def _run_primary_shortcut(self):
        if self._btn_preview.isEnabled():
            self._btn_preview.click()

    def _focus_result_search(self):
        if self._edit_result_search.isEnabled():
            self._edit_result_search.setFocus()
            self._edit_result_search.selectAll()

    def _on_merge_toggled(self, checked):
        self._chk_prune.setEnabled(checked)
        if not checked:
            self._chk_prune.setChecked(False)

    def _mark_merge_manual(self):
        self._merge_is_auto = False

    def _on_check_toggled(self, checked):
        """仅检测模式与预览互斥。"""
        if checked:
            self._chk_dryrun.setChecked(False)
        self._update_button_text()
        self._update_output_status()
        self._refresh_input_validation()

    def _on_alarm_selected(self, text):
        """下拉框切换报警头文件时刷新状态。"""
        if text:
            self._update_status_labels()

    def _build_action_buttons(self):
        row = QHBoxLayout()
        row.setSpacing(10)

        self._btn_preview = QPushButton("检查并生成 XML")
        self._btn_preview.setObjectName("primaryActionButton")
        self._btn_preview.setStyleSheet(BTN_PRIMARY_STYLE)
        self._btn_preview.setToolTip(
            "先检查输入和变更；如需人工确认会集中提示，确认后直接生成")
        self._btn_preview.clicked.connect(lambda: self._run())
        row.addWidget(self._btn_preview)

        self._btn_open_dir = QPushButton("打开目录")
        self._btn_open_dir.setIcon(
            self.style().standardIcon(QStyle.SP_DirOpenIcon))
        self._btn_open_dir.setStyleSheet(BTN_TOOL_STYLE)
        self._btn_open_dir.setToolTip("在资源管理器中打开输出文件所在目录")
        self._btn_open_dir.clicked.connect(self._open_output_dir)
        row.addWidget(self._btn_open_dir)

        row.addStretch()
        return row

    def _connect_action_state_updates(self):
        for edit in (self._edit_root, self._edit_alarm,
                     self._edit_iodefine, self._edit_output):
            edit.textChanged.connect(self._refresh_input_validation)
        self._edit_output.textChanged.connect(self._update_button_text)
        for widget in (self._spin_axis, self._spin_ml):
            widget.valueChanged.connect(self._refresh_input_validation)
        for widget in (self._chk_merge, self._chk_prune,
                       self._chk_nobackup, self._chk_checkonly):
            widget.toggled.connect(self._refresh_input_validation)

    def _input_validation_state(self):
        errors = []
        field_errors = {}

        def add(field, message):
            errors.append(message)
            field_errors.setdefault(field, message)

        root = self._edit_root.text().strip()
        if not root:
            add('root', "请选择项目根目录")
        elif not os.path.isdir(root):
            add('root', "项目根目录不存在")

        alarm_h = self._current_alarm_h()
        if not alarm_h:
            add('alarm', "未选择报警头文件")
        elif not os.path.isfile(alarm_h):
            add('alarm', "报警头文件不存在")
        elif not alarm_h.lower().endswith('.h'):
            add('alarm', "报警头文件类型不正确")

        manual_io = self._edit_iodefine.text().strip()
        if manual_io and not os.path.isfile(manual_io):
            add('iodefine', "手动指定的 iodefine.h 不存在")

        if not self._chk_checkonly.isChecked():
            output = (self._edit_output.text().strip() or
                      self._default_output_path(root))
            output_abs = os.path.abspath(output)
            output_dir = os.path.dirname(output_abs)
            if os.path.isdir(output_abs):
                add('output', "输出路径不能是目录")
            elif not output_abs.lower().endswith('.xml'):
                add('output', "输出文件应使用 .xml 扩展名")
            elif not os.path.isdir(output_dir):
                add('output', "输出目录不存在")
            elif not os.access(output_dir, os.W_OK):
                add('output', "输出目录不可写")

            input_paths = [alarm_h, manual_io or self._detected_iodefine_path]
            if any(path and self._paths_equal(path, output_abs)
                   for path in input_paths):
                add('output', "输出文件不能覆盖输入文件")
        return errors, field_errors

    def _input_validation_errors(self):
        return self._input_validation_state()[0]

    @staticmethod
    def _set_input_field_error(edit, message):
        if message:
            edit.setStyleSheet(
                "QLineEdit { border:1px solid #C62828; "
                "background-color:#FFF7F7; }")
            edit.setToolTip(message)
        else:
            edit.setStyleSheet("")
            edit.setToolTip("")

    def _refresh_input_validation(self, *_):
        if not hasattr(self, '_lbl_input_validation'):
            return False
        errors, field_errors = self._input_validation_state()
        field_widgets = {
            'root': self._edit_root,
            'alarm': self._edit_alarm,
            'iodefine': self._edit_iodefine,
            'output': self._edit_output,
        }
        for name, edit in field_widgets.items():
            self._set_input_field_error(edit, field_errors.get(name))
        valid = not errors
        if valid:
            self._lbl_input_validation.setText("输入已就绪")
            self._lbl_input_validation.setStyleSheet(
                f"color:{CLR_SUCCESS}; font-size:12px; font-weight:bold;")
            self._lbl_input_validation.setToolTip("")
            self._lbl_input_validation.hide()
        else:
            suffix = f"（另有 {len(errors) - 1} 项）" if len(errors) > 1 else ""
            self._lbl_input_validation.setText(f"{errors[0]}{suffix}")
            self._lbl_input_validation.setStyleSheet(
                f"color:{CLR_ERROR}; font-size:12px; font-weight:bold;")
            self._lbl_input_validation.setToolTip('\n'.join(errors))
            self._lbl_input_validation.show()
        if hasattr(self, '_btn_preview'):
            self._btn_preview.setEnabled(
                valid and self._actions_available)
        return valid

    def _build_log_area(self):
        self._log_view = QTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setFont(QFont("Consolas", 10))
        self._log_view.setStyleSheet("""
            QTextEdit {
                background-color: #1e1e1e;
                color: #d4d4d4;
                selection-background-color: #264f78;
                border: 1px solid #333;
                border-radius: 3px;
            }
        """)
        return self._log_view

    # ----------------------------------------------------------
    # 帮助
    # ----------------------------------------------------------

    def _show_help(self):
        dlg = HelpDialog(self)
        dlg.exec()

    # ----------------------------------------------------------
    # 自动检测
    # ----------------------------------------------------------

    def _auto_detect(self):
        root = self._edit_root.text().strip()
        if not root or not os.path.isdir(root):
            return
        if self._scan_worker and self._scan_worker.isRunning():
            self._pending_scan_root = root
            self._scan_serial += 1
            self._scan_worker.requestInterruption()
            self._status.showMessage("项目已变化，正在切换扫描...")
            return
        self._pending_scan_root = None
        self._start_scan(root)

    def _start_scan(self, root):
        self._scan_serial += 1
        worker = ScanThread(self._scan_serial, root)
        self._scan_worker = worker
        worker.progress_signal.connect(self._on_scan_progress)
        worker.finished_signal.connect(self._on_scan_finished)
        worker.finished.connect(
            lambda current=worker: self._on_scan_thread_stopped(current))
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.show()
        self._btn_cancel.show()
        worker.start()

    def _on_scan_thread_stopped(self, worker):
        if self._scan_worker is not worker:
            worker.deleteLater()
            return
        self._scan_worker = None
        worker.deleteLater()

        pending = self._pending_scan_root
        self._pending_scan_root = None
        current_root = self._edit_root.text().strip()
        if (pending and os.path.isdir(pending) and
                self._paths_equal(pending, current_root)):
            self._start_scan(pending)
            return
        if not (self._worker and self._worker.isRunning()):
            self._progress.hide()
            self._btn_cancel.hide()

    def _on_scan_progress(self, stage, value):
        self._progress.setRange(0, 100)
        self._progress.setValue(value)
        self._status.showMessage(stage)

    def _on_scan_finished(self, serial, result):
        if serial != self._scan_serial:
            return
        self._progress.hide()
        if not (self._worker and self._worker.isRunning()):
            self._btn_cancel.hide()
        if result.get('error'):
            self._status.showMessage("项目扫描失败: " + result['error'])
            self._show_actionable_error(
                "项目扫描失败", result['error'],
                "无法自动定位输入文件。",
                "请确认目录可访问，或展开高级选项手动指定文件。")
            return

        self._alarm_candidates = result.get('alarms', [])
        self._alarm_candidate_details = result.get('alarm_details', [])
        self._detected_iodefine_path = result.get('iodefine_h') or ''
        self._populate_alarm_candidates()
        self._update_status_labels()
        self._status.showMessage(
            f"扫描完成 — 找到 {len(self._alarm_candidates)} 个报警头文件")

    def _populate_alarm_candidates(self):
        self._combo_alarm.blockSignals(True)
        self._combo_alarm.clear()
        if not self._alarm_candidates:
            self._combo_alarm.hide()
        elif len(self._alarm_candidates) == 1:
            self._combo_alarm.hide()
        else:
            self._combo_alarm.show()
            details = self._alarm_candidate_details
            if not details:
                root = self._edit_root.text().strip() or '.'
                details = analyze_alarm_candidates(
                    root, self._alarm_candidates)
                self._alarm_candidate_details = details
                self._alarm_candidates = [item['path'] for item in details]
            for detail in details:
                if detail.get('error'):
                    summary = "不可解析"
                else:
                    summary = f"{detail.get('macros', 0)} 宏"
                    if detail.get('skipped'):
                        summary += f" / {detail['skipped']} 未识别"
                prefix = "推荐 · " if detail.get('recommended') else ""
                label = f"{prefix}{detail['relative_path']}（{summary}）"
                self._combo_alarm.addItem(label, detail['path'])
                index = self._combo_alarm.count() - 1
                tooltip = detail['path']
                if detail.get('encoding'):
                    tooltip += f"\n编码: {detail['encoding']}"
                if detail.get('error'):
                    tooltip += f"\n{detail['error']}"
                self._combo_alarm.setItemData(
                    index, tooltip, Qt.ToolTipRole)
            self._combo_alarm.setCurrentIndex(0)
        self._combo_alarm.blockSignals(False)

    def _auto_detect_impl(self):
        root = self._edit_root.text().strip()
        if not root or not os.path.isdir(root):
            return

        # 报警头文件
        self._alarm_candidates = find_alarm_headers(root)
        self._alarm_candidate_details = analyze_alarm_candidates(
            root, self._alarm_candidates)
        self._alarm_candidates = [
            item['path'] for item in self._alarm_candidate_details]
        self._detected_iodefine_path = find_file(root, 'iodefine.h') or ''
        self._populate_alarm_candidates()
        self._update_status_labels()

    def _current_alarm_h(self) -> str:
        """获取当前选中的报警头文件路径。"""
        manual = self._edit_alarm.text().strip()
        if manual:
            return manual
        if len(self._alarm_candidates) == 1:
            return self._alarm_candidates[0]
        if self._combo_alarm.isVisible() and self._combo_alarm.count() > 0:
            return self._combo_alarm.currentData()
        return ''

    def _update_status_labels(self):
        """更新状态卡片中的输入摘要和输出策略。"""
        root = self._edit_root.text().strip() or '.'
        alarm_h = self._current_alarm_h()

        manual_alarm = self._edit_alarm.text().strip()
        if manual_alarm:
            if os.path.isfile(manual_alarm):
                self._lbl_alarm_path.setText(os.path.basename(manual_alarm))
                self._lbl_alarm_path.setToolTip(
                    f"手动指定: {os.path.abspath(manual_alarm)}")
                self._lbl_alarm_path.setStyleSheet(
                    f"color:{CLR_SUCCESS}; font-weight:bold;")
            else:
                self._lbl_alarm_path.setText(
                    f"文件不存在: {os.path.basename(manual_alarm) or manual_alarm}")
                self._lbl_alarm_path.setToolTip(manual_alarm)
                self._lbl_alarm_path.setStyleSheet(
                    f"color:{CLR_ERROR}; font-weight:bold;")
        elif len(self._alarm_candidates) == 1:
            alarm_path = self._alarm_candidates[0]
            self._lbl_alarm_path.setText(os.path.basename(alarm_path))
            self._lbl_alarm_path.setToolTip(os.path.abspath(alarm_path))
            self._lbl_alarm_path.setStyleSheet(
                f"color:{CLR_SUCCESS}; font-weight:bold;")
        elif not self._alarm_candidates:
            self._lbl_alarm_path.setText("未找到报警文件")
            self._lbl_alarm_path.setToolTip("可在高级选项中手动指定 Alarm.h")
            self._lbl_alarm_path.setStyleSheet(
                f"color:{CLR_ERROR}; font-weight:bold;")
        else:
            self._lbl_alarm_path.setText("")

        if alarm_h and os.path.isfile(alarm_h):
            try:
                summary = analyze_alarm_header(alarm_h)
                skipped = summary['skipped']
                missing = summary.get('missing_axis_families', [])
                self._lbl_alarm_meta.setText(
                    f"{summary['macros']} 个报警" +
                    (f"，{skipped} 个未识别" if skipped else "") +
                    (f"，自动补 {len(missing)} 组轴报警宏" if missing else ""))
                color = CLR_WARN if skipped else CLR_INFO
                self._lbl_alarm_meta.setStyleSheet(
                    f"color:{color}; font-size:12px;")
                skipped_names = summary.get('skipped_names', [])
                detail = (
                    f"编码: {summary['encoding']}\n"
                    f"固定: {summary['fixed']}，参数化: {summary['param']}")
                if skipped_names:
                    detail += "\n未识别定义: " + ", ".join(skipped_names)
                if missing:
                    detail += ("\n未定义轴报警宏，识别到轴后自动按标准排布补充: "
                               + ", ".join(missing))
                self._lbl_alarm_meta.setToolTip(detail)
            except Exception as e:
                self._lbl_alarm_meta.setText("报警文件读取失败")
                self._lbl_alarm_meta.setToolTip(str(e))
                self._lbl_alarm_meta.setStyleSheet(
                    f"color:{CLR_ERROR}; font-size:12px;")
        else:
            self._lbl_alarm_meta.setText("尚未检测")
            self._lbl_alarm_meta.setToolTip("")
            self._lbl_alarm_meta.setStyleSheet(
                f"color:{CLR_GRAY}; font-size:12px;")

        # iodefine.h
        manual_io = self._edit_iodefine.text().strip()
        iodefine_h = manual_io or self._detected_iodefine_path
        if iodefine_h and not os.path.isfile(iodefine_h):
            self._lbl_io.setText(f"iodefine.h: [文件不存在] {iodefine_h}")
            self._lbl_io.setStyleSheet(
                f"color:{CLR_ERROR}; font-weight:bold;")
            self._detected_axis_count = 0
            self._axis_auto_text = "无法检测轴数"
            self._axis_auto_color = CLR_ERROR
            self._lbl_axis.setToolTip(iodefine_h)
        elif iodefine_h:
            source = "手动指定" if manual_io else "已检测"
            self._lbl_io.setText(f"iodefine.h: [{source}] {iodefine_h}")
            try:
                axes = parse_axis_info(iodefine_h)
                self._detected_axis_count = len(axes)
                if axes:
                    self._lbl_io.setStyleSheet(
                        f"color:{CLR_SUCCESS}; font-weight:bold;")
                    names = ', '.join(name for name, _ in axes[:6])
                    if len(axes) > 6:
                        names += '...'
                    self._axis_auto_text = (
                        f"{len(axes)} 轴")
                    self._axis_auto_color = CLR_SUCCESS
                    self._lbl_axis.setToolTip(
                        f"自动识别: {iodefine_h}\n轴名称: {names}")
                else:
                    self._lbl_io.setStyleSheet(
                        f"color:{CLR_WARN}; font-weight:bold;")
                    self._axis_auto_text = (
                        "未识别到轴")
                    self._axis_auto_color = CLR_WARN
                    self._lbl_axis.setToolTip(iodefine_h)
            except Exception as e:
                self._detected_axis_count = 0
                self._lbl_io.setStyleSheet(
                    f"color:{CLR_ERROR}; font-weight:bold;")
                self._axis_auto_text = "轴数检测失败"
                self._axis_auto_color = CLR_ERROR
                self._lbl_axis.setToolTip(f"{iodefine_h}\n{e}")
        else:
            self._lbl_io.setText("iodefine.h: [未找到] 将使用默认16轴")
            self._lbl_io.setStyleSheet(f"color:{CLR_WARN}; font-weight: bold;")
            self._detected_axis_count = 0
            self._axis_auto_text = "16 轴（默认）"
            self._axis_auto_color = CLR_WARN
            self._lbl_axis.setToolTip(
                "未找到 iodefine.h，使用默认值；可在高级选项中修改")

        self._refresh_axis_status()

        # 输出文件
        default_out = os.path.join(root, 'baojin.xml')
        actual_out = self._edit_output.text().strip() or default_out
        if self._merge_is_auto:
            self._chk_merge.setChecked(os.path.isfile(actual_out))
        if os.path.isfile(actual_out):
            self._lbl_existing.setText(
                f"{os.path.basename(actual_out)} · 更新")
            self._lbl_existing.setToolTip(os.path.abspath(actual_out))
            self._lbl_existing.setStyleSheet(f"color:{CLR_PRIMARY}; font-weight: bold;")
        else:
            self._lbl_existing.setText(
                f"{os.path.basename(actual_out)} · 新建")
            self._lbl_existing.setToolTip(os.path.abspath(actual_out))
            self._lbl_existing.setStyleSheet(f"color:{CLR_GRAY};")

        self._update_button_text()
        self._update_output_status()
        self._refresh_input_validation()

    def _refresh_axis_status(self, *_):
        """显示最终使用的轴数及其来源。"""
        manual_count = self._spin_axis.value()
        if manual_count > 0:
            detected = (f"；自动检测为 {self._detected_axis_count} 轴"
                        if self._detected_axis_count > 0 else "")
            self._lbl_axis.setText(f"{manual_count} 轴（手动）")
            self._lbl_axis.setToolTip(f"手动覆盖{detected}")
            self._lbl_axis.setStyleSheet(f"color:{CLR_PRIMARY};")
            return
        self._lbl_axis.setText(self._axis_auto_text)
        self._lbl_axis.setStyleSheet(f"color:{self._axis_auto_color};")

    def _update_output_status(self, *_):
        """显示当前操作会如何处理输出文件。"""
        if not hasattr(self, '_lbl_output_meta'):
            return

        root = self._edit_root.text().strip() or '.'
        output = self._edit_output.text().strip() or os.path.join(root, 'baojin.xml')
        exists = os.path.isfile(output)

        if self._chk_checkonly.isChecked():
            mode = "仅检测，不写入文件"
        elif self._chk_dryrun.isChecked():
            mode = "仅预览，不写入文件"
        elif self._chk_merge.isChecked() and exists:
            mode = "合并更新已有 XML"
        elif self._chk_merge.isChecked():
            mode = "生成新 XML"
        elif exists:
            mode = "全量覆盖已有 XML"
        else:
            mode = "全量生成新 XML"

        will_write = not (self._chk_checkonly.isChecked()
                          or self._chk_dryrun.isChecked())
        if will_write and exists and not self._chk_nobackup.isChecked():
            backup = output + '.bak'
        elif will_write and exists:
            backup = "已关闭"
        else:
            backup = "无需备份"

        color = CLR_WARN if mode == "全量覆盖已有 XML" else CLR_INFO
        self._lbl_output_meta.setText(
            f"输出方式: {mode}  |  备份: {backup}")
        self._lbl_output_meta.setStyleSheet(
            f"color:{color}; font-size:12px;")
        if hasattr(self, '_lbl_existing'):
            self._lbl_existing.setToolTip(
                f"{os.path.abspath(output)}\n{mode}\n备份: {backup}")

    def _on_root_changed(self):
        root = self._edit_root.text().strip()
        self._update_current_project_status(root)
        self._alarm_candidates = []
        self._alarm_candidate_details = []
        self._detected_iodefine_path = ''
        if hasattr(self, '_combo_alarm'):
            self._populate_alarm_candidates()
        if root:
            self._sync_auto_output(root)
        if self._loading_project:
            return
        if root and os.path.isdir(root):
            self._detect_timer.start()
        else:
            self._update_output_status()
        self._refresh_input_validation()

    def _update_current_project_status(self, root=None):
        if not hasattr(self, '_lbl_current_project'):
            return
        root = (root if root is not None
                else self._edit_root.text().strip())
        if root and os.path.isdir(root):
            absolute = os.path.abspath(root)
            name = os.path.basename(os.path.normpath(absolute)) or absolute
            self._lbl_current_project.setText(f"当前项目: {name}")
            self._lbl_current_project.setToolTip(absolute)
            self._lbl_current_project.setStyleSheet(
                f"color:{CLR_PRIMARY}; font-size:12px; "
                "font-weight:bold; padding-left:10px;")
        elif root:
            self._lbl_current_project.setText("当前项目: 路径无效")
            self._lbl_current_project.setToolTip(root)
            self._lbl_current_project.setStyleSheet(
                f"color:{CLR_ERROR}; font-size:12px; padding-left:10px;")
        else:
            self._lbl_current_project.setText("当前项目: 未选择")
            self._lbl_current_project.setToolTip("")
            self._lbl_current_project.setStyleSheet(
                f"color:{CLR_GRAY}; font-size:12px; padding-left:10px;")

    @staticmethod
    def _paths_equal(path_a: str, path_b: str) -> bool:
        if not path_a or not path_b:
            return False
        return (os.path.normcase(os.path.abspath(path_a)) ==
                os.path.normcase(os.path.abspath(path_b)))

    def _default_output_path(self, root: str = None) -> str:
        root = root if root is not None else self._edit_root.text().strip()
        return os.path.join(root or '.', 'baojin.xml')

    def _set_output_path(self, path: str, is_auto: bool):
        self._output_is_auto = is_auto
        self._edit_output.setText(path)
        self._update_override_buttons()

    def _sync_auto_output(self, root: str):
        """项目切换时仅更新自动管理的输出路径。"""
        new_auto = self._default_output_path(root)
        current = self._edit_output.text().strip()
        still_auto = (self._output_is_auto or not current or
                      self._paths_equal(current, self._last_auto_output))
        self._last_auto_output = new_auto
        if still_auto:
            self._set_output_path(new_auto, True)

    def _on_output_edited(self):
        """记录输出路径是否由用户明确指定。"""
        default = self._default_output_path()
        current = self._edit_output.text().strip()
        self._last_auto_output = default
        if not current or self._paths_equal(current, default):
            self._set_output_path(default, True)
        else:
            self._output_is_auto = False
        self._update_status_labels()

    def _update_button_text(self):
        """用一个主按钮准确说明检查完成后的实际动作。"""
        is_check = self._chk_checkonly.isChecked()
        merge = self._chk_merge.isChecked()
        output = (self._edit_output.text().strip() or
                  self._default_output_path())
        has_existing = os.path.isfile(output)

        if is_check:
            self._btn_preview.setText("开始诊断")
            self._btn_preview.setToolTip("只检查报警定义并显示问题，不生成文件")
        else:
            if merge and has_existing:
                self._btn_preview.setText("检查并更新 XML")
                self._btn_preview.setToolTip(
                    "检查并确认不确定项后，直接合并更新已有 XML")
            elif merge:
                self._btn_preview.setText("检查并生成 XML")
                self._btn_preview.setToolTip(
                    "检查并确认不确定项后，直接生成新的 XML")
            else:
                self._btn_preview.setText(
                    "检查并全量覆盖" if has_existing else "检查并全量生成")
                self._btn_preview.setToolTip(
                    "检查并确认不确定项后，从零生成 XML；已有内容不会合并保留")

    # ----------------------------------------------------------
    # 浏览 / 手动选择
    # ----------------------------------------------------------

    def eventFilter(self, obj, event):
        event_type = event.type()
        drag_types = (QEvent.DragEnter, QEvent.DragMove,
                      QEvent.DragLeave, QEvent.Drop)
        if event_type not in drag_types:
            return super().eventFilter(obj, event)
        try:
            belongs_to_window = obj is self or obj.window() is self
        except (AttributeError, RuntimeError):
            belongs_to_window = False
        if not belongs_to_window:
            return super().eventFilter(obj, event)

        if event_type == QEvent.DragLeave:
            self._reset_drop_hint()
            event.accept()
            return True

        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        local_urls = [url for url in urls if url.isLocalFile()]
        if not local_urls:
            return super().eventFilter(obj, event)

        if event_type in (QEvent.DragEnter, QEvent.DragMove):
            self._set_drop_active(True)
            event.acceptProposedAction()
            return True

        paths = [url.toLocalFile() for url in local_urls]
        accepted = self._handle_drop_paths(paths)
        self._reset_drop_hint()
        if accepted:
            event.acceptProposedAction()
        else:
            event.ignore()
        return True

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if any(url.isLocalFile() for url in urls):
            event.acceptProposedAction()
            self._set_drop_active(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._reset_drop_hint()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls()
                 if url.isLocalFile()]
        accepted = self._handle_drop_paths(paths)
        self._reset_drop_hint()
        if accepted:
            event.acceptProposedAction()
        else:
            event.ignore()

    def _reset_drop_hint(self):
        self._set_drop_active(False)

    @staticmethod
    def _infer_project_root_from_file(path):
        """从关键文件向上寻找最接近的工程根目录。"""
        start = os.path.dirname(os.path.abspath(path))
        current = start
        while True:
            name = os.path.basename(current).lower()
            if name in ('code', 'src'):
                return os.path.dirname(current)
            if (os.path.isfile(os.path.join(current, 'CMakeLists.txt')) or
                    os.path.isdir(os.path.join(current, '.git'))):
                return current
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
        return start

    def _infer_project_root_from_files(self, paths):
        if not paths:
            return ''
        roots = [self._infer_project_root_from_file(path) for path in paths]
        first = roots[0]
        if all(self._paths_equal(first, root) for root in roots[1:]):
            return first
        try:
            common = os.path.commonpath(
                [os.path.dirname(os.path.abspath(path)) for path in paths])
        except ValueError:
            return ''
        return common if os.path.isdir(common) else ''

    def _handle_drop_paths(self, paths):
        """路由拖入内容。该方法独立于 Qt 事件，便于离屏测试。"""
        clean = []
        seen = set()
        for path in paths:
            path = os.path.abspath(os.path.normpath(path))
            key = os.path.normcase(path)
            if key not in seen:
                clean.append(path)
                seen.add(key)
        if not clean:
            return False

        directories = [p for p in clean if os.path.isdir(p)]
        # Qt 实际拖入的路径通常都存在；这里仍按扩展名接收不存在的
        # 文件路径，便于从外部工具传入“计划输出 XML”。状态区会明确
        # 标注它将作为新文件创建。
        files = [p for p in clean if not os.path.isdir(p)]
        recognized = False
        if directories:
            self._set_project_root(directories[0], restore=True)
            recognized = True

        alarm_files, io_files, xml_files = [], [], []
        for path in files:
            name = os.path.basename(path).lower()
            if name.endswith('.h') and name.startswith('alarm'):
                alarm_files.append(path)
            elif name == 'iodefine.h':
                io_files.append(path)
            elif name.endswith('.xml'):
                xml_files.append(path)

        if not directories and (alarm_files or io_files or xml_files):
            candidates = alarm_files + io_files + xml_files
            key_files = alarm_files + io_files
            inferred = (self._infer_project_root_from_files(key_files)
                        if key_files else
                        os.path.commonpath([os.path.dirname(p)
                                            for p in candidates]))
            if inferred and os.path.isdir(inferred):
                self._set_project_root(inferred, restore=False)

        if alarm_files:
            self._edit_alarm.setText(alarm_files[0])
            recognized = True
        if io_files:
            self._edit_iodefine.setText(io_files[0])
            recognized = True
        if xml_files:
            self._set_output_path(xml_files[0], False)
            recognized = True

        if recognized:
            self._advanced.setExpanded(bool(alarm_files or io_files or xml_files))
            self._update_status_labels()
            self._save_config()
            names = [os.path.basename(p) or p for p in clean]
            self._status.showMessage("已接收拖入内容: " + "、".join(names))
        else:
            self._status.showMessage(
                "未识别拖入内容 — 支持项目文件夹、Alarm*.h、iodefine.h 和 XML")
        return recognized

    def _browse_root(self):
        d = QFileDialog.getExistingDirectory(self, "选择项目根目录")
        if d:
            self._set_project_root(d, restore=True)

    def _set_project_root(self, root, restore=True):
        root = os.path.abspath(os.path.normpath(root))
        self._loading_project = True
        try:
            self._edit_root.setText(root)
            if restore:
                self._restore_project_settings(root)
        finally:
            self._loading_project = False
        self._settings.add_recent_project(root)
        self._refresh_recent_projects(select=root)
        self._auto_detect()

    def _refresh_recent_projects(self, select=None):
        if not hasattr(self, '_combo_recent'):
            return
        self._combo_recent.blockSignals(True)
        self._combo_recent.clear()
        self._combo_recent.addItem("最近项目...", None)
        for root in self._settings.get_recent_projects():
            valid = os.path.isdir(root)
            label = os.path.basename(root) or root
            if not valid:
                label += "（路径失效）"
            self._combo_recent.addItem(label, root)
            self._combo_recent.setItemData(
                self._combo_recent.count() - 1, root, Qt.ToolTipRole)
        # 下拉框是“最近项目”入口；当前目录已在左侧输入框显示，
        # 因此选择后回到占位项，避免重复项目名称。
        self._combo_recent.setCurrentIndex(0)
        self._combo_recent.blockSignals(False)

    def _on_recent_selected(self, index):
        root = self._combo_recent.itemData(index)
        if not root:
            return
        if not os.path.isdir(root):
            QMessageBox.warning(
                self, "最近项目路径失效",
                f"原路径仍保留在最近项目中，但当前不存在：\n{root}\n\n"
                "可使用“浏览...”重新选择项目目录。")
            return
        self._set_project_root(root, restore=True)

    def _pick_xml_file(self):
        start_dir = self._edit_root.text() or os.getcwd()
        f, _ = QFileDialog.getOpenFileName(
            self, "选择要更新的 XML 文件", start_dir,
            "XML 文件 (*.xml);;所有文件 (*)")
        if f:
            self._set_output_path(f, False)
            self._update_status_labels()

    def _browse_alarm(self):
        f, _ = QFileDialog.getOpenFileName(self, "选择 Alarm.h",
            self._edit_root.text() or os.getcwd(), "头文件 (*.h);;所有文件 (*)")
        if f:
            self._edit_alarm.setText(f)
            self._update_status_labels()

    def _browse_iodefine(self):
        f, _ = QFileDialog.getOpenFileName(self, "选择 iodefine.h",
            self._edit_root.text() or os.getcwd(), "头文件 (*.h);;所有文件 (*)")
        if f:
            self._edit_iodefine.setText(f)
            self._update_status_labels()

    def _browse_output(self):
        d = self._edit_root.text() or os.getcwd()
        default = os.path.join(d, 'baojin.xml') if self._edit_root.text() else 'baojin.xml'
        f, _ = QFileDialog.getSaveFileName(self, "输出文件", default,
                                           "XML 文件 (*.xml);;所有文件 (*)")
        if f:
            self._set_output_path(f, False)
            self._update_status_labels()

    # ----------------------------------------------------------
    # 彩色日志
    # ----------------------------------------------------------

    def _log_clear(self):
        self._log_view.clear()

    def _log(self, text: str, level: str = 'info'):
        """追加彩色日志行。text 中的 HTML 需要转义。"""
        import html
        escaped = html.escape(text)
        color = LOG_COLORS.get(level, LOG_COLORS['info'])
        self._log_view.moveCursor(QTextCursor.End)
        self._log_view.insertHtml(
            f'<span style="color:{color};">{escaped}</span><br>')
        self._log_view.moveCursor(QTextCursor.End)

    def _log_raw(self, text: str):
        """追加原始 HTML（不转义，调用方自行确保安全）。"""
        self._log_view.moveCursor(QTextCursor.End)
        self._log_view.insertHtml(f'{text}<br>')
        self._log_view.moveCursor(QTextCursor.End)

    def _append_log(self, text: str):
        """兼容旧接口：根据内容自动判断日志等级。"""
        t = text.strip()
        if not t:
            self._log_info('')
            return

        # 自动分类
        if any(kw in t for kw in ['冲突', 'CONFLICT', '严重', '[FAIL]']):
            self._log_error(t)
        elif any(kw in t for kw in ['WARN', '警告', '注意', '!!', '[注意]', '孤儿', '不一致']):
            self._log_warn(t)
        elif any(kw in t for kw in ['==', '---', '报告', '预览']):
            self._log_header(t)
        elif any(kw in t for kw in ['总条目', '新增', '更新', '未变', 'Level', '统计', '条', 'Done', '已生成', '已合并']):
            self._log_stat(t)
        elif '错误' in t or '失败' in t or 'Error' in t:
            self._log_error(t)
        else:
            self._log_info(t)

    def _log_info(self, text: str):
        self._log(text, 'info')

    def _log_warn(self, text: str):
        self._log(text, 'warn')

    def _log_error(self, text: str):
        self._log(text, 'error')

    def _log_header(self, text: str):
        self._log(text, 'header')

    def _log_stat(self, text: str):
        self._log(text, 'stat')

    # ----------------------------------------------------------
    # 执行
    # ----------------------------------------------------------

    @staticmethod
    def _file_fingerprint(path):
        return file_fingerprint(path)

    def _fingerprint_paths_for_config(self, config):
        paths = []
        if config.alarm_h:
            paths.append(config.alarm_h)
        iodefine_h = config.iodefine_h or self._detected_iodefine_path
        if iodefine_h:
            paths.append(iodefine_h)
        if not config.check_only:
            paths.append(config.output or os.path.join(
                config.root, 'baojin.xml'))
        unique = {}
        for path in paths:
            absolute = os.path.abspath(path)
            unique[os.path.normcase(absolute)] = absolute
        return unique

    def _capture_fingerprints(self, config):
        return {
            key: self._file_fingerprint(path)
            for key, path in self._fingerprint_paths_for_config(config).items()
        }

    def _build_config_for_run(self, check_only: bool = False,
                              dry_run: bool = False) -> GenerationConfig:
        root = self._edit_root.text().strip() or '.'
        alarm_h = self._edit_alarm.text().strip() or None
        iodefine_h = self._edit_iodefine.text().strip() or None
        output = self._edit_output.text().strip() or None

        axis_count = self._spin_axis.value()
        if axis_count == 0:
            axis_count = self._detected_axis_count if self._detected_axis_count > 0 else None

        return GenerationConfig(
            root=root,
            alarm_h=alarm_h,
            iodefine_h=iodefine_h,
            output=output,
            axis_count=axis_count,
            ml_id_base=self._spin_ml.value(),
            merge=self._chk_merge.isChecked() and not check_only,
            prune_orphans=self._chk_prune.isChecked() and not check_only,
            dry_run=dry_run or self._chk_dryrun.isChecked() or check_only,
            no_backup=self._chk_nobackup.isChecked(),
            non_interactive=False,
            check_only=check_only,
        )

    def _run(self, dry_run=False, check_only=False):
        try:
            self._run_impl(dry_run, check_only)
        except Exception as e:
            self._log_error(f"[ERROR] 执行异常: {e}")
            self._progress.hide()
            self._set_buttons_enabled(True)
            self._update_last_run_status(False, error=str(e))
            QMessageBox.critical(self, "执行失败",
                f"发生未预期的错误:\n\n{e}\n\n请查看日志了解详情。")

    def _run_impl(self, dry_run=False, check_only=False):
        check_only = check_only or self._chk_checkonly.isChecked()

        if not self._refresh_input_validation():
            errors = self._input_validation_errors()
            QMessageBox.warning(
                self, "输入尚未就绪", "请先处理以下问题：\n\n" +
                "\n".join(f"- {error}" for error in errors))
            return

        self._log_clear()
        self._save_config()

        # 统一使用 GenerationConfig，check_only=True 时走诊断分支
        config = self._build_config_for_run(check_only, dry_run)

        if not config.alarm_h:
            config.alarm_h = self._current_alarm_h()

        if not config.alarm_h or not os.path.isfile(config.alarm_h):
            QMessageBox.warning(self, "未找到文件",
                "请先选择项目目录或手动指定报警头文件路径。")
            return

        if not check_only and not config.dry_run:
            try:
                config.expected_fingerprints = self._capture_fingerprints(config)
            except OSError as exc:
                self._show_actionable_error(
                    "无法锁定输入文件", str(exc),
                    "无法保证检查期间输入和输出文件保持一致。",
                    "确认文件可读取后重新执行检查并生成。")
                return

        if check_only:
            self._active_run_mode = "检测"
        elif config.dry_run:
            self._active_run_mode = "预览"
        elif config.merge and os.path.isfile(
                config.output or os.path.join(config.root, 'baojin.xml')):
            self._active_run_mode = "合并更新"
        else:
            self._active_run_mode = "生成"

        self._set_buttons_enabled(False)
        self._btn_cancel.show()
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._progress.show()

        if check_only:
            self._status.showMessage("正在检测...")
        else:
            mode = "预览" if config.dry_run else "检查并生成"
            self._status.showMessage(f"正在{mode}...")

        self._worker = WorkerThread(config)
        self._worker.log_signal.connect(self._append_log)
        self._worker.progress_signal.connect(self._on_job_progress)
        self._worker.error_signal.connect(self._on_worker_error)
        self._worker.conflict_signal.connect(self._on_conflict)
        self._worker.conflicts_signal.connect(self._on_conflicts)
        self._worker.orphans_signal.connect(self._on_orphans)
        self._worker.finished_signal.connect(
            lambda r: self._on_finished(r, is_check=check_only))
        self._active_config = config
        self._worker.start()

    def _on_job_progress(self, stage, value):
        self._progress.setRange(0, 100)
        self._progress.setValue(value)
        self._status.showMessage(stage)

    def _cancel_current_operation(self):
        cancelled = False
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_serial += 1
            self._pending_scan_root = None
            self._scan_worker.requestInterruption()
            cancelled = True
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            cancelled = True
        if cancelled:
            self._status.showMessage("正在取消，已完成的只读扫描结果将被忽略...")
        self._progress.hide()
        self._btn_cancel.hide()

    def _on_worker_error(self, msg: str):
        """WorkerThread 内部异常回调。"""
        self._log_error(msg)
        self._progress.hide()
        self._btn_cancel.hide()
        self._set_buttons_enabled(True)
        self._status.showMessage("执行失败 — 请查看日志")
        self._update_last_run_status(False, error="内部错误")
        QMessageBox.critical(self, "内部错误",
            f"执行过程中发生异常，请查看处理日志了解详情。")

    def _continue_action_text(self):
        config = self._active_config
        if config and config.check_only:
            return "应用选择并完成检测"
        if config and config.dry_run:
            return "应用选择并继续预览"
        return "应用选择并继续生成"

    def _on_conflict(self, var_name: str, entry_a: dict, entry_b: dict):
        dlg = ConflictDialog(
            var_name, entry_a, entry_b, self._continue_action_text(), self)
        if dlg.exec() == QDialog.Accepted:
            self._worker.resolve_conflict(dlg.result())
        else:
            self._worker.resolve_conflict('cancel')

    def _on_conflicts(self, conflicts):
        dlg = BatchConflictDialog(
            conflicts, self._continue_action_text(), self)
        if dlg.exec() == QDialog.Accepted:
            self._conflict_choices = dlg.choices()
            self._worker.resolve_conflicts(self._conflict_choices)
        else:
            self._worker.resolve_conflicts('cancel')

    def _on_orphans(self, orphans: dict, prune: bool):
        dlg = OrphanDialog(orphans, prune, self)
        button_box = dlg.findChild(QDialogButtonBox)
        if button_box:
            button_box.button(QDialogButtonBox.Ok).setText(
                "确认选择并继续生成")
            button_box.button(QDialogButtonBox.Cancel).setText("取消本次生成")
        if dlg.exec() == QDialog.Accepted:
            self._orphan_answer = dlg.get_kept()
            self._worker.resolve_orphans(self._orphan_answer)
        else:
            self._worker.cancel()

    def _on_finished(self, result: dict, is_check: bool = False):
        self._progress.hide()
        self._btn_cancel.hide()
        self._set_buttons_enabled(True)
        self._last_result = result
        result['_is_check'] = is_check
        result['_run_mode'] = self._active_run_mode

        is_preview = self._active_run_mode == '预览'
        if is_check:
            self._status.showMessage("检测完成，结果已显示在下方")
        elif is_preview and result.get('success'):
            self._status.showMessage("预览完成，未写入文件")
        elif result.get('success'):
            entries = result.get('entries', 0)
            self._status.showMessage(
                f"生成完成，共 {entries} 条报警；可点击“打开目录”查看输出"
            )
        else:
            self._status.showMessage(f"失败 — {result.get('error', '未知错误')}")

        self._update_last_run_status(
            result.get('success', False),
            entries=result.get('entries'),
            error=result.get('error'))

        self._populate_result_tabs(result)

        if result.get('cancelled'):
            self._status.showMessage("操作已取消，未写入文件")
            return

        if not result.get('success'):
            self._show_actionable_error(
                "检查或生成失败", result.get('error', '未知错误'),
                "本次结果不可确认写入，原输出文件保持不变。",
                self._suggest_action(result.get('error', '')))
            return

        if is_check or is_preview:
            return

    def _update_last_run_status(self, success: bool,
                                entries=None, error: str = None):
        """更新状态卡片中的最近一次执行摘要。"""
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        mode = self._active_run_mode or "执行"
        if success:
            count_text = f"，{entries} 条" if entries is not None else ""
            text = f"{timestamp}  {mode}成功{count_text}"
            color = CLR_SUCCESS
        else:
            reason = f"，{error}" if error else ""
            text = f"{timestamp}  {mode}失败{reason}"
            color = CLR_ERROR
        self._lbl_last_run.setText(f"最近执行: {text}")
        self._lbl_last_run.setStyleSheet(
            f"color:{color}; font-size:12px;")

    def _populate_result_tabs(self, result):
        result_tables = (
            self._changes_table, self._issues_table, self._address_table)
        for table in result_tables:
            table.setSortingEnabled(False)

        changes = result.get('changes') or []
        self._changes_table.setRowCount(0)
        for change in changes:
            if isinstance(change, dict):
                values = [change.get('type', ''), change.get('var_name', ''),
                          change.get('old_desc', ''), change.get('new_desc', '')]
            else:
                values = list(change)[:4]
            self._append_table_row(self._changes_table, values)

        issues = result.get('issues') or []
        if not issues:
            # 地址冲突 - 合并为单条错误
            conflict_map = {}
            for vn, a, b in result.get('conflict_details', []):
                # 提取地址编号（如 D406_3）
                addr = vn.split()[0] if ' ' in vn else vn
                # 提取宏名
                macro_a = a.get('source', '?').split()[-1] if a.get('source') else '?'
                macro_b = b.get('source', '?').split()[-1] if b.get('source') else '?'
                # 收集行号
                lines = []
                for entry in (a, b):
                    if entry.get('source_line'):
                        lines.append(entry['source_line'])
                location_key = '/'.join(str(line) for line in sorted(set(lines)))

                issues.append({
                    'severity': '地址冲突',
                    'problem': f"{addr} 被多个宏使用: {macro_a} / {macro_b}",
                    'source_locations': [
                        {'source_file': entry.get('source_file'),
                         'source_line': entry.get('source_line')}
                        for entry in (a, b) if entry.get('source_file')
                    ],
                })

            # 地址不一致警告
            addr_detail_map = {
                item.get('message'): item
                for item in result.get('addr_warning_details', [])
            }
            for warn_msg in result.get('addr_warnings', []):
                location = addr_detail_map.get(warn_msg, {})
                # 解析警告信息提取关键内容
                # 格式类似："注释与宏地址不一致: 注释 D406_3 宏→D406_3, 注释→>D406_3, 注释->D412_3"
                detail_text = warn_msg
                if '注释与宏地址不一致:' in warn_msg:
                    parts = warn_msg.split(':', 1)
                    if len(parts) > 1:
                        detail_text = parts[1].strip()

                issues.append({
                    'severity': '地址不一致',
                    'problem': detail_text,
                    'source_file': location.get('source_file'),
                    'source_line': location.get('source_line'),
                })

            # 地址越界警告
            overflow_detail_map = {
                item.get('message'): item
                for item in result.get('overflow_warning_details', [])
            }
            for warn_msg in result.get('overflow_warnings', []):
                location = overflow_detail_map.get(warn_msg, {})
                issues.append({
                    'severity': '地址越界',
                    'problem': warn_msg,
                    'source_file': location.get('source_file'),
                    'source_line': location.get('source_line'),
                })

            # 位间隙提示
            for warn_msg in result.get('gap_warnings', []):
                issues.append({
                    'severity': '位间隙',
                    'problem': warn_msg,
                })

            # 低利用率提示
            for warn_msg in result.get('sparse_warnings', []):
                issues.append({
                    'severity': '低利用率',
                    'problem': warn_msg,
                })

        self._issues_table.setRowCount(0)
        for issue in issues:
            if isinstance(issue, dict):
                location_text, location_data, location_tooltip = (
                    self._format_issue_location(issue))
                problem_type = issue.get('severity', issue.get('level', '提示'))
                detail = issue.get('problem', issue.get('message', ''))
                values = [location_text, problem_type, detail]
            else:
                values = ['', '提示', str(issue)]
                location_data, location_tooltip = None, ''
            row = self._append_table_row(self._issues_table, values)
            location_item = self._issues_table.item(row, 0)
            if location_item and location_data:
                location_item.setData(Qt.UserRole, location_data)
                location_item.setToolTip(location_tooltip)

        self._address_table.setRowCount(0)
        for key, bits in (result.get('word_bits') or {}).items():
            try:
                lv, word = [int(value) for value in key.split(',', 1)]
                base = 390 + ((lv - 1) * 4 + word) * 2
                values = [f'L{lv} / W{word}', f'{base}-{base + 1}',
                          f'{len(bits)}/32', ', '.join(map(str, bits))]
            except (TypeError, ValueError):
                values = [str(key), '', '', str(bits)]
            self._append_table_row(self._address_table, values)

        self._result_tabs.setTabText(
            0, f"变更 ({self._changes_table.rowCount()})")
        self._result_tabs.setTabText(
            1, f"问题 ({self._issues_table.rowCount()})")
        self._result_tabs.setTabText(
            2, f"地址占用 ({self._address_table.rowCount()})")
        if self._issues_table.rowCount():
            self._result_tabs.setCurrentIndex(1)
        else:
            self._result_tabs.setCurrentIndex(0)

        for table in result_tables:
            table.setSortingEnabled(True)
        self._btn_export_report.setEnabled(bool(self._last_result))
        self._filter_current_result_table(self._edit_result_search.text())

    @staticmethod
    def _format_issue_location(issue):
        raw_locations = list(issue.get('source_locations') or [])
        if issue.get('source_file'):
            raw_locations.insert(0, {
                'source_file': issue.get('source_file'),
                'source_line': issue.get('source_line'),
            })
        locations = []
        seen = set()
        for location in raw_locations:
            path = location.get('source_file')
            if not path:
                continue
            absolute = os.path.abspath(path)
            line = location.get('source_line')
            key = (os.path.normcase(absolute), line)
            if key in seen:
                continue
            seen.add(key)
            locations.append({'path': absolute, 'line': line})
        if not locations:
            return '', None, ''
        # 只显示行号
        display = []
        tooltip = []
        for location in locations:
            if location.get('line'):
                display.append(str(location['line']))
            suffix = (f":{location['line']}"
                      if location.get('line') else '')
            tooltip.append(location['path'] + suffix)
        return ' / '.join(display), locations[0], '\n'.join(tooltip)

    def _open_issue_source(self, row, _column=0):
        item = self._issues_table.item(row, 0)
        location = item.data(Qt.UserRole) if item else None
        if not location:
            return
        path = location.get('path')
        if not path or not os.path.isfile(path):
            QMessageBox.warning(self, "源文件不存在", path or "未记录源文件")
            return
        os.startfile(path)
        line = location.get('line')
        suffix = f"，请定位到第 {line} 行" if line else ""
        self._status.showMessage(f"已打开 {path}{suffix}")

    @staticmethod
    def _append_table_row(table, values):
        row = table.rowCount()
        table.insertRow(row)
        for column in range(table.columnCount()):
            value = values[column] if column < len(values) else ''
            item = QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            table.setItem(row, column, item)
        return row

    @staticmethod
    def _suggest_action(error):
        text = error.lower()
        if 'alarm' in text or '宏' in error:
            return '重新选择正确的 Alarm.h，或展开高级选项手动指定路径。'
        if 'iodefine' in text or '轴' in error:
            return '选择正确的 iodefine.h，或在高级选项手动填写轴数。'
        if 'xml' in text or '输出' in error or '写入' in error:
            return '确认输出目录可写、XML 未被其他程序占用，并保留自动备份。'
        return '查看“详细日志”，修正输入后重新执行检查预览。'

    def _show_actionable_error(self, title, problem, impact, action):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle(title)
        box.setText(
            f"<b>问题</b><br>{problem}<br><br>"
            f"<b>影响</b><br>{impact}<br><br>"
            f"<b>建议</b><br>{action}")
        advanced = box.addButton("展开高级选项", QMessageBox.ActionRole)
        pick_alarm = box.addButton("重新选择 Alarm.h", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is advanced:
            self._advanced.setExpanded(True)
        elif box.clickedButton() is pick_alarm:
            self._advanced.setExpanded(True)
            self._browse_alarm()

    def _set_buttons_enabled(self, enabled: bool):
        self._actions_available = enabled
        self._refresh_input_validation()

    # ----------------------------------------------------------
    # 配置持久化
    # ----------------------------------------------------------

    def _config_path(self):
        """旧版本配置路径，仅用于一次性迁移。"""
        return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           '.gui_config.txt')

    def _save_config(self):
        try:
            root = self._edit_root.text().strip()
            if not root:
                return
            self._settings.save_project(
                root,
                alarm_h=self._edit_alarm.text().strip(),
                iodefine_h=self._edit_iodefine.text().strip(),
                output=self._edit_output.text().strip(),
                output_is_auto=self._output_is_auto,
                axis_count=self._spin_axis.value(),
                ml_id_base=self._spin_ml.value(),
                merge=self._chk_merge.isChecked(),
                prune_orphans=self._chk_prune.isChecked(),
                no_backup=self._chk_nobackup.isChecked(),
            )
            self._refresh_recent_projects(select=root)
        except Exception:
            pass

    def _load_last_config(self):
        self._restore_ui_state()
        recent = self._settings.get_recent_projects()
        if recent:
            self._refresh_recent_projects()
            self._set_project_root(recent[0], restore=True)
            return

        # 从旧版 EXE/脚本旁的 .gui_config.txt 一次性导入。
        p = self._config_path()
        if not os.path.isfile(p):
            self._refresh_recent_projects()
            return
        try:
            with open(p, 'r', encoding='utf-8') as f:
                lines = [l.strip() for l in f.readlines()]
            if len(lines) >= 1:
                self._edit_root.setText(lines[0])
            if len(lines) >= 2:
                self._edit_alarm.setText(lines[1])
            if len(lines) >= 3:
                self._edit_iodefine.setText(lines[2])
            if len(lines) >= 4 and lines[3]:
                default = self._default_output_path(lines[0] if lines else '')
                self._last_auto_output = default
                self._set_output_path(
                    lines[3], self._paths_equal(lines[3], default))
            elif self._edit_root.text().strip():
                self._sync_auto_output(self._edit_root.text().strip())
            self._update_status_labels()
            self._save_config()
        except Exception:
            pass

    def _restore_project_settings(self, root):
        saved = self._settings.get_project(root)
        if not saved:
            self._edit_alarm.clear()
            self._edit_iodefine.clear()
            self._set_output_path(self._default_output_path(root), True)
            self._spin_axis.setValue(0)
            self._spin_ml.setValue(2608)
            self._merge_is_auto = True
            self._chk_merge.setChecked(
                os.path.isfile(self._default_output_path(root)))
            self._chk_prune.setChecked(False)
            self._chk_nobackup.setChecked(False)
            return

        self._edit_alarm.setText(saved.get('alarm_h', ''))
        self._edit_iodefine.setText(saved.get('iodefine_h', ''))
        output = saved.get('output') or self._default_output_path(root)
        self._set_output_path(output, saved.get('output_is_auto', True))
        self._spin_axis.setValue(saved.get('axis_count', 0))
        self._spin_ml.setValue(saved.get('ml_id_base', 2608))
        self._merge_is_auto = False
        self._chk_merge.setChecked(saved.get('merge', True))
        self._chk_prune.setChecked(saved.get('prune_orphans', False))
        self._chk_nobackup.setChecked(saved.get('no_backup', False))
        self._update_status_labels()

    def _restore_ui_state(self):
        try:
            state = self._settings.get_ui_state()
            if state.get('window_geometry'):
                self.restoreGeometry(QByteArray(state['window_geometry']))
            if state.get('window_state'):
                self.restoreState(QByteArray(state['window_state']))
            self._advanced.setExpanded(
                bool(state.get('advanced_panel_expanded', False)))
        except Exception:
            pass

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_drop_overlay'):
            self._drop_overlay.setGeometry(self.centralWidget().rect())

    def closeEvent(self, event):
        self._save_config()
        try:
            self._settings.save_ui_state(
                window_geometry=self.saveGeometry(),
                window_state=self.saveState(),
                advanced_panel_expanded=self._advanced.isExpanded())
        except Exception:
            pass
        if getattr(self, '_drop_filter_installed', False):
            app = QApplication.instance()
            if app is not None:
                app.removeEventFilter(self)
            self._drop_filter_installed = False
        self._cancel_current_operation()
        super().closeEvent(event)

    def _open_output_dir(self):
        output = self._edit_output.text().strip()
        target = None
        if output:
            d = os.path.dirname(output)
            if os.path.exists(d):
                target = d
        if not target:
            root = self._edit_root.text().strip()
            if root and os.path.isdir(root):
                target = root
        if not target and self._last_result and self._last_result.get('output'):
            d = os.path.dirname(self._last_result['output'])
            if os.path.exists(d):
                target = d
        if target:
            os.startfile(target)

# ═══════════════════════════════════════════════════════════════
# 入口
# ═══════════════════════════════════════════════════════════════

def main():
    app = QApplication(sys.argv)
    app.setOrganizationName("XuZhuanghongTools")
    app.setApplicationName("KunlunAlarmXmlGenerator")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setStyle('Fusion')

    app.setStyleSheet("""
        QGroupBox {
            font-weight: bold;
            margin-top: 8px;
            padding-top: 12px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 6px;
        }
        QToolButton {
            font-weight: bold;
            border: none;
            text-align: left;
            padding: 4px 0;
        }
        QComboBox {
            padding: 4px 8px;
            border: 1px solid #ccc;
            border-radius: 3px;
            min-height: 24px;
        }
        QComboBox:hover { border-color: #1565C0; }
        QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right;
                                width: 20px; border-left: 1px solid #ccc; }
    """)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
