---
status: "unreleased change record"
---
The [manifest tool](../acceptance/tools/manifest/README.md#package-initialization)
refuses a move that leaves behind initialization writing a moved variable,
records every name of a multi-variable declaration, and does not count a name
bound inside a function as a package dependency. It compares every emitted
record of a pinned field, rejects a receipt whose output changes order or line
endings around an approved change, and judges a status change the same way when
it publishes a receipt and when it reads it.
