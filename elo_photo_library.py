"""Biblioteca de fotos local do ULTRON.

As imagens nunca são copiadas ou movidas. O SQLite guarda somente metadados,
caixas/vetores faciais e o caminho original. A detecção facial é opcional até
o primeiro uso e pode ser substituída por uma função de teste.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Optional

import numpy as np
from PIL import ExifTags, Image

from commercial_paths import get_data_dir
from elo_face_db import DIM, FaceDependencyError, detect_faces, load_rgb, normalize_name

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.tif', '.tiff'}


class PhotoLibrary:
    """Índice incremental e 100% local de uma ou mais pastas de fotos."""

    def __init__(self, db_path: Optional[Path] = None,
                 detector: Optional[Callable[[np.ndarray], list[tuple[Any, Any]]]] = None,
                 face_tolerance: float = 0.52) -> None:
        self.db_path = Path(db_path) if db_path else get_data_dir() / 'photos' / 'library.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.detector = detector or detect_faces
        self.face_tolerance = float(face_tolerance)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys = ON')
            yield db

    def _init_db(self) -> None:
        with self._connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS roots (path TEXT PRIMARY KEY, added_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS photos (
                    id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, mtime REAL NOT NULL,
                    size INTEGER NOT NULL, fingerprint TEXT NOT NULL, taken_at TEXT,
                    latitude REAL, longitude REAL, indexed_at TEXT NOT NULL,
                    faces_indexed INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS faces (
                    id INTEGER PRIMARY KEY, photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
                    top INTEGER NOT NULL, right INTEGER NOT NULL, bottom INTEGER NOT NULL, left INTEGER NOT NULL,
                    embedding BLOB NOT NULL, group_id INTEGER
                );
                CREATE TABLE IF NOT EXISTS face_groups (
                    id INTEGER PRIMARY KEY, label TEXT, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_photos_taken_at ON photos(taken_at);
                CREATE INDEX IF NOT EXISTS idx_faces_group ON faces(group_id);
            ''')
            db.execute('BEGIN IMMEDIATE')
            columns = {row['name'] for row in db.execute('PRAGMA table_info(photos)')}
            if 'faces_indexed' not in columns:
                db.execute('ALTER TABLE photos ADD COLUMN faces_indexed INTEGER NOT NULL DEFAULT 0')
                db.execute('UPDATE photos SET faces_indexed=1 WHERE id IN (SELECT photo_id FROM faces)')

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _fingerprint(path: Path, size: int, mtime_ns: int) -> str:
        return hashlib.sha1(f'{path.resolve()}:{size}:{mtime_ns}'.encode()).hexdigest()

    @staticmethod
    def _exif(path: Path) -> tuple[Optional[str], Optional[float], Optional[float]]:
        try:
            with Image.open(path) as image:
                exif = image.getexif()
                original = ExifTags.Base.DateTimeOriginal
                date_tags = (exif.get_ifd(ExifTags.IFD.Exif).get(original),
                             exif.get(original), exif.get(ExifTags.Base.DateTime))
                taken_at = None
                for value in filter(None, date_tags):
                    try:
                        taken_at = datetime.strptime(str(value), '%Y:%m:%d %H:%M:%S').isoformat()
                        break
                    except ValueError:
                        continue

                try:
                    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
                    return taken_at, PhotoLibrary._coordinate(gps, 2, 1, 'S'), PhotoLibrary._coordinate(gps, 4, 3, 'W')
                except (OSError, TypeError, ValueError, ZeroDivisionError):
                    return taken_at, None, None
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return None, None, None

    @staticmethod
    def _coordinate(gps: dict, tag: int, ref: int, negative: str) -> Optional[float]:
        value = gps.get(tag)
        if not value or len(value) != 3:
            return None
        degrees, minutes, seconds = map(float, value)
        coordinate = degrees + minutes / 60 + seconds / 3600
        return -coordinate if gps.get(ref) in (negative, negative.encode()) else coordinate

    def add_root(self, path: Path | str) -> Path:
        root = Path(path).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f'Pasta inexistente: {root}')
        with self._connect() as db:
            db.execute('INSERT OR IGNORE INTO roots(path, added_at) VALUES (?, ?)', (str(root), self._now()))
        return root

    def roots(self) -> list[str]:
        with self._connect() as db:
            return [row['path'] for row in db.execute('SELECT path FROM roots ORDER BY path')]

    def index(self, paths: Optional[Iterable[Path | str]] = None, *, detect: bool = True,
              progress: Optional[Callable[[dict[str, Any]], None]] = None) -> dict[str, int]:
        roots = [self.add_root(p) for p in paths] if paths is not None else [Path(p) for p in self.roots()]
        candidates = (file for root in roots for file in root.rglob('*')
                     if file.is_file() and file.suffix.lower() in IMAGE_EXTENSIONS)
        scanned = added = skipped = faces = 0
        for path in candidates:
            scanned += 1
            try:
                stat = path.stat()
            except OSError:
                skipped += 1
                continue
            fingerprint = self._fingerprint(path, stat.st_size, stat.st_mtime_ns)
            with self._connect() as db:
                lookup = 'SELECT id, fingerprint, faces_indexed FROM photos WHERE path = ?'
                old = db.execute(lookup, (str(path),)).fetchone()
                unchanged = old is not None and old['fingerprint'] == fingerprint
                if unchanged and (not detect or old['faces_indexed']):
                    skipped += 1
                    continue
                taken_at, lat, lon = self._exif(path)
                found = None
                if detect:
                    try:
                        rgb, scale = load_rgb(path, 1024)
                        found = self.detector(rgb)
                    except FaceDependencyError:
                        detect = False
                    except (OSError, ValueError, RuntimeError, Image.DecompressionBombError):
                        pass

                db.execute('BEGIN IMMEDIATE')
                try:
                    current = path.stat()
                except OSError:
                    skipped += 1
                    continue
                if (current.st_size, current.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
                    skipped += 1
                    continue
                old = db.execute(lookup, (str(path),)).fetchone()
                unchanged = old is not None and old['fingerprint'] == fingerprint
                if unchanged and (old['faces_indexed'] or found is None):
                    skipped += 1
                    continue

                values = (stat.st_mtime, stat.st_size, fingerprint, taken_at, lat, lon,
                          self._now(), found is not None)
                if old:
                    photo_id = old['id']
                    db.execute('''UPDATE photos SET mtime=?, size=?, fingerprint=?, taken_at=?,
                                   latitude=?, longitude=?, indexed_at=?, faces_indexed=? WHERE id=?''',
                               (*values, photo_id))
                    db.execute('DELETE FROM faces WHERE photo_id=?', (photo_id,))
                else:
                    cur = db.execute('''INSERT INTO photos(path,mtime,size,fingerprint,taken_at,latitude,
                                       longitude,indexed_at,faces_indexed) VALUES(?,?,?,?,?,?,?,?,?)''',
                                     (str(path), *values))
                    photo_id = cur.lastrowid
                added += 1
                for box, vector in found or ():
                    vector = np.asarray(vector, dtype=np.float32)
                    if vector.shape != (DIM,) or not np.isfinite(vector).all():
                        continue
                    top, right, bottom, left = (round(value / scale) for value in box)
                    db.execute('INSERT INTO faces(photo_id,top,right,bottom,left,embedding) VALUES(?,?,?,?,?,?)',
                               (photo_id, top, right, bottom, left, vector.tobytes()))
                    faces += 1
            if progress:
                progress({'path': str(path), 'scanned': scanned, 'added': added, 'faces': faces})
        return {'scanned': scanned, 'added': added, 'skipped': skipped, 'faces': faces}

    def group_unknown_faces(self, tolerance: Optional[float] = None) -> list[dict[str, Any]]:
        threshold = self.face_tolerance if tolerance is None else float(tolerance)
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute('SELECT id, embedding FROM faces WHERE group_id IS NULL ORDER BY id').fetchall()
            if not rows:
                return []

            sums: dict[int, np.ndarray] = {}
            counts: dict[int, int] = {}
            for row in db.execute('''SELECT f.group_id, f.embedding FROM faces f
                                     JOIN face_groups g ON g.id=f.group_id ORDER BY g.id'''):
                group_id = row['group_id']
                vector = np.frombuffer(row['embedding'], dtype=np.float32)
                if group_id in sums:
                    sums[group_id] += vector
                    counts[group_id] += 1
                else:
                    sums[group_id] = vector.copy()
                    counts[group_id] = 1

            updated: set[int] = set()
            for row in rows:
                vector = np.frombuffer(row['embedding'], dtype=np.float32)
                distance, group_id = min(
                    ((float(np.linalg.norm(total / counts[group_id] - vector)), group_id)
                     for group_id, total in sums.items()),
                    default=(float('inf'), None),
                )
                if group_id is None or distance > threshold:
                    cur = db.execute('INSERT INTO face_groups(label,created_at) VALUES(NULL,?)', (self._now(),))
                    group_id = cur.lastrowid
                    sums[group_id] = vector.copy()
                    counts[group_id] = 1
                else:
                    sums[group_id] += vector
                    counts[group_id] += 1
                db.execute('UPDATE faces SET group_id=? WHERE id=?', (group_id, row['id']))
                updated.add(group_id)
            return [{'id': row['id'], 'label': row['label'], 'faces': counts[row['id']]}
                    for row in db.execute('SELECT id, label FROM face_groups ORDER BY id')
                    if row['id'] in updated]

    def groups(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            return [dict(row) for row in db.execute('''SELECT g.id, COALESCE(g.label, 'Pessoa ' || g.id) label,
                    COUNT(f.id) faces FROM face_groups g JOIN faces f ON f.group_id=g.id
                    GROUP BY g.id ORDER BY g.id''')]

    def label_group(self, group_id: int, name: str, face_db: Any = None, consent: bool = False) -> dict[str, Any]:
        if consent is not True:
            raise PermissionError('A nomeação de um grupo exige consentimento explícito.')
        name = normalize_name(name)
        with self._connect() as db:
            rows = db.execute('SELECT embedding FROM faces WHERE group_id=?', (int(group_id),)).fetchall()
            if not rows:
                raise ValueError('Grupo facial inexistente ou vazio.')
            db.execute('UPDATE face_groups SET label=? WHERE id=?', (name, int(group_id)))
            vectors = [np.frombuffer(row['embedding'], dtype=np.float32) for row in rows]
        linked = face_db.add_embeddings(name, vectors, consent=True) if face_db else None
        return {'group_id': int(group_id), 'label': name, 'faces': len(vectors), 'face_db': linked}

    def search(self, person: Optional[str] = None, year: Optional[int] = None,
               from_date: Optional[str] = None, to_date: Optional[str] = None,
               limit: int = 200) -> list[dict[str, Any]]:
        clauses, params = [], []
        if person:
            clauses.append('g.label = ?'); params.append(person.strip())
        if year:
            clauses.append("p.taken_at >= ? AND p.taken_at < ?")
            params.extend([f'{int(year):04d}-01-01', f'{int(year)+1:04d}-01-01'])
        if from_date: clauses.append('p.taken_at >= ?'); params.append(from_date)
        if to_date:
            if len(to_date) == 10:
                clauses.append("p.taken_at < date(?, '+1 day')")
            else:
                clauses.append('p.taken_at <= ?')
            params.append(to_date)
        where = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
        sql = f'''SELECT DISTINCT p.id, p.path, p.taken_at, p.latitude, p.longitude
                  FROM photos p LEFT JOIN faces f ON f.photo_id=p.id LEFT JOIN face_groups g ON g.id=f.group_id
                  {where} ORDER BY COALESCE(p.taken_at, p.indexed_at) DESC LIMIT ?'''
        params.append(max(1, min(int(limit), 1000)))
        with self._connect() as db:
            return [dict(row) for row in db.execute(sql, params)]

    def hud_search(self, query: str, limit: int = 50) -> dict[str, Any]:
        """Contrato pequeno e serializável para o HUD: 'Maria em 2024'."""
        text = ' '.join(str(query or '').split())
        person = re.sub(r'^fotos?(?:\s+d[aoe]s?\b|\b)\s*', '', text, flags=re.IGNORECASE)
        date = re.search(r'(?:^|\s)(?:em\s+)?([0-9]{4})$', person, flags=re.IGNORECASE)
        year = int(date[1]) if date else None
        if date:
            person = person[:date.start()].strip()
        results = self.search(person=person or None, year=year, limit=limit)
        return {'query': query, 'total': len(results), 'items': results}


__all__ = ['PhotoLibrary', 'IMAGE_EXTENSIONS']
