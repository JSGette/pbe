// Private per-leaf state. Call only with the exact common byte prefix of
// the immediately previous accepted path. A failure aborts the entire leaf.
#[derive(Default)]
struct PathPrefixValidator { boundaries: Vec<usize> }
impl PathPrefixValidator {
 fn validate(&mut self, path: &str, common: usize) -> Result<()> {
  ensure!(!path.is_empty() && path.len() <= 4096, "path bound");
  let retained = self.boundaries.partition_point(|&end| end <= common);
  let start = if retained == 0 { 0 } else { self.boundaries[retained - 1] };
  let suffix = &path[start..];
  ensure!(retained + suffix.split('/').count() <= 1024, "path bound");
  self.boundaries.truncate(retained);
  let mut offset = start;
  for part in suffix.split('/') {
   ensure!(super::forest::name_valid(part), "invalid path component");
   offset += part.len() + 1;
   if offset <= path.len() { self.boundaries.push(offset); }
  }
  Ok(())
 }
}
