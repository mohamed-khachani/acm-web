"""Private CSV snapshots of the registration database, partitioned by a row limit."""
import csv
import json
import os
import sqlite3
import tempfile
from pathlib import Path

FIELDS = ('reference', 'first_name', 'last_name', 'email', 'studies', 'interests', 'message', 'consent_version', 'created_at')
LABELS = {'hardware': 'Hardware, cablecitos y arduinos.', 'ciberseguridad': 'Ciberseguridad', 'desarrollo-web': 'Desarrollo web', 'inteligencia-artificial': 'Inteligencia Artificial', 'programacion-competitiva': 'Programación Competitiva', 'astronomia-ingenieria': 'Astronomía + Ingeniería', 'impresion-3d': 'Impresión 3D', 'python': 'Python', 'gamedev': 'GameDev', 'desarrollo-y-algoritmia': 'Web y programación competitiva'}


def safe(value):
    value = str(value).replace('\r', ' ').replace('\n', ' ')
    # Prevent spreadsheet formula interpretation, including leading whitespace.
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@', '\t')) else value


def sync(db_path: Path):
    maximum = int(os.getenv('CSV_MAX_ROWS', '1000'))
    if maximum < 1:
        raise ValueError('CSV_MAX_ROWS debe ser un entero positivo')
    directory = Path(os.getenv('CSV_DIRECTORY', str(db_path.parent / 'csv')))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # The database write lock serializes exports across workers and prevents a stale
    # snapshot from replacing a newer one. Each file is replaced atomically.
    with sqlite3.connect(db_path, timeout=30) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN IMMEDIATE')
        rows = db.execute('SELECT ' + ', '.join(FIELDS) + ' FROM inscriptions ORDER BY rowid').fetchall()
        for offset in range(0, len(rows), maximum):
            path = directory / f'inscripciones-{offset // maximum + 1:04d}.csv'
            fd, temp_path = tempfile.mkstemp(prefix='.csv-', dir=directory, text=True)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8-sig', newline='') as stream:
                    writer = csv.writer(stream)
                    writer.writerow(FIELDS)
                    for row in rows[offset:offset + maximum]:
                        interests = ', '.join(LABELS.get(value, value) for value in json.loads(row['interests']))
                        writer.writerow([safe(interests if key == 'interests' else row[key]) for key in FIELDS])
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp_path, path)
            finally:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
