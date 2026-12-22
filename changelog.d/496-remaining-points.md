---
status: "unreleased change record"
---
The element catalog validator now bounds the planes of class-level facts,
services and capabilities, and accepts a native extension fact whose subject is
unresolved without a qualifier dimension. The
[driver contract](../api/v1/driver-contract.md#22-coherent-lifecycle-catalog-reads-and-publication-notifications)
exempts the unpublished view from revision equality and limits the withheld view
to startup failures. The
[PV pack](../api/v1/packs/pv-inverter-v1.md#fields-and-topology) keeps the
measurement type in the fact key.
