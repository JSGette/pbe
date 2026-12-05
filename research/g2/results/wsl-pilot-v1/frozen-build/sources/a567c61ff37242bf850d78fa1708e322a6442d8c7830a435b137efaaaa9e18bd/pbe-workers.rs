//! Finite trusted leaf-process admission; the cap is not process RSS.
#[path = "../slice/budget.rs"] mod budget;
#[path = "../lifetime.rs"] mod lifetime;
use anyhow::{Context, Result, ensure};
use budget::{Budget, Lease};
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::fs::{self, File};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, ExitStatus, Stdio};
use std::time::{Duration, Instant};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Job { db: PathBuf, context: String, label: String, out: PathBuf }
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request { total_bytes: u64, record_bytes: u64, sqlite_bytes: u64, timeout_ms: u64, jobs: Vec<Job> }
impl Request {
    fn capacity(&self) -> Result<u64> {
        ensure!(self.record_bytes > 0 && self.sqlite_bytes >= 65536 && self.sqlite_bytes <= i64::MAX as u64, "invalid worker partitions");
        let capacity = self.record_bytes.checked_add(self.sqlite_bytes).context("worker capacity overflow")?;
        ensure!(capacity <= self.total_bytes, "worker exceeds aggregate capacity");
        ensure!(self.timeout_ms > 0 && self.timeout_ms <= 86_400_000, "invalid timeout");
        ensure!(!self.jobs.is_empty() && self.jobs.len() <= 1024, "invalid finite job count");
        Ok(capacity)
    }
    fn validate(&self) -> Result<u64> {
        let capacity = self.capacity()?;
        let mut outputs = BTreeSet::new();
        for job in &self.jobs {
            ensure!(job.db.is_absolute() && job.db.is_file(), "database must be an existing absolute file");
            ensure!(!job.context.is_empty() && job.label.starts_with("//:"), "invalid job identity");
            ensure!(job.out.is_absolute() && !job.out.exists(), "output must be fresh and absolute");
            let parent = job.out.parent().context("output parent required")?.canonicalize()?;
            let name = job.out.file_name().context("output name required")?;
            ensure!(outputs.insert(parent.join(name)), "duplicate output");
        }
        Ok(capacity)
    }
}

struct Events { start: Instant, budget: Budget }
impl Events {
    fn emit(&self, event: &str, mut value: Value) -> Result<()> {
        value["event"] = json!(event);
        value["elapsed_ns"] = json!(self.start.elapsed().as_nanos());
        value["budget"] = json!(self.budget.snapshot());
        let mut out = std::io::stdout().lock();
        writeln!(out, "{value}")?;
        out.flush()?;
        Ok(())
    }
}

struct Active { index: usize, child: Child, lease: Option<Lease>, start: Instant }
impl Drop for Active {
    fn drop(&mut self) {
        if self.lease.is_some() {
            // Never make credit reusable without a successful OS wait. This is
            // an error-path guard; normal paths emit reap before releasing.
            let _ = self.child.kill();
            if self.child.wait().is_err() {
                if let Some(lease) = self.lease.take() { std::mem::forget(lease); }
            }
        }
    }
}
fn reap(mut active: Active, status: ExitStatus, cancelled: bool, events: &Events) -> Result<bool> {
    let index = active.index;
    let pid = active.child.id();
    events.emit("reaped", json!({"index":index,"pid":pid,"success":status.success(),"exit_code":status.code(),"cancelled":cancelled,"worker_wall_ns":active.start.elapsed().as_nanos()}))?;
    active.lease.take();
    events.emit("released", json!({"index":index,"pid":pid}))?;
    Ok(status.success())
}

