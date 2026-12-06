# CAS256: фактические100M записей и миллионные графы

Обязательный мост b4 → sc2 завершён на Windows и WSL. Решение: **complete-sc2-scale-bridge**. Это доказательство масштаба конечной CAS/AC/evaluator композиции. Полные G2/G0/M0 остаются открытыми.

[Зафиксированный протокол](PROTOCOL.md), [воспроизведение](REPLAY.md), [машинный аудит](summary.json), [Windows manifest](evidence/windows-manifest.json), [WSL manifest](evidence/wsl-manifest.json). Действия и неудачные попытки сохранены в [журнале](../activity/actions.jsonl).

## Результат по отдельным критериям

| Критерий | Windows | WSL |
|---|---:|---:|
| Реальный CAS inventory | 1M → 10M → 100M | 1M → 10M → 100M |
| Максимальный рост RSS при неизменном demand; порог≤10% | 0.175% — PASS | 1.852% — PASS |
| Пиковый RSS sparse miss/exact, MiB | 8.93 | 14.50 |
| Пиковый RSS миллионных графов, MiB | 81.99 | 81.50 |
| Миллионные chain/fanout/shared fanin при64 subscribers | PASS, точные root/value/count | PASS, точные root/value/count |
| GC: сохранить1M, удалить1M; снять корень и удалить1M | PASS | PASS |
| Новые fault/streaming группы + c3 регрессии | 17 + 34 PASS | 17 + 34 PASS |
| 100M full reads/s, минимум из3 блоков | 93733 | 234069 |
| Справочный порог100k/s для100M full reads | **FAIL** | PASS |

Порог скорости не снижен. Прохождение корректности и RSS не означает прохождение P03 throughput. Прежний pg1 результат на8-byte keys не переносится на новую CAS256 схему. Здесь payload8B, canonical record34B, CAS-ID32B; это отдельный профиль, а не парное сравнение с pg1 или Bazel.

## Что реализовано и переиспользовано

sc2 создаётся из неизменяемого b4. `budget.rs`, `accounting.rs`, `async_workers.rs`, `evaluator.rs`, `storage.rs` и `reference/store.rs` совпадают побайтно; аудит проверяет это между b4/sc2 и одинаковые исходники обеих ОС. Поэтому прежние10k CAS I/O/cancel schedules, admission/oversize и1000 whole-request cancellation upper bounds сохраняют силу в своём [ограниченном b4 объёме](../budget/REPORT.md). Они не объявляются новыми sc2 измерениями.

Изменены только необходимые пути масштаба: seed/reap evaluator разбиты на1024 записи; GC использует ограниченные транзакции mark и проход sweep с продвигающимся ключом. GC по-прежнему держит writer/exclusive lifetime; при reader pin откладывается. После аварии повторяется mark от bindings, включая revoked owners. Добавлены bounded fixture writer, full-read oracle и генератор канонической цепочки. Основной scheduler не заменён.

RAM512MiB: SQLite hard heap128MiB, page-cache target64MiB (в b4 было8MiB), общие предварительно зарезервированные окна b4. Это coarse admission конечного пути, а не универсальный per-object allocator. Независимые Rust requested bytes, native SQLite и OS peak RSS проверены для каждого успешного native вызова. OS file cache и память отдельного Python-оракула не входят в RSS native процесса.

Дисковая Q256GiB даёт64GiB metadata envelope и16GiB main-index arena. Это логический лимит, а не предварительное выделение диска. Фактический catalog+packs измерен ниже; перед каждым ростом проверен запас1.25× прогнозируемого роста +5GiB (для первого1M использована консервативная оценка200B/record). Данные и сборки на SSD E:, WSL ext4 также физически на E:. Артефакты только в CAS, local AC включён, output base не добавлен.

## Реальный inventory и sparse demand

