---
status: "unreleased change record; producer and target adoption remain pending."
---
The [thermal pack](../api/v1/packs/thermal-hvac-v1.md#observed-boiler-flow-receipt-lifetime)
defines a display lifetime for the addressed boiler flow observation. The
reading is fresh for 30 seconds from receipt, stale until 60 seconds and
expired at 60 seconds. A missed read keeps the original receipt.
