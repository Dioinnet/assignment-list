# -*- coding: utf-8 -*-
"""
悬浮任务清单 —— Windows 桌面置顶小窗
功能：无边框可拖动/可拉伸窗口、系统时间同步、任务增删改、复选框完成、
      每日/每周重复任务（同一条目按周期自动重置）、按 DDL 紧急度排序、
      临期高亮 + 系统通知、托盘收纳、日夜模式切换、窗口透明度调节。
数据保存在同目录 tasks.json，重启不丢。
"""
import sys
import os
import json
import math
import uuid
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF, QSize, QLineF, QTime
from PySide6.QtGui import (
    QColor, QPixmap, QPainter, QPainterPath, QPen, QCursor, QIcon, QFont, QRegion,
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QScrollArea, QCheckBox, QDialog, QLineEdit, QTextEdit, QDateTimeEdit,
    QComboBox, QSystemTrayIcon, QMenu, QFrame, QSizePolicy, QSlider, QTimeEdit,
)

APP_NAME = "悬浮任务清单"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.json")
EDGE = 6  # 边缘拖拽识别宽度（像素）

WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 紧急度层级颜色：过期红 / 24h 橙 / 72h 黄 / 更远蓝 / 无DDL灰 / 已完成绿
TIER_COLORS = {
    0: ("#e9594f", "已过期"),
    1: ("#e8934a", "24小时内"),
    2: ("#d9a92e", "72小时内"),
    3: ("#5b8def", ""),
    4: ("#7a828f", "无截止时间"),
    9: ("#3fbe82", "已完成"),
}

# 日夜主题配色
THEMES = {
    "dark": {
        "bg": "#191c21", "card": "#24282f", "card_hover": "#2a2f38",
        "border": "#333945", "input_bg": "#22262e", "input_border": "#333a45",
        "text": "#e8eaf0", "text_dim": "#8f96a3", "text_faint": "#6b7382",
        "icon": "#c8ced6", "btn_bg": "#2c323c", "btn_hover": "#39414d",
        "scroll": "#39414d", "scroll_hover": "#4a5261", "sep": "#333945",
        "accent": "#4f8cff",
    },
    "light": {
        "bg": "#f2f3f5", "card": "#ffffff", "card_hover": "#eef1f4",
        "border": "#d5dae0", "input_bg": "#ffffff", "input_border": "#cfd5dc",
        "text": "#1c2025", "text_dim": "#6b7280", "text_faint": "#9aa0a8",
        "icon": "#3a4150", "btn_bg": "#e6e9ed", "btn_hover": "#d8dce2",
        "scroll": "#c4cad2", "scroll_hover": "#a8b0ba", "sep": "#d5dae0",
        "accent": "#2f6fe4",
    },
}

# 当前设置（由 FloatingPanel 从 tasks.json 载入并维护）
SETTINGS = {"theme": "dark", "opacity": 1.0, "daily_remind_time": "22:00"}


def theme():
    return THEMES[SETTINGS.get("theme", "dark")]


def tc(key):
    return theme()[key]


def make_qss(t):
    """按主题生成全局样式。"""
    return f"""
QWidget {{ background: {t['bg']}; color: {t['text']};
          font-family: 'Microsoft YaHei UI', 'Segoe UI'; }}
#mainPanel {{ background: transparent; border: none; }}
QPushButton {{ background: {t['btn_bg']}; border: none; border-radius: 6px;
              padding: 5px 12px; color: {t['text']}; }}
QPushButton:hover {{ background: {t['btn_hover']}; }}
QPushButton#hdrBtn {{ background: transparent; padding: 0; border-radius: 6px; }}
QPushButton#hdrBtn:hover {{ background: {t['sep']}; }}
QPushButton#rowBtn {{ background: transparent; padding: 0; border-radius: 6px; }}
QPushButton#rowBtn:hover {{ background: {t['sep']}; }}
QLineEdit, QTextEdit, QDateTimeEdit, QComboBox {{
    background: {t['input_bg']}; border: 1px solid {t['input_border']};
    border-radius: 6px; padding: 5px 8px; color: {t['text']}; font-size: 12px; }}
QLineEdit:focus, QTextEdit:focus, QDateTimeEdit:focus, QComboBox:focus {{
    border: 1px solid {t['accent']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['scroll']}; border-radius: 4px;
                              min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {t['scroll_hover']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QLabel {{ border: none; background: transparent; }}
QMenu {{ background: {t['input_bg']}; border: 1px solid {t['input_border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t['btn_hover']}; }}
QComboBox QAbstractItemView {{ background: {t['input_bg']}; color: {t['text']};
    selection-background-color: {t['btn_hover']}; border: 1px solid {t['input_border']}; }}
QToolTip {{ background: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['input_border']}; }}
"""


