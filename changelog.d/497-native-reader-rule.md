---
status: "unreleased change record"
---
The expected-outcome check reads the native-reader rule of the
[driver contract](../api/v1/driver-contract.md) from the `C-NATIVE-READER`
vector, which now lists its sentences in `expected.page_sentences`. The check
requires those sentences on the page, outside HTML comments and fenced examples,
and no longer judges the Markdown structure they stand in. The text of the
contract is unchanged.
