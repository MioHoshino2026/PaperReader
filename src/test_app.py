import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QDialog, QTextEdit
from PySide6.QtCore import Qt, QCoreApplication, QEvent
from main import Window, Store, STYLE, Editor, Picker, ROOT, icon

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
        win.navigate('unfiled')
        self.assertEqual(win.file_table.rowCount(), 0)
        win.navigate('settings')
        win.close()
        win.deleteLater()
        app.processEvents()


if __name__ == '__main__':
    icon().pixmap(256, 256).save(str(ROOT / 'assets' / 'PaperReader.ico'))
    unittest.main(verbosity=2)