def make_icon(kind, color=None, size=16):
    """手绘线条图标：pin/add/min/close/gear/edit 铅笔/del 垃圾桶。"""
    if color is None:
        color = tc("icon")
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    col = QColor(color)
    pen = QPen(col, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    if kind == "add":
        p.setPen(pen)
        p.drawLine(QLineF(8, 3.5, 8, 12.5))
        p.drawLine(QLineF(3.5, 8, 12.5, 8))
    elif kind == "min":
        p.setPen(pen)
        p.drawLine(QLineF(3.5, 8, 12.5, 8))
    elif kind == "close":
        p.setPen(pen)
        p.drawLine(QLineF(4.5, 4.5, 11.5, 11.5))
        p.drawLine(QLineF(11.5, 4.5, 4.5, 11.5))
    elif kind == "pin":
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawEllipse(QRectF(5.5, 3, 5, 5))          # 圆头
        p.setPen(pen)
        p.drawLine(QLineF(8, 7.5, 8, 13))            # 针
    elif kind == "gear":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(4.5, 4.5, 7, 7))        # 中心圆
        for angle in range(0, 360, 45):              # 轮齿辐条
            rad = math.radians(angle)
            x1 = 8 + 5.2 * math.cos(rad)
            y1 = 8 + 5.2 * math.sin(rad)
            x2 = 8 + 7 * math.cos(rad)
            y2 = 8 + 7 * math.sin(rad)
            p.drawLine(QLineF(x1, y1, x2, y2))
    elif kind == "edit":
        # 铅笔简笔画：笔身矩形 + 笔尖三角
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.translate(size / 2, size / 2)
        p.rotate(45)
        p.drawLine(QLineF(-3, -2, 5, -2))   # 笔身上边
        p.drawLine(QLineF(-3, 2, 5, 2))     # 笔身下边
        p.drawLine(QLineF(5, -2, 5, 2))     # 笔尾
        p.drawLine(QLineF(-3, -2, -6, 0))   # 笔尖左
        p.drawLine(QLineF(-6, 0, -3, 2))    # 笔尖右
        p.drawLine(QLineF(0.5, -2, 0.5, 2)) # 笔身分割线
    elif kind == "del":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QLineF(3, 4.5, 13, 4.5))       # 盖沿
        p.drawLine(QLineF(6.2, 4.5, 6.8, 3))      # 提手左
        p.drawLine(QLineF(9.8, 4.5, 9.2, 3))      # 提手右
        p.drawLine(QLineF(6.8, 3, 9.2, 3))        # 提手顶
        p.drawLine(QLineF(4.8, 4.5, 5.6, 13.5))   # 桶身左
        p.drawLine(QLineF(11.2, 4.5, 10.4, 13.5)) # 桶身右
        p.drawLine(QLineF(5.6, 13.5, 10.4, 13.5)) # 桶底
        p.drawLine(QLineF(7.2, 7, 7.2, 11))       # 桶内竖线
        p.drawLine(QLineF(8.8, 7, 8.8, 11))
    p.end()
    return QIcon(pix)


# ---------------------------------------------------------------- 数据层
def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):  # 兼容旧格式
                return {"tasks": data, "window": None}
            return data
        except Exception:
            pass
    return {"tasks": [], "window": None}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def new_task(title, note, ddl, repeat):
    return {
        "id": uuid.uuid4().hex[:8],
        "title": title,
        "note": note,
        "ddl": ddl,            # ISO 字符串或 None（重复任务以此为周期锚点）
        "repeat": repeat,      # none / daily / weekly
        "done": False,         # 仅一次性任务使用
        "done_at": None,       # 重复任务：本期完成时间
        "created": datetime.now().isoformat(timespec="seconds"),
        "notified_soon": None,
        "notified_over": None,
    }


def parse_ddl(task):
    if not task.get("ddl"):
        return None
    try:
        return datetime.fromisoformat(task["ddl"])
    except Exception:
        return None


def parse_dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


EVENT_COLOR = "#9b59b6"        # 事件标记色：紫
EVENT_ENDED_COLOR = "#7a828f"  # 已结束事件：灰


def event_state(item, now):
    """事件：返回 (阶段, 参考时间)。阶段：upcoming 未开始 / ongoing 进行中 / ended 已结束。"""
    start = parse_dt(item.get("start"))
    end = parse_dt(item.get("end"))
    if end is not None and now > end:
        return "ended", end
    if start is not None and now >= start:
        return "ongoing", end
    return "upcoming", start


def new_event(title, note, start, end):
    return {
        "id": uuid.uuid4().hex[:8],
        "type": "event",
        "title": title,
        "note": note,
        "start": start,        # ISO 字符串
        "end": end,            # ISO 字符串
        "created": datetime.now().isoformat(timespec="seconds"),
        "notified_soon": None,
        "notified_start": None,
    }


