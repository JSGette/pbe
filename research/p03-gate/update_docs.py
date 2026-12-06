"""One-time RFC/closure ledger update from independently audited results."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
s = json.loads((HERE / 'summary.json').read_text())
assert s['status'] == 'evidence-verified'
adopt = s['decision'] == 'adopt-pg1-adapter'
numbers = '; '.join(f'{host}: {h["groups"]["pg1"]["sqlite"]["full_reads"]["uniform"]["median_per_second"]:.0f} full reads/s, {h["groups"]["pg1"]["sqlite"]["peak_rss_mib"]:.2f}MiB max RSS' for host,h in s['hosts'].items())

def write(path, text):
    path.write_text(text.rstrip()+'\n',encoding='utf-8',newline='\n')

p = ROOT / 'docs/architecture/RFC-001.md'
t = p.read_text(encoding='utf-8')
assert t.startswith('# RFC-001 v0.34:') and '## 40.' not in t
t = t.replace('# RFC-001 v0.34:', '# RFC-001 v0.35:', 1)
t = t.replace('Latest follow-up:', 'Previous follow-up:', 1)
at = t.index('Previous follow-up:')
t = t[:at] + 'Latest follow-up: [mandatory P03 read gate and M0 closure decisions](../../research/p03-gate/REPORT.md).\nSection 40 freezes optional namespace tuning and records G3 scope deferral. Full G2/G0 remain open.\n\n' + t[at:]
old = 'Next bounded work: Проверить оставшуюся амплификацию чтения плоских листьев: размер листа и таблицы ссылок, с сохранением выигрыша глубоких путей и полной проверки целостности.'
assert t.count(old) == 1
t = t.replace(old,'This optional follow-up was deferred by owner direction; see section 40 for the active M0 closure order.')
t += f'''
## 40. Freeze optional tuning and close mandatory M0 evidence (v0.35)

Owner directed the project to stop optional namespace work and finish M0.
n12a remains a qualified local decoder; n6a remains the common format reference.
Read-amplification tuning is not a new mandatory gate. The original v0.4
research/PoC boundaries and numerical thresholds remain unchanged.

[Closure plan](../../research/m0-closure/PLAN.md) and
[scope decisions](../../research/m0-closure/DECISIONS.md) distinguish mandatory
failures, evidence gaps, optional improvements and owner-deferred platforms.
G3 generalized cross-context/remote metadata reuse is explicitly DEFERRED under
§15.8 because complete genuine-rule producer/consumer economics are unproven.
Local default AC and exact reuse remain in scope; G4 sharing/cancel is mandatory.

The P03 full-read follow-up compares immutable v9 against pg1. pg1 avoids
per-record pack metadata for nonempty records by proving bounds through exact
positional reads, retaining overflow, empty-record bounds and SHA256 checks.
It does not cache file size or change writes, publication, durability or GC locks.
See [protocol](../../research/p03-gate/CANDIDATE.md),
[report](../../research/p03-gate/REPORT.md) and [audit](../../research/p03-gate/summary.json).

Recorded adapter decision: {s['decision']}. {numbers}.
Both hosts retain all diagnostics, warmups, boundary/crash/lifetime checks and
three-block paired full-read/lifecycle measurements. O3/fat LTO/native CPU and
SSD E:/E:-backed ext4 remain in use. Cold warmups are not warm-threshold passes.

This8-byte-key/48-byte-locator adapter result does not qualify shared256-bit
CAS/AC at100M or owner-complete ByteBudget. Full G2/G0 remain open. Next mandatory
work is the ownership/admission and cancel/GC proof in the minimum composition,
then coherent source/causal execution and language/telemetry/component decisions.
Native Mac/ARM remains owner-deferred. No output base is introduced; CAS-only
artifacts and default local AC remain unchanged.
'''
write(p,t)
banner = f'> Новый этап: [P03 full-read gate и закрытие M0](p03-gate/REPORT.md), RFC v0.35. {numbers}. Решение: {s["decision"]}. Namespace tuning отложен; G3 generalized reuse имеет явное DEFER. Полные G2/G0 открыты.\n\n'
for name in ['research/REPORT.md','research/M0-GATES.md']:
    p = ROOT / name
    t = p.read_text(encoding='utf-8')
    if name.endswith('M0-GATES.md'):
        t = t.replace('> Актуальный эксперимент:', '> Предыдущий эксперимент:')
        t = t.replace('Первый обязательный\nпробел — Windows P03: полные point reads ниже 100k/s. Выполняется\n[диагностика](p03-gate/PROTOCOL.md) с неизменными порогами, проверкой всех байтов\nи контрольным RocksDB.', 'P03 adapter follow-up завершён:\n[результат](p03-gate/REPORT.md) с исходными порогами и RocksDB control: '+s['decision']+'.\nСледующий обязательный пакет — ownership/admission/cancel/GC в минимальной композиции.')
    write(p,banner+t)
p = ROOT / 'README.md'
t = p.read_text(encoding='utf-8').replace('[Adapted RFC v0.34,','[Adapted RFC v0.35,',1)
needle = '## M0 research branch — 2026-12-05\n\n'
assert needle in t
write(p,t.replace(needle,needle+'- [P03 full-read gate: performance, memory and recovery](research/p03-gate/REPORT.md), [M0 closure plan](research/m0-closure/PLAN.md)\n',1))
p = ROOT / 'research/g2suite/ACCEPTANCE.md'
write(p,f'> Последующий обязательный P03 follow-up: [отчёт](../p03-gate/REPORT.md), RFC v0.35. {numbers}. {s["decision"]}; профиль warmed OS-cache, не полная CAS256/G2 квалификация.\n\n'+p.read_text(encoding='utf-8'))
p = ROOT / 'research/g2suite/ADR-002.md'
t = p.read_text(encoding='utf-8').replace('Windows≥100k uniform full reads/s не достигнут.', 'В исходной серии Windows≥100k uniform full reads/s не был достигнут; актуальный follow-up приведён ниже.')
write(p,t+f'\n## P03 follow-up v0.35\n\n[Парный прогон](../p03-gate/REPORT.md): {numbers}. Решение: {s["decision"]}.\nРезультат относится к заданному warmed adapter профилю; новая shared256-bit схема\nи owner-complete memory accounting требуют отдельной композиционной проверки.\n')
p = ROOT / 'research/m0-closure/PLAN.md'
t = p.read_text(encoding='utf-8').replace('Current first work: [P03 read gate](../p03-gate/PROTOCOL.md).',f'P03 follow-up completed: [report](../p03-gate/REPORT.md), `{s["decision"]}`.\nNext: priority2 ownership/admission and cancel/GC in the minimal composition.\nG3 generalized reuse has an explicit [scope deferral](DECISIONS.md).')
t = t.replace('Resolve recorded Windows <100k full reads/s with matched SQLite/Rocks controls, full byte/checksum oracle, memory and lifecycle; preserve unsuccessful arms.',f'Follow-up completed: `{s["decision"]}`; see [measured adapter scope](../p03-gate/REPORT.md). Shared256-bit CAS scale remains a separate bridge; no blanket G2 pass.')
write(p,t)
p = ROOT / 'research/m0-closure/DECISIONS.md'
write(p,p.read_text(encoding='utf-8').replace('../REPORT.md#покрытие-p00p16','../REPORT.md'))
if adopt:
    p = ROOT / 'research/g2suite/native/src/storage.rs'
    assert hashlib.sha256(p.read_bytes()).hexdigest() == 'a97244ca5d6135ac34afbb85371212ed06cfcfcc074b469011b6797af5e70976'
    import zipfile
    with zipfile.ZipFile(HERE / 'evidence/windows.zip') as z:
        data = z.read('build-pg1/source/src/storage.rs')
    p.write_bytes(data)
print(json.dumps(dict(rfc='v0.35',decision=s['decision'],promoted_native_read_path=adopt)))
