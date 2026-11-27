import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QTextEdit, QComboBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QMessageBox,
    QScrollArea, QGridLayout, QCheckBox, QFrame)
from store import Store, normalize_path

ROOT = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent.parent
VERSION = '1.0.0'
STYLE = '''
QWidget { font-family: "Microsoft YaHei UI"; font-size: 14px; color: #243448; }
QMainWindow, QDialog { background: #f3f6fa; }
QWidget#sidebar { background: #152c40; }
QLabel#brand { color: #f8fcff; font-size: 27px; font-weight: 700; }
QLabel#sidecaption { color: #94b3c6; font-size: 12px; }
QPushButton { background: white; border: 1px solid #d9e2eb; border-radius: 8px; padding: 10px 18px; }
QPushButton:hover { background: #eaf4f3; border-color: #7eb5b0; }
QPushButton:pressed { background: #d6eae6; }
QPushButton#primary { background: #147d73; color: white; border-color: #147d73; font-weight: 600; }
QPushButton#primary:hover { background: #10695f; }
QPushButton#danger { color: #b24a4a; }
QPushButton#nav { text-align: left; background: transparent; border: none; color: #b7cbd9; padding: 15px 20px; font-size: 16px; }
QPushButton#nav:checked { background: #274b5d; color: #ffffff; font-weight: 600; }
QPushButton#nav:hover { background: #203e51; }
QLabel#title { font-size: 30px; font-weight: 700; color: #182f43; }
QLabel#muted { color: #748496; }
QLabel#eyebrow { color: #147d73; font-size: 12px; font-weight: 700; }
QLabel#section { font-size: 18px; font-weight: 600; }
QLineEdit, QTextEdit, QComboBox { background: white; border: 1px solid #d9e2eb; border-radius: 7px; padding: 10px; selection-background-color: #147d73; }
QLineEdit:focus, QTextEdit:focus { border-color: #147d73; }
QComboBox { min-width: 130px; }
QTableWidget { background: white; border: 1px solid #e0e7ef; border-radius: 10px; gridline-color: #edf1f5; selection-background-color: #e4f2ef; selection-color: #184c47; }
QTableWidget::item { padding: 12px; border-bottom: 1px solid #edf1f5; }
QHeaderView::section { background: #edf2f7; color: #66798b; padding: 13px; border: none; font-weight: 500; }
QScrollArea { border: none; background: transparent; }
QWidget#scrollbody { background: transparent; }
QFrame#panel { background: white; border: 1px solid #e0e7ef; border-radius: 12px; }
QPushButton#card { text-align: left; padding: 25px; border-radius: 14px; font-size: 17px; }
QCheckBox { spacing: 9px; padding: 5px; }
QCheckBox::indicator { width: 18px; height: 18px; }
QToolTip { background: #152c40; color: white; padding: 6px; border: none; }
'''


def label(text, style=None):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if style:
        w.setObjectName(style)
    return w


def button(text, action, primary=False):
    w = QPushButton(text)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if primary:
        w.setObjectName('primary')
    w.clicked.connect(action)
    return w


def row(*widgets):
    layout = QHBoxLayout()
    layout.setSpacing(12)
    for w in widgets:
        if w is None:
            layout.addStretch()
        else:
            layout.addWidget(w)
    return layout


def table(headers):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.verticalHeader().hide()
    w.verticalHeader().setDefaultSectionSize(64)
    w.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    w.setShowGrid(False)
    w.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return w


class Editor(QDialog):
    def __init__(self, parent, title, data=None, path=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(780, 620)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(28, 24, 28, 24)
        self.layout.setSpacing(12)
        self.layout.addWidget(label(title, 'section'))
        data = data or {}
        self.layout.addWidget(label('名称'))
        self.name = QLineEdit(data.get('name', ''))
        self.name.setPlaceholderText('输入便于查找的名称')
        self.name.setMaxLength(200)
        self.layout.addWidget(self.name)
        self.path = None
        if path:
            self.layout.addWidget(label('本地文件路径'))
            self.path = QLineEdit(data.get('path', ''))
            self.path.setPlaceholderText('粘贴路径，或点击浏览选择原文件')
            self.layout.addLayout(row(self.path, button('浏览…', self.browse)))
        self.layout.addWidget(label('简介 / 概述'))
        self.summary = QTextEdit()
        self.summary.setPlainText(data.get('summary', ''))
        self.summary.setMaximumHeight(115)
        self.summary.setPlaceholderText('记录研究主题、主要内容或用途…')
        self.layout.addWidget(self.summary)
        self.footer = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.footer.button(QDialogButtonBox.StandardButton.Ok).setText('确认保存')
        self.footer.button(QDialogButtonBox.StandardButton.Ok).setObjectName('primary')
        self.footer.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        self.footer.accepted.connect(self.validate)
        self.footer.rejected.connect(self.reject)

    def finish(self):
        self.layout.addWidget(self.footer)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, '选择本地文件', '', '所有文件 (*);;PDF 文件 (*.pdf)')
        if path:
            self.path.setText(path)
            if not self.name.text().strip():
                self.name.setText(Path(path).stem)

    def validate(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, '请填写名称', '名称不能为空。')
            return
        if self.path is not None:
            if not self.path.text().strip():
                QMessageBox.warning(self, '请填写路径', '请粘贴或选择本地文件路径。')
                return
            if not os.path.isfile(normalize_path(self.path.text())):
                if QMessageBox.question(self, '暂时找不到文件', '该路径目前无法访问。仍然保存此路径吗？') != QMessageBox.StandardButton.Yes:
                    return
        self.accept()


