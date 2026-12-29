"""Measure potential overlap only. These fingerprints never select or supply a build input."""
from collections import Counter
from functools import cache
from itertools import combinations
from pathlib import Path
import hashlib, json, subprocess

def data(variant, targets):
    system, loads = variant.rsplit('-',1)
    cmd = ['bazelisk','aquery','--noshow_progress','--output=jsonproto','--include_param_files',
           '--define=target='+system,'--define=loads='+loads,'deps(set('+' '.join(targets)+'))']
    graph = json.loads(subprocess.check_output(cmd,cwd='rattle'))
    def table(key):return {v['id']:v for v in graph[key]}
    fragments, artifacts, deps, labels = [table(s) for s in ('pathFragments','artifacts','depSetOfFiles','targets')]
    actions = graph['actions']
    produced = {k:i for i,a in enumerate(actions) for k in a.get('outputIds',())}
    @cache
    def name(n):
        f=fragments[n]
        return (name(f['parentId'])+'/' if f.get('parentId') else '')+f['label']
    def file(n):return name(artifacts[n]['pathFragmentId'])
    @cache
    def files(n):
        d=deps[n]
        return frozenset(d.get('directArtifactIds',())).union(*(files(j) for j in d.get('transitiveDepSetIds',())))
    @cache
    def stamp(i):
        a=actions[i]
        def input_of(k):
            path=file(k)
            return (path, stamp(produced[k]) if k in produced else ('tree' if not path.startswith('bazel-out/') else variant))
        ins=frozenset().union(*(files(d) for d in a.get('inputDepSetIds',())))
        values=[a.get(k) for k in ('actionKey','mnemonic','arguments','environmentVariables','executionInfo','paramFiles','executionPlatform')]
        values.extend([sorted(input_of(k) for k in ins),sorted(file(k) for k in a.get('outputIds',()))])
        return hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()
    result={}
    for i,a in enumerate(actions):
        m=a['mnemonic']
        if m not in ('RattleTheorem','RattleContracts','RattleLogic','RattleTyping','RattleVerdict','AnttCheck'):continue
        label=labels[a['targetId']]['label']
        result[m,label,file(a['primaryOutputId']) if a.get('primaryOutputId') else file(a['outputIds'][0])]=stamp(i)
    print(variant,len(actions),len(result),Counter(k[0] for k in result),flush=True)
    return result

targets=json.loads(Path('trial/arm-targets.json').read_text())
plans={k:data(k,ls) for k,ls in sorted(targets.items())}
for a,b in combinations(plans,2):
    common=plans[a].keys() & plans[b].keys()
    alike=sorted(k for k in common if plans[a][k]==plans[b][k])
    print(a,b,'common',len(common),'matching dependencies',len(alike), Counter(k[0] for k in alike))
    print('matching theorems',*[k[1] for k in alike if k[0]=='RattleTheorem'])
    print('different',*[k[1] for k in sorted(common-set(alike)) if k[0]=='RattleTheorem'][:12])
