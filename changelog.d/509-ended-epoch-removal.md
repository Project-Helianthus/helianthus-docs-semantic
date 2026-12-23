---
status: "unreleased change record; SemReg implementation is pending."
---
The kernel states one
[rule for removing ended records](../api/v1/kernel.md#removal-of-ended-records):
a retired source epoch, or the ended binding of a current epoch, leaves the
snapshot when nothing current and no observation within its retention refers to
it. The host refuses a late batch of a removed epoch, and a managed host may
restart from the accepted state and the entries after it. The limits keep their
numbers. The [driver contract](../api/v1/driver-contract.md) keeps the class and
cause of the last failure when no retry is scheduled, and calls the failure
interfaces accepted. No wire member is added and no version is raised.
