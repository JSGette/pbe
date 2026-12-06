> Новый этап: [CAS256 до100M и миллионные графы](cas-scale/REPORT.md), RFC v0.37. windows: max RSS growth 0.175%, 100M full reads min 93733/s (FAIL against100k/s); wsl: max RSS growth 1.852%, 100M full reads min 234069/s (PASS against100k/s). Ограниченный P05 scale bridge завершён; полный G2/G0 открыт.

> Новый этап: [общий бюджет CAS/AC/evaluator](budget/REPORT.md), RFC v0.36. b4: 10k интегрированных schedules на ОС, четыре RAM-профиля, same-process failure/retry, 320 итоговых измерений. Квалифицирован конечный admission; полный G2/G0 открыт.

> Новый этап: [P03 full-read gate и закрытие M0](p03-gate/REPORT.md), RFC v0.35. windows: 105982 full reads/s, 151.12MiB max RSS; wsl: 277593 full reads/s, 147.00MiB max RSS. Решение: adopt-pg1-adapter. Namespace tuning отложен; G3 generalized reuse имеет явное DEFER. Полные G2/G0 открыты.

> Предыдущий эксперимент: [проверка каноничности при декодировании](namespace-lookup/REPORT.md), RFC v0.34.
> 120 диагностических + 1200 основных замеров; 170 новых qualification cases, 20508 differential checks, 60 полных аудитов.
> Решение: adopt-local-canonical-decoder. n6a остаётся общим базовым форматом. Полные G1/G2/M0 открыты.

> Предыдущий эксперимент: [широкое сравнение n6a/n11a до 10M записей](namespace-format/REPORT.md), RFC v0.33.
> 800 новых замеров, 314 повторно использованных qualification records, 88 полных аудитов и 4 проверки несовместимости.
> Решение: retain-n6a-default-n11a-qualified-candidate. windows: deep-edit p95 21.953 ms (<=25 ms: True); wsl: deep-edit p95 22.018 ms (<=25 ms: True). Полные G1/G2/M0 открыты.

> Предыдущий эксперимент: [переиспользование проверки общих компонентов пути](namespace-prefix/REPORT.md), RFC v0.32.
> 640 замеров, 340 новых и 340 повторно использованных qualification cases,
> 160 проверок декодера и 40 полных аудитов Windows/WSL.
> На каждой ОС: 227073 перехода + 2046 путей лестницы; ответы и ошибки совпали.
> windows: deep-edit p95 45.982 ms (<=25 ms: False); wsl: deep-edit p95 15.064 ms (<=25 ms: True). Решение: adopt-local-prefix-validation. Полные G1/G2/M0 открыты.

# M0: приемка и оставшаяся работа

Состояние на 2026-12-05. **M0 не завершен; G0 остается NO-GO.**
Основание — [исходный RFC v0.4](../docs/architecture/sources/RFC-001-v0.4.pdf),
§15.8 (ворота приемки) и §16 (границы этапов), с явными
[изменениями владельца](../docs/architecture/RFC-001.md).

M0 — исследование с минимальными одноразовыми PoC, проверкой гипотез и
выбором компонентов. Production-реализация SourceFs и evaluator относится
к M1/M2. Наличие ограничений у экспериментального кода само по себе не
означает, что их все нужно устранить до конца M0. Но непроверенный
обязательный критерий нельзя заменить успешным соседним экспериментом.

Все P00–P16 имеют первоначальный диагностический результат на Windows и
WSL. Это не 17 закрытых критериев приемки. Последующие эксперименты
проверили реальные Rust/Starlark/SQLite пути, сравнение с Bazel,
учет памяти, процессы и восстановление, CAS/AC и снимки исходников.
Ни один пакет ниже не объявлен полностью пройденным.

