use std::hint::black_box;
use std::time::Instant;
use serde_json::{json, Value};

fn packed(rows: &[Value]) -> Vec<u8> {
    let mut out = Vec::new();
    out.extend_from_slice(&(rows.len() as u32).to_le_bytes());
    for r in rows {
        out.extend_from_slice(&r["id"].as_u64().unwrap().to_le_bytes());
        let s = r["name"].as_str().unwrap().as_bytes();
        out.extend_from_slice(&(s.len() as u32).to_le_bytes());
        out.extend_from_slice(s);
    }
    out
}
fn decode(data: &[u8]) -> Option<Vec<(u64, String)>> {
    if data.len() < 4 { return None; }
    let n = u32::from_le_bytes(data[..4].try_into().ok()?) as usize;
    if n > (data.len() - 4) / 12 { return None; }
    let mut pos = 4usize;
    let mut out = Vec::with_capacity(n);
    for _ in 0..n {
        let end = pos.checked_add(12)?;
        let head = data.get(pos..end)?;
        let id = u64::from_le_bytes(head[..8].try_into().ok()?);
        let len = u32::from_le_bytes(head[8..].try_into().ok()?) as usize;
        pos = end;
        let end = pos.checked_add(len)?;
        let s = std::str::from_utf8(data.get(pos..end)?).ok()?.to_owned();
        out.push((id, s)); pos = end;
    }
    if pos != data.len() { return None; }
    Some(out)
}
fn elapsed<F: FnMut()>(mut f: F) -> u128 {
    let t = Instant::now(); f(); t.elapsed().as_nanos()
}
fn main() {
    let mode = std::env::args().nth(1).unwrap_or("codec".into());
    if mode == "pool" {
        let n = 100_000u64;
        let mut compact = 0u128; let mut boxed = 0u128;
        for i in 0..5 {
            let mut a = || compact += elapsed(|| {
                let mut v: Vec<[u64; 3]> = (0..n).map(|id| [id, 1, 0]).collect();
                for x in &mut v { x[2] = x[0] + x[1]; }
                black_box(v);
            });
            let mut b = || boxed += elapsed(|| {
                let mut v: Vec<Box<[u64; 3]>> = (0..n).map(|id| Box::new([id, 1, 0])).collect();
                for x in &mut v { x[2] = x[0] + x[1]; }
                black_box(v);
            });
            if i % 2 == 0 { a(); b(); } else { b(); a(); }
        }
        println!("{}", json!({"n":n,"rounds":5,"compact_ns":compact,"boxed_ns":boxed,
            "compact_payload_bytes":n*24,"boxed_min_bytes":n*32,
            "scope":"allocation/layout only; not a scheduler"}));
        return;
    }
    let rows: Vec<Value> = (0..10_000u64).map(|id| json!({"id":id,"name":format!("target/{id}")})).collect();
    let buf = packed(&rows);
    let decoded = decode(&buf).unwrap();
    for (i, r) in decoded.iter().enumerate() {
        assert_eq!(r.0, i as u64); assert_eq!(r.1, format!("target/{i}"));
    }
    for len in 0..buf.len().min(10_000) { assert!(decode(&buf[..len]).is_none()); }
    let mut random = 17u64;
    for len in 0..10_000usize {
        let data: Vec<u8> = (0..len%256).map(|_| {
            random ^= random << 13; random ^= random >> 7; random ^= random << 17; random as u8
        }).collect();
        // Decoder must be total; arbitrary accepted buffers need not be rejected.
        black_box(decode(&data));
    }
    let mut timings = Vec::new();
    for i in 0..5 {
        let mut p = 0; let mut j = 0;
        let mut a = || p = elapsed(|| { let b = packed(&rows); black_box(decode(&b).unwrap()); });
        let mut b = || j = elapsed(|| { let b = serde_json::to_vec(&rows).unwrap();
            black_box(serde_json::from_slice::<Vec<Value>>(&b).unwrap()); });
        if i%2==0 {a();b();} else {b();a();}
        timings.push(json!({"packed_ns":p,"json_ns":j}));
    }
    println!("{}", json!({"records":rows.len(),"packed_bytes":buf.len(),
        "json_bytes":serde_json::to_vec(&rows).unwrap().len(),"samples":timings,
        "malformed_cases":20_000,"scope":"different object representations; whole-engine gate untested"}));
}
