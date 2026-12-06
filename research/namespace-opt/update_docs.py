"""One-shot ledger/RFC update after complete study; preserve historical evidence."""
import json
from pathlib import Path
HERE=Path(__file__).parent;ROOT=HERE.parents[1]
assert json.loads((HERE/'audit-result.json').read_text())['status']=='pass'
summary=json.loads((HERE/'summary.json').read_text());brief=[]
for host,value in summary['hosts'].items():
    d=next(g for g in value['groups'] if (g['version'],g['group'],g['count'])==('n5','depth',1024))
    brief.append(f"{host} depth1024 p95 {d['metrics']['native_ms']['p95']:.3f}ms")
short='; '.join(brief)
def update(name,fn):
    path=ROOT/name;s=path.read_text(encoding='utf-8');new=fn(s);assert new!=s;path.write_text(new,encoding='utf-8',newline='\n')
def rfc(s):
    assert s.startswith('# RFC-001 v0.26:') and '## 32.' not in s
    s=s.replace('# RFC-001 v0.26:','# RFC-001 v0.27:',1)
    old='Latest follow-up: [canonical paged namespace'
    assert old in s;s=s.replace(old,'Latest follow-up: [same-format grouped namespace edits and compatible identity](../../research/namespace-opt/REPORT.md).\nSection32 records paired timings, memory and catalogue reachability; depth1024\nstill misses25ms. No full G1/M0 approval.\n\nPrevious follow-up: [canonical paged namespace',1)
    return s+f'''
## 32. Same-format batch edits and compatible record identity (v0.27)

The [n4/n5 study](../../research/namespace-opt/REPORT.md) compares fresh clones
of identical quiescent n3 seeds. Windows/WSL each retain240 edit samples over
five rotating-order blocks,103 qualification case records,585 identity vectors,
full persisted-entry audits and nine complete catalogue/reachability audits.
All final snapshot IDs match across versions and hosts. O3/fat-LTO/native CPU,
SQLite WAL/FULL,8MiB cache,128-record/1MiB pending bound and quotas stay fixed.

Adopt grouped edits and the byte-compatible identity fast path as the next
experimental baseline. Grouped traversal avoids repeated collapse scans and
intermediate per-key namespace roots; it increases batch working memory.
Streaming the same SHA256 identity bytes avoids heap hex formatting without
invalidating existing CAS/AC identities. Full source and negative/error cases
remain available in evidence, together with process/Rust/SQLite metric scopes.

{short}. The original25ms single-small-edit
criterion is not met at depth1024. The path still modifies1009 pages and stages
1011 records/~2.18MB. Do not freeze this absolute-prefix representation as the
production format. Next evaluate relative prefixes or a different deep-tree
layout using a versioned semantic oracle; do not silently compare changed IDs
as byte-equivalent. Same-format optimization is complete; full G1 is open.

The zero intermediate-page garbage result applies to this distinct-key bulk
workload. Overwritten input blobs and failed intermediate batches can still
leave unbound records until GC. Catalogue ratios measure logical files against
unique reachable encoded records, not physical filesystem/VHDX amplification.
No device-cold, end-to-end Bazel speedup, complete SourceFs, coherent live ingress
or long-lived production-soak claim follows from these namespace timings.
CAS/local AC remain enabled by default with no output-base analogue. Native
Mac/ARM validation and all remaining G0/S14 interpretations are unchanged.
'''
update(Path('docs/architecture/RFC-001.md'),rfc)
def readme(s):
    assert 'RFC v0.26' in s;s=s.replace('RFC v0.26','RFC v0.27',1)
    target='- [Canonical paged namespace';assert target in s
    return s.replace(target,'- [Grouped namespace edits and compatible CAS identity: paired performance, memory and garbage (Russian)](research/namespace-opt/REPORT.md), [replay](research/namespace-opt/REPLAY.md)\n'+target,1)
update(Path('README.md'),readme)
def gates(s):
    old='Flat scale evidence есть; depth1024 latency miss требует решения по representation/collapse.';assert old in s
    s=s.replace(old,'[n4/n5 paired study](namespace-opt/REPORT.md): ещё240 samples и103 qualification records/host; группировка и совместимый ID уменьшают время и промежуточный мусор, но увеличивают batch RSS. Depth1024 всё ещё не проходит25мс; далее relative-prefix/deep-tree layout.',1)
    s=s.replace('[paged scale](namespace/REPORT.md) проверены; далее deep-path representation','[paged scale](namespace/REPORT.md) и [same-format optimization](namespace-opt/REPORT.md) проверены; далее deep-path representation',1)
    return s+'\n> Новый этап: [пакетные CAS-правки и совместимый fast identity](namespace-opt/REPORT.md), RFC v0.27. Все480 парных замеров и206 qualification case records сохранены. '+short+'. G1/M0 остаются открытыми.\n'
update(Path('research/M0-GATES.md'),gates)
update(Path('research/REPORT.md'),lambda s:'> Новый этап: [пакетные правки CAS namespace и совместимый identity fast path](namespace-opt/REPORT.md), RFC v0.27. Windows/WSL: по240 fresh-clone paired samples,103 qualification case records, одинаковые итоговые CAS-ID и полный аудит каталогов. Выигрыш времени сопровождается ростом batch RSS; глубина1024 всё ещё не проходит25мс. Полный G1/M0 остаётся открытым.\n\n'+s.replace('> Новый этап:', '> Предыдущий этап:',1))
print(json.dumps(dict(rfc='v0.27',m0='incomplete',depth=brief)))
