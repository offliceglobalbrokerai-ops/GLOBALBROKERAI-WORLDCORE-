import json
import pytest
from worldcore.legal_dataset_registry import connect,coverage_report,load_catalog,mark_import_result,mark_reconciliation,register_catalog,register_download

def make_catalog():
    return {'dataset_count_documented':43,'datasets':[{'dataset_number':n,'title':f'Dataset {n}','category':'reference','listed_in_manual':True,'field_mapping_reviewed':False} for n in range(1,44)]}

def test_catalog_requires_exact_43_unique_numbers(tmp_path):
    path=tmp_path/'catalog.json'; path.write_text(json.dumps(make_catalog()),encoding='utf-8')
    assert len(load_catalog(path)['datasets'])==43
    broken=make_catalog(); broken['datasets'].pop(); path.write_text(json.dumps(broken),encoding='utf-8')
    with pytest.raises(ValueError,match='43-dataset'): load_catalog(path)

def test_snapshot_lifecycle_never_skips_import_or_reconciliation(tmp_path):
    db=connect(tmp_path/'registry.sqlite3'); register_catalog(db,make_catalog())
    source=tmp_path/'dataset.jsonld'; source.write_bytes(b'{"polozky": []}')
    item=register_download(db,1,'https://opendata.eselpoint.gov.cz/test/data.jsonld',source)
    assert item['byte_length']==source.stat().st_size and not coverage_report(db)['complete']
    with pytest.raises(ValueError,match='successfully imported'): mark_reconciliation(db,1,item['sha256'],verified=True)
    mark_import_result(db,1,item['sha256'],success=True,record_count=0); mark_reconciliation(db,1,item['sha256'],verified=True)
    report=coverage_report(db); assert report['imported_snapshots']==1 and report['reconciled_snapshots']==1 and not report['complete']
    db.close()

def test_download_requires_official_https_host(tmp_path):
    db=connect(tmp_path/'registry.sqlite3'); register_catalog(db,make_catalog())
    source=tmp_path/'snapshot.json'; source.write_text('{}',encoding='utf-8')
    with pytest.raises(ValueError,match='official'): register_download(db,1,'http://example.com/data.json',source)
    with pytest.raises(ValueError,match='official'): register_download(db,1,'https://example.com/data.json',source)
    db.close()

def test_import_requires_registered_snapshot(tmp_path):
    db=connect(tmp_path/'registry.sqlite3'); register_catalog(db,make_catalog())
    with pytest.raises(ValueError,match='register the download'): mark_import_result(db,1,'not-real',success=True,record_count=2)
    db.close()
def test_duplicate_snapshots_cannot_fake_43_dataset_coverage(tmp_path):
    db=connect(tmp_path/'registry.sqlite3'); register_catalog(db,make_catalog())
    hashes=[]
    for index,payload in enumerate((b'first',b'second')):
        source=tmp_path/f'snapshot-{index}.json'; source.write_bytes(payload)
        item=register_download(db,1,'https://opendata.eselpoint.gov.cz/test/data.json',source)
        hashes.append(item['sha256'])
    for digest in hashes:
        mark_import_result(db,1,digest,success=True,record_count=1)
        mark_reconciliation(db,1,digest,verified=True)
    report=coverage_report(db)
    assert report['registered_snapshots']==1
    assert report['imported_snapshots']==1
    assert report['reconciled_snapshots']==1
    assert report['complete'] is False
    db.close()
