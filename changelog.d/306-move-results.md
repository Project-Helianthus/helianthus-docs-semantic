---
status: "unreleased change record"
---

# Results of the driver code move

The move manifests BB02, BB05, CC03, CC05, EE01, EE02 and EE03 now carry comparison results at the destination commits that are on main.
BB04 gains the case `bb04-growatt-prior-native-mcp`, whose output the gateway composes.
Cases that differ or could not be run have no new result; they are open comparisons.
`check` accepts a donor checkout whose HEAD is later than the donor commit, and `typed_replay.py` replays the typed-output vectors against ebusreg's publication owner.