100M SHA256 identities сгенерированы через100 ограниченных sorted runs по1M. 4GB merged corpus имеет SHA256 `740fdd6085a4cc90f6583d5c39a4e8fb796a5843e9cf97a4e846f08f9fb9f001`; ещё4GB занимают сохранённые runs. WSL читает тот же корпус через /mnt/e, но создаёт собственную БД на ext4. Writer проверяет каждый canonical ID, порядок и range; frontier атомарен с pack-before-index commit. Это controlled append-only fixture cursor, не live inventory после произвольного GC. Inventory отдельно подтверждён SQL COUNT и quick_check.

Первые1M/10M — префиксы глобально отсортированного набора, с ограниченным key range; 100M покрывает весь корпус. Это проверка роста inventory при фиксированном demand, не benchmark случайной вставки. SQL counts включают дополнительные7 записей контекстов/результатов со второй стадии; после миллионных графов —100000016.

| ОС | Inventory | Фактические файлы, GiB | Добавлено записей | Seed, с |
|---|---:|---:|---:|---:|
| windows | 1000000 | 0.1226 | 1000000 | 2.016 |
| windows | 10000000 | 1.2264 | 9000000 | 17.951 |
| windows | 100000000 | 12.2601 | 90000000 | 300.937 |
| wsl | 1000000 | 0.1226 | 1000000 | 2.608 |
| wsl | 10000000 | 1.2264 | 9000000 | 23.808 |
| wsl | 100000000 | 12.2601 | 90000000 | 392.432 |

Seed включает чтение внешнего corpus; его время не является сравнением скорости устройств или произвольного workload. Windows campaign и large полностью завершены до начала WSL campaign; аудит проверяет эту границу. Все сборки O3/fat LTO/one codegen/native CPU. Сведения о Rust/C-компиляторах и флагах, hash бинарников и исходников находятся в архивах.

Для каждой ОС:72 sparse measurements +12 warmups,9 full-read measurements +9 warmups. Sparse arms: demand1k/10k ×1/64 requesters ×forced miss/exact ×3 inventory ×3 блока. Forced miss снимает только binding; вычисление действительно выполняет все требуемые узлы. Exact authorizer разрешает только cas_records/cas_bindings; source отсутствует, evaluator не запускается. Приведены все восемь независимых RSS arms:

| ОС | Demand | Requesters | Путь | Max RSS1M, MiB | Max RSS100M, MiB | Рост |
|---|---:|---:|---|---:|---:|---:|
| windows | 1000 | 1 | build | 8.703 | 8.680 | -0.269% |
| windows | 1000 | 1 | exact | 7.703 | 7.695 | -0.101% |
| windows | 1000 | 64 | build | 8.777 | 8.785 | 0.089% |
| windows | 1000 | 64 | exact | 7.707 | 7.707 | 0.000% |
| windows | 10000 | 1 | build | 8.832 | 8.828 | -0.044% |
| windows | 10000 | 1 | exact | 7.703 | 7.699 | -0.051% |
| windows | 10000 | 64 | build | 8.918 | 8.934 | 0.175% |
| windows | 10000 | 64 | exact | 7.703 | 7.703 | 0.000% |
| wsl | 1000 | 1 | build | 14.250 | 14.250 | 0.000% |
| wsl | 1000 | 1 | exact | 13.750 | 13.500 | -1.818% |
| wsl | 1000 | 64 | build | 14.250 | 14.000 | -1.754% |
| wsl | 1000 | 64 | exact | 13.500 | 13.750 | 1.852% |
| wsl | 10000 | 1 | build | 14.250 | 14.250 | 0.000% |
| wsl | 10000 | 1 | exact | 13.500 | 13.750 | 1.852% |
| wsl | 10000 | 64 | build | 14.500 | 14.500 | 0.000% |
| wsl | 10000 | 64 | exact | 13.750 | 13.500 | -1.818% |

Полные median latency каждого arm/inventory находятся в `summary.json:hosts.*.latency`. Это три наблюдения на arm, без утверждения статистической значимости малых различий.

## Полные чтения, включая отрицательный результат

Каждый блок читает100000 uniform выбранных записей с повторениями. Проверяются locator bounds/checksum, type, canonical SHA256, payload и отсутствие refs. Python независимо проверяет все1.8M опубликованных query identities, ID sums и trace hashes. Native читает3.4MB canonical payload за блок. `read_ns` исключает preload query vector и открытие Store; полное native время/RSS сохранены отдельно. Перед измерением выполнен такой же warmup. Это warmed профиль, не OS/device cold proof.

