import json,math,collections,statistics as stats
from pathlib import Path
old=Path(__file__).parent
def load(p):
    return json.loads(p.read_text())
def rows(p):
    return list(map(json.loads,p.read_text().splitlines()))
expected={line.split('\t')[1]:line.split('\t')[0] for line in (Path(__file__).parent/'tasks.tsv').read_text().splitlines()}
base={r['task']:r for r in rows(old/'seppia.jsonl') if r['label']=='main'}
previous=load(old/'seppia-verified.json')
assert len(base)==113 and expected.keys()==base.keys()==previous.keys()
def collect(root):
    result={}
    for row in rows(root/'results.jsonl'):
        name=row['task']
        assert name not in result
        trial=next((root/'jobs'/('main.'+name)).glob('*/result.json'))
        metadata=load(trial)
        assert metadata['task_checksum']==expected[name]
        assert load(trial.parent/'verifier/reward.json')['reward']==row['reward']
        corrected=root/'regrade'/name
        verdict=None
        if (corrected/'run.json').exists():
            assert (trial.parent/'artifacts/model.patch').read_bytes()==(corrected/'artifacts/model.patch').read_bytes()
            verdict=load(corrected/'run.json')['verdict']
        result[name]=dict(**row,old=base[name]['reward'],old_verified=previous[name],verified=verdict,exception=(metadata.get('exception_info') or {}).get('exception_type'),checksum=expected[name])
    return result
def summary(data):
    for key,oldkey,target in [('reward','old',1),('verified','old_verified','passed')]:
        pairs=collections.Counter((r[oldkey]==target,r[key]==target) for r in data.values() if r[key] is not None)
        w,l=pairs[False,True],pairs[True,False]
        print(key,'n',sum(pairs.values()),'old',pairs[True,True]+l,'new',pairs[True,True]+w,'wins',w,'losses',l,'paired p',round(min(1,2*sum(math.comb(w+l,i) for i in range(min(w,l)+1))/2**(w+l)),4))
    print('exceptions',collections.Counter(r['exception'] for r in data.values()))
    print('median and mean min',stats.median(r['agent_s'] for r in data.values())/60,stats.mean(r['agent_s'] for r in data.values())/60)
first=collect(Path('.'))
summary(first)
retry=collect(Path('retries')) if Path('retries/results.jsonl').exists() else {}
if retry:
    print('retries',list(retry))
    summary({**first,**retry})
Path('paired.json').write_text(json.dumps(dict(first=first,retry=retry),indent=2)+'\n')
