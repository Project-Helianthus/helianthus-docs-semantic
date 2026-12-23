---
status: "unreleased change record; implementation and consumer adoption remain pending."
---
A published setting value is an observation. The
[kernel rule](../api/v1/kernel.md#constraints-on-a-value-that-the-operation-sets)
admits a request with another value: the arguments are checked against the
declaration of the operation, and only the limits of the device or of its
specification refuse them. The battery charge and discharge limits, the charger
current and the scalar PV watt constraint have no exact-equality rule any more,
and the two `fixed_value` storage vectors admit the new value. A zone
temperature route without limits passes the value to the driver, and a room
temperature that is not on the advertised step is sent as requested
([driver contract](../api/v1/driver-contract.md#10-row-evaluator)). No version
is raised.
