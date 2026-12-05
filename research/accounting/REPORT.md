# Native ByteBudget, decoded records и оптимизация компиляции

Дата: 2026-12-05. Ветка: `poc/m0-benchmarks-20261205`.

Завершен следующий нативный этап M0: учет собственных декодированных записей,
admission до чтения payload, ограниченный кеш с вытеснением, восстановление
владельцев при конкурентных producer/consumer/GC. По отдельному указанию владельца
добавлен и проверен профиль **O3 + fat LTO + native CPU**. **Полный M0 не закрыт:**
ограничен явно определенный домен записей, а не весь RSS или память всех процессов.
Предыдущий [нативный этап](../slice/REPORT.md) и [P00–P16](../REPORT.md) сохранены.

Дополнительные флаги дали небольшой эффект на длительность этого IO-heavy цикла:
попарная медиана perf/release — около 0.988 на Windows и 1.003 в WSL. Устойчивое
ускорение времени исполнения этим опытом не установлено. Уменьшились размер binary
и наблюдаемый peak процесса. Ограниченный кеш снижает память ценой повторных чтений;
эти два результата не смешиваются в вывод об ускорении.

## Реализация и граница учета

[ByteBudget](../native/src/slice/budget.rs) переносит контракт SkyWalker:
try-acquire до работы, единый authority для дочерних бюджетов, запрет новых
резерваций после закрытия родителя, отложенный возврат кредита пока живы дети,
идемпотентный close и уведомление об изменении с атомарной подпиской. Уведомление
не является резервацией и не гарантирует FIFO. Общий scheduler не реализован.

[Новый consumer](../native/src/slice/accounted.rs) работает с прежними типами
immutable records и получает прежний durable root lease. Перед чтением BLOB он
читает только kind/length и резервирует workspace: для типизированного JSON
`64 * data_len + 4 * refs_len + 4096`, для module/blob коэффициент data равен 1.
Это консервативная модель конкретного декодера. Она сверяется с фактической
owned capacity; временные внутренние аллокации serde отдельно не инструментированы.
Из нее не следует общий allocator/RSS bound.

Retained charge равен `size_of(Data)` плюс фактические capacity всех принадлежащих
ему String/Vec. Нет непрозрачного удерживаемого serde_json::Value/BTreeMap.
Data размещен в отдельном Box: Box и его буферы уничтожаются до возврата кредита.
После уничтожения staging/scratch излишек резервации возвращается; оставшаяся
резервация передается дочернему владельцу записи. Родитель закрывается, но кредит
сохраняется до уничтожения последнего Arc с записью. Arc/lease control blocks
явно находятся вне decoded-домена.

Кеш имеет 64 фиксированных слота, их память учтена. Вытесняются только записи без
внешних живых handles. Цель resident cache — 128 KiB; закрепленные активные записи
могут превышать эту цель. Жесткий admission limit данного домена — 8 MiB **на
consumer**, не на машину. При нехватке доступного кредита consumer вытесняет
незакрепленные записи или возвращает ошибку, а не ждет, удерживая ресурсы.
Provider manifest пишется потоково; все application files сохраняют прежние bytes,
порядок provider/depsets и sync_all.

Вне этого домена: SQLite C allocations/cache, allocator overhead, стеки, Arc/lease
bookkeeping, control/diagnostic/path objects, root-acquisition gateway, producer
и Starlark runtime, observer. Их стоимость отражается в OS CPU/peak, но не закрыта
единым budget. Подробный [ledger](CLOSURE.md) различает decoded bytes, резерв и RSS.

## Проверки

Финальные perf-прогоны: [Windows](results/windows-perf-check-v1/check.json),
[WSL](results/wsl-perf-check-v1/check.json). На каждой ОС прошли **7 unit-тестов и
35 black-box групп**: прежняя 21 группа плюс 14 новых. Unit workload включает
8 потоков × 1 000 резерваций с общим authority, вложенных живых владельцев,
запрет admission после закрытия родителя и пропущенное ранее освобождение.

Новые black-box проверки: 8 целей против реального Bazel oracle; отказ до payload
при бюджете 4096 bytes; tiny-cache eviction без изменения результата; повреждение
blob; ошибка output; полный census 11 семейств; сценарий живых декодированных
владельцев. Во всех успешных/проверенных error cleanup доменный used возвращается
к нулю, durable lease не утекает. Source API attempts у consumer равен нулю.
Независимый syscall sandbox/trace по-прежнему не заявлен.