Предыдущий завершённый эксперимент: [WAL/checkpoint](checkpoint/REPORT.md),
RFC v0.29. 530 измерений, 336 qualification records и 28 полных аудитов
Windows/WSL; cp1 сокращает checkpoint с проверкой запаса WAL до записи pack.
Цена — больший ограниченный WAL. cp1 ускорил Windows bulk, но ухудшил WSL
bulk/tail median; общий baseline сохраняет cp0. cp2 улучшил Windows tail p95.
CAS-ID и формат совместимы, FULL сохранён. Это квалификация отдельной
политики publish; целевая композиция, deep-tree 25 мс и полные G1/G2 ещё открыты.

Предыдущий завершённый эксперимент: [namespace reference pages](namespace-refs/REPORT.md),
RFC v0.30. 1020 измерений, 464 qualification records и 132 полных аудита Windows/WSL.
n9a устраняет глубокую цепочку из-за 64 direct blob refs: 2046 entries помещаются
в один leaf + 16 ref pages. Полностью измерены edit/lookup/RSS и новый формат;
структурный выигрыш не заменяет 25 мс gate. Совместимый n6a сохранён базовым; n9a не принят общим форматом.
Полные G1/G2/M0 остаются открытыми.

Последний завершённый эксперимент: [декодирование и проверка имён](namespace-decode/REPORT.md),
RFC v0.31. 680 замеров, 510 новых qualification cases и 170 reused cases,
42 полных аудита; 951581 имя на каждой ОС проверено старой и новой функцией.
Выделение uppercase String устранено без изменения правил и CAS-ID.
Сравнение непрофилированных n9a/n10a и стоимость таймеров приведены отдельно.
Оптимизация проверки имён принята локально; выбор общего disk format и полные
G1/G2/M0 остаются открытыми.

## Ворота

