# Повторение квотного эксперимента

## Проверка опубликованного evidence без native toolchain

Из корня checkout, Python3.11+ (stdlib):

```powershell
python -X utf8 research/quota/audit.py
python -X utf8 research/quota/write_report.py
python -X utf8 research/harness/run_logged.py --action verify-evidence --timeout 120 -- python -X utf8 research/harness/verify_evidence.py
```

Audit проверяет четыре ZIP/manifests, все source/build hashes, raw native
receipts, обе стороны start/finish, успешные/неуспешные attempts, Python payload
oracle, file-length sums и заново вычисляет summary. Последний verifier запускают
отдельно, когда остальные журналируемые команды закончены. Replay отчёта
детерминирован; старые измерения не переименовывать и не перезаписывать.

## Native build

Требования и tooling — в [P03–P05 replay](../g2suite/REPLAY.md). Использованы
Rust1.94.0, MSVC/GCC13, libclang18.1.1, закреплённый Cargo.lock; Python с psutil.
Rust perf profile: O3, fat LTO, один codegen unit, target-cpu=native, без debug и
incremental; C/C++ Windows /O2 /Ob3 /arch:AVX2, WSL -O3 -march=native -mtune=native.

Все generated DB/pack, build/cache/toolchain размещать на другом SSD, здесь E:.
WSL ext4 VHDX тоже расположен на E:. Репозиторий и небольшие evidence остаются
в checkout. Используйте новые каталоги: init/prepare/build/campaign намеренно
отказываются перезаписывать существующие результаты.

Для точного q4 replay распакуйте `build-q4/source` из основного архива нужного
хоста, предварительно сверив manifest. Затем:

```powershell
python research/g2suite/build.py --root E:/pbe-quota-replay --version q4 --source E:/pbe-quota-source/build-q4/source
```

Для разработки следующей версии `prepare.py --root ROOT --version qN` копирует
существующий ROOT/build-v9/source и добавляет quota driver/extension. Не меняйте
уже измеренные q1–q4. Все эти снимки и неудачные попытки лежат в основном ZIP.

WSL: задайте RUSTUP_HOME/CARGO_HOME/PATH своего toolchain на SSD, например
RUSTUP_HOME=/var/tmp/pbe-m0-20261205/rustup,
CARGO_HOME=/var/tmp/pbe-m0-20261205/cargo. `build.py` задаёт compiler flags и
LIBCLANG_PATH=ROOT/tooling/clang/native. Бинарник q4 должен совпасть с hash
proof-прогона при переходе к benchmark.

## Corpus и последовательные timings

```powershell
python research/quota/proof.py --root E:/pbe-quota-replay --version q4 --name quota-proof-v3 --host windows
python research/quota/bench.py --root E:/pbe-quota-replay --version q4 --name quota-bench-v1 --host windows --proof quota-proof-v3
python research/quota/boundary.py --root E:/pbe-quota-replay --host windows
```

Для WSL заменить root/host, запустить тем же порядком на ext4. Correctness двух
хостов может идти одновременно, но timings — строго последовательно, без
компиляции, хеширования архивов и других benchmark workloads в фоне.
Каждый вызов верхнего уровня оборачивать в `run_logged.py --action NAME -- ...`.
Внутренние native argv, stdout/stderr и interactive commands сохраняются сами.

`proof.py`: 19 групп, `boundary.py`: ещё одна точная граница. `bench.py` требует
успешный 19-group proof с тем же binary hash, делает пять блоков Q16/32/64,
отключает 1ms polling файлов для timings, сохраняет OS wall/CPU/peak RSS и I/O.
Большая часть operations имеет N=5, а не квалифицированный production tail.

Generated fixtures этого узкого corpus занимают порядка нескольких GiB с
историческими попытками; не нужны прежние 100M базы. Архиватор исключает DB,
pack и исполняемые файлы. Для нового набора сначала закончить все прогоны,
затем `collect.py --root ROOT --host HOST`; поздняя boundary-серия может быть
собрана отдельно с `--boundary`. Файлы evidence не перезаписываются.

Не смешивайте новый disposable cache с legacy mutators. Все писатели обязаны
соблюдать writer lock, end watermark, checkpoint и общий pack ceiling. Все GC
actors обязаны соблюдать reader gate. Q — logical file lengths, не физический
volume quota; final CAS/AC identity, power-cut и scheduler здесь не доказаны.
