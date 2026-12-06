# Canonical decoding equivalence argument

The encoder is unchanged. The old decoder reconstructed all entries, encoded
them again, and compared the page bytes and references. n12a enforces each
condition that made that reconstructed representation unique while decoding.

* Header kind, maximum data size, reference bound and leaf entry count retain
  their existing checks. Every input byte is consumed, so appended bytes fail.
* A front-coded path inherits exactly `common` bytes from the previous path.
  The old length bound is retained. If the suffix and the old path both have
  another byte, those next bytes must differ. This is equivalent to requiring
  the maximal common byte prefix; no full prefix rescan is needed.
* UTF-8 conversion, full name/depth validation via the existing private prefix
  validator, type/flag/blob metadata checks are retained. The prefix validator
  receives the exact common prefix just proven, never an untrusted hint.
* Strict lexicographic comparison of ASCII-folded bytes equals the encoder's
  comparison of folded high/low nibbles (each incremented by one), followed by
  a zero terminator. It also rejects aliases, duplicates and unsorted entries.
* A sorted strictly unique reference table, with every reference used, is
  exactly the encoder's sorted/deduplicated set. Metadata validation requires
  all used blob IDs to have 32 bytes. Every encoded reference index therefore
  selects the same unique position as the encoder's binary search.
* Indirect references remain mandatory above 64 IDs and impossible at or below
  64. Chunk count, kind, empty payload and exact chunk sizes are retained;
  explicit chunk-ID verification preserves the old encoder's recomputed IDs,
  even for a reader that does not verify identities itself. No chunk is skipped.
* Branch canonical re-encoding is unchanged.

Consequently accepted leaves reconstruct the same entries and would encode
to the input bytes/references. Error order and wording may change. The native
differential probe tests acceptance and decoded values, not error wording.
Its mutation corpus supplements this argument; it is not exhaustive proof
over all possible byte strings. Inherited qualification separately exercises
persisted corruption, GC, crashes, old snapshots and cached actions.