| Пакет | Текущие доказательства | Что нужно для закрытия |
|---|---|---|
| G1 / P01–P02 | [s3 ingress/edits](capture/REPORT.md), [n3 paged namespace](namespace/REPORT.md): фактически сохранённые10k/1M/10M entries, bounded iterative pages, same-root oracle, seek/replay,42 qualification records и1591 timing samples/host;1000 snapshots,8/16 readers, faults/quota, matched durable controls. | [n4/n5 paired study](namespace-opt/REPORT.md): ещё240 samples и103 qualification records/host; группировка и совместимый ID уменьшают время и промежуточный мусор, но увеличивают batch RSS. [Codec/tail study](namespace-layout/REPORT.md): сжатие и крупные листья помогают shared-content деревьям, но unique-content depth1024 остаётся контрпримером; [n9a reference pages](namespace-refs/REPORT.md) устранили цепочку (1 leaf + 16 ref pages), но p95 глубокой правки остаётся выше 25 мс и lookup регрессирует. n6a сохранён базовым; [Decode study](namespace-decode/REPORT.md) выделил проверку путей (~89% lookup) и квалифицировал n10a без аллокаций в name_valid; остаточная задержка и полная семантика ещё требуют работы. [Prefix study](namespace-prefix/REPORT.md): windows: deep-edit p95 45.982 ms (<=25 ms: False); wsl: deep-edit p95 15.064 ms (<=25 ms: True). [Широкая матрица n6a/n11a](namespace-format/REPORT.md) завершена; решение: retain-n6a-default-n11a-qualified-candidate. Порог 25 мс сохранён. Полный parent/traversal/BUILD/overlay контракт, source provenance/cooperating ingress и capability matrix остаются открытыми. Два равных live scan могут принять несуществовавшее целое дерево. CAS edits не являются автоматическим capture workspace; native Mac/ARM отложены. G1 не pass. |
| G2 / P03–P05 | [Native campaign](g2suite/REPORT.md): SQLite/RocksDB+packs до100M и [ADR-002](g2suite/ADR-002.md); sparse inventory1M→100M, demanded1M graphs,10M edges, отмена и I/O workers. [P04 readpath](readpath/REPORT.md): короткий reader guard, depth1M/unrelated100M, selective chunks и guest cold. [Квоты/retention](quota/REPORT.md): общий учёт packs, metadata reserve, resumable relocation, crash-tail recovery, Q16/32/64MiB и 19+1 групп на хост. | [Карта приемки](g2suite/ACCEPTANCE.md). [P03 pg1](p03-gate/REPORT.md) достиг ≥100k full uniform reads/s на Windows/WSL в зафиксированном warmed adapter профиле; это не квалификация CAS256. Старый durable P04 baseline сохраняет latency miss; новый readpath требует композиционного доказательства. [Минимальная CAS/AC/evaluator композиция](composition/REPORT.md) теперь проверена: canonical256-bit IDs/bindings/edges, один каталог и metadata arena,35 групп correctness на хост, exact bypass и100k unrelated. [sc2 scale bridge](cas-scale/REPORT.md) квалифицировал actual CAS256 inventory1M→100M и миллионные chain/fanout/fanin при512MiB; RSS growth≤10% на обеих ОС. Windows full-read при100M остаётся ниже100k/s. Окончательный disk format, полная composition/fairness и менее расточительный reserve ещё открыты. Owner-complete ByteBudget, полный cold/device/power-loss scope и полная M0 composition открыты. Лимит logical file lengths не является квотой физического тома. G2 не pass. |
| G3 / P06, P11 | Модель dependency capture/reuse и независимые randomized schedules; локальные точные попадания AC | **DEFER обобщённого cross-context/remote metadata reuse**, разрешённый §15.8 исходного RFC. [Мотивировка и узкий объём](m0-closure/DECISIONS.md): экономика на настоящей rule family не доказана; локальный AC/exact reuse сохраняются. Это явное решение, не performance PASS; обязательства G4 остаются. |
| G4 / P07–P08 | Причинные probes; [ограниченные процессы](workers/REPORT.md), [смерть supervisor и fencing](recovery/REPORT.md), [нативные действия/CAS/AC](actions/REPORT.md), реальные Bazel-оракулы. [e3](execution/REPORT.md): snapshot → trusted child → atomic action AC → fresh consumer в общем CAS/arena; dependency causality, cancel/error/timeout, crash/retry, runtime identity, corruption и held-reader/GC | Общий phase-free interpreter и доказательство discovery/execution overlap; claims/errors/effects, независимые producers/cancel и fairness на требуемом масштабе; применимые execution/REAPI и recovery cases. Finite coordinator и встроенный bootstrap tool не доказывают произвольный compiler backend. Учитывать измененную владельцем модель артефактов. |
| G5 / P09, P00, P10 | Реальный Starlark и finite filegroup; начальные OTLP/telemetry receipts; [Bazel comparison](bazel-comparison/REPORT.md) | Полный unsupported-API manifest/решение по dialect, lossless compatibility projection и заданные бюджеты/нагрузка инструментирования. Небольшой filegroup не доказывает произвольные Bazel rules. |
| G6 / P13–P16, расширенный P09 | Dependency ledger, исходные сравнительные probes, O3/LTO, последующий native accounting | Полный component adopt/retain/defer с tuned controls, интеграционными receipts и критериями §10.9.4. Сохранить зрелый reference backend допустимо; пропустить измерение/решение — нет. |
| G0 / P12 + stress | Часть вертикальных native сценариев и конечных randomized моделей | G1/G2/G4/G5/G6 pass; G3 pass или мотивированное defer; composition, применимые S01–S20, ADR/риски и review. Пока не выполнено. |

## Порядок завершения

1. Конечный G2/P05 scale bridge [завершён](cas-scale/REPORT.md); Windows CAS256 full-read miss остаётся явным критерием. Оставшиеся G2 доказательства согласовать с G1/G4 composition, не повторяя завершённые масштабные серии. Использовать
   существующие native пути и минимальные синтетические probes. Отрицательные
   результаты влияют на решение по архитектуре, а не скрываются оптимизацией
   порога после измерений.
2. Продолжить G1/G4 на [проверенной конечной композиции](execution/REPORT.md)
   source snapshot → action → CAS/AC → fresh consumer. [Пакетный ingress и явные
   CAS edits](capture/REPORT.md) и [paged scale](namespace/REPORT.md) и [same-format optimization](namespace-opt/REPORT.md) проверены; проверка общих префиксов [завершена](namespace-prefix/REPORT.md); широкое сравнение n6a/n11a [завершено](namespace-format/REPORT.md); далее полный SourceFs,
   надёжный source ingress и полная capability matrix, discovery/execution
   overlap, claims/errors/effects и независимая отмена в требуемом объёме.
