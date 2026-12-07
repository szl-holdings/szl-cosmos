import datetime
import json
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def validate(snapshot):
    if snapshot.get('schema') != 'szl.cosmos.public-inventory/v1':
        raise ValueError('schema')
    datetime.datetime.fromisoformat(snapshot['observed_at'])
    rows = snapshot['rows']
    if not isinstance(rows, list) or not 0 < len(rows) <= 2000:
        raise ValueError('inventory size')
    seen = set()
    for row in rows:
        if set(row) != {'kind','id','revision','visibility','updated','downloads'}:
            raise ValueError('row fields')
        key = (row['kind'], row['id'])
        if row['kind'] not in ('model','space') or row['visibility'] != 'public':
            raise ValueError('public inventory only')
        if not re.fullmatch(r'SZLHOLDINGS/[A-Za-z0-9_.-]+', row['id']):
            raise ValueError('identity')
        if not re.fullmatch(r'[0-9a-f]{40}', row['revision']) or key in seen:
            raise ValueError('revision or duplicate')
        if row['downloads'] is not None and (type(row['downloads']) is not int or row['downloads'] < 0):
            raise ValueError('downloads')
        if row['updated'] is not None:
            datetime.datetime.fromisoformat(row['updated'])
        seen.add(key)
    return rows

def load_snapshot():
    snapshot = json.loads((ROOT/'inventory.json').read_text(encoding='utf-8'))
    validate(snapshot)
    return snapshot

def manifest(snapshot):
    rows = validate(snapshot)
    stars = [{'name':r['id'],'family':'public inventory','color':'#4cc9f0',
              'updated':r['updated'] or 'not reported','downloads':r['downloads'],
              'public':True,'idx':i}
             for i,r in enumerate(x for x in rows if x['kind']=='model')]
    orbits = [{'name':r['id'],'updated':r['updated'] or 'not reported'}
              for r in rows if r['kind']=='space']
    note = 'Public inventory observed '+snapshot['observed_at']+'; no live receipt, training, or revenue claim.'
    return {'stars':stars,'orbits':orbits,'receipts':[note],
            'legend':[{'family':'public inventory','color':'#4cc9f0','label':'Observed public models'}]}

def safe_json(data):
    return json.dumps(data, ensure_ascii=True, separators=(',',':')).replace('<',chr(92)+'u003c').replace('>',chr(92)+'u003e').replace('&',chr(92)+'u0026')

def hologram(snapshot):
    source=(ROOT/'hologram.html').read_text(encoding='utf-8')
    if source.count('__MANIFEST__') != 1:
        raise ValueError('template contract')
    return source.replace('__MANIFEST__', safe_json(manifest(snapshot)))

def ledger_rows(snapshot):
    return [[r['kind'],r['id'],r['revision'],r['updated'],r['downloads']] for r in validate(snapshot)]
