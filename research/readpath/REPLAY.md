# Повторение исследования P04 read path

## Проверка готовых доказательств

Из корня опубликованного checkout, Python 3.11+ (stdlib):

```powershell
python -X utf8 research/readpath/audit.py
```

Аудитор читает [Windows](evidence/windows.zip) и [WSL](evidence/wsl.zip), проверяет
SHA-256 каждого файла, snapshots всех кандидатов, stdout/exit/OS counters,
независимо восстанавливает канонические RecordId и SHA-256 выбранных payload,
сверяет каждый ответ и SQL census, заново строит [summary](summary.json).
Последовательность хостов проверяется по Windows host wrapper timestamps.
Guest UTC не используется как единственные часы причинного порядка.

Архивы содержат все попытки, включая неудачный первый Python oracle Stage A
и ошибку интерактивного наблюдателя WSL. Generated DB, executables, toolchain
и caches не включены. Вся история команд находится в
[журнале](../activity/actions.jsonl). Большие DB можно восстановить по старому
[G2 протоколу](../g2/PROTOCOL.md) и сохраненным input/source receipts.

## Сборка

Требования и pinned toolchain такие же, как в [P03–P05 replay](../g2suite/REPLAY.md):
Rust 1.94.0, libclang 18.1.1, MSVC/GCC13, Python + psutil. Cargo.lock, compiler
output и флаги включены в `build-rpN` каждого архива. O3, fat LTO, один codegen
unit, native CPU; C/C++ Windows `/O2 /Ob3 /arch:AVX2`, Linux
`-O3 -march=native -mtune=native`. Большие файлы и Cargo target/cache — на E:.

Распакуйте нужный `build-rpN/source` в отдельный каталог, затем:

```powershell
python -X utf8 research/g2suite/build.py --root E:/pbe-readpath-replay --version rp3 --source E:/readpath-source/build-rp3/source
```

Используйте [bootstrap инструкции](../g2suite/REPLAY.md) для fresh зависимостей.
`prepare.py` нужен только для создания новой версии из `build-v9/source`;
для точного исторического replay используйте уже зафиксированный source snapshot.
rp1 — long snapshot, rp2 — поддержка произвольного sealed root/label,
rp3 — сравнение durable, long epoch и short epoch в одном бинарнике.
Исходный `research/native/src/slice/store.rs` не изменялся.

## Порядок прогонов

Каждый output directory должен быть новым. Запускайте команды через
`research/harness/run_logged.py`; примеры ниже показывают внутреннюю команду.
Windows и WSL performance выполняются строго последовательно, без параллельной
компиляции, копирования, хеширования и чужих benchmark workloads.

```powershell
python -X utf8 research/readpath/proof.py --root E:/pbe-readpath-replay --host windows --version rp3 --name readpath-proof-v4 --modes durable epoch epoch-short
python -X utf8 research/readpath/scale.py --root E:/pbe-readpath-replay --host windows --version rp3 --proof readpath-proof-v4 --name readpath-scale-v2 --modes durable epoch epoch-short --deep-db E:/recreated-g2/graph.db --deep-receipt E:/recreated-g2/result.json
python -X utf8 research/readpath/retention.py --root E:/pbe-readpath-replay --host windows --version rp3 --proof readpath-proof-v4 --name readpath-retention-v2 --modes durable epoch epoch-short
```

В WSL замените host/root и используйте ext4 на E:. `scale.py` сначала копирует
закрытый 100M-unrelated fixture и проверяет полный hash; это setup, не latency.
Нужны минимум размер исходной DB плюс новая копия и небольшой запас. Для истории
rp2/rp3 на обоих хостах сохранено несколько отдельных копий порядка 13GiB каждая.
Исторический scale script лежит в архиве; текущий дополнительно принимает
`--deep-db/--deep-receipt` для переноса replay на другой путь, default unchanged.

Stage A (`layout.py`) использует неизменный `build-v9` из предыдущего исследования:
две свежие схемы, один бинарник, 64x1MiB. Подготовьте его source/binary по
[предыдущему replay](../g2suite/REPLAY.md), затем `layout.py --root ROOT --host HOST`.
Stage A свежий процесс не означает cold cache. Stage B/C warm статистика
исключает первый вызов каждого процесса; первый вызов показан отдельно.
WSL cold квалифицирован только для guest page cache через mincore; Windows,
VHD/host/device cold не заявлены.

Перед публикацией нового набора сначала закончите все команды, затем соберите
`collect.py --root ROOT --host HOST`, запустите audit и общий `verify_evidence.py`.
Не перезаписывайте старые архивы или результаты при исправлении теста.
Reader GC gate нельзя удалять/заменять при живых участниках. Все destructive
actors должны использовать один gate; смешивание с legacy processes не поддержано.
