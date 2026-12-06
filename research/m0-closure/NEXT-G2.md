> Обновление v0.37: [actual CAS256 scale bridge](../cas-scale/REPORT.md) завершён:1M→100M, RSS growth≤10%, streamable1M chain/fanout/fanin и million closure/GC на Windows/WSL. Windows full-read <100k/s остаётся FAIL; общий G2 открыт. Следующий приоритет — G1/G4 coherence/causal execution; повторять закрытые масштабные серии не требуется.

> Обновление v0.36: [b4 finite admission](../budget/REPORT.md) квалифицирован. Общий ledger, native hard limit и cancel/GC/retry proof выполнены в указанном ограниченном объеме. Следующий приоритет — streamable1M и CAS256 inventory1M→100M; прежние обязательства ниже сохраняются за пределами доказанного пути.

# G2: исходная граница доказательства и завершённый finite bridge

Это граница следующей работы, не заранее проставленный PASS и не новый
performance-протокол. Основание — исходный RFC v0.4 P05/G2; production evaluator
не требуется для M0, но минимальный PoC должен доказывать заявленный бюджет.

Найденный конкретный пробел: [accounting.rs](../g2suite/native/src/accounting.rs)
считает requested bytes глобального Rust allocator, исключая native DB allocations
и allocator overhead. Он не является общим admission/ownership ByteBudget.
В [композиции](../composition/PROTOCOL.md) Q ограничивает размеры owned files и
SQLite arena; дисковая квота не доказывает RAM budget. Успешный RSS ниже лимита
на конечном trace также не доказывает полноту владельцев.

Следующая реализация и доказательства должны охватить:

1. Один явно заданный RAM budget с владельцами: активные frames/workers, queued
   notifications/requests, pack decode buffers, DB cursors/page pins/native cache,
   event buffers. Отдельно учесть allocator/stack/runtime overhead и OS file cache.
   Проверять admission до выделения ресурса и освобождение на всех исходах.
2. Повторно использовать CAS/AC/evaluator композицию, точные hits и реальные
   reader/GC guards. Сверить ledger с независимыми Rust/native/OS измерителями,
   включая peak и остаток после teardown; не подменять отсутствие владельца
   суммой усреднённых метрик или лимитом logical-file bytes.
3. Целевые контрпримеры: cancel одного/последнего subscriber, late completion,
   failure, exhausted reserve, queued I/O, живой reader при revoke/GC,
   crash/reopen и новый допустимый запрос после resource error. Нужны bounded
   release и отсутствие утечек/ложной публикации; исходный p99≤1s для synthetic
   cancellation сохраняется, процессная отмена относится к отдельному P08.
4. Сопоставить затронутые исходники с [P05 scale/fairness/cancel evidence](../g2suite/ACCEPTANCE.md).
   Не повторять неизменённые проверки без причины; повторить те, чьё доказательство
   затронуто изменением ownership/admission. Для заявляемого общего пути сохранить
   512MiB профиль, ≤10% RSS growth при1M→100M и фиксированном sparse demand,
   завершение streamable1M chain/fanin/fanout, явный отказ indivisible oversize.
   Дисковую квоту задавать отдельно и достаточно большой: произвольный отказ
   streamable workload из-за искусственного маленького arena не закрывает P05.

Новая схема с256-bit CAS IDs не наследует100M квалификацию старых8-byte keys.
Собственное [sc2 доказательство](../cas-scale/REPORT.md) теперь завершено для fixed-demand/million-graph scope; оно сохраняет Windows throughput miss и не закрывает G2 целиком.
После достаточного результата этого пакета — G1/G4 coherence/causal execution,
G5/G6 решения и применимый интеграционный stress/G0 review; namespace tuning
в активную очередь не входит.
