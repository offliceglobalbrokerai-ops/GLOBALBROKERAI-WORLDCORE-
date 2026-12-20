from __future__ import annotations
import hashlib, json, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

OFFICIAL_HOSTS = {'opendata.eselpoint.gov.cz', 'api.e-sbirka.gov.cz'}
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS legal_dataset (dataset_number INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL, listed_in_manual INTEGER NOT NULL, field_mapping_reviewed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS legal_dataset_snapshot (id INTEGER PRIMARY KEY, dataset_number INTEGER NOT NULL REFERENCES legal_dataset(dataset_number), source_url TEXT NOT NULL, local_path TEXT NOT NULL, retrieved_at TEXT NOT NULL, snapshot_date TEXT, sha256 TEXT NOT NULL, byte_length INTEGER NOT NULL, record_count INTEGER, import_status TEXT NOT NULL CHECK(import_status IN ('not_imported','imported','failed')), imported_at TEXT, reconciliation_status TEXT NOT NULL CHECK(reconciliation_status IN ('not_checked','verified','mismatch')), UNIQUE(dataset_number,sha256));
CREATE INDEX IF NOT EXISTS idx_legal_dataset_snapshot_dataset ON legal_dataset_snapshot(dataset_number,retrieved_at);
"""

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def connect(path: Path | str) -> sqlite3.Connection:
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(p); db.execute('PRAGMA foreign_keys=ON'); db.executescript(SCHEMA); return db

def load_catalog(path: Path | str) -> dict[str,Any]:
    catalog=json.loads(Path(path).read_text(encoding='utf-8')); items=catalog.get('datasets')
    if catalog.get('dataset_count_documented')!=43 or not isinstance(items,list): raise ValueError('Expected the documented 43-dataset catalog')
    numbers=[x.get('dataset_number') for x in items]
    if sorted(numbers)!=list(range(1,44)) or len(set(numbers))!=43: raise ValueError('Dataset numbers must be unique and cover 1..43')
    return catalog

def register_catalog(db: sqlite3.Connection,catalog: dict[str,Any]) -> int:
    items=catalog.get('datasets')
    if catalog.get('dataset_count_documented')!=43 or not isinstance(items,list): raise ValueError('Catalog is not the documented 43-dataset inventory')
    numbers=[x.get('dataset_number') for x in items]
    if sorted(numbers)!=list(range(1,44)) or len(set(numbers))!=43: raise ValueError('Dataset numbers must be unique and cover 1..43')
    for x in items:
        db.execute('''INSERT INTO legal_dataset VALUES(?,?,?,?,?) ON CONFLICT(dataset_number) DO UPDATE SET title=excluded.title,category=excluded.category,listed_in_manual=excluded.listed_in_manual,field_mapping_reviewed=excluded.field_mapping_reviewed''',(x['dataset_number'],x['title'],x['category'],int(bool(x.get('listed_in_manual'))),int(bool(x.get('field_mapping_reviewed')))))
    db.commit(); return 43

def _validate_official_url(url: str) -> None:
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname not in OFFICIAL_HOSTS: raise ValueError('Source URL must use HTTPS on an approved official e-Sbirka host')

def register_download(db: sqlite3.Connection,dataset_number: int,source_url: str,local_path: Path | str,snapshot_date: str | None=None) -> dict[str,Any]:
    _validate_official_url(source_url); path=Path(local_path)
    if not path.is_file(): raise FileNotFoundError(path)
    if db.execute('SELECT 1 FROM legal_dataset WHERE dataset_number=?',(dataset_number,)).fetchone() is None: raise ValueError(f'Dataset {dataset_number} is not registered')
    digest=hashlib.sha256(); size=0
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): size+=len(chunk); digest.update(chunk)
    sha=digest.hexdigest(); retrieved=utc_now()
    db.execute('''INSERT OR IGNORE INTO legal_dataset_snapshot(dataset_number,source_url,local_path,retrieved_at,snapshot_date,sha256,byte_length,record_count,import_status,reconciliation_status) VALUES(?,?,?,?,?,?,?,NULL,'not_imported','not_checked')''',(dataset_number,source_url,str(path.resolve()),retrieved,snapshot_date,sha,size))
    db.commit(); return {'dataset_number':dataset_number,'sha256':sha,'byte_length':size,'retrieved_at':retrieved}

def mark_import_result(db: sqlite3.Connection,dataset_number: int,snapshot_sha256: str,*,success: bool,record_count: int) -> None:
    if record_count<0: raise ValueError('record_count cannot be negative')
    cur=db.execute('''UPDATE legal_dataset_snapshot SET import_status=?,imported_at=?,record_count=?,reconciliation_status='not_checked' WHERE dataset_number=? AND sha256=?''',('imported' if success else 'failed',utc_now() if success else None,record_count,dataset_number,snapshot_sha256))
    if cur.rowcount!=1: raise ValueError('No matching registered snapshot; register the download first')
    db.commit()

def mark_reconciliation(db: sqlite3.Connection,dataset_number: int,snapshot_sha256: str,*,verified: bool) -> None:
    cur=db.execute('''UPDATE legal_dataset_snapshot SET reconciliation_status=? WHERE dataset_number=? AND sha256=? AND import_status='imported' ''',('verified' if verified else 'mismatch',dataset_number,snapshot_sha256))
    if cur.rowcount!=1: raise ValueError('Reconciliation requires a successfully imported snapshot')
    db.commit()

def coverage_report(db: sqlite3.Connection) -> dict[str,Any]:
    total=db.execute('SELECT COUNT(*) FROM legal_dataset').fetchone()[0]
    row=db.execute('''SELECT COUNT(DISTINCT dataset_number),COUNT(DISTINCT CASE WHEN import_status='imported' THEN dataset_number END),COUNT(DISTINCT CASE WHEN reconciliation_status='verified' THEN dataset_number END) FROM legal_dataset_snapshot''').fetchone()
    snaps,imports,reconciled=row
    return {'catalog_datasets':total,'registered_snapshots':snaps,'imported_snapshots':imports,'reconciled_snapshots':reconciled,'complete':total==43 and snaps==43 and imports==43 and reconciled==43}