В конкурентном сценарии два consumer останавливаются, уже удерживая декодированные
artifact/blob. После unbind один процесс убивается; GC снимает ровно его lease и
сохраняет граф для второго. Затем 4 независимых producer с разными edits и
8 процессов GC работают рядом с материализацией оставшегося consumer. Provider
и все output bytes совпадают с Bazel. После удаления новых bindings и завершения
consumer финальные records/edges/bindings/leases равны нулю. Это конечные трассы,
не исчерпывающий перебор interleavings.

Самопроверка выявила два ownership-нюанса до замеров: inline allocation Arc
освобождался позже lease field — Data вынесен в Box; unlink orphan lock мог
соревноваться с нормальным release — NotFound теперь допускается только после
удаления lease или доказательства orphan. Отсутствие lock при живой durable lease
по-прежнему останавливает GC. Прежние успешные v1 receipts сохранены, затем обе
ОС заново прошли v2 на окончательной структуре владения.

Linux rustc 1.94.0 упал в annotate_snippets при форматировании dead_code warning.
Unit-тесты до этого прошли. Для Linux leaf binary применен `-A dead_code`; типизация,
оптимизация и runtime checks не отключались. Полный ICE и успешный повтор сохранены
в [журнале](../activity/actions.jsonl). После этого perf-код также прошел все проверки.

## Оптимизационный профиль

Исходный release уже использовал O3. Новый [profile.perf](../native/Cargo.toml):
opt-level=3, fat LTO, codegen-units=1, incremental=false, debug=false,
strip=debuginfo, panic=abort. [Рецепт сборки](build_perf.py) добавляет Rust
`-C target-cpu=native`; C-код собирается MSVC `/O2 /Ob3 /arch:AVX2` на Windows и
GCC `-O3 -march=native -mtune=native` в WSL. Доступность AVX2 подтверждена компилятором.
Это сборки под текущий CPU. LTO охватывает Rust crates; cross-language LTO и PGO
не выполнялись. Fast-math и несовместимые флаги не добавлялись.

Rust 1.94.0 / LLVM 21.1.8, Cargo.lock unchanged. Cargo unit harness использует unwind,
а actual perf CLI — abort; black-box проверки запускали именно CLI. Result-based
cleanup и recovery после смерти процесса проходят. Перечень флагов и toolchain
сохранен в build receipts. `rustc --print cfg` в них — отдельный CPU probe, а не
вывод cfg профиля сборки.