class Picker(QWidget):
    def __init__(self, rows, selected=(), files=False):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索文件名称或路径…' if files else '搜索项目…')
        layout.addWidget(self.search)
        self.table = table(['选择', '文件名' if files else '项目名称', '状态', '本地修改时间'] if files else ['选择', '项目名称', '论文数'])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 60)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        if files:
            self.table.setColumnWidth(2, 75)
            self.table.setColumnWidth(3, 155)
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.setMinimumHeight(150)
        self.rows = rows
        self.checks = []
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            ck = QTableWidgetItem()
            ck.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            ck.setCheckState(Qt.CheckState.Checked if r['id'] in selected else Qt.CheckState.Unchecked)
            self.table.setItem(i, 0, ck)
            self.checks.append((r['id'], ck))
            item = QTableWidgetItem(r['name'])
            item.setToolTip(r.get('path', r.get('summary', '')))
            self.table.setItem(i, 1, item)
            self.table.setItem(i, 2, QTableWidgetItem(('已读' if r['is_read'] else '未读') if files else str(r['count'])))
            if files:
                self.table.setItem(i, 3, QTableWidgetItem(format_time(r['mtime'])))
        layout.addWidget(self.table)
        if not rows:
            layout.addWidget(label('暂无可选文件，请先添加文件。' if files else '暂无项目，可稍后在项目中心新建。', 'muted'))
        self.search.textChanged.connect(self.filter)

    def filter(self, text):
        for i, r in enumerate(self.rows):
            self.table.setRowHidden(i, text.casefold() not in (r['name'] + ' ' + r.get('path', '')).casefold())

    def selected(self):
        return [rid for rid, ck in self.checks if ck.checkState() == Qt.CheckState.Checked]


