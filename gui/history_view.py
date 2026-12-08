"""历史记录页：作品记录 + 批次记录。

两个表都直接从 SQLite 只读查询，支持搜索、类型/时间筛选、分页加载、
右键菜单（打开文件夹 / 复制链接 / 重新下载 / 删除记录）。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from storage.history_store import (
    clear_aweme,
    clear_batches,
    delete_aweme,
    format_time,
    item_folder,
    query_aweme,
    query_batches,
    resolve_db_path,
)

PAGE_SIZE = 200

TYPE_FILTERS = [("全部类型", ""), ("视频", "video"), ("图文", "note"), ("合集", "mix"), ("音乐", "music")]
TIME_FILTERS = [("全部时间", 0), ("今天", 1), ("最近 7 天", 7), ("最近 30 天", 30)]

AWEME_COLUMNS = ["下载时间", "类型", "作者", "标题", "文件"]
BATCH_COLUMNS = ["时间", "链接", "类型", "作品数", "成功"]


class HistoryView(QWidget):
    redownload = Signal(str)
    notify = Signal(str)

    def __init__(self, config_path: str = "config.yml", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.config_path = config_path
        self.db_path: Path = resolve_db_path(config_path)
        self._aweme_offset = 0
        self._batch_offset = 0
        self._aweme_total = 0
        self._batch_total = 0
        self._aweme_items: List[Dict[str, Any]] = []
        self._batch_items: List[Dict[str, Any]] = []
        self._dirty = True

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 10, 0, 0)
        root.setSpacing(8)

        root.addLayout(self._build_toolbar())
        self.stats_label = QLabel("尚未读取记录")
        self.stats_label.setObjectName("hint")
        root.addWidget(self.stats_label)

        self.inner = QTabWidget()
        self.aweme_table = self._make_table(AWEME_COLUMNS, stretch_col=3, fixed={4: 84})
        self.batch_table = self._make_table(BATCH_COLUMNS, stretch_col=1, fixed={3: 74, 4: 66})
        self.inner.addTab(self._wrap_table(self.aweme_table), "作品记录")
        self.inner.addTab(self._wrap_table(self.batch_table), "批次记录")
        self.inner.currentChanged.connect(lambda _i: self.refresh())
        root.addWidget(self.inner, 1)

        self.aweme_table.doubleClicked.connect(lambda _i: self._open_row_folder())
        self.aweme_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.aweme_table.customContextMenuRequested.connect(self._aweme_menu)
        self.batch_table.doubleClicked.connect(lambda _i: self._copy_batch_url())
        self.batch_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.batch_table.customContextMenuRequested.connect(self._batch_menu)

    # ---------------- 搭建 ----------------

    def _build_toolbar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索标题 / 作者 / 作品 ID")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumHeight(30)
        self.search_edit.returnPressed.connect(self.refresh)
        row.addWidget(self.search_edit, 2)

        self.type_combo = QComboBox()
        for label, value in TYPE_FILTERS:
            self.type_combo.addItem(label, value)
        self.type_combo.setMinimumHeight(30)
        self.type_combo.setMinimumWidth(104)
        self.type_combo.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.type_combo)

        self.time_combo = QComboBox()
        for label, value in TIME_FILTERS:
            self.time_combo.addItem(label, value)
        self.time_combo.setMinimumHeight(30)
        self.time_combo.setMinimumWidth(112)
        self.time_combo.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.time_combo)

        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setMinimumHeight(30)
        self.refresh_btn.clicked.connect(lambda: self.refresh(force=True))
        row.addWidget(self.refresh_btn)

        self.open_dir_btn = QPushButton("打开下载目录")
        self.open_dir_btn.setMinimumHeight(30)
        self.open_dir_btn.clicked.connect(self._open_download_dir)
        row.addWidget(self.open_dir_btn)
        return row

    def _make_table(
        self,
        headers: List[str],
        stretch_col: Optional[int] = None,
        fixed: Optional[Dict[int, int]] = None,
    ) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setTextElideMode(Qt.TextElideMode.ElideRight)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(False)
        for col in range(len(headers)):
            if stretch_col is not None and col == stretch_col:
                header.setSectionResizeMode(col, QHeaderView.Stretch)
            elif fixed and col in fixed:
                header.setSectionResizeMode(col, QHeaderView.Fixed)
                table.setColumnWidth(col, fixed[col])
            else:
                header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        table.verticalHeader().setDefaultSectionSize(30)
        return table

    def _wrap_table(self, table: QTableWidget) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(table, 1)

        bottom = QHBoxLayout()
        self.more_btn = QPushButton("加载更多")
        self.more_btn.setMinimumHeight(28)
        self.more_btn.clicked.connect(self._load_more)
        bottom.addWidget(self.more_btn)
        bottom.addStretch(1)

        clear_btn = QPushButton("清空记录")
        clear_btn.setMinimumHeight(28)
        clear_btn.setToolTip("只删除数据库里的记录，不会删除已下载的文件")
        clear_btn.clicked.connect(self._clear_current)
        bottom.addWidget(clear_btn)
        layout.addLayout(bottom)
        return page

    # ---------------- 数据 ----------------

    def refresh(self, force: bool = False):
        self.db_path = resolve_db_path(self.config_path)
        self._aweme_offset = 0
        self._batch_offset = 0
        self._load_aweme()
        self._load_batch()
        self._dirty = False
        del force

    def mark_dirty(self):
        self._dirty = True

    def _load_aweme(self):
        items, total = query_aweme(
            self.db_path,
            keyword=self.search_edit.text(),
            media_type=str(self.type_combo.currentData() or ""),
            days=int(self.time_combo.currentData() or 0),
            limit=PAGE_SIZE,
            offset=self._aweme_offset,
        )
        self._aweme_items = list(items)
        self._aweme_total = total
        self._fill_aweme(items)
        self._update_stats()

    def _load_batch(self):
        items, total = query_batches(self.db_path, limit=PAGE_SIZE, offset=self._batch_offset)
        self._batch_items = list(items)
        self._batch_total = total
        self._fill_batch(items)
        self._update_stats()

    def _fill_aweme(self, items: List[Dict[str, Any]]):
        table = self.aweme_table
        table.setRowCount(len(items))
        for row, item in enumerate(items):
            base = [self.db_path.parent, Path.cwd()]
            folder = item_folder(item, base)
            values = [
                format_time(item.get("download_time")),
                str(item.get("type_label") or "—"),
                str(item.get("author_name") or "—"),
                str(item.get("title") or "—"),
                "已下载" if folder else "缺失",
            ]
            for col, text in enumerate(values):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text if col != 4 else (str(folder) if folder else "文件已不存在"))
                if col == 4:
                    cell.setForeground(Qt.GlobalColor.darkGreen if folder else Qt.GlobalColor.darkRed)
                table.setItem(row, col, cell)
        table.resizeColumnToContents(0)
        table.setColumnWidth(4, 84)

    def _fill_batch(self, items: List[Dict[str, Any]]):
        table = self.batch_table
        table.setRowCount(len(items))
        for row, item in enumerate(items):
            total = item.get("total_count")
            success = item.get("success_count")
            values = [
                format_time(item.get("download_time")),
                str(item.get("url") or "—"),
                str(item.get("type_label") or "—"),
                "—" if total is None else str(total),
                "—" if success is None else str(success),
            ]
            for col, text in enumerate(values):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                table.setItem(row, col, cell)
        table.resizeColumnToContents(0)

    def _update_stats(self):
        if not self.db_path.exists():
            self.stats_label.setText(f"还没有历史库：{self.db_path.name}（下载成功后会自动生成）")
            self.more_btn.setEnabled(False)
            return
        try:
            conn = sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True, timeout=5)
            try:
                db_total = conn.execute("SELECT COUNT(*) FROM aweme").fetchone()
                db_size = self.db_path.stat().st_size / 1024 / 1024
            except sqlite3.Error:
                db_total = None
                db_size = 0.0
            finally:
                conn.close()
        except sqlite3.Error:
            db_total = None
            db_size = 0.0

        shown = len(self._aweme_items)
        text = f"库文件 {self.db_path.name}"
        if db_total:
            text += f" · 共 {db_total[0]} 条作品记录"
        text += f" · 本次筛选 {self._aweme_total} 条，已显示 {shown} 条"
        text += f" · 批次 {self._batch_total} 条"
        if db_size:
            text += f" · {db_size:.1f} MB"
        if self._aweme_total < shown:
            text = text.replace(f"已显示 {shown} 条", f"已显示 {self._aweme_total} 条")
        self.stats_label.setText(text)
        self.more_btn.setEnabled(shown >= PAGE_SIZE and shown + PAGE_SIZE <= self._aweme_total + PAGE_SIZE)

    def _load_more(self):
        if self.inner.currentIndex() == 0:
            self._aweme_offset += PAGE_SIZE
            items, total = query_aweme(
                self.db_path,
                keyword=self.search_edit.text(),
                media_type=str(self.type_combo.currentData() or ""),
                days=int(self.time_combo.currentData() or 0),
                limit=PAGE_SIZE,
                offset=self._aweme_offset,
            )
            self._aweme_items.extend(items)
            self._aweme_total = total
            self._fill_aweme(self._aweme_items)
        else:
            self._batch_offset += PAGE_SIZE
            items, total = query_batches(self.db_path, limit=PAGE_SIZE, offset=self._batch_offset)
            self._batch_items.extend(items)
            self._batch_total = total
            self._fill_batch(self._batch_items)
        self._update_stats()

    # ---------------- 交互 ----------------

    def _current_aweme(self) -> Optional[Dict[str, Any]]:
        row = self.aweme_table.currentRow()
        if row < 0 or row >= len(self._aweme_items):
            return None
        return self._aweme_items[row]

    def _current_batch(self) -> Optional[Dict[str, Any]]:
        row = self.batch_table.currentRow()
        if row < 0 or row >= len(self._batch_items):
            return None
        return self._batch_items[row]

    def _open_row_folder(self):
        item = self._current_aweme()
        if not item:
            return
        folder = item_folder(item, [self.db_path.parent, Path.cwd()])
        if not folder:
            QMessageBox.information(self, "文件缺失", "这条记录对应的文件已经不在了，可能已被移动或删除。")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _open_download_dir(self):
        try:
            import yaml

            cfg_file = Path(self.config_path)
            target = "./Downloaded/"
            if cfg_file.exists():
                data = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}
                target = data.get("path") or target
            path = Path(str(target)).expanduser()
            if not path.is_absolute():
                path = (cfg_file.parent / path)
            path.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "打开目录失败", str(exc))

    def _aweme_menu(self, pos):
        item = self._current_aweme()
        if not item:
            return
        menu = QMenu(self)
        act_open = QAction("打开所在文件夹", self)
        act_open.triggered.connect(self._open_row_folder)
        menu.addAction(act_open)

        act_copy_id = QAction("复制作品 ID", self)
        act_copy_id.triggered.connect(lambda: self._copy_text(str(item.get("aweme_id") or "")))
        menu.addAction(act_copy_id)

        act_copy_title = QAction("复制标题", self)
        act_copy_title.triggered.connect(lambda: self._copy_text(str(item.get("title") or "")))
        menu.addAction(act_copy_title)

        act_redl = QAction("重新下载这条", self)
        act_redl.triggered.connect(
            lambda: self.redownload.emit(f"https://www.douyin.com/video/{item.get('aweme_id')}")
        )
        menu.addAction(act_redl)

        menu.addSeparator()
        act_del = QAction("删除这条记录", self)
        act_del.triggered.connect(lambda: self._delete_one(item))
        menu.addAction(act_del)
        menu.exec(self.aweme_table.viewport().mapToGlobal(pos))

    def _batch_menu(self, pos):
        item = self._current_batch()
        if not item:
            return
        menu = QMenu(self)
        act_copy = QAction("复制链接", self)
        act_copy.triggered.connect(self._copy_batch_url)
        menu.addAction(act_copy)

        act_redl = QAction("重新下载这个链接", self)
        act_redl.triggered.connect(lambda: self.redownload.emit(str(item.get("url") or "")))
        menu.addAction(act_redl)
        menu.exec(self.batch_table.viewport().mapToGlobal(pos))

    def _copy_batch_url(self):
        item = self._current_batch()
        if item:
            self._copy_text(str(item.get("url") or ""))

    def _copy_text(self, text: str):
        if not text:
            return
        from PySide6.QtGui import QGuiApplication

        QGuiApplication.clipboard().setText(text)
        self.notify.emit(f"已复制：{text[:60]}")

    def _delete_one(self, item: Dict[str, Any]):
        title = str(item.get("title") or item.get("aweme_id") or "")
        answer = QMessageBox.question(
            self,
            "删除记录",
            f"只删除数据库里的这条记录，已下载的文件不受影响。\n\n{title[:80]}\n\n继续吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        count = delete_aweme(self.db_path, str(item.get("aweme_id")))
        self.notify.emit("已删除 1 条记录" if count else "删除失败（库被占用或记录不存在）")
        self.refresh(force=True)

    def _clear_current(self):
        if self.inner.currentIndex() == 0:
            what, action = "作品记录", clear_aweme
        else:
            what, action = "批次记录", clear_batches
        answer = QMessageBox.question(
            self,
            "清空记录",
            f"将清空全部{what}（仅数据库，下载的文件不会删除），删除后无法恢复。\n\n继续吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        count = action(self.db_path)
        self.notify.emit(f"已清空{what}（{count} 条）" if count else "没有可清空的记录")
        self.refresh(force=True)