Выбор согласован с официальными описаниями [Cargo profiles](https://doc.rust-lang.org/cargo/reference/profiles.html),
[rustc codegen options](https://doc.rust-lang.org/rustc/codegen-options/index.html),
[MSVC /Ob3](https://learn.microsoft.com/en-us/cpp/build/reference/ob-inline-function-expansion?view=msvc-170)
и [MSVC /O2](https://learn.microsoft.com/en-us/cpp/build/reference/o-options-optimize-code).
Включение флагов само по себе не доказывает ускорение; ниже приведен отдельный тест.

## Производительность и память

Один компьютер, Windows NTFS / WSL2 ext4; 1 000 файлов × 256 bytes, 2 000
materialized files с sync_all. 10 пар на ОС, чередование порядка; fresh process
и output каждый раз. OS cache не очищался. Producer, oracle, подготовка fixture и
post-run verification вне consumer-интервала. Spawn→exit включает SQL, admission,
integrity, decode, copies, release, serialization, ACK и выход. OS CPU и peak
снимаются прежним [Runner](../slice/measure.py); observer costs сохранены отдельно.
Peak наблюдается перед ACK; короткий участок shutdown после него не входит.
Windows CPU квантован. p95 при n=10 — максимум выборки, не квалификация tail latency.

### Прежний и bounded consumer в оптимизированной сборке

| ОС / режим | Wall ms p50 / p95 | OS CPU ms p50 / p95 | Peak MiB p50 / p95 |
|---|---:|---:|---:|
| windows / existing | 1838.204 / 1862.652 | 742.188 / 906.250 | 12.824 / 12.840 |
| windows / bounded | 1997.693 / 2008.526 | 835.938 / 1078.125 | 7.850 / 7.879 |
| wsl / existing | 2178.616 / 2203.005 | 176.818 / 181.448 | 12.250 / 12.250 |
| wsl / bounded | 2263.897 / 2282.988 | 248.493 / 251.593 | 7.750 / 8.000 |

Это сравнение целых consumer: bounded пишет provider.json на диск, existing
выдает полный provider/digest JSON в stdout. Application bytes одинаковы, но
wire/output representation различается. Нельзя приписывать всю разницу только
ByteBudget или только декодеру. [Windows raw](results/windows-perf-bench-v1/benchmark.json),
[WSL raw](results/wsl-perf-bench-v1/benchmark.json).

Контрольные пары release, сохраненные до просьбы включить дополнительные флаги:

| ОС / режим | Wall ms p50 / p95 | OS CPU ms p50 / p95 | Peak MiB p50 / p95 |
|---|---:|---:|---:|
| windows / existing | 1856.549 / 1871.320 | 781.250 / 875.000 | 13.363 / 13.375 |
| windows / bounded | 2015.520 / 2034.660 | 906.250 / 984.375 | 8.357 / 8.379 |
| wsl / existing | 2179.670 / 2188.171 | 179.354 / 181.688 | 13.750 / 14.000 |
| wsl / bounded | 2247.345 / 2268.536 | 252.475 / 258.240 | 9.250 / 9.500 |

### Одинаковый bounded consumer: release против perf

| ОС / режим | Wall ms p50 / p95 | OS CPU ms p50 / p95 | Peak MiB p50 / p95 |
|---|---:|---:|---:|
| windows / release | 2078.683 / 2766.580 | 906.250 / 1046.875 | 8.379 / 8.391 |
| windows / perf | 2037.160 / 2648.133 | 882.812 / 1062.500 | 7.875 / 7.891 |
| wsl / release | 2257.961 / 2459.764 | 252.364 / 257.525 | 9.375 / 9.500 |
| wsl / perf | 2264.660 / 2466.600 | 248.980 / 255.161 | 7.750 / 7.750 |

В этом отдельном опыте native .rs исходники byte-identical; оба binary прошли
проверки. Профили чередуются на одной sealed DB с одинаковым output протоколом.
[Windows compiler pairs](results/windows-compiler-pairs-v1/comparison.json),
[WSL compiler pairs](results/wsl-compiler-pairs-v1/comparison.json).
Медиана попарного wall ratio perf/release: Windows
0.9879, WSL
1.0026.
Значение меньше 1 означает меньший wall в этом наборе. CPU, память и wall следует
читать раздельно: FS/sync_all остаются существенной частью стоимости. Это оценка
конкретного профиля, не доказательство глобально оптимальной комбинации флагов.

Размер binary release → perf: Windows
9347072 →
6988800 bytes; WSL
84716416 →
9688056 bytes. Часть снижения
объясняется удалением debuginfo; это не равнозначно сокращению исполняемого кода.

Учетный peak bounded consumer: Windows
5921215 bytes, WSL
5921215 bytes при лимите 8 388 608.
После завершения used=0. В текущем последовательном обходе кеш дает 0 hits,
4 010 payload reads и 3 946 evictions: малый resident set требует повторных чтений.
Это явный обмен памяти на работу; скорость не объявляется улучшенной только из-за
меньшего RSS. Census перечисляет 2 081 уникальную запись всех 11 семейств.

## Аудит, воспроизведение и следующий незакрытый блок

[Протокол](PROTOCOL.md), [отдельный протокол флагов](OPTIMIZATION-PROTOCOL.md),
[raw/summary](results/summary.json), [проверка доказательств](verify.py),
[replay](REPLAY.md), [append-only журнал](../activity/actions.jsonl).
Сохранены control и perf: суммарно 40 design pairs + 20 compiler pairs,
120 измеренных fresh consumer процессов. Реальные исходники, binary/oracle/input
hashes и subprocess receipts включены; итоговые commit/push receipts внешние по
отношению к удостоверяемому commit.

Остаются: allocator-level проверка transient scratch bound, учет исключенных
SQLite/runtime/control domains, общий budget нескольких workers, larger-than-cache
нативные графы, scheduler/fairness/cancellation API, более широкий Bazel/provider
контракт и G0–G6. Текущий census — offline diagnostic при сохраненном binding,
не snapshot API поверх одновременно меняющейся DB. Mac/ARM отложены владельцем.
Следующий полезный шаг — замкнуть SQLite/decoder scratch accounting и проверить
ограничение на существенно большем графе, сохранив этот oracle/lifetime контракт.