| ОС | Inventory | Все3 измерения, records/s | Max RSS, MiB |
|---|---:|---|---:|
| windows | 1000000 | 158636, 158249, 158526 | 82.46 |
| windows | 10000000 | 117580, 117172, 116755 | 82.47 |
| windows | 100000000 | 94108, 94525, 93733 | 82.47 |
| wsl | 1000000 | 378272, 387048, 368206 | 84.00 |
| wsl | 10000000 | 287082, 308126, 304256 | 83.75 |
| wsl | 100000000 | 235754, 234069, 239447 | 83.75 |

Все результаты, включая ниже100k/s, сохранены. Этот пакет не выбирает новый backend: нет парного полного CAS256 lifecycle сравнения с RocksDB. SQLite сохраняется reference; Windows throughput остаётся конкретным открытым критерием. Он не даёт оснований ни для blanket G2 PASS, ни для бесконечного необязательного tuning.

## Миллионные графы и GC

Все графы выполняются на том же actual100M CAS с64 subscribers, без worker-specific клонирования producers. Python проверяет итоговые значения и CAS roots. Chain выполняет1000000 узлов, fanout1000001, shared fanin1000002; все64 roots завершены. Следующий exact запрос подтверждает сохранённый результат без evaluator.

| ОС | Форма | Native время, с | Peak RSS, MiB |
|---|---|---:|---:|
| windows | chain | 15.691 | 74.46 |
| windows | fanout | 17.227 | 58.40 |
| windows | fanin | 27.001 | 81.99 |
| wsl | chain | 25.219 | 81.50 |
| wsl | fanout | 30.863 | 58.25 |
| wsl | fanin | 41.579 | 80.75 |

Отдельный GC store содержит1M unrelated records +1M связанных canonical records и999999 ordered edges. Mark сохраняет всю цепь, sweep удаляет1M unrelated. Полный Python catalog audit проверяет каждый record/edge/binding; затем выполнены relocation и physical GC. Снятие корня удаляет оставшийся1M, records/edges становятся нулевыми. Это million closure/sweep proof; задержка GC при100M не измерена.

| ОС | Keep1M/remove1M, с | RSS, MiB | После unbind remove1M, с | RSS, MiB |
|---|---:|---:|---:|---:|
| windows | 91.378 | 79.54 | 4.098 | 86.08 |
| wsl | 50.736 | 80.25 | 9.711 | 84.75 |

## Доказательства, ошибки и оставшаяся граница

На каждой ОС17 новых групп: полностью независимый corpus oracle на1000100 IDs; пять pack/index/frontier crash boundaries с recovery; частичный seed/reap с чистым retry; пять форм графов; четыре reset/mark/sweep/finish GC faults. Дополнительно повторены34 группы прежней composition на новом бинарнике. Сохранены corruption, reader lifetime, revoke, source closure, exact bypass и atomic publication проверки.

sc1 не собрался на Windows из-за unsupported `u64: FromSql` в SQL count decoder. Ошибка, исходники и лог сохранены; sc2 использует i64. Это единственная предварительная native-сборка этого пакета и не часть итоговых timings.

Архивный replay выполнил **1808384 проверок** и сохранил отдельные функциональный, RSS и throughput статусы. Source manifests связывают прежние b4 доказательства с неизменёнными файлами, не перенося автоматически100M квалификацию8-byte adapter.

Закрыт ограниченный обязательный P05 мост: actual CAS256 inventory growth и streamable million demand/closure на Windows/WSL. Остаются полная композиционная квалификация G2 и Windows100M full-read threshold; cold/device/power-loss scope не доказан. Следующий приоритет владельца — G1/G4 coherence/causal execution, затем G5/G6 решения и применимый stress/G0 review. G3 generalized reuse имеет мотивированный DEFER. Namespace tuning заморожен. Native Mac/ARM отложены владельцем, а не пройдены. Этот конечный stress не является24-часовым soak.
