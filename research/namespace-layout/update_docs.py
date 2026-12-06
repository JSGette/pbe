import json
from pathlib import Path
HERE=Path(__file__).parent
def update(p,f):p.write_text(f(p.read_text(encoding='utf-8')),encoding='utf-8',newline='\n')
brief=[]
for host in ['windows','wsl']:
    s=json.loads((HERE/(host+'-summary.json')).read_text());g=s['groups']
    def metric(v,group):return next(r for r in g if r['study']=='layout' and r['version']==v and r['group']==group and r['count']==1024)['metrics']['native_ms']['median']
    brief.append(f"{host}: depth1024 {metric('n6a','depth'):.3f}→{metric('n8b','depth'):.3f}ms; unique ladder {metric('n6a','ladder-unique'):.3f}→{metric('n8b','ladder-unique'):.3f}ms")
short='; '.join(brief)
def rfc(s):
    assert '# RFC-001 v0.27:' in s;s=s.replace('# RFC-001 v0.27:','# RFC-001 v0.28:',1)
    s=s.replace('Latest follow-up:', 'Latest follow-up: [namespace codecs and latency attribution](../../research/namespace-layout/REPORT.md).\nSection33 retains the unique-content deep-tree counterexample; no full G1/M0 approval.\n\nPrevious follow-up:',1)
    return s+f'''
## 33. Namespace codec experiments and latency attribution (v0.28)

The [n6a/n7a/n8b study](../../research/namespace-layout/REPORT.md) retains480
fresh-clone edit samples,348 final qualification case records and126 full tree
audits across Windows/WSL. n6a adds phase telemetry to the n5 format; n7a
front-codes exact leaf paths and packs absolute branch-prefix nibbles; n8b
raises the leaf cap128→2048. Payload32KiB,64 direct refs, CAS/local AC,
WAL/FULL,cache8MiB,quota4GiB,pending128 records/1MiB and compiler flags stay
fixed. New codecs have distinct page kinds/snapshot domains; old-format reads
are explicitly rejected. Exact IDs agree within each format and host;
semantic stream digests agree across formats. No silent migration is adopted.

{short}.

Compression plus larger leaves is useful for shared-content and all-directory
trees, but does not solve general deep namespaces. Unique blob refs force
branches; a loose compressed-byte collapse bound can gather/rebuild a whole
small subtree despite the64-ref cap. Keep n5 as the compatible experimental
baseline; retain n7a/n8b as measured alternatives, not the frozen production
format. Next compare a representation that separates namespace packing from
blob-reference cardinality (or a bounded directory/B-tree design), including
unique-content depth1024 and per-edit memory. Do not waive the25ms criterion.

Thirty alternating n5/n6a tail pairs per host quantify tracing overhead.
Trace intervals include pack writes/sync, SQLite apply/commit, namespace work,
publication and store close. Inclusive intervals overlap. Attribution is
limited to reproduced measured phases; the original uninstrumented spike has
no retrospective syscall attribution. No fsync disabling or outlier deletion.
The current quota path performs wal_checkpoint(TRUNCATE) before every CAS
publish: the10M/k100 edit has four checkpoints and four commits. Their observed
durations justify a separate bounded-WAL/checkpoint-cadence experiment, with
FULL durability, quota/admission, atomic heads and recovery preserved. This
study does not implement or qualify that optimization.

Qualification exposed and retained an invalid long-component fixture, a missed
action snapshot discriminator, and a shared Cargo-target stale artifact.
The build harness now refreshes copied source mtimes; n8b exactly reproduces
n8a source content but has the correctly compiled codec. All final binaries
pass independent format/canonical oracles before timing. SourceFs completeness,
coherent live ingress, owner-complete ByteBudget, native Mac/ARM, G0/S14 and all
remaining M0 gates remain open. No output-base analogue is introduced.
'''
update(Path('docs/architecture/RFC-001.md'),rfc)
update(Path('README.md'),lambda s:s.replace('RFC v0.27','RFC v0.28',1).replace('- [Grouped namespace edits','- [Namespace codecs and latency tails: complete Windows/WSL study (Russian)](research/namespace-layout/REPORT.md), [replay](research/namespace-layout/REPLAY.md)\n- [Grouped namespace edits',1))
def gates(s):
    old='Depth1024 всё ещё не проходит25мс; далее relative-prefix/deep-tree layout.'
    assert old in s;s=s.replace(old,'[Codec/tail study](namespace-layout/REPORT.md): сжатие и крупные листья помогают shared-content деревьям, но unique-content depth1024 остаётся контрпримером; нужен иной layout/ref budget. Порог25мс сохранён.',1)
    return s+'\n> Новый этап: [форматы namespace и причины хвостов задержек](namespace-layout/REPORT.md), RFC v0.28. 480 samples,348 qualification case records,126 полных аудитов; '+short+'. G1/M0 остаются открытыми.\n'
update(Path('research/M0-GATES.md'),gates)
update(Path('research/REPORT.md'),lambda s:'> Новый этап: [форматы namespace и хвосты задержек](namespace-layout/REPORT.md), RFC v0.28. Завершены480 замеров,348 qualification cases и126 полных аудитов Windows/WSL. Новый формат помогает общим данным, но unique-content deep-tree остаётся отрицательным контролем. Полный G1/M0 открыт.\n\n'+s.replace('> Новый этап:', '> Предыдущий этап:',1))
print(json.dumps(dict(rfc='v0.28',m0='incomplete',brief=brief)))
