"""Previewed, atomic category-only changes; accounting facts stay untouched."""
import hashlib
import json
from collections import Counter
from . import categories, model as m, transfers

COLLECTIONS = ('transactions', 'rules', 'planning_records')


def plan(data, values):
    overrides = values.get('overrides', {})
    if not isinstance(overrides, dict) or set(overrides)-set(COLLECTIONS):
        raise ValueError('Invalid category override collection.')
    changes = []
    for collection in COLLECTIONS:
        specified = overrides.get(collection, {})
        rows = {r['id']:r for r in data.get(collection, [])}
        if not isinstance(specified, dict) or set(specified)-set(rows):
            raise ValueError('A category override refers to a missing record.')
        for id, row in rows.items():
            before = row.get('category', 'Uncategorized')
            after = specified.get(id, categories.canonical(before, row.get('kind')))
            if after == before:
                continue
            if not isinstance(after, str) or after not in categories.INDEX:
                raise ValueError('Choose a current leaf category.')
            if collection == 'transactions':
                m.transaction(dict(row, category=after), data)
            elif collection == 'rules':
                m.transaction(dict(account_id=row['account_id'],date=m.today(),description=row['pattern'],
                                   amount='-1' if row['direction']=='outflow' else '1',kind=row['kind'],category=after),data)
            changes.append(dict(collection=collection,id=id,before=before,after=after))
    digest = hashlib.sha256(json.dumps(changes, sort_keys=True).encode()).hexdigest()
    return dict(changes=changes, digest=digest, revision=data['revision'],
                counts=dict(Counter(c['collection'] for c in changes)))


def apply(data, values):
    proposal = plan(data, values)
    if values.get('preview_revision') != data['revision'] or values.get('preview_digest') != proposal['digest']:
        raise ValueError('The category migration changed. Preview again before applying.')
    # A category rename must not invalidate an otherwise unchanged paired transfer.
    rows = {t['id']:t for t in data['transactions']}
    valid_pairs = [p for p in transfers.active(data)
                   if all(i in rows and transfers.signature(rows[i]) == p['signatures'][i] for i in p['ids'])]
    collections = {name:{r['id']:r for r in data.get(name, [])} for name in COLLECTIONS}
    for change in proposal['changes']:
        collections[change['collection']][change['id']]['category'] = change['after']
    for pair in valid_pairs:
        pair['signatures'] = {id:transfers.signature(rows[id]) for id in pair['ids']}
    m.audit(data, 'category_catalog_migrated', str(len(proposal['changes'])))
    return dict(counts=proposal['counts'], changed=len(proposal['changes']))
