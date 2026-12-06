# G2: общая композиция CAS, локального AC и evaluator

Проверен минимальный native PoC c3 на Windows x86_64 и Linux x86_64 в WSL. CAS, bindings локального AC и дисковые состояния evaluator теперь находятся в одном SQLite-каталоге и делят лимит метаданных. Артефакты и исходные байты хранятся в packs CAS; постоянного output base или дерева результатов нет. Этот этап завершён в границах [протокола](PROTOCOL.md). G2 и M0 целиком не закрыты.

## Что реализовано и переиспользовано

Из v9 переиспользованы pack store, позиционное чтение с SHA-256, reader/GC lock и state machine evaluator; из q4 — общий учёт всех packs, committed-end recovery и возобновляемый перенос. Сохранена исходная canonical identity: SHA-256 от domain tag, типа, длины/байтов данных и упорядоченных ссылок. Индекс теперь использует реальные 32-байтные ключи; ordered edges и bindings публикуются атомарно вместе с locator и committed end. Это не переоценка старых synthetic-key измерений до100M.

Envelope: `PBC1`, kind length u8, data length u64LE, reference count u32LE, UTF-8 kind, data, затем 32-байтные ссылки. Максимум1MiB на запись,64 ссылок,64 байта типа. Binding key: `B || ContextId[32] || label_length_u16BE || label`; значение: admission byte и root[32]. Label ограничен256 байтами. Служебные quota keys находятся в другом пространстве.

Seal один раз читает файл ≤64KiB и создаёт `context → plan → source blob`. После удаления файла miss выполняется только по CAS. Target хранит i64 и ссылку на context. Локальный AC включён по построению. Exact читает binding и target, проверяет тип/identity/context и возвращает значение; SQL authorizer запрещает обращения к остальным таблицам и записи во время lookup. На каждом измеренном exact из pack прочитано63 байта. Это не весь OS I/O процесса: открытие SQLite, библиотек и метаданных учитывается отдельно.

Evaluator работает в том же `index.db`; bridge задаёт typed graph и очищает предыдущую чистую попытку под единственным writer lock. Исходная state machine сохранена; после каждого commit quantum добавлен checkpoint. Сбой означает пересчёт чистой попытки, а не восстановление внешнего эффекта. Результат публикуется только при успешном живом спросе.

Квота Q: metadata reserve M=Q/4; SQLite arena M/4=Q/16; обычные packs ≤(Q−M)/2, maintenance ≤Q−M. Проверены Q32/128/512MiB. Размеры файлов DB/WAL/SHM/locks/policy входят в reserve. Spill отключён, checkpoint обязателен. GC использует дисковый worklist порциями128 IDs; корни включают revoked bindings. Reader держит общий GC gate и реальный locator, не SQL snapshot. Unbind не отзывает уже выданное чтение; logical/physical GC ждут последнего reader.

## Проверки и найденные ошибки

Независимый аудит выполнил **11,417 проверок**. Архивы включают **2,071 ACK-ответов** всех попыток, включая неудачные, плюс интерактивные reader receipts. На каждом хосте финальная основная серия:34 группы /181 вызов; boundary:1 группа /390 вызов; benchmark:454 вызова подготовки/измерений, из них400 exact и20 miss. Итого35 групп корректности на хост.

| Группа | Проверенный результат |
|---|---|
| Sealed source; chain/fanout/hot/branch/failure;1/64 requests | Python independently derives IDs/results; source file deleted before build; errors do not publish target |
| Cancel one/all | One of64 cancellation preserves63 subscribers; all cancellation fences epoch and rejects late completion; no target binding |
| Crash after seed/evaluation, pack write/sync, before/after index commit | No partial binding; committed publication survives; uncommitted tail trimmed; pure retry succeeds |
| Two readers, revoke/unbind, relocation, release/process death | Old locator remains readable from disk; GC deferred until last reader exits; child closure retained; final unbind releases records |
| Revoked owner and relocation faults | Revocation retains transitive closure; interrupted generation start/batch resumes |
| Wrong context/type, corruption, missing root | Explicit error; no alternative result silently published |
| Metadata FULL | Q32 rejects100k demanded plan without result binding; subsequent100-node plan succeeds after attempt reset |
| Scale | 1k/10k demanded chain at Q32/128/512;100k unrelated canonical records; benchmark covers both1k/10k with100k unrelated |
| Pack boundary Q32 |191 sealed64KiB inputs fit; next seal rejects; no partial record set; unbind/GC/relocate/reclaim permits new work |

Ошибки не скрыты: c1 не скомпилировался из-за immutable borrow при установке authorizer; исправлен в c2. Первый Windows fixture записывал CRLF, а независимый oracle ожидал LF: fixture переведён на точные байты, runtime правильно различал разные исходники. В c2 bridge неверно предполагал произвольное значение synthetic WAIT; оригинальный deferred WAIT возвращает1. В c3 source base перенесён в MAP delta, WAIT оставлен1. WSL rustc1.94.0 падал внутри renderer предупреждения dead_code для включённых legacy методов; wrapper подавляет только этот lint, профиль оптимизации сохранён. Все неудачные sources/build/test receipts оставлены.

## Производительность и память

O3, fat LTO,1 codegen unit, target-cpu=native, panic=abort; C/C++ `/O2 /Ob3 /arch:AVX2` на Windows и `-O3 -march=native -mtune=native` в WSL. Данные и сборки на NVMe E:, WSL — ext4 VHDX на E:. Correctness серии могли идти одновременно; их времена не используются как benchmark. Timing серии шли последовательно: сначала Windows, затем WSL, по5 блоков с ротацией fixtures. Каждый exact — новый процесс и новый reader guard.100 samples/fixture; miss —5 samples/fixture. Кеш ОС не сбрасывался.

