---
status: "unreleased change record"
---
`scripts/check_docs.sh` runs its five longest tests beside the others. Each
writes to its own file, is printed and counted after the sequence, and fails the
script when it fails. The tests that run are unchanged.
