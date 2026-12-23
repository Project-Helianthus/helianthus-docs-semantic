---
status: "unreleased change record; the driver change is pending."
---
The
[low-voltage BMS CAN storage mapping gate](../api/v1/mappings/growatt-bms-can-storage-v1.md)
maps the current limits, the remaining and full charge, the cycle count and the
charge direction to elements of the storage pack. The highest and lowest cell
voltage are on a cell named by the index in the frame, with the pack as parent.
The gate adds the V1.08, common projection and addressed monitor profiles. A
LINK full capacity is the full charge, not the cumulative charge. Every value
without a target stays native with its reason. No version is raised.