def recur_effective(task, now):
    """重复任务：返回 (本期是否已完成, 当前生效截止时间)。
    每日任务按自然日重置；每周任务按 7 天周期（锚定原 DDL 的星期）重置。"""
    daily = task["repeat"] == "daily"
    base = parse_ddl(task)
    done_at = None
    if task.get("done_at"):
        try:
            done_at = datetime.fromisoformat(task["done_at"])
        except Exception:
            done_at = None
    if base is None:
        if daily:
            done = bool(done_at and done_at.date() >= now.date())
        else:
            done = bool(done_at and (now - done_at).days < 7)
        return done, None
    if daily:
        period_start = datetime.combine(now.date(), datetime.min.time())
        occ_cur = datetime.combine(now.date(), base.time())
        occ_next = occ_cur + timedelta(days=1)
    else:
        days_since = (now.date() - base.date()).days
        k = max(days_since // 7, 0)
        period_start = datetime.combine(base.date() + timedelta(days=7 * k), datetime.min.time())
        occ_cur = base + timedelta(days=7 * k)
        occ_next = occ_cur + timedelta(days=7)
    done = bool(done_at and done_at >= period_start)
    return done, (occ_next if done else occ_cur)


def effective_state(task, now):
    """返回 (是否已完成, 生效截止时间)。重复任务按周期自动重置。"""
    if task.get("repeat") in ("daily", "weekly"):
        return recur_effective(task, now)
    return task["done"], parse_ddl(task)


def tier_of(task, now):
    """0 过期/进行中事件 / 1 24h内 / 2 72h内 / 3 更远 / 4 无DDL / 9 已完成或已结束"""
    if task.get("type") == "event":
        phase, ref = event_state(task, now)
        if phase == "ended":
            return 9
        if phase == "ongoing":
            return 0
        if ref is None:
            return 4
        delta = (ref - now).total_seconds()
        if delta <= 24 * 3600:
            return 1
        if delta <= 72 * 3600:
            return 2
        return 3
    done, dt = effective_state(task, now)
    if done:
        return 9
    if dt is None:
        return 4
    delta = (dt - now).total_seconds()
    if delta < 0:
        return 0
    if delta <= 24 * 3600:
        return 1
    if delta <= 72 * 3600:
        return 2
    return 3


def _fmt_delta(delta_seconds):
    delta = abs(int(delta_seconds))
    days, rem = divmod(delta, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days:
        return f"{days} 天 {hours} 小时"
    if hours:
        return f"{hours} 小时 {mins} 分"
    return f"{mins} 分钟"


def countdown_text(task, now):
    if task.get("type") == "event":
        phase, ref = event_state(task, now)
        if phase == "ended":
            return "已结束"
        if ref is None:
            return ""
        if phase == "ongoing":
            return "进行中 · 剩 " + _fmt_delta((ref - now).total_seconds()) + "结束"
        return _fmt_delta((ref - now).total_seconds()) + "后开始"
    _, dt = effective_state(task, now)
    if dt is None:
        return "无截止时间"
    delta = (dt - now).total_seconds()
    past = delta < 0
    return ("已过期 " if past else "剩 ") + _fmt_delta(delta)


def fmt_ddl(task, now):
    if task.get("type") == "event":
        start = parse_dt(task.get("start"))
        end = parse_dt(task.get("end"))
        if start is None:
            return ""
        s = start.strftime("%m-%d %H:%M ") + WEEKDAYS_CN[start.weekday()]
        if end is None:
            return s
        if end.date() == start.date():
            return f"{s} — {end.strftime('%H:%M')}"
        return f"{s} — {end.strftime('%m-%d %H:%M')}"
    _, dt = effective_state(task, now)
    if dt is None:
        return ""
    return dt.strftime("%m-%d %H:%M ") + WEEKDAYS_CN[dt.weekday()]


REPEAT_LABEL = {"none": "", "daily": "每日", "weekly": "每周"}


def dim_label(text):
    """对话框字段小标签：11px 暗色，统一字体层级。"""
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
    return lbl


# ---------------------------------------------------------------- 编辑对话框
class TaskDialog(QDialog):
    def __init__(self, parent, task=None, existing_titles=()):
        super().__init__(parent)
        # 主窗口是置顶窗口，对话框必须同样置顶，否则会被压在主窗口下面
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("编辑任务" if task else "添加任务")
        self.setModal(True)
        self.setMinimumWidth(330)
        self.result_task = None
        self.task = task
        self.existing_titles = set(existing_titles)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(6)

        lay.addWidget(dim_label("标题"))
        self.title_edit = QLineEdit(task["title"] if task else "")
        self.title_edit.setPlaceholderText("例如：雅思学习")
        lay.addWidget(self.title_edit)

        self.warn_lbl = QLabel("已存在同名任务，请换一个标题")
        self.warn_lbl.setStyleSheet("color: #e9594f; font-size: 11px;")
        self.warn_lbl.hide()
        lay.addWidget(self.warn_lbl)

        lay.addWidget(dim_label("备注"))
        self.note_edit = QTextEdit(task.get("note", "") if task else "")
        self.note_edit.setMaximumHeight(60)
        lay.addWidget(self.note_edit)

        # 类型：任务 / 事件
        lay.addWidget(dim_label("类型"))
        self.type_combo = QComboBox()
        self.type_combo.addItem("任务（有截止时间）", "task")
        self.type_combo.addItem("事件（开始–结束）", "event")
        is_event = bool(task and task.get("type") == "event")
        self.type_combo.setCurrentIndex(1 if is_event else 0)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        lay.addWidget(self.type_combo)

        # 事件字段：开始 / 结束时间
        self.start_lbl = dim_label("开始时间")
        lay.addWidget(self.start_lbl)
        self.start_edit = QDateTimeEdit()
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        start_dt = parse_dt(task.get("start")) if is_event else None
        self.start_edit.setDateTime(
            start_dt or (datetime.now() + timedelta(days=1)).replace(second=0, microsecond=0)
        )
        lay.addWidget(self.start_edit)

        self.end_lbl = dim_label("结束时间")
        lay.addWidget(self.end_lbl)
        self.end_edit = QDateTimeEdit()
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        end_dt = parse_dt(task.get("end")) if is_event else None
        self.end_edit.setDateTime(
            end_dt or (datetime.now() + timedelta(days=1, hours=1)).replace(second=0, microsecond=0)
        )
        lay.addWidget(self.end_edit)

        # 任务字段：截止时间 / 重复
        self.no_ddl = QCheckBox("无截止时间")
        self.no_ddl.setChecked(not (task and task.get("ddl")))
        lay.addWidget(self.no_ddl)

        self.ddl_lbl = dim_label("截止时间（与本机时间同步）")
        lay.addWidget(self.ddl_lbl)
        self.ddl_edit = QDateTimeEdit()
        self.ddl_edit.setCalendarPopup(True)
        self.ddl_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        if task and task.get("ddl"):
            dt = parse_ddl(task)
            self.ddl_edit.setDateTime(dt if dt else datetime.now())
        else:
            self.ddl_edit.setDateTime((datetime.now() + timedelta(days=1)).replace(second=0, microsecond=0))
        lay.addWidget(self.ddl_edit)
        self.no_ddl.toggled.connect(self.ddl_edit.setDisabled)

        self.repeat_lbl = dim_label("重复")
        lay.addWidget(self.repeat_lbl)
        self.repeat_combo = QComboBox()
        self.repeat_combo.addItem("不重复", "none")
        self.repeat_combo.addItem("每日", "daily")
        self.repeat_combo.addItem("每周", "weekly")
        if task:
            idx = self.repeat_combo.findData(task.get("repeat", "none"))
            self.repeat_combo.setCurrentIndex(max(idx, 0))
        lay.addWidget(self.repeat_combo)

        self._on_type_changed()

        btns = QHBoxLayout()
        ok = QPushButton("保存")
        cancel = QPushButton("取消")
        ok.setStyleSheet(f"background: {tc('accent')}; color: white; padding: 6px 18px;"
                         " border-radius: 6px; font-size: 12px;")
        cancel.setStyleSheet(f"background: {tc('btn_bg')}; color: {tc('text')};"
                             " padding: 6px 18px; border-radius: 6px; font-size: 12px;")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addStretch(1)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        lay.addSpacing(6)
        lay.addLayout(btns)

    def _on_type_changed(self):
        is_event = self.type_combo.currentData() == "event"
        for w in (self.start_lbl, self.start_edit, self.end_lbl, self.end_edit):
            w.setVisible(is_event)
        for w in (self.no_ddl, self.ddl_lbl, self.ddl_edit, self.repeat_lbl, self.repeat_combo):
            w.setVisible(not is_event)

    def accept(self):
        title = self.title_edit.text().strip()
        if not title:
            self.title_edit.setFocus()
            return
        # 同名检测：编辑自身时排除原标题
        current = self.task["title"] if self.task else None
        if title in self.existing_titles and title != current:
            self.warn_lbl.setText("已存在同名任务，请换一个标题")
            self.warn_lbl.show()
            self.title_edit.setFocus()
            self.title_edit.selectAll()
            return
        self.warn_lbl.hide()
        if self.type_combo.currentData() == "event":
            start = self.start_edit.dateTime().toPython().replace(second=0, microsecond=0)
            end = self.end_edit.dateTime().toPython().replace(second=0, microsecond=0)
            if end <= start:
                self.warn_lbl.setText("结束时间必须晚于开始时间")
                self.warn_lbl.show()
                return
            self.result_task = {
                "type": "event",
                "title": title,
                "note": self.note_edit.toPlainText().strip(),
                "start": start.isoformat(),
                "end": end.isoformat(),
            }
            super().accept()
            return
        ddl = None if self.no_ddl.isChecked() else self.ddl_edit.dateTime().toPython().replace(second=0, microsecond=0).isoformat()
        self.result_task = {
            "type": "task",
            "title": title,
            "note": self.note_edit.toPlainText().strip(),
            "ddl": ddl,
            "repeat": self.repeat_combo.currentData(),
        }
        super().accept()


# ---------------------------------------------------------------- 设置对话框
class SettingsDialog(QDialog):
    """主题切换 + 窗口透明度调节，即时生效并持久化。"""
    def __init__(self, panel):
        super().__init__(panel)
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("设置")
        self.setModal(True)
        self.setMinimumWidth(300)
        self.panel = panel

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)

        lay.addWidget(dim_label("界面模式"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("深色（夜）", "dark")
        self.theme_combo.addItem("浅色（日）", "light")
        self.theme_combo.setCurrentIndex(
            0 if SETTINGS.get("theme") == "dark" else 1
        )
        self.theme_combo.currentIndexChanged.connect(
            lambda _i: panel.set_theme(self.theme_combo.currentData())
        )
        lay.addWidget(self.theme_combo)

        lay.addWidget(dim_label("窗口透明度"))
        row = QHBoxLayout()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(30, 100)
        self.slider.setValue(int(SETTINGS.get("opacity", 1.0) * 100))
        self.pct_lbl = QLabel(f"{self.slider.value()}%")
        self.pct_lbl.setFixedWidth(42)
        self.pct_lbl.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
        self.slider.valueChanged.connect(self.on_opacity)
        row.addWidget(self.slider, 1)
        row.addWidget(self.pct_lbl)
        lay.addLayout(row)

        hint = QLabel("30% = 很透，100% = 完全不透明")
        hint.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
        lay.addWidget(hint)

        lay.addWidget(dim_label("每日任务提醒时间"))
        self.time_edit = QTimeEdit()
        hh, mm = SETTINGS.get("daily_remind_time", "22:00").split(":")
        self.time_edit.setTime(QTime(int(hh), int(mm)))
        self.time_edit.setDisplayFormat("HH:mm")
        self.time_edit.timeChanged.connect(
            lambda t: panel.set_daily_remind_time(t.toString("HH:mm"))
        )
        lay.addWidget(self.time_edit)

        hint2 = QLabel("当日未完成的每日任务，在该时间提醒（23:59 截止）")
        hint2.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
        lay.addWidget(hint2)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        lay.addWidget(close_btn, alignment=Qt.AlignRight)

    def on_opacity(self, value):
        self.pct_lbl.setText(f"{value}%")
        self.panel.set_opacity(value / 100.0)


# ---------------------------------------------------------------- 任务行
class TaskRow(QFrame):
    def __init__(self, task, now, on_toggle, on_edit, on_delete):
        super().__init__()
        self.task = task
        tier = tier_of(task, now)
        is_event = task.get("type") == "event"
        if is_event:
            phase, _ = event_state(task, now)
            color = EVENT_ENDED_COLOR if phase == "ended" else EVENT_COLOR
            done = False
        else:
            color, _ = TIER_COLORS[tier]
            done, _ = effective_state(task, now)
        self.setObjectName("taskRow")
        self.setStyleSheet(
            f"#taskRow {{ background: {tc('card')}; border-left: 3px solid {color};"
            f" border-radius: 6px; }}"
            f"#taskRow:hover {{ background: {tc('card_hover')}; }}"
        )

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 8, 8)
        lay.setSpacing(8)

        if is_event:
            # 事件无完成概念，显示紫色标记代替复选框
            marker = QLabel("◆")
            marker.setFixedWidth(16)
            marker.setStyleSheet(f"color: {color}; font-size: 12px;")
            lay.addWidget(marker)
        else:
            box = QCheckBox()
            box.setChecked(done)
            # 用 clicked（仅用户真实点击触发），避免程序化勾选造成二次触发
            box.clicked.connect(lambda _c: on_toggle(self.task))
            lay.addWidget(box)

        mid = QVBoxLayout()
        mid.setSpacing(2)
        title = QLabel(task["title"])
        title.setWordWrap(True)
        if done:
            title.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {tc('text_faint')};"
                " text-decoration: line-through;"
            )
        else:
            title.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {tc('text')};")
        mid.addWidget(title)

        meta_parts = []
        if fmt_ddl(task, now):
            meta_parts.append(fmt_ddl(task, now))
        meta_parts.append(countdown_text(task, now))
        if REPEAT_LABEL.get(task.get("repeat")):
            meta_parts.append("🔁 " + REPEAT_LABEL[task["repeat"]])
        meta = QLabel("  ·  ".join(meta_parts))
        meta.setWordWrap(True)
        meta.setStyleSheet(f"color: {color}; font-size: 11px;")
        mid.addWidget(meta)

        if task.get("note"):
            note = QLabel(task["note"])
            note.setWordWrap(True)
            note.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
            mid.addWidget(note)

        lay.addLayout(mid, 1)

        edit_btn = QPushButton()
        edit_btn.setObjectName("rowBtn")
        edit_btn.setIcon(make_icon("edit"))
        edit_btn.setIconSize(QSize(15, 15))
        edit_btn.setToolTip("编辑")
        edit_btn.setFixedSize(28, 28)
        edit_btn.clicked.connect(lambda _c: on_edit(self.task))
        lay.addWidget(edit_btn)

        del_btn = QPushButton()
        del_btn.setObjectName("rowBtn")
        del_btn.setIcon(make_icon("del"))
        del_btn.setIconSize(QSize(15, 15))
        del_btn.setToolTip("删除")
        del_btn.setFixedSize(28, 28)
        del_btn.clicked.connect(lambda _c: on_delete(self.task))
        lay.addWidget(del_btn)


# ---------------------------------------------------------------- 主窗口
class FloatingPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("mainPanel")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        # 仅四角圆弧边缘允许透明（内容区由 paintEvent 实打实涂成不透明）
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(280, 220)
        self.resize(340, 460)
        self.stay_on_top = True
        self._drag_pos = None
        self._resize_edges = None
        self._resize_geo = None
        self._tick = 0
        self._display_order = []

        self.data = load_data()
        SETTINGS.update(self.data.get("settings", {}) or {})
        win = self.data.get("window")
        if win:
            self.move(win.get("x", 100), win.get("y", 100))
            self.resize(max(win.get("w", 340), 280), max(win.get("h", 460), 220))
        else:
            self.move(100, 100)

        root = QVBoxLayout(self)
        root.setContentsMargins(EDGE + 6, EDGE + 4, EDGE + 6, EDGE + 6)
        root.setSpacing(6)

        # ---- 顶栏：等宽数字时钟 + 线条图标按钮
        header = QHBoxLayout()
        header.setSpacing(2)
        self.clock_lbl = QLabel()
        self.clock_lbl.setStyleSheet(
            "font-family: Consolas, 'Cascadia Mono'; font-size: 18px;"
            " font-weight: bold;"
        )
        header.addWidget(self.clock_lbl)
        header.addStretch(1)

        self.pin_btn = self._hdr_btn("pin", tc("accent"), "置顶 / 取消置顶",
                                     self.toggle_top)
        header.addWidget(self.pin_btn)

        self.gear_btn = self._hdr_btn("gear", None, "设置（主题 / 透明度）",
                                      self.open_settings)
        header.addWidget(self.gear_btn)

        self.add_btn = self._hdr_btn("add", None, "添加任务", self.add_task)
        header.addWidget(self.add_btn)

        self.min_btn = self._hdr_btn("min", None, "收纳到托盘", self.hide)
        header.addWidget(self.min_btn)

        self.close_btn = self._hdr_btn("close", None,
                                       "收纳到托盘（从托盘菜单退出）", self.hide)
        header.addWidget(self.close_btn)

        root.addLayout(header)

        self.date_lbl = QLabel()
        self.date_lbl.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
        root.addWidget(self.date_lbl)

        self.summary_lbl = QLabel()
        self.summary_lbl.setStyleSheet(f"font-size: 11px; color: {tc('text_dim')};")
        root.addWidget(self.summary_lbl)

        # 机械风细分隔线
        self.sep = QFrame()
        self.sep.setFixedHeight(1)
        self.sep.setStyleSheet(f"background: {tc('sep')};")
        root.addWidget(self.sep)

        # ---- 任务列表
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(6)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.list_container)
        root.addWidget(self.scroll, 1)

        # ---- 托盘
        icon = self._make_tray_icon()
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        show_act = menu.addAction("显示 / 隐藏")
        show_act.triggered.connect(self.toggle_visible)
        quit_act = menu.addAction("退出")
        quit_act.triggered.connect(self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.toggle_visible()
            if reason == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()

        # ---- 定时器：时钟 1s，列表/通知 60s
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_tick)
        self.timer.start(1000)

        # 应用持久化的主题与透明度
        self.apply_theme()
        self.setWindowOpacity(SETTINGS.get("opacity", 1.0))

        self.refresh_clock()
        self.rebuild_list()

    # ------------------------------------------------ 主题 / 透明度
    def _hdr_btn(self, icon_kind, color, tip, slot):
        b = QPushButton()
        b.setObjectName("hdrBtn")
        b.setIcon(make_icon(icon_kind, color))
        b.setIconSize(QSize(15, 15))
        b.setToolTip(tip)
        b.setFixedSize(30, 28)
        b.clicked.connect(slot)
        b._icon_kind = icon_kind
        b._icon_color = color
        return b

    def apply_theme(self):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(make_qss(theme()))
        # 内联样式控件
        self.clock_lbl.setStyleSheet(
            "font-family: Consolas, 'Cascadia Mono'; font-size: 18px;"
            f" font-weight: bold; color: {tc('text')};"
        )
        self.date_lbl.setStyleSheet(f"color: {tc('text_dim')}; font-size: 11px;")
        self.summary_lbl.setStyleSheet(f"font-size: 11px; color: {tc('text_dim')};")
        self.sep.setStyleSheet(f"background: {tc('sep')};")
        # 顶栏图标换色
        for b, kind, color in (
            (self.pin_btn, "pin", tc("accent") if self.stay_on_top else tc("text_dim")),
            (self.gear_btn, "gear", None),
            (self.add_btn, "add", None),
            (self.min_btn, "min", None),
            (self.close_btn, "close", None),
        ):
            b.setIcon(make_icon(kind, color))
        self.update()  # paintEvent 重绘面板底色

    def set_theme(self, name):
        SETTINGS["theme"] = name
        self.data["settings"] = dict(SETTINGS)
        save_data(self.data)
        self.apply_theme()
        self.rebuild_list()

    def set_opacity(self, value):
        SETTINGS["opacity"] = value
        self.data["settings"] = dict(SETTINGS)
        save_data(self.data)
        self.setWindowOpacity(value)

    def set_daily_remind_time(self, value):
        SETTINGS["daily_remind_time"] = value
        self.data["settings"] = dict(SETTINGS)
        save_data(self.data)

    def open_settings(self):
        dlg = SettingsDialog(self)
        dlg.exec()

    # ------------------------------------------------ 窗口行为
    def _make_tray_icon(self):
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(tc("accent")))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(2, 2, 28, 28, 7, 7)
        p.setPen(QColor("white"))
        f = QFont()
        f.setBold(True)
        f.setPixelSize(20)
        p.setFont(f)
        p.drawText(QRect(0, 0, 32, 32), Qt.AlignCenter, "✓")
        p.end()
        return QIcon(pix)

    def paintEvent(self, e):
        # 用抗锯齿画笔绘制不透明圆角面板：内容区完全不透明，
        # 只有四角圆弧边缘的少量像素允许透明（平滑无锯齿）
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(tc("border")), 1))
        p.setBrush(QColor(tc("bg")))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 12, 12)
        p.end()
        super().paintEvent(e)

    def toggle_top(self):
        self.stay_on_top = not self.stay_on_top
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.stay_on_top)
        self.pin_btn.setIcon(
            make_icon("pin", tc("accent") if self.stay_on_top else tc("text_dim"))
        )
        self.show()

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def quit_app(self):
        self.persist_window()
        QApplication.quit()

    def persist_window(self):
        self.data["window"] = {
            "x": self.x(), "y": self.y(), "w": self.width(), "h": self.height(),
        }
        save_data(self.data)

    # ------------------------------------------------ 拖动 & 边缘缩放
    def _edges_at(self, pos):
        r = self.rect()
        left = pos.x() <= EDGE
        right = pos.x() >= r.width() - EDGE
        top = pos.y() <= EDGE
        bottom = pos.y() >= r.height() - EDGE
        return (left, right, top, bottom)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            edges = self._edges_at(e.position().toPoint())
            if any(edges):
                self._resize_edges = edges
                self._resize_geo = (self.geometry(), e.globalPosition().toPoint())
            else:
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self._resize_edges:
            geo0, p0 = self._resize_geo
            delta = e.globalPosition().toPoint() - p0
            left, right, top, bottom = self._resize_edges
            rect = QRect(geo0)
            if left:
                rect.setLeft(geo0.left() + delta.x())
            if right:
                rect.setRight(geo0.right() + delta.x())
            if top:
                rect.setTop(geo0.top() + delta.y())
            if bottom:
                rect.setBottom(geo0.bottom() + delta.y())
            if rect.width() < self.minimumWidth():
                if left:
                    rect.setLeft(rect.right() - self.minimumWidth())
                else:
                    rect.setRight(rect.left() + self.minimumWidth())
            if rect.height() < self.minimumHeight():
                if top:
                    rect.setTop(rect.bottom() - self.minimumHeight())
                else:
                    rect.setBottom(rect.top() + self.minimumHeight())
            self.setGeometry(rect)
        elif self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
        else:
            left, right, top, bottom = self._edges_at(pos)
            if (left or right) and (top or bottom):
                self.setCursor(
                    Qt.SizeFDiagCursor if left == top else Qt.SizeBDiagCursor
                )
            elif left or right:
                self.setCursor(Qt.SizeHorCursor)
            elif top or bottom:
                self.setCursor(Qt.SizeVerCursor)
            else:
                self.unsetCursor()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        self._resize_edges = None
        self._resize_geo = None
        self.unsetCursor()
        super().mouseReleaseEvent(e)

    # ------------------------------------------------ 定时刷新
    def refresh_clock(self):
        now = datetime.now()
        self.clock_lbl.setText(now.strftime("%H:%M:%S"))
        self.date_lbl.setText(
            now.strftime("%Y-%m-%d ") + WEEKDAYS_CN[now.weekday()] + " · 与本机时间同步"
        )

    def on_tick(self):
        self.refresh_clock()
        self._tick += 1
        if self._tick >= 60:
            self._tick = 0
            self.rebuild_list()
            self.check_notifications()

    # ------------------------------------------------ 任务操作
    def add_task(self):
        titles = [t["title"] for t in self.data["tasks"]]
        dlg = TaskDialog(self, existing_titles=titles)
        if dlg.exec() and dlg.result_task:
            r = dict(dlg.result_task)
            kind = r.pop("type", "task")
            item = new_event(**r) if kind == "event" else new_task(**r)
            self.data["tasks"].append(item)
            save_data(self.data)
            self.rebuild_list()

    def edit_task(self, task):
        titles = [t["title"] for t in self.data["tasks"]]
        dlg = TaskDialog(self, task, existing_titles=titles)
        if dlg.exec() and dlg.result_task:
            task.update(dlg.result_task)
            task["done_at"] = None      # 编辑后重新计时
            task["notified_soon"] = None
            task["notified_over"] = None
            task["notified_start"] = None
            save_data(self.data)
            self.rebuild_list()

    def delete_task(self, task):
        self.data["tasks"] = [t for t in self.data["tasks"] if t["id"] != task["id"]]
        save_data(self.data)
        self.rebuild_list()

    def toggle_task(self, task):
        """一次性任务：直接翻转完成状态。
        重复任务：在同一条目上打勾，记录本期完成时间；到下一周期自动变回未完成。
        打勾后保持原位置（preserve_order），避免列表瞬间跳位造成误点。"""
        now = datetime.now()
        if task.get("repeat") in ("daily", "weekly"):
            done, _ = effective_state(task, now)
            task["done_at"] = None if done else now.isoformat(timespec="seconds")
        else:
            task["done"] = not task["done"]
        save_data(self.data)
        self.rebuild_list(preserve_order=True)

    # ------------------------------------------------ 列表 & 排序
    def rebuild_list(self, preserve_order=False):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        now = datetime.now()

        if preserve_order and self._display_order:
            order = {tid: i for i, tid in enumerate(self._display_order)}
            tasks = sorted(self.data["tasks"],
                           key=lambda t: order.get(t["id"], len(order)))
        else:
            def key(t):
                tier = tier_of(t, now)
                if t.get("type") == "event":
                    _, dt = event_state(t, now)
                else:
                    _, dt = effective_state(t, now)
                return (tier, dt or datetime.max, t["created"])
            tasks = sorted(self.data["tasks"], key=key)

        for task in tasks:
            row = TaskRow(task, now, self.toggle_task, self.edit_task, self.delete_task)
            self.list_layout.addWidget(row)

        if not tasks:
            empty = QLabel("暂无任务\n点击右上角 ＋ 添加第一个任务")
            empty.setAlignment(Qt.AlignCenter)
            empty.setStyleSheet(f"color: {tc('text_faint')}; font-size: 12px; padding: 36px 0;")
            self.list_layout.addWidget(empty)

        self.list_layout.addStretch(1)
        self._display_order = [t["id"] for t in tasks]

        # 顶部统计：进行中 / 已过期 / 已完成
        active = sum(1 for t in tasks if tier_of(t, now) != 9)
        overdue = sum(1 for t in tasks if tier_of(t, now) == 0 and t.get("type") != "event")
        html = f'<span style="color:{tc("text_dim")};">{active} 项进行中</span>'
        if overdue:
            html += f'  ·  <span style="color:#e9594f;">{overdue} 项已过期</span>'
        done_cnt = len(tasks) - active
        if done_cnt:
            html += f'  ·  <span style="color:#3fbe82;">{done_cnt} 项已完成</span>'
        self.summary_lbl.setText(html)

        self.persist_window()

    # ------------------------------------------------ 通知
    def check_notifications(self):
        now = datetime.now()
        changed = False
        for task in self.data["tasks"]:
            # 事件：开始前 30 分钟提醒一次，开始时提醒一次
            if task.get("type") == "event":
                phase, _ = event_state(task, now)
                start = parse_dt(task.get("start"))
                if start is None or phase == "ended":
                    continue
                key = start.isoformat()
                if phase == "upcoming":
                    delta = (start - now).total_seconds()
                    if 0 < delta <= 1800 and task.get("notified_soon") != key:
                        task["notified_soon"] = key
                        mins = max(int(delta // 60), 1)
                        self.tray.showMessage(
                            "事件提醒", f"「{task['title']}」将在 {mins} 分钟后开始",
                            QSystemTrayIcon.Warning, 5000,
                        )
                        changed = True
                elif phase == "ongoing" and task.get("notified_start") != key:
                    task["notified_start"] = key
                    self.tray.showMessage(
                        "事件开始", f"「{task['title']}」现在开始了",
                        QSystemTrayIcon.Information, 5000,
                    )
                    changed = True
                continue
            done, dt = effective_state(task, now)
            # 每日任务日末提醒：当日未完成时，在设定时间点提醒 23:59 前完成
            if task.get("repeat") == "daily" and not done:
                hh, mm = SETTINGS.get("daily_remind_time", "22:00").split(":")
                remind_point = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
                today_str = now.date().isoformat()
                if now >= remind_point and task.get("daily_reminded") != today_str:
                    task["daily_reminded"] = today_str
                    self.tray.showMessage(
                        "每日任务提醒",
                        f"「{task['title']}」今天还未完成，记得在 23:59 前完成",
                        QSystemTrayIcon.Information, 5000,
                    )
                    changed = True
            if done or dt is None:
                continue
            delta = (dt - now).total_seconds()
            key = dt.isoformat()
            if 0 < delta <= 3600 and task.get("notified_soon") != key:
                task["notified_soon"] = key
                mins = max(int(delta // 60), 1)
                self.tray.showMessage(
                    "任务临近", f"「{task['title']}」将在 {mins} 分钟后到期",
                    QSystemTrayIcon.Warning, 5000,
                )
                changed = True
            elif delta <= 0 and task.get("notified_over") != key:
                task["notified_over"] = key
                self.tray.showMessage(
                    "任务已过期", f"「{task['title']}」已超过截止时间",
                    QSystemTrayIcon.Critical, 5000,
                )
                changed = True
        if changed:
            save_data(self.data)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setQuitOnLastWindowClosed(False)  # 关窗不退出，托盘常驻
    panel = FloatingPanel()
    panel.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