def format_time(value):
    return datetime.fromtimestamp(value).strftime('%Y-%m-%d %H:%M') if value is not None else '文件不可访问'


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.route = ('home', None)
        self.back_route = ('files', None)
        self.setWindowTitle('PaperReader · 离线论文整理')
        self.resize(1440, 900)
        self.setMinimumSize(1000, 600)
        QShortcut(QKeySequence('F11'), self, activated=lambda: self.showMaximized() if self.isFullScreen() else self.showFullScreen())
        QShortcut(QKeySequence('Escape'), self, activated=lambda: self.showMaximized() if self.isFullScreen() else None)
        host = QWidget()
        self.setCentralWidget(host)
        outer = QHBoxLayout(host)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(245)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(22, 38, 22, 24)
        side.addWidget(label('PaperReader', 'brand'))
        side.addWidget(label('让阅读有迹可循', 'sidecaption'))
        side.addSpacing(45)
        self.nav = {}
        for key, title in [('home', '▦   项目中心'), ('files', '≡   全部文件'), ('unfiled', '◇   未归档文件')]:
            b = button(title, lambda checked=False, k=key: self.navigate(k))
            b.setObjectName('nav')
            b.setCheckable(True)
            self.nav[key] = b
            side.addWidget(b)
        side.addStretch()
        b = button('⚙   设置', lambda: self.navigate('settings'))
        b.setObjectName('nav')
        b.setCheckable(True)
        self.nav['settings'] = b
        side.addWidget(b)
        side.addSpacing(24)
        side.addWidget(label('OFFLINE LIBRARY', 'sidecaption'))
        side.addWidget(label('仅记录路径 · 原文件留在原处', 'sidecaption'))
        outer.addWidget(sidebar)
        self.content = QVBoxLayout()
        self.content.setContentsMargins(42, 32, 42, 24)
        self.content.setSpacing(20)
        outer.addLayout(self.content, 1)
        self.statusBar().showMessage('就绪  ·  所有整理记录自动保存在本文件夹')
        self.navigate('home')

    def navigate(self, kind, rid=None):
        self.route = (kind, rid)
        while self.content.count():
            item = self.content.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        for key, b in self.nav.items():
            b.setChecked(key == kind or (kind == 'project' and key == 'home'))
        page = QWidget()
        self.content.addWidget(page)
        self.page = QVBoxLayout(page)
        self.page.setContentsMargins(0, 0, 0, 0)
        self.page.setSpacing(20)
        if kind == 'home':
            self.home()
        elif kind in ('files', 'unfiled', 'project'):
            self.files(kind, rid)
        elif kind == 'detail':
            self.detail(rid)
        else:
            self.heading('设置', '')
            self.page.addWidget(label('PaperReader 版本 ' + VERSION, 'section'))
            self.page.addStretch()

    def refresh(self):
        self.navigate(*self.route)

    def heading(self, title, subtitle):
        self.page.addWidget(label('PAPERREADER  /  YOUR RESEARCH LIBRARY', 'eyebrow'))
        title_label = label(title, 'title')
        title_label.setWordWrap(True)
        self.page.addWidget(title_label)
        if subtitle:
            sub = label(subtitle, 'muted')
            sub.setWordWrap(True)
            self.page.addWidget(sub)

    def home(self):
        count = len(self.store.papers())
        self.heading('项目中心', f'将想法连成脉络，让每一篇论文各得其所。    共 {len(self.store.projects())} 个项目 · {count} 篇论文')
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索项目名称、概述…')
        self.page.addLayout(row(self.search, button('未归档文件  →', lambda: self.navigate('unfiled')), button('＋ 新建项目', self.edit_project, True)))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName('scrollbody')
        self.cards = QGridLayout(body)
        self.cards.setSpacing(20)
        self.cards.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(body)
        self.page.addWidget(scroll, 1)
        self.search.textChanged.connect(self.render_cards)
        self.render_cards()

    def render_cards(self):
        while self.cards.count():
            item = self.cards.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        query = self.search.text().casefold()
        projects = [p for p in self.store.projects() if query in (p['name'] + p['summary']).casefold()]
        for i, p in enumerate(projects):
            name = p['name'][:24] + ('…' if len(p['name']) > 24 else '')
            summary = p['summary'].replace('\n', ' ')[:26] or '为这个项目收集论文，记录研究方向。'
            b = button(f"▦   {name}\n\n{p['count']} 篇论文\n\n{summary}", lambda checked=False, pid=p['id']: self.navigate('project', pid))
            b.setObjectName('card')
            b.setMinimumHeight(205)
            b.setToolTip(p['name'] + '\n' + p['summary'])
            self.cards.addWidget(b, i // 2, i % 2)
        i = len(projects)
        b = button('＋  新建项目\n\n为下一个研究主题建立空间', self.edit_project)
        b.setObjectName('card')
        b.setMinimumHeight(205)
        self.cards.addWidget(b, i // 2, i % 2)
        self.cards.setColumnStretch(0, 1)
        self.cards.setColumnStretch(1, 1)

    def files(self, kind, pid):
        if kind == 'project':
            project = next(p for p in self.store.projects() if p['id'] == pid)
            self.heading(project['name'], f"{project['count']} 篇论文  ·  " + (project['summary'] or '暂无项目概述'))
            self.page.addLayout(row(button('← 项目中心', lambda: self.navigate('home')), None,
                button('编辑项目 / 选择文件', lambda: self.edit_project(pid)), button('删除项目', lambda: self.remove('projects', pid))))
        else:
            self.heading('未归档文件' if kind == 'unfiled' else '全部文件', '点击文件行查看详情。修改时间取自本地原文件，无法访问的文件排在最后。')
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索文件名、简介或本地路径…')
        self.status_filter = QComboBox()
        self.status_filter.addItems(['全部阅读状态', '仅看未读', '仅看已读'])
        self.sort_filter = QComboBox()
        self.sort_filter.addItems(['修改时间 · 近 → 远', '修改时间 · 远 → 近'])
        self.page.addLayout(row(self.search, self.status_filter, self.sort_filter, button('刷新', self.fill_files), button('＋ 添加文件', self.edit_paper, True)))
        self.file_table = table(['文件名称', '阅读状态', '本地修改时间', '操作'])
        self.file_table.setColumnWidth(1, 120)
        self.file_table.setColumnWidth(2, 180)
        self.file_table.setColumnWidth(3, 100)
        self.file_table.cellClicked.connect(self.file_clicked)
        self.page.addWidget(self.file_table, 1)
        self.empty = label('', 'muted')
        self.page.addWidget(self.empty)
        self.search.textChanged.connect(self.fill_files)
        self.status_filter.currentIndexChanged.connect(self.fill_files)
        self.sort_filter.currentIndexChanged.connect(self.fill_files)
        self.fill_files()

    def fill_files(self, *_):
        kind, pid = self.route
        self.visible_papers = self.store.papers(project_id=pid if kind == 'project' else None, unfiled=kind == 'unfiled',
            query=self.search.text(), status=self.status_filter.currentIndex(), oldest=bool(self.sort_filter.currentIndex()))
        self.file_table.setRowCount(len(self.visible_papers))
        for i, p in enumerate(self.visible_papers):
            name = QTableWidgetItem(p['name'])
            name.setToolTip(p['path'] + '\n' + p['summary'])
            self.file_table.setItem(i, 0, name)
            state = QTableWidgetItem('●  已读' if p['is_read'] else '○  未读')
            state.setForeground(QColor('#147d73' if p['is_read'] else '#b17b2b'))
            self.file_table.setItem(i, 1, state)
            self.file_table.setItem(i, 2, QTableWidgetItem(format_time(p['mtime'])))
            self.file_table.setCellWidget(i, 3, button('打开 ↗', lambda checked=False, path=p['path']: self.open_file(path)))
        self.empty.setText(f'共 {len(self.visible_papers)} 篇论文' if self.visible_papers else '这里还没有文件。点击「添加文件」记录论文路径，或调整搜索与筛选条件。')

    def file_clicked(self, r, c):
        if c != 3:
            self.back_route = self.route
            self.navigate('detail', self.visible_papers[r]['id'])

    def detail(self, pid):
        p = self.store.paper(pid)
        self.page.addLayout(row(button('← 返回列表', lambda: self.navigate(*self.back_route)), None,
            button('编辑文件', lambda: self.edit_paper(pid)), button('删除记录', lambda: self.remove('papers', pid))))
        self.heading(p['name'], '')
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName('scrollbody')
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(18)
        scroll.setWidget(body)
        self.page.addWidget(scroll, 1)
        state = QCheckBox('已读（点击切换阅读状态）')
        state.setChecked(bool(p['is_read']))
        state.toggled.connect(lambda checked: self.store.update_read(pid, checked))
        layout.addLayout(row(state, None, button('打开原文件 ↗', lambda: self.open_file(p['path']), True)))
        layout.addWidget(label('本地路径', 'section'))
        path = QLineEdit(p['path'])
        path.setReadOnly(True)
        layout.addWidget(path)
        if not os.path.isfile(p['path']):
            layout.addWidget(label('文件暂不可访问，请连接对应磁盘或通过「编辑文件」更新路径。', 'muted'))
        layout.addWidget(label('文件简介', 'section'))
        summary = label(p['summary'] or '暂无简介')
        summary.setWordWrap(True)
        summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(summary)
        layout.addLayout(row(label('所属项目', 'section'), None, button('归档 / 调整项目', lambda: self.archive(pid))))
        projects = [x for x in self.store.projects() if x['id'] in self.store.project_ids(pid)]
        if not projects:
            layout.addWidget(label('尚未归档', 'muted'))
        for project in projects:
            layout.addWidget(button('▦  ' + project['name'], lambda checked=False, x=project['id']: self.navigate('project', x)))
        layout.addLayout(row(label('关联版本', 'section'), None, button('＋ 添加版本', lambda: self.edit_version(pid))))
        layout.addWidget(label('可关联中文版、补充材料等；这些版本不会出现在全部文件中。', 'muted'))
        for v in self.store.versions(pid):
            panel = QFrame()
            panel.setObjectName('panel')
            box = QVBoxLayout(panel)
            box.setContentsMargins(18, 16, 18, 16)
            box.addLayout(row(label(v['name'], 'section'), None, button('编辑', lambda checked=False, x=v: self.edit_version(pid, x)),
                button('移除', lambda checked=False, x=v: self.remove('versions', x['id'])), button('打开 ↗', lambda checked=False, path=v['path']: self.open_file(path))))
            for text in [v['path'], v['summary']]:
                if text:
                    l = label(text, 'muted')
                    l.setWordWrap(True)
                    box.addWidget(l)
            layout.addWidget(panel)
        layout.addWidget(label('阅读笔记', 'section'))
        notes = QTextEdit()
        notes.setPlaceholderText('记录重点、疑问和阅读结论…（自动保存）')
        notes.setPlainText(p['notes'])
        notes.setMinimumHeight(150)
        notes.textChanged.connect(lambda: self.store.save_notes(pid, notes.toPlainText()))
        layout.addWidget(notes)
        layout.addStretch()

    def edit_paper(self, pid=None):
        if isinstance(pid, bool):
            pid = None
        data = self.store.paper(pid) if pid else None
        dialog = Editor(self, '编辑文件' if pid else '添加文件', data, path=True)
        initial = self.store.project_ids(pid) if pid else ([self.route[1]] if self.route[0] == 'project' else [])
        picker = Picker(self.store.projects(), initial)
        toggle = button('归档到项目  ▾', lambda: picker.setVisible(not picker.isVisible()))
        dialog.layout.addWidget(toggle)
        dialog.layout.addWidget(picker)
        dialog.finish()
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.store.save_paper(dialog.name.text(), dialog.path.text(), dialog.summary.toPlainText(), picker.selected(), pid)
                self.refresh()
                return
            except sqlite3.IntegrityError:
                QMessageBox.warning(self, '文件已存在', '这个路径已经添加过，请在全部文件中搜索并编辑现有记录。')

    def edit_project(self, pid=None):
        if isinstance(pid, bool):
            pid = None
        data = next((p for p in self.store.projects() if p['id'] == pid), None)
        dialog = Editor(self, '编辑项目' if pid else '新建项目', data)
        dialog.layout.addWidget(label('勾选纳入项目的论文（可同时属于多个项目）'))
        picker = Picker(self.store.papers(), self.store.project_papers(pid) if pid else [], files=True)
        dialog.layout.addWidget(picker)
        dialog.finish()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.save_project(dialog.name.text(), dialog.summary.toPlainText(), picker.selected(), pid)
            self.refresh()

    def archive(self, pid):
        dialog = QDialog(self)
        dialog.setWindowTitle('归档到项目')
        dialog.resize(650, 470)
        box = QVBoxLayout(dialog)
        box.addWidget(label('选择所属项目，可同时勾选多个。', 'section'))
        picker = Picker(self.store.projects(), self.store.project_ids(pid))
        box.addWidget(picker)
        box.addLayout(row(None, button('取消', dialog.reject), button('保存归档', dialog.accept, True)))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.archive(pid, picker.selected())
            self.refresh()

    def edit_version(self, pid, version=None):
        dialog = Editor(self, '编辑关联版本' if version else '添加关联版本', version, path=True)
        dialog.finish()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.save_version(pid, dialog.name.text(), dialog.path.text(), dialog.summary.toPlainText(), version['id'] if version else None)
            self.refresh()

    def remove(self, table_name, rid):
        text = {'papers': '删除这条论文记录及其关联版本和笔记？', 'projects': '删除这个项目？其中的论文仍保留在全部文件中。', 'versions': '移除这个关联版本？'}[table_name]
        if QMessageBox.question(self, '确认删除', text + '\n本地原文件不会被删除。', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.store.delete(table_name, rid)
        if table_name == 'projects':
            self.navigate('home')
        elif table_name == 'papers':
            self.navigate(*self.back_route)
        else:
            self.refresh()

    def open_file(self, path):
        if not os.path.isfile(path):
            QMessageBox.warning(self, '无法打开文件', '文件不存在或所在磁盘不可访问。\n请在文件详情中编辑本地路径。\n\n' + path)
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(self, '无法打开文件', '请检查 Windows 中是否已安装可打开此类文件的程序。')


def icon():
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor('#147d73'))
    painter.drawRoundedRect(0, 0, 64, 64, 14, 14)
    painter.setPen(QColor('white'))
    painter.setFont(QFont('Segoe UI', 30, QFont.Weight.Bold))
    painter.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, 'P')
    painter.end()
    return QIcon(pix)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('PaperReader')
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon())
    def report_error(typ, value, tb):
        import traceback
        log = ROOT / 'data' / 'error.log'
        log.parent.mkdir(exist_ok=True)
        with log.open('a', encoding='utf-8') as f:
            traceback.print_exception(typ, value, tb, file=f)
        QMessageBox.critical(None, '操作未完成', '操作发生错误，详细信息已写入 data/error.log。\n' + str(value))
    sys.excepthook = report_error
    store = Store(ROOT / 'data' / 'paperreader.db')
    window = Window(store)
    window.showMaximized()
    if '--smoke-test' in sys.argv:
        QTimer.singleShot(1500, lambda: (window.grab().save(str(ROOT / 'build' / 'exe-preview.png')), app.quit()))
    result = app.exec()
    store.db.close()
    return result


if __name__ == '__main__':
    sys.exit(main())
