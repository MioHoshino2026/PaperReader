import os
import tempfile
import unittest
import threading
import time
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog, QTextEdit
from PySide6.QtCore import Qt, QCoreApplication, QEvent
from PySide6.QtTest import QTest
from main import Window, Store, STYLE, Editor, Picker, ROOT, icon
from exporter import ExportWorker, safe_name, copy_unique

app = QApplication.instance() or QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(STYLE)


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'build')
        self.root = Path(self.temp.name)
        self.store = Store(self.root / 'test.db')
        self.a = self.root / '论文一.pdf'
        self.a.write_bytes(b'original one')
        self.b = self.root / '论文二.pdf'
        self.b.write_bytes(b'original two')
        os.utime(self.a, (100000, 100000))
        os.utime(self.b, (200000, 200000))
        self.p1 = self.store.save_paper('Transformer 注意力机制', str(self.a), '自注意力与序列建模', [])
        self.p2 = self.store.save_paper('深度残差网络', str(self.b), '视觉识别与网络结构', [])

    def tearDown(self):
        self.store.db.close()
        self.temp.cleanup()

    def test_sort_filter_missing_and_no_copy(self):
        self.assertEqual([p['id'] for p in self.store.papers()], [self.p2, self.p1])
        self.assertEqual([p['id'] for p in self.store.papers(oldest=True)], [self.p1, self.p2])
        self.store.update_read(self.p1, True)
        self.assertEqual(len(self.store.papers(status=2)), 1)
        self.assertEqual(self.store.papers(status=1)[0]['id'], self.p2)
        self.assertEqual(self.store.papers(query='transformer')[0]['id'], self.p1)
        self.b.unlink()
        self.assertIsNone(self.store.papers()[-1]['mtime'])
        self.assertEqual(self.a.read_bytes(), b'original one')

    def test_membership_versions_persistence(self):
        x = self.store.save_project('自然语言处理', '研究语言模型', [self.p1])
        y = self.store.save_project('深度学习', '基础方法', [self.p1, self.p2])
        self.assertEqual(set(self.store.project_ids(self.p1)), {x, y})
        self.assertEqual(self.store.papers(unfiled=True), [])
        self.store.save_version(self.p1, '中文版', str(self.b), '关联翻译')
        self.store.save_notes(self.p1, '重点：多头注意力')
        other = Store(self.root / 'test.db')
        self.assertEqual(other.paper(self.p1)['notes'], '重点：多头注意力')
        self.assertEqual(len(other.papers()), 2)
        self.assertEqual(len(other.versions(self.p1)), 1)
        other.db.close()
        self.store.delete('projects', x)
        self.assertEqual(self.store.project_ids(self.p1), [y])
        self.store.delete('papers', self.p1)
        self.assertEqual(self.store.versions(self.p1), [])
        self.assertTrue(self.a.exists())
        self.assertTrue(self.b.exists())

    def test_duplicate_and_rollback(self):
        with self.assertRaises(Exception):
            self.store.save_paper('重复', str(self.a), '', [])
        self.assertEqual(len(self.store.papers()), 2)

    def test_window_caption_controls(self):
        win = Window(self.store)
        win.showMaximized()
        app.processEvents()
        self.assertEqual(win.title_bar.height(), 40)
        self.assertEqual(win.title_bar.close_button.width(), 46)
        self.assertTrue(win.isMaximized())
        self.assertEqual(win.title_bar.maximize.toolTip(), '还原')
        self.assertTrue(win.screen().availableGeometry().contains(win.geometry()))
        win.grab().save(str(ROOT / 'build' / 'preview-titlebar.png'))
        win.title_bar.maximize.click()
        app.processEvents()
        self.assertFalse(win.isMaximized())
        win.title_bar.maximize.click()
        app.processEvents()
        self.assertTrue(win.isMaximized())
        win.showFullScreen()
        app.processEvents()
        self.assertTrue(win.title_bar.isVisible())
        QTest.keyClick(win, Qt.Key.Key_Escape)
        app.processEvents()
        self.assertFalse(win.isFullScreen())
        self.assertTrue(win.isMaximized())
        win.title_bar.minimize.click()
        app.processEvents()
        self.assertTrue(win.isMinimized())
        win.showMaximized()
        app.processEvents()
        win.title_bar.close_button.click()
        self.assertFalse(win.isVisible())

    def test_export_names_collisions_and_failures(self):
        self.assertEqual(safe_name('研究 A:/\\*?"<>|'), '研究_A_________')
        self.assertEqual(safe_name('CON.txt'), '_CON.txt')
        self.assertEqual(safe_name('...'), '项目')
        other = self.root / 'other'
        other.mkdir()
        same_name = other / self.a.name
        same_name.write_bytes(b'another paper')
        first = ExportWorker(self.root, '项目 A', [str(self.a), str(same_name)])
        first.run()
        self.assertEqual(first.errors, [])
        self.assertEqual({p.read_bytes() for p in first.folder.iterdir()}, {b'original one', b'another paper'})
        second = ExportWorker(self.root, '项目 A', [str(self.a), str(self.root / 'missing.pdf')])
        second.run()
        self.assertEqual(second.folder.name, '项目_A_1')
        self.assertEqual(second.copied, 1)
        self.assertEqual(len(second.errors), 1)
        self.assertEqual(len(list(second.folder.iterdir())), 1)
        self.assertEqual(self.a.read_bytes(), b'original one')
        broken = ExportWorker(self.root / 'missing-directory', '项目', [str(self.a)])
        broken.run()
        self.assertTrue(broken.errors)

    def test_export_settings_and_background_dialog(self):
        project = self.store.save_project('导出 项目', '', [self.p1])
        self.store.save_version(self.p1, '补充版本', str(self.b), '')
        before = (self.root / 'test.db').read_bytes()
        win = Window(self.store)
        win.show()
        with patch('main.QMessageBox.warning') as warning:
            win.export_project(project)
            self.assertEqual(warning.call_args.args[2], '请先选择导出路径')
        win.navigate('settings')
        with patch('main.QFileDialog.getExistingDirectory', return_value=str(self.root)):
            win.choose_export_directory()
        self.assertEqual(win.settings.value('export_directory'), str(self.root))
        started, release = threading.Event(), threading.Event()
        def slow_copy(source, folder):
            started.set()
            if not release.wait(5):
                raise TimeoutError('Test release timed out')
            copy_unique(source, folder)
        with patch('exporter.copy_unique', slow_copy):
            win.export_project(project)
            worker = next(iter(win.export_jobs))
            dialog, badge, heading, info, progress = win.export_jobs[worker]
            try:
                self.assertTrue(started.wait(2))
                dialog.close()
                app.processEvents()
                self.assertTrue(badge.isVisible())
                win.navigate('files')
                self.assertTrue(worker.isRunning())
                win.close()
                self.assertTrue(win.isVisible())
            finally:
                release.set()
                self.assertTrue(worker.wait(5000))
            deadline = time.monotonic() + 3
            while win.export_jobs and time.monotonic() < deadline:
                app.processEvents()
            self.assertFalse(win.export_jobs)
            self.assertEqual(dialog.windowTitle(), '导出完成')
            self.assertTrue(dialog.isVisible())
            self.assertFalse(badge.isVisible())
            self.assertEqual({p.read_bytes() for p in (self.root / '导出_项目').iterdir()}, {b'original one', b'original two'})
            self.assertEqual((self.root / 'test.db').read_bytes(), before)
            dialog.close()
        win.close()

    def test_ui_navigation_and_edit_flows(self):
        win = Window(self.store)
        win.resize(1600, 950)
        win.show()
        app.processEvents()
        x = self.store.save_project('自然语言处理', '收集语言模型与注意力机制研究', [self.p1])
        self.store.save_project('计算机视觉', '从图像表征到视觉理解', [self.p2])
        win.refresh()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        win.grab().save(str(ROOT / 'build' / 'preview-projects.png'))
        win.navigate('files')
        self.assertEqual(win.file_table.rowCount(), 2)
        win.search.setText('Transformer')
        self.assertEqual(win.file_table.rowCount(), 1)
        win.search.clear()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        win.grab().save(str(ROOT / 'build' / 'preview-files.png'))
        win.navigate('project', x)
        self.assertEqual(win.file_table.rowCount(), 1)
        win.file_clicked(0, 0)
        self.assertEqual(win.route, ('detail', self.p1))
        notes = win.centralWidget().findChildren(QTextEdit)[-1]
        notes.setPlainText('自动保存验证')
        self.assertEqual(self.store.paper(self.p1)['notes'], '自动保存验证')
        app.processEvents()
        win.grab().save(str(ROOT / 'build' / 'preview-detail.png'))
        def fake_exec(dialog):
            dialog.name.setText('新增论文')
            dialog.path.setText(str(self.root / 'external.pdf'))
            dialog.summary.setPlainText('测试简介')
            picker = dialog.findChild(Picker)
            if picker:
                picker.checks[0][1].setCheckState(Qt.CheckState.Checked)
            return QDialog.DialogCode.Accepted
        with patch.object(Editor, 'exec', fake_exec):
            win.edit_paper()
        self.assertEqual(len(self.store.papers()), 3)
        self.assertTrue(self.store.project_ids(self.store.papers(query='新增')[0]['id']))
        with patch.object(Editor, 'exec', fake_exec):
            win.edit_version(self.p1)
        self.assertEqual(len(self.store.versions(self.p1)), 1)
        self.assertEqual(len(self.store.papers()), 3)
        win.navigate('files')
        win.archive_filter.setCurrentIndex(1)
        self.assertEqual(win.file_table.rowCount(), 0)
        win.navigate('settings')
        win.close()
        win.deleteLater()
        app.processEvents()

    def test_filter_rename_and_preserve_data(self):
        project = self.store.save_project('项目', '不应显示的简介', [self.p1])
        self.store.save_notes(self.p1, '保留笔记')
        self.store.save_version(self.p1, '版本', str(self.b), '保留版本')
        before = self.store.paper(self.p1)
        win = Window(self.store)
        self.assertNotIn('unfiled', win.nav)
        card = win.cards.itemAt(0).widget()
        self.assertNotIn('不应显示的简介', card.text() + card.toolTip())
        win.navigate('files')
        win.archive_filter.setCurrentIndex(1)
        self.assertEqual([p['id'] for p in win.visible_papers], [self.p2])
        win.search.setText('不存在')
        self.assertEqual(win.file_table.rowCount(), 0)
        win.navigate('project', project)
        self.assertEqual([p['id'] for p in win.visible_papers], [self.p1])
        win.file_clicked(0, 0)
        with patch('main.QInputDialog.getText', return_value=('新文件名', True)):
            win.rename_paper(self.p1)
        after = self.store.paper(self.p1)
        self.assertEqual(after.pop('name'), '新文件名')
        before.pop('name')
        self.assertEqual(before, after)
        self.assertEqual(self.store.project_ids(self.p1), [project])
        self.assertEqual(len(self.store.versions(self.p1)), 1)
        self.assertEqual(self.a.read_bytes(), b'original one')
        win.close()

    def test_open_file_and_pdf_settings(self):
        win = Window(self.store)
        editor = Editor(win, '添加文件', path=True)
        self.assertFalse(editor.open_button.isEnabled())
        editor.path.setText('"' + str(self.a) + '"')
        with patch('main.QDesktopServices.openUrl', return_value=True) as opened:
            editor.open_button.click()
            self.assertEqual(opened.call_args.args[0].toLocalFile(), str(self.a).replace('\\', '/'))
        self.assertEqual(len(self.store.papers()), 2)
        win.navigate('settings')
        reader = self.root / 'PDF Reader.exe'
        reader.write_bytes(b'test')
        win.set_pdf_application(str(reader))
        with patch('main.QProcess.startDetached', return_value=(True, 123)) as launched:
            win.open_file(str(self.a))
            launched.assert_called_once_with(str(reader), [str(self.a)])
        second = Window(self.store)
        self.assertEqual(second.settings.value('pdf_application'), str(reader))
        with patch('main.QMessageBox.warning') as warning:
            reader.unlink()
            win.open_file(str(self.a))
            warning.assert_called_once()
        win.set_pdf_application('')
        with patch('main.QDesktopServices.openUrl', return_value=True) as opened:
            win.open_file(str(self.a))
            opened.assert_called_once()
        editor.close()
        second.close()
        win.close()


if __name__ == '__main__':
    icon().pixmap(256, 256).save(str(ROOT / 'assets' / 'PaperReader.ico'))
    unittest.main(verbosity=2)