3. Завершить решения G5/G6 и явное решение G3. У каждого применимого пункта
   S01–S20 должны быть receipt и вывод; у неприменимого — обоснование.
4. Зафиксировать состав композиции и протокол S14: 1k/10k последовательных
   edits/builds, периодические большие сборки/GC и наблюдение за накоплением
   ресурсов. Исходный S14 оговаривает ≥24h soak условием «if resource allowed»;
   объём M0-прогона и ограничения ресурсов фиксируются в evidence/review.
   Минимум 24h обязателен перед заявлением long-lived production stability
   (§15.5). Короткий smoke или только запуск процесса не доказывают сутки.
5. Свести отчет, проверить воспроизводимость и пройти G0 review. Mac/ARM остаются
   отдельным согласованным отложенным пакетом; локальная приемка не заменяет
   полный четырехплатформенный G0 исходного RFC.

## Ограничения интерпретации

CAS и локальный AC включены по умолчанию. Постоянного output base и дерева
артефактов нет. Старое сравнение материализации с Bazel — исторический
эксперимент с указанными границами, не текущая оценка CAS-only execution.
Снимки исходников в CAS задают направление модели, но полный повторный scan
не является доказательством быстрого incremental seal.

Смена диска в раннем P04 исследовании — отдельное условие эксперимента:
Windows NTFS и WSL ext4 находятся на NVMe E:. Результаты не следует
приписывать изменениям алгоритма относительно прежних прогонов на C:.
В том P04 исследовании проверяемый native бинарник уже был собран с O3/LTO
и не менялся. Последующая P03–P05 кампания использует отдельно версионированные
native кандидаты с O3/LTO, включая исправления relocation и cancellation;
старые timings не приписываются новой версии.

Из этой ведомости нельзя честно получить процент готовности или точный ETA:
обязательные пакеты различаются по объему, некоторые гипотезы могут дать
отрицательный результат. Прежняя формулировка о безусловном минимальном
календарном остатке в 24 часа была чрезмерным толкованием RFC, а не изменением
владельца. Исходная условность S14 восстановлена; production stability без
завершённого ≥24h soak не заявляется.

> Новый этап: [пакетные CAS-правки и совместимый fast identity](namespace-opt/REPORT.md), RFC v0.27. Все480 парных замеров и206 qualification case records сохранены. windows depth1024 p95 115.994ms; wsl depth1024 p95 166.814ms. G1/M0 остаются открытыми.

> Новый этап: [форматы namespace и причины хвостов задержек](namespace-layout/REPORT.md), RFC v0.28. 480 samples,348 qualification case records,126 полных аудитов; windows: depth1024 59.922→52.646ms; unique ladder 155.645→744.368ms; wsl: depth1024 72.113→38.608ms; unique ladder 158.311→600.486ms. G1/M0 остаются открытыми.

Предыдущий ограниченный эксперимент (завершён v0.34): Профилировать lookup в flat-unique/10000 (k=0): отдельно измерить чтение пакетов, подготовку ссылок, восстановление записей и каноническую проверку; затем проверить узкий кандидат на том же контрпримере и отрицательных контролях.

Решение владельца после v0.34: дальнейшая оптимизация namespace отложена.
n12a сохранён как квалифицированный локальный decoder; n6a остаётся общей
форматной базой. Амплификация чтения плоских листьев — известное ограничение,
а не дополнительный обязательный gate M0.

Текущий порядок закрытия: [план M0](m0-closure/PLAN.md). P03 adapter follow-up завершён:
[результат](p03-gate/REPORT.md) с исходными порогами и RocksDB control: adopt-pg1-adapter.
Следующий обязательный пакет — ownership/admission/cancel/GC в минимальной композиции. После этого — владение ByteBudget и композиция G2,
coherent source/causal execution G1/G4, решения G3/G5/G6 и финальный G0 review.
