# P03–P05: проверка и повторение

## Проверить опубликованные результаты без повторения бенчмарков

Из корня checkout, Python3.11+ (stdlib):

```powershell
python -X utf8 research/g2suite/audit.py
python -X utf8 research/harness/run_logged.py --action verify-evidence --timeout 120 -- python -X utf8 research/harness/verify_evidence.py
```

Первый скрипт заново вычисляет сводку из архивов; проверяет SHA-256 всех файлов,
исходники каждой сборки, пары start/finish, native stdout, OS counters и ответы
графов по независимым формулам. Второй проверяет общий журнал действий; его
следует запускать отдельно, когда нет незавершенных журналируемых команд.
`summary.json` — производный файл, а не первичные данные.

Архивы [Windows](evidence/windows-final.zip) и [WSL](evidence/wsl-final.zip) содержат
исходники кандидатов, Cargo.lock, build receipts, зафиксированные протоколы,
scripts, полные native stdout и команды, отрицательные прогоны, compressed
strace. Их состав и SHA-256 перечислены в соседних `*-manifest.json`.
В archive нет сотен гигабайт generated DB/pack, toolchain/cache или executables.

## Собрать нужную историческую версию

Все benchmark roots должны быть новыми: scripts отказываются переписывать
существующий каталог. Для этой кампании использованы `E:/pbe-m0-20261205/g2suite`
и WSL `/var/tmp/pbe-m0-20261205/g2suite`; ext4 VHDX расположен на SSD E:.
Windows C: не использовался для больших fixtures, Cargo target/cache или tooling.
Потребуется несколько десятков GiB свободного места для баз; полная история
сохраняемых повторов требует больше. Сначала проверить доступное место.

Требования: Rust1.94.0, MSVC C++ на Windows / GCC13 в WSL, Python3.11 + psutil,
libclang18.1.1. `bootstrap.py` и build receipts описывают точные параметры.
Зависимости crates закреплены Cargo.lock; старые сборки с ошибками также сохранены.
Для fresh tooling установите `psutil` в свой Python environment, затем
`python -m pip install --target ROOT/tooling --cache-dir ROOT/pip-cache libclang==18.1.1`.
`bootstrap.py --root ROOT` собирает зависимости из существующего lockfile
с пустым main; он не изменяет lockfile в checkout. Затем используйте `build.py`.

Распакуйте `build-vN/source` нужного хоста в промежуточный каталог. После
проверки archive manifest передайте его явно:

```powershell
python -X utf8 research/g2suite/build.py --root E:/pbe-replay --version v9 --source E:/pbe-replay-source/build-v9/source
```

Без `--source` собирается текущий `native/` с копией original Store из
`research/native/src/slice/store.rs`. Этот Store в измеренных v4–v9 snapshots
байтово одинаков с reference, SHA-256
`a434f8ed2787cfbb6ab4611c60a67c90ffef2f9b052a5538376697f24f079ecc`.

Build profile: Rust `opt-level=3`, fat LTO, 1 codegen unit, native CPU,
incremental/debug disabled. Windows C/C++ `/O2 /Ob3 /arch:AVX2`;
WSL `-O3 -march=native -mtune=native`.
Для WSL задать `RUSTUP_HOME`, `CARGO_HOME`, PATH своего toolchain;
`build.py` задает `LIBCLANG_PATH` и GCC include для bindgen.
Не использовать fast-math или небезопасные семантические преобразования ради
названия «все флаги»: для этого integer/storage workload они не нужны.

## Порядок экспериментов

Запускать через `research/harness/run_logged.py`; каждая команда и ее вывод
попадут в `research/activity`. Корректность можно проверять параллельно;
измерения производительности — строго по одному хосту, без компиляции,
копирования или хеширования больших данных рядом.

| Кандидат | Проверки до измерения | Измерения |
|---|---|---|
| v2 | `correctness.py --version v2 --name correctness-v2` | `scale.py` |
| v4 | `p04_correctness.py`; `p05_correctness.py --version v4 --name p05-oracles-10k-v4 --seeds 10000` | `p04_scale.py`, `p05_scale.py` |
| v5 | `p05_correctness.py --version v5 --name p05-correctness-v5` | `p05_cancel.py` |
| v6 | `correctness.py --version v6 --name correctness-v6-bloom` при `PBE_ROCKS_BLOOM=1`; `p03_lifetime.py --version v6` | `p03_tune.py`, затем отдельно `p03_io.py` в WSL |
| v7 | `p05_epoch.py --proof-only --version v7` | `p05_epoch.py --version v7` |
| v8 | `p05_correctness.py --version v8 --name p05-correctness-v8`; `p05_fairness.py --proof-only` | `p05_fairness.py` |
| v9 | `revalidate.py ROOT HOST`; `p05_async.py --proof-only`; `p03_boundaries.py` | `p05_async.py` |

Основная P05 scale серия использует
`p05_scale.py --name p05-scale-v4-recheck` и [дополнительный протокол](P05-RECHECK-PROTOCOL.md).
Сначала полностью завершить Windows wrapper, затем запускать WSL. Исходные
данные `p05-scale-v4` сохранены, но их cross-host wrapper boundary не квалифицирована.
Финальные архивы добавляют rerun, сохраняя каждый файл первоначальных архивов
побайтово; это также проверяет audit.

Добавляйте `--root ROOT` и `--host windows|wsl` тем scripts, где они требуются;
точные исторические argv сохранены в журнале. Для воспроизведения ранней
версии harness использовать его snapshot из соответствующего archive,
расположив рядом текущий `runner.py` и сохранив импорт reference observer
`research/slice/measure.py`. Новые контрольные функции не переписывают старые
данные. В частности v6 граница 1MiB должна воспроизвести ошибку relocation;
исправление появилось только в v9.

`p03_tune.py` копирует закрытую RocksDB inventory, сверяет файлы по хешам и
принудительно перестраивает SST. Стоимость копирования отдельно, rebuild
включен в receipts. Baseline fixture остается доступен.
`p03_io.py` требует `strace`; его timings исключены из сравнительных latency.
`p03_boundaries.py` в WSL собирает test-only `enospc.c` с O3; LD_PRELOAD
передается только дочернему процессу теста. Это не изменение глобальной среды.

В P04 `posix_fadvise` + `mincore` квалифицируют только guest-page-cache cold;
не добавлять Windows/host/device cold pass. В cancellation различать
durable epoch fence, row reap, checkpoint и отсутствующий file vacuum.
Полный перечень ограничений: [ACCEPTANCE](ACCEPTANCE.md).

## Версии и отрицательные результаты

v1/v3 — сохраненные неудачные сборки; v2 — storage baseline; v4 — исходный
evaluator/chunk reader; v5 — прекращение admission после ухода последнего
consumer; v6 — tuned RocksDB и forced compaction; v7 — усиленный late-child
epoch probe; v8 — fairness/dense graphs; v9 — byte-bounded relocation,
идемпотентные async completions и atomic reservation.
Изменение native версии не делает старые timings измерением новой версии.
Неудачный P04 cleanup oracle, неправильно переданная Windows Bloom environment
и первый WSL ENOSPC suffix сохранены и объяснены в отчете.

Скрипты сборки/анализа поддерживаются отдельно от frozen measured sources.
Повторная сборка может дать иной binary hash из-за пути/toolchain; требуется
новая provenance receipt и новый correctness pass перед сравнением timings.
