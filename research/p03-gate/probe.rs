// Qualification-only entry point: invokes the unchanged public Store read method.
use anyhow::{Context, Result};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fs::OpenOptions, io::{Write,Seek,SeekFrom}, path::Path};
use crate::storage::Store;

pub fn run(c: &Value) -> Result<Value> {
    let path = Path::new(c["path"].as_str().context("path")?);
    let mut store = Store::open(c["backend"].as_str().context("backend")?, path, 256 << 20, u64::MAX)?;
    // External append/truncate after open exercises length changes with a live handle.
    for action in c["actions"].as_array().context("actions")? {
        let generation = action["generation"].as_u64().context("generation")?;
        let mut f = OpenOptions::new().create(true).read(true).write(true).truncate(false).open(path.join(format!("pack-{generation:08}.dat")))?;
        if let Some(size) = action["truncate"].as_u64() { f.set_len(size)?; }
        if let Some(bytes) = action.get("append") {
            let bytes: Vec<u8> = serde_json::from_value(bytes.clone())?;
            f.seek(SeekFrom::End(0))?;
            f.write_all(&bytes)?;
        }
        f.sync_all()?;
    }
    let loc: Vec<u8> = serde_json::from_value(c["locator"].clone())?;
    Ok(match store.read_location(&loc) {
        Ok(bytes) => json!({"accepted":true,"bytes":bytes.len(),"sha256":Sha256::digest(&bytes).iter().map(|b|format!("{b:02x}")).collect::<String>()}),
        Err(e) => json!({"accepted":false,"error":format!("{e:#}")}),
    })
}
