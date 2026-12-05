"""Render audited parent-death and generation replay evidence."""
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
s=json.loads((HERE/'results/summary.json').read_text(encoding='utf-8'));assert s['status']=='pass'
timing=[];stops=[]
for host,value in s['hosts'].items():
    t=value['timing'];left=t['legacy'];right=t['protected'];ratio=t['paired_ratio']['median']
    timing.append(f"| {host} | {left['median']:.3f} | {left['min']:.3f}–{left['max']:.3f} | {right['median']:.3f} | {right['min']:.3f}–{right['max']:.3f} | {ratio:.4f} | {(ratio-1)*100:+.2f}% |")
    c=value['correctness'];d=c['stop_observation_ms'];stops.append(f"| {host} | {c['protected_kills']} | {c['protected_children']} | {d['median']:.3f} | {d['min']:.3f}–{d['max']:.3f} |")
timing='\n'.join(timing);stops='\n'.join(stops)
text=f'''# Гибель supervisor: завершение workers и безопасный повтор очереди

Дата: 2026-12-05. Windows x86_64/NTFS и WSL2 x86_64/ext4 на одной физической машине.
Добавлен opt-in `--recover-state DIR`: механизм ОС завершает доверенные leaf workers при гибели supervisor, а независимая блокировка поколения не допускает новый учет памяти поверх старых владельцев. Старый режим остается доступен для сравнения.

## Причинная проверка

Старые бинарники из worker v0.12 использованы как положительный контроль: после принудительного завершения supervisor на обеих ОС остались живые workers. Harness явно завершил только эти контрольные дочерние процессы. Контроль подтверждает исходный пробел.

Новая версия проверена в четырех точках отдельной lifecycle-probe сборки: parent-before-spawn, parent-after-spawn, worker-before-generation-join и worker-after-generation-join. Дополнительно на каждой ОС трижды завершен обычный supervisor во время реальной выдачи файлов. В защищенных успешных сценариях harness **не посылал kill детям**. Все 22 наблюдаемых дочерних процесса прекратили выполнение. Точка до spawn не создает детей.

| ОС | Protected parent kills | Наблюдаемых детей | Медиана stop observation, мс | Min–max, мс |
|---|---:|---:|---:|---:|
{stops}

Наблюдения включают kill/wait родителя и polling статуса детей, в том числе случай без созданных детей. Это **не гарантия времени завершения**. Linux zombie считается завершенным и не исполняющим код; умерший родитель его не reap-нул. Истинная граница повторного admission задается файловой блокировкой владельцев, а не PID или этим таймером.

После каждого контрольного/аварийного запуска выполнены GC, проверка durable leases=0 и полный повтор очереди с тем же каталогом состояния, но новыми output-путями. Старые частичные файлы сохранены. Поколение последовательно увеличивается; устаревшие workers отклоняются до Store/ByteBudget admission.

## Корректность и независимый аудит

- 7 supervisor + 14 worker native unit tests на каждой ОС; прежние инварианты ByteBudget сохранены.
- **66 batch-сценариев**: по 33 на ОС, включая прежнюю матрицу лимитов/ошибок, восемь полных replay после control/fault, второй активный координатор, generation fence и поврежденный счетчик.
- **6 прямых отказов worker**: устаревшее поколение и каждая из неполных пар generation-флагов. Ни один не создал указанную тестовую базу.
- Независимый shared-lock удерживался минимум 200 мс: новый supervisor не выдавал ни одного события admission; после освобождения продолжил работу. Второй координатор был отклонен.
- 106 успешных correctness-workers и 80 timed-workers выдали по 2 000 файлов. Provider/байты сверены с прежним фактическим Bazel 9.3.3 oracle и повторно прочитаны host-local аудитором: **372 000 файлов**.
- Аудитор выполнил **{s['audit_checks']}** проверок raw parent/child events, identity/marker, build/source hashes, поколений, лимитов, результатов и статистики. [Машиночитаемая сводка](results/summary.json).

## Стоимость защиты при одинаковом бюджете

Пять чередующихся пар на ОС, обычные O3-бинарники, одинаковые четыре задачи, record=2 + SQLite=2 МиБ на worker и общий лимит **8 МиБ**, максимум два живых worker. Windows и WSL измерены последовательно после correctness/audit, без параллельных сборок или проверок. Всего 20 batches/80 workers. Проверки output вынесены за таймер.

| ОС | Legacy median, с | Legacy min–max, с | Protected median, с | Protected min–max, с | Медиана парного отношения | Изменение |
|---|---:|---:|---:|---:|---:|---:|
{timing}

Это описательная статистика одной машины и пяти пар; все замеры сохранены. Разница wall не является изолированной оценкой CPU-расходов, доказательством бесплатной защиты или ускорения всего движка. RSS/CPU в этой серии не измерялись. Batch wall включает запуск, ожидание, события, создание состояния и fsync счетчика. В WSL workload/state лежат на ext4, request/raw logs — в checkout на `/mnt/c`; эта стоимость включена. Длительности монотонные, UTC используется только в журнале действий.

## Реализация и границы

На Windows supervisor до spawn входит в закрытый для наследования handle частного Job Object с kill-on-close; членство детей наследуется ОС. На нормальном выходе флаг снимается только после reap всех прямых leaf workers. В WSL pre_exec устанавливает SIGKILL при смерти родителя и повторно проверяет его PID. Эти механизмы сопровождаются отдельной shared/exclusive блокировкой generation, которую каждый worker захватывает до открытия SQLite и держит до завершения своего run. Условия ОС и владение подробно разобраны в [closure](CLOSURE.md).

State — доверенный локальный каталог; его нельзя удалять/подменять, пока есть участники. Поврежденные/оборванные метаданные отказывают закрыто; ремонта нет. Windows nested-job ограничения среды могут привести к отказу setup; в текущей среде проверка прошла. Linux-квалификация относится к прямым leaf процессам без смены credentials/privileged exec, не к произвольному дереву потомков.

Восстановление — **полный повтор очереди по запросу вызывающего кода**, не автоматическое продолжение с checkpoints. Сохранение прогресса задач, exactly-once actions, host/power-loss recovery, общий лимит независимых state-каталогов и полный RSS не реализованы. ByteBudget по-прежнему покрывает зарезервированные record/SQLite доли; parent/control/state/runtime/stack/allocator/OS расходы исключены.

## Сохраненный сбой сборки

Первая WSL-сборка получила внутренний panic Rust 1.94 в `check_mod_deathness` при рендеринге предупреждения о неиспользуемой половине общего модуля. Backtrace и v1 snapshot сохранены. Добавлен локальный `allow(dead_code)` для этого модуля; O3, fat LTO, codegen-units=1, native CPU, panic=abort и C-флаги GCC O3/native либо MSVC O2/Ob3/AVX2 не снижались. Свежие v2 сборки и unit suites прошли на обеих ОС. Диагностические lifecycle-probe и normal бинарники имеют отдельные hashes; probe не участвовал в timing.

**Решение:** принять opt-in защиту прямых доверенных workers и generation-fenced full replay как проверенный PoC. Следующий этап требует исполняемых actions и устойчивого состояния задач общего планировщика. **M0/G0–G6 остаются открыты**, как и native scale, полная source/repository closure и отложенные Mac/ARM.

[Протокол](PROTOCOL.md) · [Closure](CLOSURE.md) · [Повторный запуск](REPLAY.md) · [RFC v0.13](../../docs/architecture/RFC-001.md) · [Журнал](../activity/actions.jsonl)
'''
(HERE/'REPORT.md').write_text(text,encoding='utf-8',newline='\n');print(json.dumps({'report':str(HERE/'REPORT.md'),'audit_checks':s['audit_checks']}))
