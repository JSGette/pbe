# G1/G4: sealed source tree и реальные действия в общем CAS

Завершён конечный исследовательский этап e3 по [протоколу](PROTOCOL.md): directory capture → sealed context → DAG дочерних процессов → артефакты и локальный AC в общем CAS → новый consumer. Проверено на Windows x86_64/NTFS и WSL x86_64/ext4 на SSD E:. Production SourceFs, произвольные компиляторы и полный G1/G4/G2/M0 pass не заявляются.

## Реализация и повторное использование

Основа — [c3](../composition/REPORT.md): canonical256-bit records, packs, ordered edges, bindings, общий SQLite arena, quota recovery, reader gate и GC. Из прежних source_tree/actions прототипов переиспользованы проверки имён, reparse/execute-bit, Plan validation, детерминированный byte contract action tool и логика ready/reap/deduplicate. OS containment взят из lifetime.rs: Windows private kill-on-close Job и Linux parent-death SIGKILL с проверкой родителя. Точные исходники и преобразования сохранены.

Новый конечный source profile допускает глубину64,64 children/directory,4096 entries,64KiB/file. Директории содержат отсортированные entries и согласованные ordered refs; сохраняются пустые директории и доступный Unix execute bit. Symlinks/reparse/special files, небезопасные имена и case-fold collisions отвергаются. CAS и workspace должны быть раздельны. Capture публикует snapshot binding после совпадения двух сканов; промежуточные неподтверждённые записи остаются GC-кандидатами. Два скана не доказывают атомарность или отсутствие ABA при конкурентной записи. Это не watcher и не весь API SourceFs.

Plan читается из snapshot, context удерживает snapshot и runtime identity. Реальный доверенный child запускается из того же bootstrap executable; его SHA-256 входит в context и action key. Это встроенный fixture tool с отдельным процессом, не произвольный compiler backend. Bootstrap runtime не является генерируемым артефактом и не извлекается в output tree. Входные байты передаются из CAS через ограниченный stdin;65-байтный stdout проверяется и сразу публикуется в CAS. Внешних output-файлов, второго loose-object cache или output base нет.

Action key включает runtime, flavor и упорядоченные CAS inputs. Action-result record, edges, local AC binding и completion attempt записываются одним pack/index commit. Default AC переиспользует неизменившиеся действия между различными context. Exact context hit допускает только binding/target SQL reads: ни plan/source, ни runtime hash, ни scheduler не запускаются. Он возвращает ссылки; новый consumer отдельно проверяет выбранные output blobs. Exact lookup не выдаётся за полную рекурсивную проверку всех объектов.

Координатор ограничен64 nodes,16 roots,32 inputs/deps и1MiB input/action,1..8 children. Зависимый action стартует после commit его входов. Один writer сериализует изменения каталога; CAS/evaluator/attempt metadata делят c3 arena. Числовой evaluator сохранён и проверен регрессией. Доказан стык через общий CAS/arena; это не единый общий phase-free interpreter с перекрытием discovery/execution.

## Корректность, ограничения платформ и найденный дефект

Аудит: **17,190 проверок**, **2,498 ACK-ответов** всех сохранённых серий плюс интерактивные probes. Финальный e3:34 записи основного корпуса на каждом хосте. Windows —31 проверенный сценарий и3 явно отмеченных ограничения; WSL —34 проверенных сценария. Дополнительно на каждом хосте прошли34 группы c3-регрессии. Все counts отделены от benchmark.

| Проверка | Результат |
|---|---|
| Source-free DAG, jobs1/4/8 | Workspace переименован вне доступного пути; Python независимо восстановил Merkle/context/action/output identities; committed deps предшествуют spawn |
| Общий semantic key |8 эквивалентных leaf demands дают1 producer, затем общий root; executed2, cache_hits7 |
| Edit/rename/delete/flavor/order | Изменение одного входа пересчитывает его leaf и root; неиспользуемый файл —0 действий; переименование при тех же байтах сохраняет action key; flavor и порядок входов входят в identity |
| Cancel one/all,64 requests | Отмена одного оставляет63 подписчика; all прекращает детей и не публикует target; retry проходит |
| Error/timeout/supervisor death | Ошибочный action и timeout не публикуют target; реальный живой child прекращается после смерти supervisor |
| Publication faults | После output/before commit неподтверждённое действие повторяется; after action commit переиспользуется; before target commit сохраняются все action results |
| Held consumer + relocation/GC | Target и output перечитываются по старым физическим locators; unbind не отзывает reader; GC ждёт release |
| Source race and validation | Изменение между сканами обнаружено; oversized/overfull directories и malformed plans отвергаются; старый snapshot сохраняет старые байты |
| Shared quota and runtime | FULL числовой попытки не ломает следующий action build; несовпадающий bootstrap binary отвергается на miss |
| Corrupt AC | Отсутствующий output или action definition даёт ошибку при reuse, без успешной альтернативной публикации |

