//! SQLite allocator counters, separate from the Rust record domain and RSS.
use anyhow::{ensure,Result};
use rusqlite::{ffi,Connection};
use serde_json::{json,Value};

pub fn global()->Value {
    // SAFETY: SQLite's process-wide status functions take no pointers; reset=0
    // observes the existing highwater without changing another measurement.
    let (current,peak)=unsafe {(ffi::sqlite3_memory_used(),ffi::sqlite3_memory_highwater(0))};
    json!({"current_bytes":current,"peak_bytes":peak})
}
pub fn connection(db:&Connection)->Result<Value> {
    fn status(db:&Connection,verb:i32)->Result<i32> {
        let(mut current,mut highwater)=(0,0);
        // SAFETY: handle belongs to the borrowed live connection. Output pointers
        // are valid local i32s. No connection mutation or ownership transfer.
        let code=unsafe {ffi::sqlite3_db_status(db.handle(),verb,&mut current,&mut highwater,0)};
        ensure!(code==ffi::SQLITE_OK,"SQLite memory status unavailable: {code}");Ok(current)
    }
    let mut value=global();
    value["connection_cache_bytes"]=json!(status(db,ffi::SQLITE_DBSTATUS_CACHE_USED)?);
    value["connection_schema_bytes"]=json!(status(db,ffi::SQLITE_DBSTATUS_SCHEMA_USED)?);
    value["connection_statement_bytes"]=json!(status(db,ffi::SQLITE_DBSTATUS_STMT_USED)?);
    value["scope"]=json!("SQLite allocator including SQLite overhead, excluding underlying system allocator overhead; connection counters approximate and overlapping, not additive");
    Ok(value)
}
