---
status: "unreleased change record"
---
A value that a device does not report no longer removes the whole device from
the [Matter 1.6.1 target](../api/v1/targets/matter-1.6.1-v1.md#values-that-a-device-does-not-publish):
each attribute of that section lists its sources in order, and the published
value comes first. A battery without faults, a charger, a heat pump and a
hot water circuit have their endpoints. The rated battery capacity is left out
where no source states it, and the Device Energy Management part of a battery,
a charger and a heat pump exists only while the device publishes every mandatory
value of its cluster; the page lists both under the requirements that are not
met. A [`symbols` value](../api/v1/kernel.md#type-value) has 0 to 64 members:
the empty set says that no member applies and is different from a missing value.
No version is raised.