На Windows тестовый том не позволил представить две записи Case/case; создание symlink недоступно текущему токену; POSIX execute bit отсутствует. Эти пункты записаны как ограничения, а не pass. WSL выполнил соответствующие отрицательные проверки и изменение execute bit. Native Mac/ARM остаются отложены по указанию владельца.

В e1/e2 обнаружен дефект: AC проверял action-result и output, но не перечитывал referenced action-definition. После искусственного удаления определения старый e2 ошибочно переиспользовал5 результатов. Отрицательный контроль воспроизвёл это на обеих платформах. e3 добавляет canonical read определения; тот же случай теперь явно отвергается. e1/e2 sources, результаты старых корпусов и negative-control receipts сохранены, их успешные старые тесты не объявлены доказательством исправленного свойства.

Cancel здесь — конечная модель подписчиков с событием после spawn; это не независимые асинхронные client connections. Дети доверенные, без произвольного process tree/внешних side effects. Выполнение at-least-once: неподтверждённые действия могут повторяться. Child не пишет каталог сам, commit принадлежит supervisor; exactly-once внешних эффектов не заявляется.

## Производительность и память

Сборки: Rust1.94.0, O3/fat LTO/1 codegen unit/target-cpu=native, C/C++ оптимизации как в c3. Timing:5 serial blocks/host, сначала Windows, затем WSL; builds/copies/hashing другого хоста в эти периоды не запускались.17 действий —16 коротких hash leaves и1 join; искусственной задержки в timing нет. У каждого cold-action fixture новый semantic cache, но кеш ОС не сбрасывался. Полная компиляция и сравнение с Bazel этим не моделируются.

Время capture/seal **не входит** в последующий action-build замер и приведено отдельно. Native включает открытие/закрытие store; process включает запуск и ACK observer. Exact —100 новых процессов. Остальные строки —5 samples; p95 nearest-rank при n5 равен max, без статистического заявления о хвосте. Наблюдатель с периодом1мс включён одинаково, добавляет overhead.

Parent peak RSS — Windows PeakWorkingSet/Linux VmHWM при ACK. Tree RSS — максимальная **наблюдаемая сумма RSS** supervisor и доступных descendants; она может пропустить короткий пик и повторно считает shared pages. Это не физическая уникальная память и не hard memory bound.

| Хост / режим | Jobs | n | Native median, мс | Native p95, мс | Process median, мс | Parent RSS max, MiB | Sampled tree RSS max, MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| windows / cold-actions | 1 | 5 | 163.504 | 182.147 | 172.052 | 8.53 | 15.82 |
| windows / cold-actions | 4 | 5 | 100.881 | 105.207 | 108.300 | 8.52 | 15.87 |
| windows / cold-actions | 8 | 5 | 95.890 | 99.634 | 106.216 | 8.52 | 15.71 |
| windows / exact | 4 | 100 | 1.364 | 1.464 | 7.125 | 7.62 | 7.58 |
| windows / one-input-edit | 1 | 5 | 31.649 | 32.028 | 38.979 | 8.45 | 15.89 |
| windows / one-input-edit | 4 | 5 | 29.980 | 30.906 | 38.238 | 8.42 | 15.95 |
| windows / one-input-edit | 8 | 5 | 29.576 | 31.028 | 37.933 | 8.44 | 15.14 |
| windows / unobserved-edit | 1 | 5 | 11.792 | 12.010 | 19.952 | 8.02 | 7.92 |
| windows / unobserved-edit | 4 | 5 | 11.585 | 11.975 | 22.890 | 8.05 | 7.93 |
| windows / unobserved-edit | 8 | 5 | 11.757 | 12.192 | 19.586 | 8.02 | 7.88 |
| wsl / cold-actions | 1 | 5 | 256.474 | 264.847 | 259.588 | 14.25 | 25.50 |
| wsl / cold-actions | 4 | 5 | 230.157 | 233.929 | 233.686 | 14.25 | 25.50 |
| wsl / cold-actions | 8 | 5 | 228.652 | 231.813 | 231.932 | 14.00 | 25.50 |
| wsl / exact | 4 | 100 | 0.849 | 0.970 | 3.938 | 13.75 | 14.00 |
| wsl / one-input-edit | 1 | 5 | 47.628 | 51.232 | 50.874 | 14.00 | 25.50 |
| wsl / one-input-edit | 4 | 5 | 47.215 | 47.735 | 50.088 | 13.75 | 25.25 |
| wsl / one-input-edit | 8 | 5 | 48.258 | 48.554 | 51.318 | 13.75 | 25.50 |
| wsl / unobserved-edit | 1 | 5 | 18.685 | 19.268 | 21.871 | 13.75 | 13.75 |
| wsl / unobserved-edit | 4 | 5 | 19.162 | 19.691 | 22.122 | 13.75 | 13.75 |
| wsl / unobserved-edit | 8 | 5 | 19.135 | 19.487 | 22.466 | 13.75 | 14.00 |

