import os
import sqlite3
from pathlib import Path


def normalize_path(value):
    return os.path.abspath(os.path.expandvars(os.path.expanduser(value.strip().strip('"'))))


class Store:
    def __init__(self, path):
        self.path = Path(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS papers (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL,
                path_key TEXT NOT NULL UNIQUE, summary TEXT NOT NULL DEFAULT '',
                is_read INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS membership (
                paper_id INTEGER REFERENCES papers(id) ON DELETE CASCADE,
                project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
                PRIMARY KEY(paper_id, project_id));
            CREATE TABLE IF NOT EXISTS versions (
                id INTEGER PRIMARY KEY, paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
                name TEXT NOT NULL, path TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '');
        ''')

    def papers(self, project_id=None, unfiled=False, query='', status=0, oldest=False):
        rows = self.db.execute('SELECT * FROM papers').fetchall()
        members = self.db.execute('SELECT paper_id, project_id FROM membership').fetchall()
        included = {r['paper_id'] for r in members if project_id is None or r['project_id'] == project_id}
        result = []
        for r in rows:
            if project_id is not None and r['id'] not in included:
                continue
            if unfiled and r['id'] in included:
                continue
            if query.casefold() not in (r['name'] + ' ' + r['summary'] + ' ' + r['path']).casefold():
                continue
            if status and r['is_read'] != (status == 2):
                continue
            item = dict(r)
            try:
                item['mtime'] = os.path.getmtime(r['path']) if os.path.isfile(r['path']) else None
            except OSError:
                item['mtime'] = None
            result.append(item)
        result.sort(key=lambda r: (r['mtime'] is None, (r['mtime'] or 0) * (1 if oldest else -1), r['id']))
        return result

    def paper(self, pid):
        return dict(self.db.execute('SELECT * FROM papers WHERE id=?', (pid,)).fetchone())

    def projects(self):
        return [dict(r) for r in self.db.execute('''SELECT p.*, COUNT(m.paper_id) AS count
            FROM projects p LEFT JOIN membership m ON m.project_id=p.id GROUP BY p.id ORDER BY p.id DESC''')]

    def project_ids(self, pid):
        return [r[0] for r in self.db.execute('SELECT project_id FROM membership WHERE paper_id=?', (pid,))]

    def project_papers(self, pid):
        return [r[0] for r in self.db.execute('SELECT paper_id FROM membership WHERE project_id=?', (pid,))]

    def save_paper(self, name, path, summary, projects, pid=None):
        path = normalize_path(path)
        with self.db:
            if pid is None:
                pid = self.db.execute('INSERT INTO papers(name,path,path_key,summary) VALUES(?,?,?,?)',
                                      (name.strip(), path, os.path.normcase(path), summary.strip())).lastrowid
            else:
                self.db.execute('UPDATE papers SET name=?,path=?,path_key=?,summary=? WHERE id=?',
                                (name.strip(), path, os.path.normcase(path), summary.strip(), pid))
            self.db.execute('DELETE FROM membership WHERE paper_id=?', (pid,))
            self.db.executemany('INSERT INTO membership VALUES(?,?)', [(pid, p) for p in projects])
        return pid

    def save_project(self, name, summary, papers, pid=None):
        with self.db:
            if pid is None:
                pid = self.db.execute('INSERT INTO projects(name,summary) VALUES(?,?)', (name.strip(), summary.strip())).lastrowid
            else:
                self.db.execute('UPDATE projects SET name=?,summary=? WHERE id=?', (name.strip(), summary.strip(), pid))
            self.db.execute('DELETE FROM membership WHERE project_id=?', (pid,))
            self.db.executemany('INSERT INTO membership VALUES(?,?)', [(p, pid) for p in papers])
        return pid

    def archive(self, pid, projects):
        with self.db:
            self.db.execute('DELETE FROM membership WHERE paper_id=?', (pid,))
            self.db.executemany('INSERT INTO membership VALUES(?,?)', [(pid, p) for p in projects])

    def update_read(self, pid, value):
        with self.db:
            self.db.execute('UPDATE papers SET is_read=? WHERE id=?', (int(value), pid))

    def rename_paper(self, pid, name):
        if not name.strip():
            raise ValueError('名称不能为空')
        with self.db:
            self.db.execute('UPDATE papers SET name=? WHERE id=?', (name.strip(), pid))

    def save_notes(self, pid, notes):
        with self.db:
            self.db.execute('UPDATE papers SET notes=? WHERE id=?', (notes, pid))

    def versions(self, pid):
        return [dict(r) for r in self.db.execute('SELECT * FROM versions WHERE paper_id=? ORDER BY id', (pid,))]

    def save_version(self, pid, name, path, summary, vid=None):
        with self.db:
            if vid is None:
                self.db.execute('INSERT INTO versions(paper_id,name,path,summary) VALUES(?,?,?,?)',
                                (pid, name.strip(), normalize_path(path), summary.strip()))
            else:
                self.db.execute('UPDATE versions SET name=?,path=?,summary=? WHERE id=?',
                                (name.strip(), normalize_path(path), summary.strip(), vid))

    def delete(self, table, rid):
        if table not in ('papers', 'projects', 'versions'):
            raise ValueError('Invalid table')
        with self.db:
            self.db.execute(f'DELETE FROM {table} WHERE id=?', (rid,))
