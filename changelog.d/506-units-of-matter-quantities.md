---
status: "unreleased change record"
---
Eight catalog quantities get the unit that the Matter text states. The battery
time remaining and time to full of the storage pack are new catalog facts in
`unit.second`. The efficiency of a vehicle is `unit.metre_per_joule`, harmonic
currents are `unit.ampere`, harmonic phases are `unit.radian` and positive when
the phase leads, and the two grid carbon intensities are
`unit.kilogram_per_joule` of carbon dioxide equivalent. The tariff threshold
takes the unit of its tariff and has no direction or lower bound. The
[Matter 1.6.1 target](../api/v1/targets/matter-1.6.1-v1.md#units-of-eight-quantities)
names one factor for each of the eight and serves the two battery times and the
efficiency, which it also writes. The power of the `energy.esa` and
`energy.series` elements, of direct control and of a heat generator is `signed`,
positive for power that is taken
([graph EN-4](../api/v1/graph.md#12-power-and-energy-the-subject-rule)), and the
[eeBUS target](../api/v1/targets/eebus-spine-1.3.0-v1.md#direction-of-signed-values)
states the factor of each cited row. No version is raised.