fn supervise(request: &Request, worker: &Path, logs: &Path, cancel: Option<&Path>, state: Option<&Path>) -> Result<bool> {
    let capacity = request.validate()?;
    ensure!(worker.is_absolute() && worker.is_file(), "worker must be an existing absolute executable");
    fs::create_dir(logs).context("logs directory must be fresh")?;
    let recovery=state.map(lifetime::Recovery::open).transpose()?;
    let containment=if recovery.is_some() {Some(lifetime::Containment::new()?)} else {None};
    let events = Events { start: Instant::now(), budget: Budget::new(request.total_bytes)? };
    let mut active: Vec<Active> = Vec::new();
    let mut next = 0;
    let mut spawned = 0;
    let mut reaped = 0;
    let mut successful = 0;
    let mut peak_active = 0;
    let mut failure: Option<String> = None;
    events.emit("started", json!({"jobs":request.jobs.len(),"worker_capacity":capacity,"record_bytes":request.record_bytes,"sqlite_bytes":request.sqlite_bytes,"recovery":recovery.as_ref().map(|r|json!({"generation":r.id,"file":r.path,"mechanism":containment.as_ref().unwrap().name()}))}))?;
    loop {
        if cancel.is_some_and(Path::exists) { failure = Some("cancelled".into()); }
        if failure.is_some() { break; }
        while next < request.jobs.len() {
            let Some(lease) = events.budget.try_acquire(capacity)? else { break; };
            let index = next;
            let job = &request.jobs[index];
            events.emit("admitted", json!({"index":index,"capacity":capacity}))?;
            lifetime::pause("parent-before-spawn")?;
            let launch = (|| -> Result<Child> {
                // The consumer owns the atomic fresh-directory claim.
                let stdout = File::create(logs.join(format!("{index}.stdout.txt")))?;
                let stderr = File::create(logs.join(format!("{index}.stderr.txt")))?;
                let mut command=Command::new(worker);
                command.arg("consume-bounded")
                    .arg("--db").arg(&job.db).arg("--context").arg(&job.context)
                    .arg("--label").arg(&job.label).arg("--out").arg(&job.out)
                    .arg("--memory-budget").arg(request.record_bytes.to_string())
                    .arg("--sqlite-memory-budget").arg(request.sqlite_bytes.to_string())
                    .arg("--common-memory-budget").arg(capacity.to_string())
                    .arg("--cache-bytes").arg("131072").arg("--project-records")
                    .stdin(Stdio::null()).stdout(stdout).stderr(stderr);
                if let Some(recovery)=&recovery {command.arg("--generation-file").arg(&recovery.path).arg("--generation-id").arg(recovery.id.to_string());}
                if let Some(containment)=&containment {containment.prepare(&mut command);}
                Ok(command.spawn()?)
            })();
            match launch {
                Ok(child) => {
                    let pid = child.id();
                    active.push(Active { index, child, lease: Some(lease), start: Instant::now() });
                    lifetime::pause("parent-after-spawn")?;
                    spawned += 1; next += 1; peak_active = peak_active.max(active.len());
                    events.emit("spawned", json!({"index":index,"pid":pid}))?;
                },
                Err(error) => {
                    failure = Some(format!("spawn_failed: {error:#}"));
                    events.emit("spawn_failed", json!({"index":index,"error":failure}))?;
                    drop(lease);
                    events.emit("released", json!({"index":index,"pid":null}))?;
                    break;
                }
            }
        }
        if failure.is_some() { break; }
        let mut index = 0;
        while index < active.len() {
            if let Some(status) = active[index].child.try_wait()? {
                let child = active.remove(index);
                let job = child.index;
                let success = reap(child, status, false, &events)?;
                reaped += 1; successful += usize::from(success);
                if !success { failure = Some(format!("worker_failed: {job}")); break; }
            } else if active[index].start.elapsed() >= Duration::from_millis(request.timeout_ms) {
                failure = Some(format!("timeout: {}", active[index].index));
                break;
            } else { index += 1; }
        }
        if failure.is_some() || (next == request.jobs.len() && active.is_empty()) { break; }
        std::thread::sleep(Duration::from_millis(2));
    }
    if let Some(reason) = &failure {
        events.emit("stopping", json!({"reason":reason,"active":active.len()}))?;
        // Signal every child first, then reap every child. Retain all permits.
        for child in &mut active {
            let result = child.child.kill();
            events.emit("kill_requested", json!({"index":child.index,"pid":child.child.id(),"kill_error":result.err().map(|e|e.to_string())}))?;
        }
        for mut child in active.drain(..) {
            let status = child.child.wait()?;
            successful += usize::from(reap(child, status, true, &events)?);
            reaped += 1;
        }
    }
    ensure!(events.budget.snapshot().used == 0 && spawned == reaped, "unreaped worker reservation");
    let pass = failure.is_none() && successful == request.jobs.len();
    if let Some(containment)=containment {containment.finish()?;}
    events.emit("finished", json!({"status":if pass {"pass"} else {"failed"},"failure":failure,"spawned":spawned,"reaped":reaped,"successful":successful,"not_started":request.jobs.len()-spawned,"peak_active":peak_active,"scope":"aggregate reserved record/SQLite capacity of supervised trusted leaf processes; not RSS or host-wide quota"}))?;
    Ok(pass)
}
fn run() -> Result<bool> {
    let mut args = std::env::args_os().skip(1);
    let mut worker = None; let mut request = None; let mut logs = None; let mut cancel = None; let mut state = None;
    while let Some(key) = args.next() {
        let target = match key.to_str() {
            Some("--worker") => &mut worker, Some("--request") => &mut request,
            Some("--logs") => &mut logs, Some("--cancel-file") => &mut cancel,
            Some("--recover-state") => &mut state,
            _ => anyhow::bail!("unknown option"),
        };
        ensure!(target.is_none(), "duplicate option");
        *target = Some(PathBuf::from(args.next().context("option value required")?));
    }
    let mut bytes = Vec::new();
    File::open(request.context("--request required")?)?.take(1_048_577).read_to_end(&mut bytes)?;
    ensure!(bytes.len() <= 1_048_576, "request exceeds 1MiB");
    let request: Request = serde_json::from_slice(&bytes)?;
    supervise(&request, &worker.context("--worker required")?, &logs.context("--logs required")?, cancel.as_deref(),state.as_deref())
}
fn main() {
    match run() {
        Ok(true) => {}, Ok(false) => std::process::exit(1),
        Err(error) => { eprintln!("{error:#}"); std::process::exit(1); }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn request() -> Request {
        Request { total_bytes: 131072, record_bytes: 65536, sqlite_bytes: 65536, timeout_ms: 1000,
            jobs: vec![Job { db: PathBuf::new(), context: "c".into(), label: "//:bundle".into(), out: PathBuf::new() }] }
    }
    #[test]
    fn partitions_and_finite_requests_are_checked() {
        assert_eq!(request().capacity().unwrap(), 131072);
        let mut r=request(); r.record_bytes=u64::MAX; assert!(r.capacity().is_err());
        let mut r=request(); r.total_bytes=131071; assert!(r.capacity().is_err());
        let mut r=request(); r.sqlite_bytes=65535; assert!(r.capacity().is_err());
        let mut r=request(); r.record_bytes=0; assert!(r.capacity().is_err());
        let mut r=request(); r.timeout_ms=0; assert!(r.capacity().is_err());
        let mut r=request(); r.jobs.clear(); assert!(r.capacity().is_err());
    }
    #[test]
    fn request_rejects_unknown_fields() {
        assert!(serde_json::from_str::<Request>(r#"{"total_bytes":131072,"record_bytes":65536,"sqlite_bytes":65536,"timeout_ms":1000,"jobs":[],"extra":1}"#).is_err());
        assert!(serde_json::from_str::<Job>(r#"{"db":"x","context":"c","label":"//:x","out":"y","extra":1}"#).is_err());
    }
}