Источник capture: по1KiB на файл, не более32 файлов в директории, новый CAS, два полных прохода.

| Хост | Файлов | Native median, мс | Native max, мс | Parent RSS max, MiB |
|---|---:|---:|---:|---:|
| windows | 16 | 25.29 | 27.42 | 7.91 |
| windows | 256 | 315.43 | 317.39 | 8.33 |
| windows | 1024 | 1293.68 | 1305.65 | 8.71 |
| wsl | 16 | 82.86 | 85.74 | 13.75 |
| wsl | 256 | 1174.83 | 1236.37 | 14.00 |
| wsl | 1024 | 4626.53 | 4754.09 | 14.25 |

Результат кеширования подтверждён не только временем: cold исполняет17 действий; one-input-edit —2 с15 AC hits; unobserved-edit —0 с17 hits; exact не входит в scheduler. Exact возвращает metadata/root refs, а read-output проверяется отдельно. Межконтекстный AC всё ещё проходит finite plan и проверяет inputs/definitions, поэтому0 запусков не означает стоимость exact hit.

Короткие children не насыщают восемь workers: max_active считает запущенные, ещё не reaped процессы и может включать уже завершившиеся. Его нельзя считать числом одновременно занятых CPU. В доказательстве overlap использована отдельная задержка20мс; в benchmark её нет. Не следует переносить наблюдаемый выигрыш jobs4/8 на реальные компиляторы без workload-контроля.

Полный capture заметно дороже exact и может доминировать в общей стоимости маленькой сборки. Текущий алгоритм повторно читает всё дерево и фиксирует небольшие CAS records последовательно. Требуется отдельный tuned контроль batching и корректный incremental/source witness protocol; данный этап не доказывает дешёвый seal. Старые [Bazel-замеры](../bazel-comparison/REPORT.md) остаются отдельным исследованием.

## Решения и оставшиеся критерии

Сохранить для следующего исследовательского шага общий canonical CAS, атомарный action AC commit, проверку definition/output при reuse, parent-owned publication и reader protection. Подтверждён конечный путь source snapshot → реальные процессы → CAS/AC → fresh consumer, без output tree. Не фиксировать этот ограниченный формат как окончательный production API.

Открыты: атомарный/ABA-safe source capture, watcher/capability matrix и tuned seal costs; произвольные tools/sandbox, discovery/execution overlap, claims/errors/effects на требуемом масштабе, независимые producers/cancel/fairness; полная RAM ByteBudget и физическая квота тома; G2 numeric thresholds, G3/G5/G6 решения, применимые S01–S20 и G0 review. Два конечных coordinator paths в одном arena не являются доказательством общего phase-free evaluator. Нет power-loss/device-cold, долгоживущего soak или production-stability claim.

Полный список — [ведомость M0](../M0-GATES.md). Исходная условность ≥24h S14 сохранена; prerequisite24h для long-lived production stability не отменён.

## Доказательства и воспроизведение

[Replay](REPLAY.md), [машинный итог](summary.json), [audit](audit.py), [журнал](../activity/actions.jsonl). Generated DB/packs/binaries находятся на SSD E:; архивы содержат точные inputs для воспроизведения, source/build hashes, raw ACK/interactive receipts, process-tree/file samples и ошибки.

- [windows.zip](evidence/windows.zip), SHA-256 `9d324dac0f6d35429dfc24aadb615c1fe49a207fb9b5d8e0798da7e1a931d130`; [manifest](evidence/windows-manifest.json); e3 binary SHA-256 `766abddc2a1240617ffdf70255fa472aaa6dca558bc45b8f368dfff38e2e78ec`.
- [wsl.zip](evidence/wsl.zip), SHA-256 `dd189a879953e160c0a0cb9ee6b6fde7c6dd2d9e1e493a119a9179088973b79b`; [manifest](evidence/wsl-manifest.json); e3 binary SHA-256 `32394f2acb850093813711f7b5a42991f9b0555d7c3fc1c354a12e5760363ff2`.