Lookup включает binding/root/integrity, но не открытие store и захват reader guard. Native включает жизненный цикл store; process wall также включает запуск и ACK observer. p95 — nearest rank, не доверительный интервал. В таблице RSS — OS peak RSS at completion; платформенные определения могут различаться.

| Хост | Unrelated / demand | Exact lookup p95, мс | Exact native p95, мс | Exact process p95, мс | Exact RSS p95, MiB | Miss native median, мс | Miss RSS max, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| windows | 0 / 1000 | 0.0625 | 1.4123 | 6.9855 | 7.57 | 43.71 | 8.15 |
| windows | 0 / 10000 | 0.0617 | 1.3664 | 6.9869 | 7.57 | 335.95 | 8.71 |
| windows | 100000 / 1000 | 0.0677 | 1.3894 | 7.1883 | 7.57 | 42.35 | 8.19 |
| windows | 100000 / 10000 | 0.0702 | 1.4103 | 7.2122 | 7.57 | 335.31 | 8.70 |
| wsl | 0 / 1000 | 0.0287 | 0.8546 | 3.5607 | 13.50 | 124.98 | 13.75 |
| wsl | 0 / 10000 | 0.0306 | 0.8510 | 3.7078 | 13.50 | 930.88 | 14.25 |
| wsl | 100000 / 1000 | 0.0313 | 0.8504 | 3.5719 | 13.50 | 123.16 | 13.75 |
| wsl | 100000 / 10000 | 0.0565 | 0.9132 | 3.8833 | 13.50 | 940.05 | 14.25 |

Наблюдаемый вывод: увеличение demanded chain с1k до10k существенно увеличивает miss, но exact остаётся близким по стоимости в проверенном диапазоне. Это согласуется с SQL census и63-байтным чтением: кеш обходит evaluator и граф.100k посторонних записей не вызвали пропорционального роста exact RSS. Это ограниченное свидетельство, не асимптотическое доказательство. Открытие store и запуск процесса заметно дороже lookup; данные не показывают throughput долгоживущего сервера и не закрывают Windows≥100k full uniform reads/s.

Miss здесь — подготовка/пересчёт синтетического чистого графа, включая очистку предыдущей попытки и частые durable checkpoints. Его стоимость нельзя выдавать за время реальной компиляции или сравнение с Bazel. Отдельного настроенного контроля без checkpoint на каждый quantum в этом этапе нет: поэтому причина разницы Windows/WSL не установлена. Старое [сравнение с Bazel](../bazel-comparison/REPORT.md) сохраняет собственную область применимости.

## Границы и решения

Принять для следующего PoC: canonical CAS envelope и atomic binding publication; exact bypass с запретом SQL-доступа к графу; общий SQLite arena для CAS/evaluator; retained-pack admission и resumable relocation. Сохранить reference backend и закрывать численные gates отдельными измерениями. Это исследовательская схема, не утверждённый окончательный disk format.

Reserve намеренно расточителен: при Q512 metadata arena32MiB, хотя reserve128MiB. Shared quota пока сериализует mutators; tenant fairness и разделяемый owner-complete RAM ByteBudget отсутствуют. Reader gate удерживает весь GC. Состояние evaluator — одна чистая попытка, отсутствуют внешние actions/effects и независимые scheduler writers. Нет filesystem watcher, ABA-proof seal, многофайлового source tree или произвольного Starlark.100M schema qualification не наследуется от старых8-байтных ключей. Нет device-cold/power-loss, Mac/ARM,24h soak или production-stability claim.

Про24 часа уточнена прежняя чрезмерно жёсткая формулировка: исходный S14 требует1k/10k последовательных edits/builds с большими сборками/GC и ≥24h **if resource allowed**; §15.5 требует минимум24h до заявления long-lived production stability. Это восстановление смысла исходного RFC, а не новая уступка владельца. Текущие отдельные короткие процессы не доказывают отсутствие утечек долгоживущего сервиса.

Следующий обязательный шаг — расширить эту композицию на G1/G4 source capture и реальные actions/claims/errors/cancellation, затем применимые S01–S20 и G0 review. Открытые численные G2 thresholds и остальные G1/G3/G4/G5/G6 решения перечислены в [ведомости M0](../M0-GATES.md).

## Воспроизводимость и журнал

[Replay](REPLAY.md), [машинный итог](summary.json), [audit](audit.py), [журнал действий](../activity/actions.jsonl). Архивы содержат точные sources, build profile, ошибки, raw stdout/stderr/ACK, file-length samples, SQL census и OS I/O. Большие DB/packs и binaries остаются на SSD; fixture генераторы воспроизводят их.

- [windows.zip](evidence/windows.zip), SHA-256 `fcc84769676a2f7d52a07c2a87796c98e1176930c827010eedf5805c10ce8b52`; [manifest](evidence/windows-manifest.json); c3 binary SHA-256 `729e1744e5524155891092e9b71f90c87dfd669f1763ed7373cce831564b03cb`.
- [wsl.zip](evidence/wsl.zip), SHA-256 `430346c0559ad3caae9e22cdcd9fca5c1487a64915646081c01c3ccb4d780ad1`; [manifest](evidence/wsl-manifest.json); c3 binary SHA-256 `eb5c65e5e2fb79d7a1ef001d956e868508d70b857507cb6f92201b19b7ae1ab1`.
