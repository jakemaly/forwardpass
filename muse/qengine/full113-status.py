from pathlib import Path
import json,collections,time,shutil
def rows(f):
    return [json.loads(l) for l in Path(f).read_text().splitlines()]
a=rows('requests.jsonl')
r=rows('results.jsonl')
v=collections.Counter(json.loads(p.read_text())['verdict'] for p in Path('regrade').glob('*/run.json'))
old={x['task']:x['reward'] for x in rows('../../../tuning/muse/deepswe/results.jsonl') if x['label']=='main'}
print('graded',len(r),'passed',sum(x['reward'] or 0 for x in r),'baseline',sum(old[x['task']] for x in r),'missing',sum(x['reward']==None for x in r),'verified',v)
print('started',len(set(x['run'] for x in a)),'requests',len(a),'status',collections.Counter(x['status'] for x in a),'length',sum(x['finish']=='length' for x in a),'tokens',sum((x['usage'] or {}).get('completion_tokens',0) for x in a),'disk GB',round(shutil.disk_usage('.').free/1e9))
print(Path('gpu.csv').read_text().splitlines()[-1])
