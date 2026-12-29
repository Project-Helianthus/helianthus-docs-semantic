---
status: "proposed contract text; the pre-dispatch architecture review, the Go types in the SemReg driver package and the runtime adoption are pending."
---

# Driver contract v1

This page is the stable interface every host programs against. It states how a
driver is composed into any host, how it publishes devices, values, relations,
sources and operations into SemReg, how identities stay stable, how several
sources of one element resolve, how a consumer that is also a driver reads
SemReg, and how a driver declares its diagnostic namespace for MCP and GraphQL.
A second host, such as an energy dispatcher or a building manager, needs nothing
from the gateway.

Each rule is followed by its source in square brackets: OPERATOR item numbers,
RULES rule numbers, decision and ruling identifiers, the approved design
contract it freezes, or a public file written as `repository:path`. The page
copies no specification text. Restricted specification text is cited by title,
version, and requirement identifier or scenario number only (OPERATOR item 34).

The numbered and named labels (OPERATOR items, RULES rules, decision and ruling
identifiers, design contracts) point at project decision records that are not
published in this repository. This page does not republish them: each rule
is the normative statement, and a label is a pointer for the project
owner, not public evidence. Until a public source index exists, a reader treats
a rule whose only support is such a label as a project decision, not as a fact
verified against a public source. Public source files are named as
`repository:path`.

The vectors that make each rule checkable are in
[`acceptance/contracts/`](../../acceptance/contracts/check_expected_outcomes.py).
Each vector has an `id` and a canonical `expected` outcome; the checker compares
the complete outcome for exact equality against its own independently written
expectation.

## 1. Scope and placement

- SemReg is the stable interface. It names no vendor and no register. [items 1,
  6; rule 2]
- A driver (`*reg`) holds all protocol knowledge and maps to SemReg in both
  directions as table rows. What a row cannot express is a compiled driver
  `RowHook`, declared next to its row. [items 1, 2; rule 4]
- A transport holds vendor-neutral bus mechanics. A driver uses the transport
  libraries. [item 7; rule 3]
- A host picks the drivers, passes configuration and serves the surfaces. The
  gateway exposes only hooks for mandatory protocol elements, for example eeBUS
  pairing, through which drivers extend it, and a driver extends the portal and
  MCP with its own elements. [items 1, 2]
- Imports point down only: host to driver to SemReg and transport. [rule 3]

## 2. Composition

- A driver exposes a public constructor. A host composes any subset of drivers
  with SemReg and receives every device, value, relation and method of those
  drivers. [items 4, 5; design contract 4]
- An instance plan carries an immutable configured `InstanceKey`, never a display
  name. Several instances of one driver kind run side by side and nothing is
  global to the process. [item 12]
- Transport claims are optional: a driver may have zero transports, and one that
  has a transport declares it. An existing transport claim may carry
  `LinkNodeSlot string`, the claiming driver's immutable configured slot for the
  link equipment it publishes itself. Empty selects the normal configured-link
  key construction. The durable `NodeKey` is formed in the actual installation,
  driver and instance scope from the configured parent plus the slot anchor. The
  field identifies equipment, not a session; it changes neither transport
  ownership nor exclusive-claim conflict matching. The same family then
  publishes on the reserved key, so there is no separate placeholder for that
  link. [SR93]
- Ordinary factory configuration is one record. The host owns dispatch to the
  chosen factory; the factory owns strict decoding of its two independent,
  owned byte operands. [approved runtime design 1]

  ```go
  type Config struct {
      Instance  string
      Enabled   bool
      Transport json.RawMessage
      Options   json.RawMessage
      SecretRef string
  }
  ```

  `Instance` carries the exact configured `InstanceKey` value and `Enabled` its
  configured flag. `SecretRef` carries the selected instance's optional
  `secret_ref` string unchanged; an omitted reference is empty. Neither the host
  nor generic planning resolves a secret or treats a neighbouring instance's
  reference as shared authority.
- A factory's descriptor declares the driver kinds the factory plans. The host
  knows the owner of a configured instance from these declarations alone and
  never calls a planning step, with a placeholder or otherwise, to find it. Two
  factories of one host must not declare the same kind. The host passes a
  configured instance, with its `SecretRef`, only to the factory that declares
  the instance's kind. An instance whose kind no factory declares is reported
  unmatched, receives no factory call and no reference, and the other instances
  start.
- `InstancePlan` carries `RetryPolicy`, the neutral record below. Normalization
  applies the preserved donor values and invents no other default.
  [helianthus-gateway:internal/drivermanager/manager.go]

  ```go
  type RetryPolicy struct {
      Budget       int
      InitialDelay time.Duration
      MaxDelay     time.Duration
      JitterRatio  float64
      Persistent   PersistentRetry
  }

  type PersistentRetry struct {
      Enabled      bool
      InitialDelay time.Duration
      MaxDelay     time.Duration
  }
  ```

  A negative `Budget` becomes 0. An `InitialDelay` of zero or less becomes one
  second. A `MaxDelay` below `InitialDelay` becomes `InitialDelay`. A
  `JitterRatio` of 0 becomes 0.2, a negative one becomes 0, and one above 0.5
  becomes 0.5. When `Persistent.Enabled`, its delays are normalized with the same
  initial and maximum rules; when it is not enabled they are left as given.
- Optional failure reporting in `semreg/v1/driver` covers start errors and
  terminal failures. The types are in `semreg/v1/driver/failure.go` and the host
  logic is in `semreg/runtime/life/supervisor.go` and
  `semreg/runtime/life/provider_failure.go`.
  [SemReg pull request #306](https://github.com/Project-Helianthus/helianthus-semreg/pull/306/files)

  ```go
  type FailureClass string

  const (
      FailureDialFailed      FailureClass = "DIAL_FAILED"
      FailureTimeout         FailureClass = "TIMEOUT"
      FailureTransportClosed FailureClass = "TRANSPORT_CLOSED"
      FailureOther           FailureClass = "OTHER"
  )

  type FailureDetail struct {
      Class FailureClass
      Cause string
  }

  type RejectedConfiguration interface {
      ConfigRejected() bool
  }

  type DetailedFailure interface {
      FailureDetail() FailureDetail
  }

  type TerminalFailureDetailSource interface {
      TerminalFailureDetail() FailureDetail
  }
  ```

  `FailureClass.Valid()` reports membership in the closed set above.
  Drivers supply `Cause` as short display text and omit sensitive information.

  The host uses `errors.As` on the error returned by `Instance.Start` to find
  `RejectedConfiguration` and `DetailedFailure`, including through wrapping.
  If `ConfigRejected()` returns true, the host reports `CONFIG_INVALID` and
  skips retry. When the host schedules a retry for a start error that supplies
  `DetailedFailure`, it includes the `Class` and `Cause` from `FailureDetail()`
  in the instance's retry status. If the error chain also supplies the host's
  existing lifecycle failure detail, that detail takes precedence. The
  existing retry rules determine eligibility.

  After a successful start, an admitted `Instance` that implements
  `TerminalFailureSource` signals a terminal failure by closing its
  `TerminalFailure()` channel. If the plan has a positive retry budget or enables
  persistent retry, the host looks for `TerminalFailureDetailSource` on that
  instance after the channel closes and calls `TerminalFailureDetail()` once
  if available. The driver makes the detail available before closing the channel
  and returns it promptly. The host attaches the detail to the retryable
  `DEPENDENCY_UNAVAILABLE` failure and carries it into the retry status, whose
  reason is `RETRY_SCHEDULED`. With neither retry option, the host reports
  `PROVIDER_UNAVAILABLE`.

  The host keeps the class and cause of the last failure when it schedules no
  retry. A start or a running instance that ends in `FAILED` states them in the
  instance's status, beside the reason of that state. This includes a rejected
  configuration (`CONFIG_INVALID`), a start error that the retry rules do not
  retry, a used-up retry budget (`RETRY_EXHAUSTED`), and a terminal failure with
  neither retry option (`PROVIDER_UNAVAILABLE`). For a start error the host takes
  them as it does for a scheduled retry, including the precedence of its own
  lifecycle failure detail. For a terminal failure with neither retry option it
  also looks for `TerminalFailureDetailSource` after the channel closes and calls
  `TerminalFailureDetail()` once if available. The class and cause are those of
  the last failure only: when that failure supplies no detail, both are empty and
  no earlier detail stands in. They stay readable while the instance reports that
  `FAILED` state. SemReg implementation of this paragraph is pending.

  A detail with empty `Class` and `Cause` stays empty. For any other detail,
  the host reports a class outside the closed set as `OTHER`, including an
  empty class paired with a cause. Before showing the cause in a view, the
  host redacts addresses and bounds the text to 160 printable ASCII characters
  on one line.

  All three interfaces are optional. A driver that implements none of them
  behaves as before. `Plan`, `Construct`, `Start`, `Stop`, `FenceWithdrawal`,
  `RetryPolicy`, and the terminal failure channel are unchanged.
- The embedding application can set `StartupBudget` on `OpenHost` to extend
  the deadline for new START and RESTART work. A driver may need additional time
  to finish its first native acquisition at the protocol's own cadence.
  Go applications using `semreg/host.Open` pass the same value in
  `host.Config.StartupBudget`. This is a typed embedding option outside
  the host JSON configuration.
  Values from zero through 30 seconds keep the default 30-second budget.
  A negative value is invalid. RESTART shares one deadline between cleanup and
  replacement. Each STOP or cleanup attempt keeps its existing bound. When
  STOP or RESTART cancels an in-progress START, its cleanup deadline is the
  earlier of the existing startup deadline and one operation budget from
  cancellation. Retry, wake, repeated desired-state requests and recovery do
  not extend a persisted deadline. Attempt count, source fencing and shutdown
  rules remain in force. The
  [host startup test](https://github.com/Project-Helianthus/helianthus-semreg/blob/001e2cc926f5d870a1d310d0ba088c3dcfd1c992/semreg/runtime/host_startup_budget_test.go)
  covers normalization and the deadline for new RESTART work. The
  [lifecycle startup test](https://github.com/Project-Helianthus/helianthus-semreg/blob/001e2cc926f5d870a1d310d0ba088c3dcfd1c992/semreg/runtime/life/startup_budget_test.go)
  verifies the cleanup clamp when typed and untyped drivers cancel startup.
- One installation clock feeds the ordinary lifecycle and the managed publisher
  through the runtime configuration, with the wall sample and the recovery
  continuity kept as distinct operands. The runtime's installation calendar
  service supplies the session's `Calendar() Calendar` port when a native
  acquisition uses civil dates. `Calendar.BeginAcquisition() CalendarAcquisition`
  returns an immutable acquisition: `Reference() CalendarReference` exposes the
  one observed `time.Time` and the exact civil year, month and day, with the
  previous-year and previous-month operations, and `Check(Calendar) error` keeps
  the same-calendar generation and civil-day guard. The runtime owns calendar
  selection and drives it from the same clock. A driver uses it for native
  date-dependent queries only, never as a freshness or retention clock or as an
  identity. [approved runtime design; item 6]
- Factory-owned early dispatch is an optional interface. The driver performs the
  exact command recognition and owns any child command; the host calls the
  selected factories that implement it before configuration parsing, returns the
  handled exit code or error, and holds no protocol argument switch. A factory
  that does not implement it is not called. [approved runtime design]

  ```go
  type EarlyDispatcher interface {
      DispatchEarly(context.Context, []string) (handled bool, exitCode int, err error)
  }
  ```
- Each driver declares its families and their composition evidence when it
  registers through this contract, in any host. SemReg stores no vendor family
  row and no gateway composition record. The family evidence is `module` and
  `version`, omitted when empty; a claimed composition requires both and
  `composition_verified=true`, and `not_composed` carries neither and has
  `composition_verified=false`. This is the evidence of the driver's own
  registration, not a gateway token. The vocabulary is that of the
  [family catalog contract](family-catalog-v1.md#composition). [design 3.4;
  PA03; PA21; R3-028; R3-087]
- The family list is every family the registered drivers declare, with no fixed
  count. A consumer's pinned list names the required families; a missing
  required family is rejected, a valid additional family that a linked driver
  declares is admitted, and an unknown member of a Family object is rejected.
  `not_composed` and `no_producer` record the current state with its reason and
  leave what exists available. [rules 6, 14; F4-108; F4-215]
- The session passed to `Instance.Start` carries `Native()`, `SemanticInput()`,
  `ScopedOperations()`, `Calendar()` and the session's own transactional
  publisher. [sections 7 and 9]
- The managed host also supplies the optional
  [resource identity port](#41-managed-driver-resource-identity).

### 2.1 Native recovery admission

This process-local lifecycle observer contract is proposed for SemReg
implementation. A successful `Instance.Start` makes a native lifetime eligible
for admission. It reaches admitted `RUNNING` when the lifecycle owner commits
the running transition for that exact start, after the admission hold clears
and while the attempt is still current. This applies to the initial start and
to automatic replacements. Admission of an outer host lifetime into native
recovery in `BACKOFF` leaves native admission pending until a native start
reaches `RUNNING`.

The observer correlates successful start, running admission and loss by the
configured instance, its outer host lifetime (source epoch and host
generation), and the native lifetime created by that start. Automatic
replacements can share the outer lifetime. A native generation can serve as
that identity if the lifecycle owner uses it to correlate successful start,
guarded running admission and loss for the same attempt. Any separate
identifier for the same start needs an explicit association established by
the lifecycle owner. Latest status, coincident timestamps and independently
advanced counters without that association are insufficient evidence.

Record a correlated admission notification at the guarded running decision,
before a subsequent loss or replacement can overtake it. The observer must be
able to relate that decision to the same start and loss in lifecycle order
even when it processes them late. A successful start, clearance of the hold,
or a queued state update alone is insufficient. A replacement establishes a
recovery when its own running admission is recorded. If the owner establishes
loss while that start is still awaiting admission and retires it without
committing `RUNNING`, the outcome is refused admission. If the observer lacks
the evidence to distinguish the two outcomes, it leaves the outcome unknown.

For example, within one outer lifetime an initial start is admitted, then
lost. Replacement A starts, is admitted and is lost. Replacement B starts and
is lost while held, so it is retired without admission. Replacement C starts
and is admitted. An observer that catches up when C is running can identify
A's recovery followed by loss and B's refused admission from their own
correlated outcomes. C's admission is evidence for C alone. Once explicit
`STOP` or `RESTART` fences the outgoing lifetime, late observations from it
cannot establish or alter a recovery in the stopped or successor lifetime.

#### Retry decisions after a failed native start

For a current lifetime with observation enabled, the lifecycle owner
associates an identity with each `Instance.Start` call before invoking it,
including calls that fail before creating a native generation. A retry
scheduling decision identifies the configured instance, source epoch, host
generation and exact failed start. Carry that association through cleanup
until the owner settles the attempt. Failures before `Instance.Start` is
called have no native start to correlate.

Settle the failed start's cleanup under the existing lifecycle rules before
deciding whether to schedule. Fence the failed start's work, apply the existing
close and withdrawal rules, and preserve any pending withdrawal as an
obligation for the next start. An unconfirmed close still quarantines the
runtime and prevents retry. Fencing the failed native work leaves its identity
available for the scheduling decision while the owning operation and outer
lifetime are current.

After cleanup, record the scheduling decision at the guarded commitment of a
pending retry under the existing policy. Order the commitment and its evidence
together against the operation and outer lifetime fences, and before the retry
can execute or be canceled. A retryable error is an input to that decision.
The recorded decision proves that the owner actually scheduled a retry for the
failed start.

| Outcome | What the observer can establish |
| --- | --- |
| Scheduled, then canceled by `STOP` or `RESTART` | The fence cancels the pending retry before it invokes `Instance.Start`, possibly before anyone reads `BACKOFF`. The scheduling decision remains evidence for the original failed start within the retention window. |
| Scheduled, then retried | The failed start keeps its scheduling decision. When the retry invokes `Instance.Start`, that call has its own identity and its own outcome, even within the same outer lifetime. The schedule alone establishes neither invocation nor admission. |
| Retry exhausted or start failure is terminal | The owner settles the failure with no retry scheduled for that call. A retryable classification can still end in exhaustion. |
| `STOP` fences the attempt before scheduling | The old attempt can finish cleanup, but cannot commit a retry for that lifetime. The same ordering applies when `RESTART` fences the outgoing lifetime first. |

`Snapshot` and `Watch` keep their latest-state behavior. Ordered process-local
evidence keeps the correlated decisions available to a delayed observer within
bounded retention, including when updates coalesce across `STOP` or `RESTART`.
The decisions remain historical evidence for their original calls and give no
authority over the successor.
Report a gap when the reader's requested evidence is outside the retention
window. Leave any outcome that depends on missing or unavailable evidence
unknown. Establish that no retry was scheduled only from evidence of the
correlated failure settlement or of the fence winning before commitment. A
missing decision or a later snapshot alone is insufficient. Establish
cancellation or execution only from evidence relating it to that schedule.

The proposal adds read-only observation of the existing policy decision. Retry
policy, control and logging stay with their existing owners. The existing
lifecycle behavior is described by `admission_observation.go`, `instance.go`
and `manager.go` under `semreg/runtime/life`.
[SemReg pull request #312](https://github.com/Project-Helianthus/helianthus-semreg/pull/312/files)

#### Retry decisions after an accepted provider loss

A native start that reached `Instance.Start` successfully can later be lost.
The failed-start contract above is unchanged. This subsection extends the same
optional, bounded admission observation to a retry that the owner commits
because an accepted provider loss ended a native start. The decision belongs to
the start whose loss caused it, not to the next start and not to the latest
status.

An accepted loss is one the lifecycle owner accepts for the current native
start under the existing correlation rules: the configured instance, source
epoch, host generation and exact native start, while the operation and the
outer lifetime are current. The loss may follow admission or may be established
while the start is still awaiting admission. A report the owner does not accept
records neither a loss nor a decision. A loss alone does not establish a retry.
The existing policy decides whether a retry is scheduled, and a retryable
classification can still end in exhaustion.

When an accepted loss results in an actual retry commitment, the owner records
one decision that identifies:

- the configured instance, source epoch, host generation and the exact native
  start whose accepted loss caused it, as already correlated for that loss;
- the retry ordinal, equal to the attempt in the retry status committed with
  the decision;
- the due time as the same UTC instant as that status.

The ordinal and due time are set together or not at all. They are the
committed values, not a prediction. The ordinal can restart at 1 for each
recovery after an admitted start is lost, so neither the ordinal nor the due
time identifies the start. Attribution comes from the start identity carried by
the decision.

Order the evidence for one loss as follows. The owner records the accepted loss
first, then withdraws effective capability under the existing rules, then
commits the retry, with its decision, together under the operation and outer
lifetime fences. All of this happens before the retry can execute, be canceled
or be superseded by a replacement start. The decision names the same start as
the loss it follows. If the outer fence or a newer operation wins before the
commitment, no decision exists for that loss, and the loss evidence remains. If
the existing cleanup rules prevent a retry, such as an unconfirmed close that
quarantines the runtime, no decision exists. Cleanup, close proof, the retry's
timer and the replacement's own start are separate owner steps with separate
evidence.

| Outcome after an accepted loss | What the observer can establish |
| --- | --- |
| Loss of an admitted start, retry committed | The decision attributes the ordinal and due time to that start. It establishes that the owner scheduled a retry. It establishes neither that the replacement's `Instance.Start` was invoked nor that it was admitted. |
| Loss while awaiting admission, retired without `RUNNING`, retry committed | The start has a refused admission, and the decision attributes the retry to that same start. Compare evidence by start identity. This contract does not fix where the retirement falls relative to the decision, so the observer must not infer from that position. |
| Scheduled, then canceled by `STOP` or `RESTART` | The fence cancels the pending retry before it invokes `Instance.Start`, possibly before anyone reads `BACKOFF`. The decision remains evidence for the lost start within the retention window. Cancellation needs evidence that relates it to that schedule. |
| Scheduled, then retried | The decision stays with the lost start. The replacement has its own identity and its own start, admission and loss outcomes, even within the same outer lifetime. |
| Retry exhausted, or the loss is terminal | The owner settles the loss with no retry scheduled. The observer can establish that only from evidence of the loss's settlement, or of the fence winning before commitment. |
| Fence wins before the commitment | No decision exists for that loss. The loss, if it was accepted, stays recorded. |
| Observation not enabled | No decision evidence exists. The outcome is unknown, and the existing latest status is unchanged. |
| Requested evidence outside the retention window | The reader receives a gap. Conclusions that depend on the missing events are discarded and the outcome is unknown. |

The decision does not say what caused it by itself. An observer separates a
loss-caused decision from a failed-start decision by the start's own evidence:
an accepted loss for that start, or a failed `Instance.Start` call with no
successful start. If that evidence is missing or lies outside the retention
window, the cause is unknown. The decision can still be attributed to the
start it names. The contract fixes what must be attributable, not the spelling
of the record. SemReg may carry it in the existing retry-decision record or in
a distinct one.

For example, within one outer lifetime the delayed reader has not read since
before start `S1`, and the due times below are synthetic:

| Order | Evidence in the journal | Attribution |
| --- | --- | --- |
| 1 | `S1` started and admitted | `S1` is a recovery. |
| 2 | `S1` lost | The accepted loss of `S1`. |
| 3 | Retry decision for `S1`, attempt 1, due `T1` | Owned by `S1`. The ordinal and due time describe this schedule only. |
| 4 | `S2` invoked, started and admitted | `S2` has its own evidence. The decision at 3 does not establish this. |
| 5 | `S2` lost | The accepted loss of `S2`. |
| 6 | Retry decision for `S2`, attempt 1, due `T2` | Owned by `S2`. The ordinal restarted at 1. |

At the time the reader catches up, the latest status can be `BACKOFF` for
attempt 1, due `T2`, and notifications for the first and second `BACKOFF` can
coalesce into one. A `BACKOFF` the reader cached earlier, also attempt 1, can
belong to the first loss. The reader pairs neither status with a loss by its
ordinal, its due time, a timestamp or its position relative to other status
reads. It uses the decisions at 3 and 6, each with its own start identity. Step
3 then attributes attempt 1 and due `T1` to `S1`, and step 6 attributes attempt
1 and due `T2` to `S2`, even if the schedule at 6 has since run and a later
replacement is admitted. A later `RUNNING` snapshot proves nothing about either schedule.
If the retention window dropped step 3, the reader reports a gap and leaves the
first schedule's attribution unknown. It does not attach the cached `BACKOFF`
to `S1` or to `S2`.

`Snapshot` and `Watch` keep their latest-state behavior, and this addition
does not alter retry policy, retry status, the failed-start decision or the
decision to start a replacement. The observation stays read-only and bounded:
it adds no hook, callback, command, switch or limit that a driver or an observer
can use to influence scheduling, and it runs no observer code in the owner's
critical path. Ordering and retention are the existing process-local ones.
Decisions are historical evidence for their original starts and give no
authority over a successor lifetime.

### 2.2 Coherent lifecycle catalog reads and publication notifications

This process-local host read is a contract pending implementation in SemReg.
No released SemReg type or method provides it yet. It adds one method to
`host.Site` next to `Snapshot` and `Watch`:

```go
func (s *Site) WatchLifecycleCatalog() (life.Catalog, <-chan struct{})
```

The method takes no reference, context or option, and returns no error. It
passes the lifecycle service's cached view and a signal for its next
publication through unchanged. It is additive: instance decisions, `SetDesired`,
`Snapshot`, `Watch`, external tools and lifecycle events keep their meaning,
and no existing signature changes. The current service already holds the
coherent view and serves it to `List` and to the per-instance reads. The source
of that baseline read behavior is the pair of owner files
`helianthus-semreg:semreg/runtime/life/service.go` and
`helianthus-semreg:semreg/host/host.go`, as they stand at the result of the
merged
[SemReg pull request #323](https://github.com/Project-Helianthus/helianthus-semreg/pull/323)
(merged 2026-12-15). They are evidence of the current service only and not of
the new method.

#### Catalog value

The returned `life.Catalog` is one view and carries three things:

| Field | Meaning |
| --- | --- |
| `Revision` | The one catalog revision of this view. Every entry carries the same value. |
| `Drivers` | Every served instance, each by its full `InstanceID` exactly as configured, ordered bytewise by that identity. No display name, prefix or shortened form stands in for it. |
| `EventCursor` | The cursor of the newest lifecycle event emitted at or before this view, provided the retained event window still reaches it. After a publication that marked a gap, it is instead a cursor the retained event window reaches, as set out below. |

The value is detached: the caller owns the entry slice and the host keeps no
alias to it, so a later publication or a caller's edit changes neither.
Entries are the existing `life.DriverStatus` values. Their fields, including
each instance's `DesiredRevision`, keep the meaning they have for `Snapshot`.

The catalog revision orders views. It is not a desired-state precondition. The
`precondition` operand of `SetDesired` is the target instance's own desired
revision, and a caller takes it from that instance's entry, never from the
catalog revision. The catalog revision can advance for an observed transition
that leaves every desired revision unchanged. A view whose revision is equal to
an earlier one has the same content, except for the unpublished view. Before the
service has published a view, the read returns an empty view with `Revision`
zero. A first view published after startup failed to read the store can also
have `Revision` zero and list every configured instance as `FAILED`. A reader
does not treat that unpublished view and a later view of revision zero as equal
content. Nothing in the catalog read grants, reserves or checks admission for a
later request.

The catalog is also not the embedding application's own publication. An
application that combines it with other state, for example its own identities
or availability, owns that combined publication and its consistency. The host
read makes no claim that the catalog and any application state were sampled
together, and it adds no field for the application's data.

`EventCursor` lets a reader continue from this view with the existing event
read: events after that cursor are the ones this view does not yet show. The
read adds no event of its own. When the retained event window no longer
reaches a reader's cursor, the existing resynchronization rule applies and the
reader continues from the cursor of a fresh catalog.

A publication that marks a gap in the event window without appending an event
is still a publication of a changed view, and it closes the signal. The
`EventCursor` of the view that follows it is a cursor the retained event window
reaches, so a reader that resynchronizes from a fresh catalog resumes with the
existing event read and does not meet the same gap again. A catalog never
carries the cursor that the gap invalidated, even when that cursor belongs to
the newest event emitted. A reader that finds a cursor unreachable on a fresh
catalog's own cursor first calls `WatchLifecycleCatalog` again. The reader
decides only by comparing the new catalog with the earlier sample, and never
by whether the earlier sample's signal has closed, since a closed signal can be
a spurious wake. If the new catalog shows a different revision or
`EventCursor`, a later publication, possibly a second gap, landed between the
sample and the event read. That is a valid sample that has been overtaken, and
the reader resynchronizes again from the new catalog. Only when the new
catalog shows the same revision and `EventCursor` as the sample, so that
nothing was published since, does the reader treat the unreachable cursor as a
defect of the view, and it does not loop on it, even when the earlier signal
has closed. A nil signal on that second call means that watching has ended, and
the reader stops as for any other nil signal and does not report a defect.

#### Read path

The read serves the cached view that the lifecycle service publishes. It makes
no store write, no store read, no wait for a reconciler, a decision, an
executor or a recovery adapter, and it starts no work. It does not create a
view when none has been published and does not repair or refresh one. It
reports what the service has published at the moment of the read.

#### Pairing with the change signal

The returned channel closes on the next publication of the view after the one
the catalog shows. The two results are one sample: the catalog and the signal
are taken so that no publication falls between them. A publication that
completes before the sample is in the catalog and does not close the signal.
A publication after the sample that shows a different revision, or the first
view, closes the signal. There is no instant at which
a change is missed between sampling the view and subscribing to the signal.

- A new view is visible to `WatchLifecycleCatalog` before any signal for it
  fires. A reader woken by the signal and rereading finds a view at least as
  new as the one that woke it.
- Publications may coalesce. One closed signal can stand for several
  publications, and the reread shows the latest. A reader never counts wakes
  or derives intermediate views from them. A wake can also be spurious: the
  reread can show content equal to the sampled view, and the reader compares
  instead of assuming a change.
- Each signal is single-use. After it closes, a reader calls
  `WatchLifecycleCatalog` again for the next catalog and the next signal.
  The host never reuses a closed channel, and never sends a value on it.

The existing event wake is not enough for this. Today it fires only when a
publication appends an event or marks a gap, and the initial view and a view
re-exposed after a failed or deferred publication can be published with no
event. The new signal must close for every publication of a changed or first
view, whether or not the publication carried an event. A publication that only
re-exposes the view the sample already shows, at the same revision and so with
the same content, requires no wake: the waiting reader has missed no change.
An implementation may leave the signal open or close it for such a retry, and
both conform; a reader that is woken treats it as a spurious wake. This
latitude covers only a retry whose revision equals the sampled one. A retry
that publishes any other revision, or the first view, even one of revision
zero, must close the signal.

| Situation | Contract |
| --- | --- |
| Empty view | A view with no entries is valid and has an empty `Drivers`. Zero entries is not evidence that no instance is configured. The signal still closes when the view first gains entries. |
| Initial publication | The first view the service publishes closes the signal paired with an earlier empty read, though it carries no event. A reader that sampled before startup completed sees it. |
| Deferred publication | A view whose publication failed and is retried later closes the signal when it finally publishes a view other than the one the sample shows, even when the retried publication appends no event. A retry that republishes the sampled revision may leave the signal open or close it as a spurious wake, as in the paragraph above. Before then the read keeps showing the last published view. |
| Read-only view or unavailable control state | The host serves the view the service published. When startup fails on a read-only or unavailable store, the service publishes its own withheld view, with entries it already carries. A store that becomes read-only or unavailable after a successful startup yields no withheld view: the publication is deferred and the last published view stays, so its entries can still be `RUNNING`. The absence of a withheld status is therefore no evidence that control is available. The read adds no entry, status or failure to either view. The reader does not infer a desired state, or a recovery, from the read. |
| Shutdown of the watch | When the host stops, a waiting reader is released so that it does not wait forever. That release is a wake and not a publication. The next call returns a nil signal. |
| No fabrication | The read adds no event, no failure, no status, no refusal reason and no revision. It reports no error for a stopped host; a nil signal is the only end-of-watch indication. |

A nil signal means that watching has ended, and the reader must not wait on it.
The catalog returned with it is the last published view, detached as usual. The
reread, and not the wake, tells a reader that watching has ended: a reader
released at shutdown calls again, finds the nil signal and stops. It does not
treat the end of watching as a change, a failure or a reason for any lifecycle
request, and the host fabricates no event, status or failure for it.

#### Per-reference Watch stays distinct

`Watch(ref)` keeps its behavior. It reports one instance and closes when that
instance's state next changes. A catalog publication that changes only other
instances, or only the catalog revision, does not close it. The catalog
signal closes for any publication of a changed view. A caller that needs a
single instance reads the catalog or `Watch(ref)`, and one does not replace the
other. A reader never builds the catalog by joining independent `Snapshot` or
`Watch` results, since those reads can come from different views.

#### Status

- Pending implementation: the method, the nil signal, the wake for a
  publication without an event, and the detached copy. A claim that they are
  delivered needs the SemReg implementation and its tests. No test is cited
  here for them.
- Unknown: whether a revision-zero empty view is distinguishable by value from
  a configured set of zero instances. A reader uses the signal and the first
  non-empty view, and does not decide this from the value.
- Unknown: the bound on how long a failed publication stays deferred. The
  contract fixes only that a retry that publishes a view other than the sampled
  one closes the signal.
- Unknown: the SemReg version that first carries the method. This page
  names no version until a released one exists.

### 2.3 Scoped application recovery before host startup

This additive embedding contract is pending implementation in SemReg. The
embedding application owns restoration of its committed state. It supplies
the optional field on `host.Config`, and `host.Open` forwards it through
`runtime.HostOptions` to `runtime.OpenHost`.

```go
RestoreBeforeStart func(context.Context) ([]life.Ref, error) `json:"-"`
```

The field is process-local and has no serialized form. The host keeps its
existing store, lifecycle decisions, and protocol-neutral inputs. A nil hook
preserves the existing startup behavior.

#### Ordering and error scope

With a hook supplied, lifecycle startup runs the existing host recovery and
installation steps first, then invokes the hook once before admission or any
lifecycle executor call. With committed host material, registry restoration
precedes installation even when registry restoration reports a scoped error.
With an empty host store, the empty restoration precedes installation, which
runs only if the empty restoration succeeds. Both recovery paths invoke the
application hook, including when host recovery reports a failure that the
lifecycle service can handle. A startup that fails before entering recovery
does not call the hook. The hook receives the startup context. Its work must
honor cancellation, and a canceled startup during recovery returns the
cancellation cause without admitting or starting instances. Factories, later
transitions, and reads never rerun the hook.

On success the host ignores the returned references and retains any native
failure. On error the host resolves each `life.Ref` against the active plan
using both its `Driver` kind and its `Instance` key. Repeated matches name
one instance. An empty list or a list containing any reference outside the
active plan leaves the full affected scope uncertain. The host withholds the
entire active plan in that case, including peers whose references were not
returned. If the plan is empty, the host still surfaces the error.

The host retains the native causes and their existing affected scopes,
including the host recovery material's instance IDs for an unscoped native
error, or the whole plan when neither a native scope nor material IDs are
available. When native and application recovery both fail, the host supplies
one `life.RestoreError` with the union of the affected instance IDs and keeps
all underlying causes in its error chain. The lifecycle service reads the
scope from the first matching `RestoreError`, so joining separate scoped
wrappers without forming that union can leave an affected instance admitted.

#### Lifecycle outcome and verification

An otherwise eligible instance affected by the restore failure reports
`FAILED` with `DEPENDENCY_UNAVAILABLE`, even if its committed desired value
is `STOPPED`. Existing disabled and internal-failure observations keep their
precedence. Subject to the earlier decision checks, START and RESTART for an
affected instance are refused at row 7 with `FAILED_PRECONDITION`. No affected
endpoint opens, and withholding and refusal leave the durable desired value
and revision intact. Healthy peers eligible to run still reconcile and start.
The caller can inspect the `Start` error chain for `life.SemanticError` with
operation `restore` and the affected instance ID, and can inspect the scoped
`life.RestoreError` and underlying causes. An unrelated fatal startup error
continues to prevent admission and is reported through the existing fatal
startup path.

These are conformance cases for the SemReg implementation and its embedding
caller. Use a synthetic executor to observe native start and check the
committed desired values and revisions before and after the refusals.

| Recovery case | Required outcome |
| --- | --- |
| Successful hook with empty or populated host recovery | The ordered trace shows host recovery, applicable installation, one hook call, then the first native start. Subsequent reads and transitions leave the hook count at one. |
| Native failure and successful hook | The native cause and scope remain visible. Returned references from the successful hook do not withhold peers. |
| Application failure for an enabled instance with committed `STOPPED` | The instance is `FAILED` with `DEPENDENCY_UNAVAILABLE`. START and RESTART with current revisions refuse at row 7. Its endpoint never opens and `STOPPED` and its revision are preserved. An eligible peer starts. |
| Native and application failures for different instances | Both causes are discoverable and both instances are withheld, including one with committed `RUNNING`. The withheld instances' desired values and revisions remain intact and an unrelated eligible peer starts. |
| References that differ only by driver kind or only by instance key | Each error with a valid scope withholds only the exact references in the plan. A peer sharing either coordinate remains eligible. |
| Failed hook with empty, wholly unknown, or mixed known and unknown references | The full active plan is withheld and the cause is visible. No native start occurs. An empty plan still surfaces the cause. |
| Canceled recovery, unrelated fatal startup error, or nil hook | The hook receives the startup context and cancellation during recovery prevents startup. A fatal error before recovery returns without invoking the hook. With nil, startup follows the existing recovery and installation path. |
| Serialized host configuration | The callback is omitted and cannot be supplied by configuration data. |

The baseline is the source tree produced by the merge of
[SemReg pull request #325](https://github.com/Project-Helianthus/helianthus-semreg/pull/325).
The following paths and line ranges refer to that merge result.

| Source path and lines | Existing behavior |
| --- | --- |
| `semreg/runtime/host_open.go`, 93–113 | `hostRecovery.Restore` and `hostRecovery.RestoreEmpty` order registry recovery and installation. |
| `semreg/runtime/life/service.go`, 449–516 | `(*Service).start` scopes restoration failures and withholds affected instances before it starts eligible reconcilers. |
| `semreg/runtime/life/service.go`, 852–866 | `(*Service).planner` refuses admission at row 7 for a recovery-blocked instance. |
| `semreg/runtime/life/recovery.go`, 44–57 | `RestoreError` carries the affected instance IDs and exposes the underlying cause through `Unwrap`. |
| `semreg/host/host.go`, 166–208 | `run` uses `ownerScoped` to distinguish owner-scoped startup errors from fatal errors. |

The cases above specify the pending application hook and its composition with
this baseline. The first SemReg release with the hook is unknown. ZS228 uses
the contract to address the startup failure in
[Gateway #1888](https://github.com/Project-Helianthus/helianthus-gateway/issues/1888#issuecomment-7737947673).

### 2.4 Staging and committing related host publications

The implementation baseline is the source tree produced by the merge of
[SemReg pull request #367](https://github.com/Project-Helianthus/helianthus-semreg/pull/367).
The source paths below refer to that tree.

**Current behavior.** The embedding application configures
`HostPublicationGrants`. Each grant names one persisted source and its
explicit set of asset homes. `Site.OpenOwnedPublication(ctx, source)`
acquires that source on the started site and fences any previous handle for it.
`OwnedPublication.Publish(ctx, batch)` validates, seals and applies one
`PublicationBatch` for one granted home. SemReg owns the epoch, generation,
sequence and expected semantic revision. `Withdraw` ends the source one home at
a time. One commit for the home explicitly changes each resource that the source
owns there from `current` to `withdrawn`, with a new revision
([graph section 6.7](graph.md#67-resource-lifecycle)), and retires the source
epoch. The driver's `Session.Publisher().Begin`, `Stage` and
`Commit` already separate staging from visibility for a single ordinary
batch. The kernel's [detached fork](kernel.md#publicationkernel-detached-fork)
can validate prospective changes for one asset without touching its live
state. Neither gives the host-owned handle a multi-home commit. The current
recovery path can apply a batch before the accepted outcome is durably
recorded. An error writing that outcome can therefore follow live visibility.

See `README.md`, `semreg/host/owned_publication.go`,
`semreg/runtime/host_owned_publication.go` and `semreg/runtime/cut_recovery.go`.

**Required owner behavior (implementation pending).** The missing surface is
private staging and one accept-or-discard decision for a related set of
ordinary batches under an active host-owned handle. It covers one home when
the application must decide whether to admit a new subject with its first
observations, and several homes when a move or exchange must be seen together.
It reuses the configured grant, record shapes and validation. The application
can inspect the prospective result within the grant and decline it before
commit. SemReg owns final admission, publication and recovery. The embedding
application, including a gateway hub, uses the grant in its existing role.

- **Stage privately.** Use the exact source and admitted homes. Stage the
  subject, its binding and identity link where required, its first
  observations and any other required records together. Validate references
  against the prospective state, so a first observation can refer to its
  staged subject. Staging and inspection do not change current snapshots,
  ownership, revisions, publication sequences, cut cursors, replay, or
  notifications. Recovery never replays staged intent as an accepted change.
- **Admit the final placement.** Check the active handle and grant, current
  ownership, identity, revisions, dependencies and catalog rules at commit.
  Evaluate the complete proposed placement, including departures and
  arrivals. A move keeps the record's public identity with exactly one
  current home after commit. An exchange keeps each moved identity with
  exactly one current home. Candidate identities, source lineage and evidence
  keep their existing meanings. Home-bound references must resolve under
  the resulting placement. Preserve required non-current evidence under its
  existing lifecycle rules without causing a cut identity conflict. Refuse a
  collision, dangling dependency, fenced handle, ungranted home or change
  that would override another publisher. If a concurrent change invalidates
  the inspected result, refuse it and preserve the intervening commit.
- **Make one durable decision visible.** A successful commit has one
  visibility point in the host's ordered publication stream, backed by an
  accepted outcome for the whole set. A reader before it sees the prior
  placement. A reader after it sees every affected home at its new state.
  Capture and cursor replay agree on the transition, with no intermediate
  withdrawal, duplicate current identity, or subject-only first snapshot
  when its observations were included. Per-asset snapshots and their
  revision rules still apply. Previously captured views stay immutable.
- **Preserve the accepted state on refusal or failure.** Discard and
  cancellation before acceptance, validation refusal, or a failed commit
  with no accepted outcome leave all affected snapshots, including any
  partial last-known-good state, and their ownership at the prior accepted
  state. They publish no cursor step or notification.
  On restart, recover the whole last accepted state, ignoring incomplete or
  refused staging. If the commit was durably accepted before interruption,
  recover every member even if the caller missed the response. A lost
  response or an uncertain store outcome is not a refusal: resolve it from
  the owner's durable outcome before treating the operation as rejected or
  repeating it. A failure cannot expose or recover a subset of the set.
  Unrelated publishers' records and commits, including those sharing a
  touched home, keep their ordinary publication and recovery behavior.

Check in SemReg with a move and a two-way exchange, a new subject with its
first observations, and a peer publication in a touched home. Observe both
sides of each accepted commit in captures and replay. Refuse the new subject
after staging and verify the prior snapshots, cursors and restart result.
Interrupt at the durable outcome boundary and verify recovery on both sides
of it. A visible intermediate state, a duplicate or missing moved record, or
replay of a refused observation falsifies the contract. The staged operation's
Go signature and durable representation remain open. The
[grouped read contract](graph.md#251-grouped-capture) uses the same committed
state without expanding read scope.

### 2.5 Restoring a withdrawn subject under a successor source

A host can start with a different source identity for equipment it already
published. The `ResourceID` does not depend on the source, so the new source
presents the subject that the earlier source withdrew. This section states when
the host admits that publication in the same home.

**Current behavior.** The baseline is the source tree produced by the merge of
[SemReg pull request #374](https://github.com/Project-Helianthus/helianthus-semreg/pull/374).
The graph lets a `withdrawn` resource become `current` again and keeps `retired`
final ([graph section 6.7](graph.md#67-resource-lifecycle)). The host records
which source owns each host-owned record and keeps that owner for a withdrawn
resource. In the same home, `prepareOwnedMember` in
`semreg/runtime/host_owned_commit.go` refuses every upsert of a held record by
another source with `duplicate_identity`. The refusal continues after a
confirmed withdrawal and after a restart, so the subject stays withdrawn until
its earlier source returns.
[Gateway #2057](https://github.com/Project-Helianthus/helianthus-gateway/pull/2057)
has the regression for this case.

**Required owner guarantee (implementation pending).** An active publishing
handle whose source is granted the home can publish a resource there as
`current` when another host-owned source is its recorded owner and all the
conditions below hold. The host evaluates them at commit. If one fails, it
refuses the whole commit. Two states are used:

- **The accepted state** decides condition 1, the recorded values in condition 2
  and the state of the resource in every home in condition 4. The commit cannot
  supply these itself.
- **The prospective state** decides condition 3 and the anchor-key check in
  condition 4. It is the accepted state with the complete commit applied. The
  successor can therefore publish its first binding and qualified link in the
  restoration commit.

1. **The earlier source is withdrawn in this home.** The recorded owner's
   `Withdraw` was accepted for the home. That commit withdraws each resource the
   owner still has `current` there and retires its source epoch. The accepted
   snapshot then has the resource as `withdrawn`, and the owner has no current
   source epoch there. Retiring the epoch alone does not withdraw a resource.
   Only an accepted `Withdraw` can leave a host-owned source without a current
   epoch.
   - **The publisher supplies no lifecycle fields.** SemReg assigns the source
     epoch and the driver generation, and only SemReg forms a source retirement
     or a generation fence. `Publish` and `Stage` refuse an input batch that sets
     any of these fields with `stale_driver_generation`. This includes a
     retirement paired with a replacement descriptor. The owner then keeps its
     epoch and its subject. This section adds no method that replaces an epoch.
   - **A kernel epoch replacement is not a withdrawal.** The kernel admits an
     internal batch that retires a source's old epoch and supplies the same
     source's new current descriptor
     ([kernel batch rules](kernel.md#type-publicationbatch)). For a host-owned
     source, only SemReg can form that batch. The normal validation applies. The
     replacement alone leaves each resource and its revision unchanged (vector
     G-POS-ID-1,
     [graph section 6.3](graph.md#63-allocation-identification-schemes-and-what-can-be-detected)).
     It does not release ownership or transfer the subject to another source.

   A closed or fenced handle, a stopped process, a removed grant, a stale value
   or an unresolved commit outcome is not a withdrawal. A remaining record of
   another source can block the withdrawal, as described below.
2. **The subject is the same.** The upsert has the same `ResourceID`, kind and
   anchor. Only the anchor's evidence can differ. The recorded `supersedes`
   stays as it is. The successor can make an anchor upgrade in a later commit,
   when it is the owner.
3. **The successor has its own identity basis.** For a `native_identity` or
   `native_slot` anchor, the resource's origin names a current binding of the
   successor, and that binding has a `qualified` identity link.
   - For a `native_identity` anchor, the link names the resource itself and
     carries its anchor key (RES-7). A link to a parent does not identify the
     unit, even when the upsert repeats the recorded anchor.
   - For a `native_slot` anchor, the link names the resource, or its anchor
     parent chain as in [RES-6](graph.md#68-rules) up to and including the
     nearest `native_identity` resource. A link that names a `native_identity`
     resource carries that resource's anchor key. When the chain reaches a
     `native_identity` resource, a link that names a resource below it, the
     component itself included, also carries that key. The same position in a
     replaced unit is another component
     ([graph section 6.3](graph.md#63-allocation-identification-schemes-and-what-can-be-detected)).
   - For an `operator_slot` anchor, the origin is an operator origin with its
     authority and audit evidence.

   A matching name, address or value establishes nothing.
4. **The subject is free.** The resource is `current` in no other home and
   `retired` in none, and no other current resource of the home has its anchor
   key. This home is the resource's last home: the one where the accepted state
   most recently had it `current`. A `withdrawn` record that a move left in a
   former home cannot be restored by a successor, whether or not the owner in
   the last home has withdrawn. The usual catalog, reference and revision checks
   also pass.

The grant is the installation's decision that the source may publish in the
home. The withdrawal is the earlier owner's release of the subject. Succession
needs both. The host does not infer it from a similar source name or from the
order of starts, and the successor does not name its predecessor in the batch.

**Records of another source.** `Withdraw` explicitly withdraws only the records
of its own source. The kernel then applies its existing dependency closure to the
same prospective commit. It withdraws each inferred candidate whose input no
longer resolves, and the candidates that depend on it, whichever source
published them ([kernel batch rules](kernel.md#type-publicationbatch)). An inferred
fact that another source computed from an observation of the earlier source
therefore ends in that commit and does not block it. The closure gives no source
a right to withdraw a record of another source.

The host checks [RES-8](graph.md#68-rules) against the records that remain after
the closure. Another source of the home can hold a current record that does not
depend on the withdrawn records but names a resource of the earlier source, for
example a relation with a `configuration` basis. While such a record remains, the
commit for that home is refused with `dangling_reference`. The refusal changes
nothing, and the closure is discarded with it: the earlier source keeps its epoch
and its resources, the other source keeps all its records, inferred facts
included, and the successor is still refused. The source that published the
remaining record withdraws it explicitly, or ends through its own `Withdraw`. The
earlier source then resumes `Withdraw`. Neither the host nor the successor
removes the remaining record for that source. After the restoration, the other
source can publish the record again.

A relation held in another home does not block the withdrawal. Its coherence in a
cut follows the complete rules of
[graph section 11.3](graph.md#113-graph-cut-and-coherence), which this section
does not change. The withdrawal alone does not decide it: a relation that those
rules put in `conflict` stays in `conflict`, even if its target is withdrawn or
in no member of the cut.

The guarantee covers the resource record and its change to `current`, nothing
else. The successor cannot withdraw or retire a resource it does not own yet.
Bindings, identity links, services, capabilities and candidates of the earlier
source stay reserved while the snapshot holds them, retained observations
included. The successor uses its own identifiers for these records. Resources
that a managed driver published are outside this guarantee, and a managed driver
gains no claim to a host-owned resource. A move to another home, a former home
included, keeps the rules of
[section 2.4](#24-staging-and-committing-related-host-publications).

#### Example: a new source identity after a restart

All identifiers are synthetic. `source:plant.a` published
`resource:circuit.1`, which has a `native_slot` anchor, in `asset:heating`.
After a restart the host publishes the same circuit as `source:plant.b`, and the
trusted configuration grants that source `asset:heating`.

| Step | Resource record | Current source of the subject |
| --- | --- | --- |
| `source:plant.a` publishes | `current`, revision 4 | `source:plant.a` |
| `source:plant.a` is withdrawn, and the commit is accepted | `withdrawn`, revision 5 | none |
| The host restarts and restores the accepted state | `withdrawn`, revision 5, recorded owner `source:plant.a` | none |
| `source:plant.b` commits the resource, its binding, qualified link and first observations | `current`, revision 6, same `ResourceID`, kind and anchor | `source:plant.b` |

The following attempts are refused. All but the last two are on the same circuit.
Each leaves the accepted state as it was.

| Attempt | Why it is not a succession | Error |
| --- | --- | --- |
| A source without a grant for `asset:heating` presents the withdrawn circuit | The installation did not authorize the claimant. | `invalid_value` |
| A replaced or withdrawn handle of a granted source presents it | The handle is fenced. | `stale_driver_generation` |
| `source:plant.b` presents the circuit while `source:plant.a` has it `current` | This is a takeover from an active owner. A grant for the same home does not permit it. | `duplicate_identity` |
| `source:plant.a` withdrew only the circuit and still has a current epoch in the home | The owner is active and can restore its own subject. | `duplicate_identity` |
| The circuit moved from `asset:heating` to another home, its owner there withdrew only the circuit, and `source:plant.b` presents it in `asset:heating` after `source:plant.a` completed `Withdraw` there | `asset:heating` is a former home. This is a move, and the active owner in the last home did not release the circuit. | `duplicate_identity` |
| The circuit is `retired` | Retirement is final for every source, the owner included. | `duplicate_identity` |
| The kind or the anchor differs | It is another subject, for example a replaced unit. | `identity_drift` |
| The successor's native binding has no qualified link that condition 3 accepts for the circuit | The successor has not shown that it observes this subject. | `identity_not_qualified` |
| A withdrawn resource has a `native_identity` anchor, and the successor's link names only its parent, has no key or has another key | The successor has not shown that this unit is still the one fitted. | `identity_not_qualified` |
| A withdrawn component has a `native_slot` anchor in a unit with a `native_identity` anchor, and the successor's link names the component but has no key or has the key of another unit | The successor observes the same position, but has not shown that the enclosing unit is still the one fitted. | `identity_not_qualified` |

When two granted sources present the withdrawn circuit, the first accepted
commit makes its source the owner. The other then meets an active owner. Its
proposal staged before that commit is refused with `revision_conflict`, and a
new one with `duplicate_identity`. The earlier source has no priority: if it
returns after the succession, it is refused in the same way until the new owner
withdraws.

#### What readers see

- **After a refusal** no part of the refused commit is visible, including
  records that were valid by themselves. Snapshots, ownership, revisions,
  publication sequences and the cut cursor do not change, and there is no
  notification. A withdrawn subject stays withdrawn with no current fact. The
  last sample of the earlier source can remain only as a retained observation
  with its original path, times and deadline. It is never served as current.
  When the refused attempt was a takeover, the active owner's records remain
  current.
- **After a restoration** the resource, its origin, bindings, links and
  observations become visible in one step, and only the successor is their
  current source. The successor becomes the recorded owner. A retained
  observation of the earlier source keeps its lineage, is not rebound, and does
  not compete with the successor's facts.
- **Revisions continue.** The resource takes the revision after the withdrawn
  one. The home's `semantic` and `structure` revisions each increase once, and
  each other component revision increases once if its records changed. The
  successor publishes under its own source epoch, generation and sequence and
  does not continue those of the earlier source.
- **Provenance stays exact.** The current record names the successor's origin
  and evidence. Earlier snapshots keep the earlier origin. No record states that
  the two sources are the same.
- **The withdrawal is visible** between the two commits. A capture in that
  interval shows the subject as withdrawn. This contract defines no single
  commit for two sources.

#### Recovery after a restart

The host restores the state of each resource, its recorded owner and its last
home together.

- **The earlier source was withdrawn before the restart.** Its `Withdraw` was
  accepted for this home. The successor needs no grant, handle or process of the
  earlier source.
- **The earlier source was not withdrawn.** Its resource is restored in its last
  accepted state. A `current` resource stays `current`. If the source withdrew
  only the resource, it stays `withdrawn`. In both cases the source is still the
  active owner, and the successor is refused. The host grants the earlier source
  the home again, opens it and completes `Withdraw`. That commit changes a
  `current` resource to `withdrawn` and retires the source epoch. After it is
  accepted, the host publishes the successor.
- **The withdrawal was interrupted or its outcome is uncertain.** Resolve the
  durable outcome first, as in section 2.4. `Withdraw` commits each home
  separately, so a home without an accepted withdrawal still has its owner.
- **The withdrawal was refused because of a remaining record of another source.**
  That record and the owner are restored as they were. If the other source no longer
  runs, the host grants it the home again, opens it and withdraws the record. The
  earlier source then completes `Withdraw`.
- **The restoration was accepted before the restart.** Recovery restores the
  whole commit with the successor as owner. It does not decide the succession
  again, and a returned grant of the earlier source changes nothing.
- **The restoration was refused or not accepted.** Recovery restores the last
  accepted state, without any record of the attempt. If the resource is
  `withdrawn` there, the successor can publish again. If another successor's
  restoration was accepted first, the resource stays `current` at its accepted
  revision under that source, and the refused source meets an active owner.

#### Conformance cases

Check in SemReg with synthetic grants and one shared home, through both the
direct publication and the staged commit. Run the example with and without the
restart. The successor has no binding or link in the home before its restoration
commit, and that commit succeeds. Run each refused attempt with one additional valid record in the
batch. Compare snapshots, ownership, cursors and replay before and after each
refusal, and again after a reopen. Include an owner that withdrew only the
circuit: after the reopen the circuit is still `withdrawn` and the successor is
still refused. Let that owner then submit, through `Publish` and through `Stage`,
a batch that retires its own epoch, once without and once with a replacement
descriptor. Each batch is refused with `stale_driver_generation`, and the epoch
stays current. The successor is still refused until the owner's `Withdraw` is
accepted. Check the kernel rule separately, with an internal batch applied to the
kernel and not submitted through a publishing handle. The batch retires a
source's epoch and supplies the same source's new current descriptor. It
succeeds, and a `current` and a `withdrawn` resource each keep their state and
revision. In a separate run, let that owner restore the circuit while its epoch
is current: the commit succeeds. In another run, reopen while the circuit is
still `current` under its owner, and complete the owner's `Withdraw`: the circuit
is `withdrawn` at its next revision, and the successor then succeeds. In another
run, let a second granted source hold an inferred fact computed from an
observation of the owner. The owner's `Withdraw` succeeds, the snapshot that has
the circuit `withdrawn` does not have the inferred fact as current, and the
successor then succeeds. Repeat with the inferred fact and a `configuration` relation of the
second source to the circuit. The owner's `Withdraw` is refused, the inferred
fact, the relation and the circuit stay current, and the successor is refused,
before and after a reopen. After the second source withdraws the relation, the
owner's `Withdraw` and the successor succeed. Move the
circuit to a second home, withdraw only the circuit there, and complete `Withdraw` in the first home but not in the
second: a successor granted only the first home is refused, before and after a
reopen. It is still refused there after `Withdraw` completes in the second home,
and a successor granted the second home then succeeds in the second home. Run the
restoration once with the qualified link on the circuit
and once with it only on an eligible anchor parent. Both succeed. Repeat with a
withdrawn `native_identity` child and its recorded anchor: a link only to its
parent, a link without a key and a link with another key are each refused, and a
link to the child with its anchor key succeeds. For a `native_slot` resource
below that child, a link only to a resource above the child is refused. A link
directly to that `native_slot` resource is refused without the child's anchor key
or with another key, and succeeds with the child's key. Stage the
restoration from two granted successors, commit one, refuse the other and
reopen: the circuit is still `current` at revision 6 under the accepted source.
Reopen after the restoration, then let the earlier source present the subject. The
contract is falsified if a refused record becomes visible, if a sample of the
earlier source is served as current after its withdrawal, if a restoration
changes the `ResourceID`, if a replaced unit's resource is restored through its
parent, if a component of a replaced unit is restored through its position, or if
a source replaces an owner that has not withdrawn.

## 3. Qualification

- `qualified` means the native owner declares the mapping from the protocol
  specification, or from the public documentation it pins, and the binding is
  current at runtime: current source, epoch, binding and generation, and the
  identity link of the participant actually present. [PA01; rule 12; D14]
- A hardware test is a verification level recorded beside the state, with a
  reference to a public record: `tested_on_hardware` or
  `not_tested_on_hardware`. It never raises or lowers qualification, promotion or
  an operation. No row is held below `qualified` for lack of a hardware test, and
  a family once held at "seen on one device" is qualified from its declaration.
  `tested_on_hardware` needs a public hardware test record in a project
  repository. Every declared profile is exposed with its level. [rule 12; D5;
  R2-072]
- A family whose specification facts declare its mapping gets no candidate or
  experimental state. `gree-vrf-can` is qualified from its specification facts,
  with the mapping declared and commands included; a fact the source does not
  give stays unknown for that element only, and its verification level is
  recorded beside it and conditions nothing. [R2-053; item 55; D1; F4-023]
- `candidate` means decoded, with no pinned source stating the semantic mapping;
  the missing fact is named and the reason is `semantic_mapping_unknown`.
  `unknown` means no source is pinned or the value is not decoded. Two public
  sources in conflict are both recorded with the reason
  `specification_conflict`. `unsupported` means the specification says the
  capability is absent; `rejected` is a runtime rejection with a reason. [rule
  14; PA01]
- A `qualified` record has the reason `declared_by_specification` and an
  evidence entry of kind `specification`, and tests reject drift from it. A
  reference to the specification or public document is enough activation
  evidence. A model string, an address or a similar concept alone declares
  nothing. [PA01; F4-021]
- Qualify, admit, accept and promote stay distinct. Qualify is this
  declared-by-specification binding. Admission applies an explicit gate.
  Acceptance is relative to a named contract. Promotion exposes a stable
  consumer contract. [PA01; rule 7]
- A field is published under its own declared type and meaning wherever the
  native documentation states its source. A categorical or boolean observation,
  for example a diagnosis state, needs no physical unit and does not go
  native-only for lacking one. [F4-028; F4-029]
- A refrigerant pressure is published wherever the native documentation states
  its pressure reference, meaning and unit; compressor speed wherever it states
  the mechanical meaning and the unit. Their poll starts when a heat pump is
  identified. A pressure whose reference, meaning or unit, or a speed whose
  mechanical meaning or unit, no public page states (a relative pressure with a
  stated reference but no documented unit included) stays native with the
  missing fact named and has no typed value or SI conversion. Any other field is
  published under the documented type and meaning rule with only the operands
  its type requires; a declared condensing temperature with documented meaning
  and unit is typed. [item 30; F4-028; rule 21]
- A value, bit or word the documentation does not define stays native and named,
  never guessed, zeroed or defaulted, and everything the documentation defines is
  decoded and published. [rule 14]
- The eeBUS normative sources are the specification files in the operator's
  eeBUS folder, each recorded by title and revision, and `eebus-inbound` is
  declared `qualified` with `declared_by_specification` from them. Flexible Load
  / Smart Heater DHW, and Monitoring and Control of Smart Grid Ready Conditions,
  exist only as drafts and are not available; nothing is built from assumptions
  about them, and no other eeBUS specification is assumed. [item 55; F4-021]
- Qualification records the declaration and its runtime binding. It does not
  gate observation visibility or operation admission: unqualified, unavailable
  and unknown observations retain their actual state. Every key the device
  declares writable, and every in-scope setting the specification itself
  declares writable (for example a SunSpec storage setting with a SemReg
  counterpart and no device-reported write bit), has its operation, and the
  level never gates it. Where SemReg has the element, the write is the semantic
  operation. A writable point with no SemReg counterpart (for example a SunSpec
  grid-code register) invents no semantic element and is exposed as a registered
  driver method in the driver's namespace, callable through MCP and GraphQL.
  [item 48; item 53; RESOLVE D3; SR36]
- SemReg promotes Matter HVAC, Energy and Hydraulics, all of eeBUS, and data a
  confirmed second major vendor also provides. An element with a Matter or eeBUS
  source is promoted on that source regardless. An element whose only basis is
  two vendors, and whose second vendor is not confirmed, stays in the driver
  namespace (MCP, GraphQL, Prometheus), is listed in the release report and is
  promoted once confirmed. Qualified alone does not promote. A candidate state
  is never by itself a promotion veto; the
  [kernel Quality rule](kernel.md#type-quality) and the separate capability and
  projection rules apply. [item 3; R2-085; R3-005; D14; SR55]

## 4. Identity

- The identity types freeze as follows. [design contract 1]
  - `NodeKey`: installation, driver kind, instance key, kind, anchor.
  - `NodeRef`: bridge, resource id.
  - `LinkKey`: type, `From`, `To`, the ordered tuple that identifies a directed
    link.
  - `LinkClaim`: key and basis.
- Each publisher's claim and its basis are retained separately under the link
  key. Two publishers attesting the same directed tuple keep two claims; one
  publisher's basis never replaces the other's, and withdrawing one publisher's
  claim leaves the other's in place. [design 3.1; SS05 item 5]
- A declaration to an absent target keeps the same `To`. When the target returns,
  the same key resolves with every publisher's retained claim and basis. Cut
  states are dangling on a complete cut, outside-cut on a partial cut, and stale
  and excluded where those apply; there is no phantom current resource. Where v1
  requires a locally homed current start, the declaration is retained in the
  publisher's runtime overlay rather than by relaxing kernel relation
  validation, so a typed link whose two endpoints are both foreign is kept and
  resolves with no resource fabricated. [design 3.1;
  helianthus-semreg:semreg/v1/publication_relations.go]
- Path-node identity is distinct from canonical equipment identity. With no
  durable anchor the node is a configured slot or unresolved. Arrival order,
  epoch, network address, credential and current value never enter an identity.
  [item 15; rule 20]
- Existing resource ids keep the allocator domain
  `helianthus.semgraph.resource/v1` and the legacy minters. The legacy id is
  `resource:` and the first 32 lowercase hexadecimal characters of SHA-256 over
  the domain bytes followed by the key members, each preceded by one `0x00`
  byte: kind, `slot`, parent, slot for a configured-slot anchor; kind, `key`,
  digest for a native anchor. [helianthus-gateway:internal/semgraph/allocator.go]
- A new path node is minted under a separate domain, the ASCII bytes
  `helianthus.semgraph.path-node/v1`. The ordered key fields are installation,
  driver kind, instance key, node kind, the anchor tag, then the anchor members:
  `slot` with the parent resource id (empty when the anchor has none) and the
  slot, or `key` with the identity digest. The digest input is the domain bytes
  followed, for each field in that order, by its UTF-8 byte length as four
  big-endian bytes and then its bytes. The id is `resource:` and the first 32
  lowercase hexadecimal characters of the SHA-256 result. The length prefix makes
  the encoding injective, and the field count is fixed by the anchor tag. The
  independent literal allocation vectors are the `I-ALLOC-` vectors of
  [`identity.json`](../../acceptance/contracts/identity.json).
- A changed serial or identifier creates a new, unbound claim. The old reference
  and its history stay; nothing is inferred as a replacement, and only a person
  rebinds. [item 16]
- An unchanged installation gives the same nodes and links on every start. The
  lifecycle test reopens durable state and compares canonical graph results; it
  does not compare cut digests, timestamps or leases. [item 15; rule 20]

### 4.1 Managed-driver resource identity

This contract describes the managed host port under implementation in
SemReg #219. The [implementation under review](https://github.com/Project-Helianthus/helianthus-semreg/pull/220)
includes `TestManagedResourceIdentityPublishesAndReopens` and
`TestManagedResourceIdentityRefusesForeignKeysAndFailedWrites` in
`semreg/host/resource_identity_test.go`.

- The session passed to `Instance.Start` by the managed SemReg host implements
  `driver.ResourceIdentitySession`. Drivers request the port by asserting that
  optional interface on `driver.Session` and calling
  `ResourceIdentity() ResourceIdentity`. A driver that requires durable
  resource IDs returns a start error if the port is unavailable. The base
  `Session` interface keeps its existing methods.
  [helianthus-semreg:semreg/v1/driver/session.go;
  helianthus-semreg:semreg/runtime/life/instance.go]
- The host supplies `Scope() ResourceScope` with `Installation`, `Driver`,
  `Instance`, and `Bridge`. `Allocate(NodeKey) (v1.ResourceID, error)` requires
  the first three fields to match the session scope. Use `Bridge` with the
  returned ID when forming a `NodeRef`. The bridge homes the reference and the
  path-node ID uses the key fields defined above.
  [helianthus-semreg:semreg/v1/driver/identity.go;
  helianthus-semreg:semreg/runtime/host_identity.go;
  helianthus-semreg:semreg/runtime/identity/pathnode.go]
- For a configured resource, supply its kind and a durable slot. Supply a
  parent when the anchor class requires one. Any supplied parent must already
  be allocated on that bridge and owned within the same installation, driver
  kind, and configured instance. The same kind and slot in different configured
  instances identify separate resources. An exact key for a planned transport
  link resolves to the installation's existing link. For a claim with an
  explicit `TransportClaim.LinkNodeSlot`, use kind `resource.equipment` and
  that slot with an empty parent.
  [helianthus-semreg:semreg/runtime/identity/managed.go;
  helianthus-semreg:semreg/runtime/life/plan.go;
  helianthus-semreg:semreg/host/resource_identity_test.go]
- Allocation resolves an existing key or adds a host identity record.
  The host writes a new identity to its installation checkpoint before
  returning its ID. Reopening the same state directory with the same scope
  resolves the same keys to their previous IDs, including identities allocated
  without a publication. Drivers publish resource records separately through
  `Session.Publisher()` under the existing transaction and ownership rules.
  `Session.Native()` continues to handle native node, member, and view
  registration.
  [helianthus-semreg:semreg/runtime/identity/managed.go;
  helianthus-semreg:semreg/runtime/host_open.go;
  helianthus-semreg:semreg/v1/driver/namespace.go;
  helianthus-semreg:semreg/host/resource_identity_test.go]
- A failed allocation returns an empty ID and an error. This covers malformed
  or out-of-scope keys, unknown or foreign parents, identity conflicts, calls
  made after the session is fenced, and a host that is closing or lacks
  exclusive access. If writing the checkpoint fails, the host discards the new
  identity record and keeps the previous checkpoint and published state. The
  driver propagates the error to its caller.
  [helianthus-semreg:semreg/runtime/host_identity.go;
  helianthus-semreg:semreg/runtime/life/instance.go;
  helianthus-semreg:semreg/runtime/identity/managed.go;
  helianthus-semreg:semreg/host/resource_identity_test.go]

## 5. Several sources of one element

- The types freeze as `Element`, `Source`, `Sample`, `SettingRoute` and
  `Resolution`. An `Element` is the canonical subject plus the whole versioned,
  dimensioned `FactKey`, so two slots of one definition on one subject are two
  elements and never contend. A `Source` has a producer, a durable path key, a
  priority, an optional step in SI and known relays. [design contract 2]
- A source declaration, its candidate and its setting route are committed
  together under the publisher's session transaction stamp, so a reader sees
  them from one commit and never a replacement candidate with a route of the
  prior generation. The runtime derives the source's owning member from that
  accepted publication and evaluates it at the selected capture. An active source
  follows its own asset's member revision; a kept stopped sample uses its prior
  owner member basis under the same evaluation context and existing lifetime.
  Source and member ownership remain distinct from the canonical subject,
  including for two joined assets with equal candidate ids and revisions. [SR56]
- The driver publishes a priority per source. SemReg returns every source as a
  link with its priority, path, resolution and availability, and takes data only
  from the highest current source. If that source is unknown or stale, the
  element shows that state and no lower source substitutes. Sources are not
  averaged. [items 21, 25]
- A stopped generation (`GenerationStopped(SourceRef)`) keeps the source and its
  last value visible as stale and it stays the highest source, so no lower
  source or mirror becomes authoritative. An explicit withdrawal of the
  declaration removes the source from current contention. An accepted
  `FactWithdrawals` for its sample, including a retained sample of a fenced
  predecessor, removes the sample from current outputs in the same commit; a
  still-declared source keeps its priority and link without borrowing a value.
- Equal declared priorities are a driver bug. A `Finding` of `Resolution.Findings`
  keeps its two ordered source references and an optional `PriorityTie *int32`.
  When present it carries the shared declared priority, including zero, with no
  sample values, steps or incomparable marker. The producers are the owners
  identified by the two source references in the returned source views. Other
  findings keep the existing sample-disagreement or incomparable payload with
  `PriorityTie` absent. Exact kernel conflicts are separate. Ties are reported
  even below the winner and before either source has a sample. Only among the
  highest sources of a tie does the most recent runtime receipt win;
  indistinguishable receipts use stable source-key order. A replayed observation
  does not refresh its receipt, and unrelated device clocks are never compared.
  [item 21]
- Disagreement is compared only between commensurate, contemporaneous samples in
  SI with both steps known. Beyond the larger step of the two sources it is
  reported as a finding with the sources, values and steps (a 0.5 °C step is
  0.5 K), and it changes no winner. Samples that are not commensurate or
  contemporaneous, for example a fresh boiler sample after a setpoint change
  against an internet mirror's pre-change sample, or an unknown step, are
  reported incomparable and never as disagreement. [item 21; rule 21; SR56]
- A value that a certificate states about a device is held as a
  [certification reference](certification-references-v1.md), a source category
  of its own and never mixed with a value the device publishes. A driver publishes
  it with origin kind `declared` and certification evidence. Its source has a
  lower priority than every device source of the same element, and it is never
  published beside a device value for the same fact key: a driver declares no
  certification source for a fact key for which it declares a device source.
  [operator decision 2026-11-26; rule 20]
- A write goes to the one owner route of the setting, checked at dispatch. It is
  never written to the latest reader and never broadcast. With no owner route, an
  ambiguous one or a withdrawn one, nothing is sent. [item 56; rule 17]

### 5.1 Observations from a second managed publisher

A managed driver may receive native evidence about an existing resource that
another managed instance publishes. The resource has one home asset. The
semantic graph's [several-source model](graph.md#64-one-unit-seen-through-two-paths)
puts both source paths in that asset, each with its own binding and qualified
identity link. Capturing the resource through semantic input confers read
access. A second publisher needs an explicit observation grant from trusted
installation configuration for the resource's home asset.

Only a host implementing managed multiple-source admission may activate a
grant. A host without that support refuses the grant. It cannot represent the
observation by publishing a second resource or a cross-asset pair.

A grant identifies both managed instances, the committed resource and its
home asset, the exact versioned and dimensioned fact keys, and the source
priority authorized by the installation. The observer cannot choose that
priority. Current and retained observations compete under section 5 at the
configured priority. If the installation gives an observer priority over an
owner source for the same key, its stale retained value keeps that priority
until withdrawal or expiry. An operator who wants the owner's value to remain
authoritative assigns it higher priority.

The host checks the same grant, owner, home asset and current resource as part
of accepting the publication. It stamps the observer's own source, epoch and
generation and retains qualified native evidence. The binding's identity link
names only the granted resource. The observer cannot create or alter resources,
capabilities, services, operation routes or another source through this port.

Grants are immutable during a host run. Removing or narrowing one in trusted
configuration prevents its removed observations from becoming current on
reopen. An owner or observer generation change, resource withdrawal or home
asset change invalidates pending writes. A moved resource needs a new grant
for its new home. An observer stop fences its own observations. An owner stop
makes the asset unavailable until the current owner publishes it. Recovery may
replay accepted history to restore the member revision chain. A replayed record
can enter current selection only under its original observer ownership and
the matching grant, subject to current resource and source availability.

Using the home asset preserves the kernel's existing resource, binding and
candidate checks. Giving the observer a second copy of the resource would create
a second subject, even when the cut can identify the pair. Routing the observer's
raw messages through the owner's driver would couple the owner to the observing
protocol and obscure which producer supplied the evidence. Sharing an asset
without scope would give the observer more publication rights than its evidence
requires.

## 6. Joins

- The types freeze as `MatchClaim` (member, scheme, issuer, digest key, proof)
  and `CertifiedJoin` (A, B, survivor, statement). A driver attests only its own
  observation of a scoped, catalog-admitted identifier; for example the SKI of an
  eeBUS host seen over eBUS identifies that host, not the appliances behind it. A
  digest is comparison evidence, never the resource id. A claim is validated for
  scheme, issuer, uniqueness domain, kinds, evidence and conflicts. [design
  contract 3]
- Device-reported manufacturer and serial evidence is a separate public record,
  not a `MatchClaim` scheme. [D17; R3-104; SR43]

  ```go
  type ManufacturerSerialClaim struct {
      Member       NodeRef
      Manufacturer string
      Serial       string
      Proof        []v1.EvidenceRef
  }
  ```

  It is admitted through the consuming session's existing transactional
  publisher, with that transaction's driver, instance, epoch and generation
  ownership stamp. A driver attests only its own reported evidence. When both
  components are present, equal and unambiguous across two protocol members, they
  join deterministically and the two members resolve as one resource. Missing or
  ambiguous evidence keeps its reason and infers no identity. No catalog scheme
  id, new minted identity or second publisher is involved.
- An authenticated, revisioned operator statement naming the exact pair
  certifies a join, recorded as a `CertifiedJoin`. A driver cannot certify a join
  itself. The statement reference carries the accepted statement revision and the
  authenticated origin evidence. The installation's trusted host configuration
  supplies explicit certify, rebind or revoke through the existing identity
  owner. Both immutable member references and the named survivor come from that
  statement. A revocation names the earlier statement by its exact revision and
  the same pair and survivor, and carries its own verified disposition revision.
  Drivers and ordinary editing surfaces cannot supply authenticated origin. Host
  input and statement history stay with the existing configuration and identity
  checkpoint; no new records database or editor exists. [item 16: a changed
  serial number or identifier never implies a replacement, only a person
  rebinds; SR109]
- Only a full `CertifiedJoin` takes precedence over driver claim evidence and
  supplies the authority to rebind. Joins are computed from the validated claim
  set independent of insertion order. The representative is the certified
  survivor when that survivor is unique, otherwise the smallest canonical member
  reference, and it is a view: member references stay resolvable. Rebind and
  revocation are explicit. Mutually inconsistent operator statements leave a
  disputed join unapplied. A valid operator override takes precedence over
  contradictory driver evidence; without an applicable operator statement
  incompatible driver proofs remain unapplied with a finding. No match is made
  from a name, address, quantity, topology position or resemblance. [items 16,
  21; rules 14, 17; SR58]
- The configured binding association (an `IdentityLink` of a binding to its
  operator-selected resource) stays scoped to that binding. It changes neither
  identity membership nor routes, is no certification, and neither merges nor
  rebinds. In the eligible owner batch (its source, epoch and generation) it
  takes precedence over a competing link on that same binding, the binding
  resolves to the operator-selected resource without a new certification, and
  unrelated publisher links survive. [SR90]
- The session publication transaction offers
  `OperatorLinks([]v1.NativeBinding) []v1.IdentityLink`, using the transaction's
  source, asset, epoch and generation. The operand is its binding upserts plus
  the same owner's still-current committed bindings. Returned links are ordered
  by binding and replace only the same binding's link in that batch; a
  withdrawal travels in the same transaction. A binding whose operator link is
  already withdrawn takes no link again: re-declaring the same native reference
  while that binding remains current leaves its link withdrawn, and the next
  eligible successor binding carries the declaration. Declaration alone, another
  owner, or a batch without that carry leaves the declaration pending. An
  eligible withdrawals-only batch may carry every pending withdrawal while
  independent qualified associations stay pending. A qualified carry must match
  the whole pending set. [SR90; helianthus-gateway:internal/semgraph/operator_links.go]

## 7. Consumers that are also drivers

- A consumer driver reads SemReg through the scoped `SemanticInput` and acts
  through `ScopedOperations`, both supplied by the `Session` passed to
  `Instance.Start`: `SemanticInput() SemanticInput` and
  `ScopedOperations() ScopedOperations`, alongside the session's own publisher
  and `Native()` registry. A driver imports neither the SemReg host nor a
  concrete runtime. [item 17; SR75]
- `SemanticInput` captures a cut and resumes from a cursor, and exposes the
  typed graph operations on a captured cut or a retained commit delivered by
  `Resume`. `graph` is the public
  `semreg/v1/graph` leaf that owns the graph query and result types.

  ```go
  type SemanticInput interface {
      Capture(context.Context, Filter) (SemanticCut, error)
      Resume(context.Context, Cursor, Filter) (Changes, error)
      RetrieveLens(context.Context, CutRef, graph.LensRequest) (graph.LensResult, error)
      SumMembers(context.Context, CutRef, graph.LensRequest, v1.DefinitionRef, v1.ResourceID) (graph.MemberSum, error)
  }
  ```

  The session supplies the cut id, the scoped members and omissions,
  and the retained catalog and evaluation context. The caller supplies the lens,
  traversal and paging selection and the sum's member definition and scope. The
  caller cannot switch revisions, supply replacement snapshots or widen the
  captured scope. `RetrieveLens` returns its existing typed partial and frontier
  result with the in-scope members and paging it retrieved; it does not turn a
  partial cut or an omitted frontier into an early reason return. `SumMembers`
  calls the frozen graph reducer on that result and returns its exact typed
  value, or the absence reason, and the observed aggregate beside it; the
  reducer decides when an omission makes the sum unavailable. The lens result and
  the sum absence are verified separately on the same retained cut.
- The `Cursor` is an incarnation plus an ordered commit position, separate from
  the cut id. `Resume` replays every intervening commit in order, so A to B to A
  returns both transitions and not only the endpoint state. The scoped wait is
  atomic under the caller's context, so a commit between handoff and wait is not
  lost. Unavailable history returns an explicit resync. A session can pass the
  full `CutRef` of a commit it received through `Resume` to `RetrieveLens` or
  `SumMembers`. Both read that commit’s members, omissions and evaluation
  context under the original filter. Another session needs its own reference
  to the cut. Resuming leaves the session’s digest-only capture pin in place.
  A read of an expired resumed reference returns `revision_conflict`.
  A newer commit in the same scope starts the previous commit’s retention
  period. The last commit in scope remains readable until it is superseded
  and that period elapses.
  [SR43; SR56]
- The returned scoped `SemanticCut` exposes detached `Snapshots []v1.Snapshot`
  and `SettingRoutes []SettingRoute` from the same commit, filtered to the
  session's scope, carrying the frozen snapshot capabilities, bindings and
  revisions and the committed setting-route declarations, including the route and
  capability instance selected by XX06. A consumer still uses scoped invocation
  for an independently revalidated operation. There is no second capture, route
  authority or public transport surface.
- `ScopedOperations` has two entries. Both invoke the same registered
  setting-owner router with the session's actual caller identity and scope.

  ```go
  type ScopedOperations interface {
      Invoke(context.Context, OperationRequest) (OperationResult, error)
      InvokeCallBound(context.Context, OperationRequest) (OperationResult, error)
  }
  ```

  Ordinary `Invoke` uses the existing finite request and caller deadline rules.
  `InvokeCallBound` accepts only a live, cancellable, in-process invocation
  without an absolute execution deadline; it cannot be serialized, prepared for
  later dispatch or replayed, and dropping `Timeout` cannot opt into it. [item
  67; operator conversation: «Aprob execuția legată de apel pentru comenzile
  Matter fără termen absolut (recomandat)»]
- `OperationRequest` has the closed fields `AssetID v1.AssetID`,
  `BindingID v1.NativeBindingID`, `CapabilityInstanceID
  v1.CapabilityInstanceID`, `Operation v1.DefinitionRef`, `Arguments
  []v1.TypedField`, `ExpectedSemanticRevision`, `ExpectedCapabilityRevision`,
  `ExpectedCapabilityInstanceRevision` and `ExpectedDriverGeneration` of type
  `v1.Uint64`, `ExpectedSourceEpochID v1.SourceEpochID`, `Preconditions
  []operation.Precondition` and `Timeout time.Duration`. Cut and revision
  constraints and typed canonical validation keep the donor shape; the driver
  supplies neither the effect, the route nor a causal expiry.
- `OperationResult` keeps `Status`, `KernelOutcome`, `Delivery`,
  `Acknowledgement`, `ReadbackRelation` and `Reason`, with the existing route's
  status and the operation package's evidence types. A nullable
  `CompoundExecution` contains `Partial` and the ordered `Steps`. A step contains
  its stable owner point name, `Attempted`, an optional delivery,
  acknowledgement and readback relation, and a sanitized reason. A step that was
  not attempted carries no delivery, acknowledgement or readback. No native
  coordinates, frame or unredacted transport error enter the public result. This
  is the one result shape for both invocations and their synchronously returned
  evidence. [items 66, 67; operator conversation: «Aprob comanda compusă cu
  rezultat parțial explicit (recomandat)»]
- On the setting-owner side the session exposes
  `RegisterExecutor(SettingRoute, Executor) (unregister func(), err error)`,
  where `Executor` has `Execute(context.Context, Dispatch) (Completion, error)`
  in `semreg/v1/driver`. The driver supplies its setting route and callback; the
  instance-bound session supplies the owner scope and generation. Registration
  may precede the matching route publication in the same generation so that a
  published route is usable on its first cut, but until the route is committed
  and selected by the router, registration alone cannot authorize a send. The
  scoped host adapter refuses a foreign, duplicate or retired registration under
  the existing binding and operation selector. Stopping or replacing the
  generation disables the registration, and an unregister returned for an old
  generation cannot remove its successor. [SS08 item 5]
- `Dispatch` contains the admitted `Request OperationRequest`, `Route
  operation.Route`, `Guard operation.GuardClaims`, `ExpectedEffect
  operation.ExpectedEffect`, `AdmittedAt v1.TimePoint` and `AdmittedRevision
  v1.RevisionVector`, detached from router state. The exact caller context flows
  to the executor. A call-bound invocation carries no finite-wire intent and no
  invented UTC or causal expiry. The executor supplies only `Completion`
  evidence: `Dispatch *operation.DispatchEvidence`, `Acknowledgement
  *operation.Acknowledgement`, `Readback *operation.Readback`, `ReadbackSnapshot
  *v1.Snapshot`, `Outcome operation.Outcome`, `ErrorID *v1.ErrorID`,
  `OutcomeEvidence []v1.EvidenceRef` and an optional `CompoundExecution
  *CompoundExecution`. No terminal outcome means no terminal evidence was
  supplied. The router retains ownership of the admitted intent, the exact later
  snapshot and the pack correlation. For a finite call it assembles and validates
  the strict `operation.ExecutionRecord`; for an admitted call-bound invocation
  it applies the same evidence checks without constructing a finite-wire record.
  The owner rechecks `Guard` and the active cancellation context immediately
  before the native send. An executor's own refusal before anything is
  sent (for example a precondition it reads from the device and finds unmet) is
  recorded as `failed_no_contact` with dispatch evidence `not_sent` and no
  possible side effect; `rejected` stays the admission outcome with no dispatch
  and is never produced by an executor. A readback with relation `contradicts`
  and no candidate (candidate id and revision omitted, non-empty `evidence`)
  is a valid record with delivery `sent` and yields `conflict`, as in the
  kernel page, for the recorded and the call-bound invocation alike; the
  relation hook is not called for it and the missing candidate is not
  `dangling_reference`. There is one registration path.
- `Session.Native() NativeRegistry` is instance- and generation-rooted.
  `NativeRegistry` provides `Node(NodeSpec) (NodeRef, error)`,
  `ReadMember(NodeRef, MemberSpec, NativeReader) error` and
  `Method(NodeRef, MethodSpec, NativeMethod) error`. `NodeSpec` carries the
  parent, kind, stable local identity, native contract and an optional semantic
  subject link. A member spec carries the stable member id, schema, units, mode,
  visibility, channel and scope, and bounds. Instance and transport setup are
  registered before device discovery. `Resume` reports the ordered changes,
  every intervening commit and endpoint recurrence included, while cursor history
  is available, independently of retained cuts. Unavailable history resyncs, and
  an unavailable pinned cut returns `revision_conflict`. A `NativeReader`
  returns the driver's retained value of the member and performs no transport
  input or output; it returns that value with its time and starts, schedules or
  sends no bus request. The host may call a registered reader at each capture
  and at each read through a cut, so a consumer such as a metrics scrape may
  call it at its own rate. A driver whose value needs a device exchange obtains
  it in its own schedule and registers a reader of the value it holds.
  [approved runtime design 3; item 6]

  The optional [retained observation port](#82-retained-native-observations)
  supplies metadata alongside that retained value. The proposed
  [typed call binding](#85-typed-and-manual-calls-on-one-native-method) lets the
  owner of a native method supply a binding for an existing typed entry point.
- A driver opens a `driver.PublicationTransaction` through
  `Session.Publisher().Begin(ctx)`. To publish the source and candidate together
  as in section 5, it uses `DeclareSource(driver.Source) error` for the
  declaration and `StageSample(driver.Sample) error` for the sample. The
  sample names the declared source and the candidate also carried in the
  batch's `FactUpserts`; the runtime stamps the sample's receipt on admission.
  A setting route, if supplied, is staged with `DeclareSettingRoute` in the
  same transaction. [helianthus-semreg:semreg/v1/driver/session.go;
  helianthus-semreg:semreg/runtime/cut_publish.go]
- The session-backed batch preparation supplies the transaction's ownership
  stamp (driver and instance in the session, asset, source, epoch and generation
  in the batch), the next publication sequence and the expected semantic
  revision. It computes the batch digest after the batch contents are filled
  in. The handoff to the driver transaction is `Stage(v1.PublicationBatch)
  error` with that prepared batch, followed by `Commit(ctx)`; the driver does
  not call a concrete runtime's preparation method. Staging alone publishes
  nothing. [helianthus-semreg:semreg/runtime/cut_publish.go]
- An ordinary `driver.PublicationTransaction` may expose the optional method
  `RetireOwnedDeclaredCandidate(key v1.FactKey, id v1.CandidateID) error`.
  Supply the committed ID of a current `OriginDeclared` candidate and its full
  exact fact key, including pack ID, pack version, fact ID, and all dimension
  IDs and values. At commit the current owner session must match the declaring
  driver and durable instance on the same asset. That authority survives recovery
  into a successor epoch, and the request still uses the original committed ID.
  Stage the ordinary publication batch separately with `Stage`. A successful
  retirement request stages intent only. Use `Commit(ctx)` to determine the
  outcome. A successful commit can retire the candidate and its matching sample
  atomically with a native replacement carried in the same batch. Rejected
  authorization or a failed transaction leaves the committed candidate and sample
  in place. [helianthus-semreg:semreg/runtime/cut_publish.go;
  helianthus-semreg:semreg/runtime/cut_declared_test.go]
- The same `driver.PublicationTransaction` offers
  `StageLink(driver.LinkClaim) error`. The claim commits with the staged batch
  under the transaction's ownership stamp. Aborting the transaction or
  rejecting its commit discards the staged claim without changing committed
  claims. Claims and their bases remain separate per publisher under section 4,
  including when a target is absent. [helianthus-semreg:semreg/runtime/cut_publish.go]
- A consumer that is also a driver publishes through its own publisher. These
  types freeze with it. [design contract 4]

  ```go
  type InputRef struct {
      At        CutRef
      Subject   NodeRef
      Candidate v1.CandidateID
      Revision  v1.Uint64
  }

  type Origin struct {
      Kind     OriginKind
      Evidence []v1.EvidenceRef
  }

  type Formula struct {
      Algorithm v1.DefinitionRef
      Inputs    []InputRef
  }

  type SemanticOutput interface {
      StartOutput(context.Context, SemanticInput, ScopedOperations) error
  }
  ```

  `OriginKind` is `measured`, `declared` or `derived`. The evidence supports the
  declaration, including an operator-declared observation published without a
  derivation, and is retained on the scoped publishing path. `Site.Watch` is
  lifecycle state, never a replacement feed.
- A derived value's inputs are validated on the captured cut across assets, not
  by snapshot-local candidate lookup: each `InputRef` resolves at that exact
  `Revision` of the foreign `Subject` and `Candidate`, and a reused local
  identifier never binds to a local candidate. The snapshot-local `v1.Derivation`
  validator and its bounds stay local to that record; foreign inputs are
  validated only under the captured graph's established dependency scope and
  bounds. A derived value carries its lineage and is never presented as measured.
  A formula with a cycle is rejected, and missing, stale or withdrawn inputs
  propagate. A consumer does not mutate a donor snapshot. [design 3.4; rule 20]
- Typed links between two foreign subjects (the publisher's claim stays in the
  runtime overlay where the kernel requires a locally homed current start) and
  virtual nodes with durable keys are admitted. The same local id on two bridges
  does not collide, and reflected origins and loops are rejected. [design 3.4;
  item 15]
- A remote bridge read is implemented by the ordinary factory. It authenticates
  the remote bridge and pages one cut: every page is of that one fixed cut, so a
  bridge that advances between pages never yields a mixed-revision view. It
  resumes or explicitly resyncs, an expired or unavailable resume position being
  an explicit resync and never a silent mixed cut, and keeps the original
  `(BridgeID, ID)` and provenance under local publisher ownership.
  `_helianthus-graphql._tcp` is discovery, not identity or authority. [design
  3.4]
- An output (Matter, eeBUS) takes its semantic data from SemReg only, with the
  existing summary exclusion interface; everything is exposed by default. The two
  halves of a two-way driver may share one transport session, trust store and
  library. [items 17, 50]

### 7.1 Scoped reads of committed relations

A publishing driver can look up committed assignments at selected relation
ends through its session's `SemanticInput()`. The optional interface below is
the proposed v1 contract reviewed in
[SemReg pull request #386](https://github.com/Project-Helianthus/helianthus-semreg/pull/386/files).
Drivers obtain it by type assertion. The base `SemanticInput` interface and
the behavior of its existing methods stay the same.

```go
type RelationSemanticInput interface {
    SemanticInput
    ReadRelations(context.Context, RelationQuery) (RelationRead, error)
}

type RelationQuery struct {
    Ends []v1.RelationAbsenceKey
}

type RelationRead struct {
    Cursor    Cursor
    Relations []HeldRelation
    Absences  []HeldRelationAbsence
}

type HeldRelation struct {
    AssetID  v1.AssetID
    Relation v1.RelationInstance
}

type HeldRelationAbsence struct {
    AssetID v1.AssetID
    Absence v1.RelationAbsence
}
```

#### Selection and result

Each end is a distinct `(definition, resource, side)` triple. The definition
is the full catalog [relation `ElementRef`](graph.md#relation-definition-identity),
including its owner and version, and must be a graph member. The resource is a
typed `ResourceID`. The side is `from` or `to` in the definition's declared
direction. An end may name a valid ID before the resource's first publication.
The read does not require either endpoint to be present in a snapshot.

The query selects the union of its ends. A committed
[`RelationInstance`](graph.md#type-relationinstance) matches on its `from` or
`to` triple. An instance matching both appears once. A committed
[`RelationAbsence`](graph.md#type-relationabsence) matches on its own full key.
Each row names the asset whose snapshot holds it, which can differ from the
queried resource's home. The two collections are each ordered by holding asset
ID, then by order within the snapshot. The rows retain their committed state,
basis class, evidence, origin and revision. The results are detached, including
nested evidence. Caller edits leave committed records intact, and later commits
leave earlier results intact.

#### Visibility and consistency

The existing input scope must cover every host publication home at the read
position, even if an omitted home has no matching rows. In the SemReg host an
empty scope asset list covers the host. An explicit scope must include every
registered kernel home and any home hidden during recovery. A kernel that has
never committed contributes no rows. A hidden home or incomplete publisher
recovery prevents a successful read even with sufficient scope.

The host selects records from committed snapshots at a single position. The
returned `Cursor` carries that host incarnation and commit position. Staged
changes are invisible. A commit racing with a read can precede or follow that
position. Every result describes one position even if another commit becomes
visible before the caller receives it. This read uses no graph capture or
capture member limit. It returns stored records without computing cross-home
[coherence](graph.md#113-graph-cut-and-coherence) or selecting an authority.

A successful empty result establishes that no matching record was committed at
that position. The graph relationship stays unknown. An explicit absence is a
separate record for one end, subject to the graph's qualification and conflict
rules. A failed read or unavailable capability leaves coverage unknown. A
successful read grants no publication authority, reserves no end, and creates
no precondition for a later write. The publication transaction independently
applies its ownership and revision checks.

#### Limits and errors

The query accepts 1 through 256 distinct ends. The result accepts up to 8,192
matching rows across both collections. Rows that do not match use no result
capacity. Errors return the zero `RelationRead`, with no usable cursor or
partial rows.

| Error | Meaning for this read |
| --- | --- |
| `bounds_exceeded` | The number of ends is outside 1 through 256, or the combined result would exceed 8,192 matching rows. |
| `duplicate_key` | Two supplied ends have the same complete triple. |
| End validation error | A malformed definition, resource ID or side returns the corresponding field validation error. An invalid side returns `invalid_enum`. |
| `membership_missing` | A validly formed definition reference does not identify a catalog relation with graph membership. |
| `dangling_reference` | The input's scope omits a host publication home. The requested resource itself may be unpublished. |
| `revision_conflict` | The host cannot establish complete committed coverage, for example during incomplete startup or after publisher recovery fails. This error does not describe disagreement between relation records. |
| `stale_driver_generation` | The reading generation is fenced or failed, or its own session home is hidden. |
| `stale_source_epoch` | The reading session's source epoch has ended and the stale-generation check did not already refuse it. |
| Context error | The read observes cancellation or deadline expiry. SemReg checks before processing, on entry to the committed read, during the scan between homes, and before returning the detached result. |

An implementation can omit the optional interface. A SemReg tree input can
expose the interface even when its cut source cannot supply relation records.
That input returns an unsupported-source error without a stable semantic error
ID and does not fall back to `Capture`.

#### Relation read examples

Consider a driver that selects the `to` end of a proposed assignment to its
detector. With complete coverage and no matching records it gets an empty
success, even before the detector is published. An operator assignment from
a zone held in another home appears with that holding asset and the original
operator evidence. A qualified absence on the detector's `to` end appears in
`Absences`. If both are committed in different homes, the read returns both
and leaves the contradiction to the graph coherence rules. With scope limited
to the detector's home, the read fails even after the remote assignment is
withdrawn. A call rejected by the session fence returns no records even if a
prior call succeeded. Concurrent changes must never pair one commit's cursor
with another commit's rows. These cases are covered by the runtime, host and
tree tests in the SemReg proposal.

## 8. Diagnostic namespaces

- The types freeze as `Namespace` (owner driver kind, key), `MemberKey`
  (namespace, instance, node, local id) and `Member` (key, schema, access mode,
  scope). A driver reserves its namespace at planning; instances are scoped
  separately. Conflicting namespace owners are rejected. There is no per-driver
  resolver, no arbitrary schema injection and no per-driver MCP server. [design
  contract 5; item 13]
- A roster read on `TreeCut` returns the namespaces declared at capture, in
  namespace-key order. For each namespace it gives the owner driver kind, the
  namespace key and every instance planned under it, in instance-key order.
  This is a read of planning declarations, not an enumeration of published
  members: a namespace with no instances and an instance that has published
  nothing are both visible. [helianthus-semreg:semreg/runtime/tree/registry.go]
- A root accessor on `TreeCut` returns the `NodeRef` of the captured tree's
  installation node, the starting node for `List`. It is not a driver
  instance or a semantic site selected from published resources. The node is
  present even before any driver publishes.
  [helianthus-semreg:semreg/runtime/tree/registry.go]
- Keep the `CutID` returned by `TreeCut.ID()` to continue in a later call. Look
  up that identifier on `Tree` to get the same captured `TreeCut` for `List`,
  `Describe` and `Read`; do not capture again. To continue a listing, pass
  the previous page's `Next` as `Page.Token` on that cut. An empty `Next` ends
  the listing. Release the capture with `Tree.Release(CutID)` or
  `TreeCut.Close()`. Looking up or releasing an unknown or released `CutID`
  returns `dangling_reference`; using another cut's page token returns
  `revision_conflict`. These are tree-capture operations, distinct from graph
  retrieval's pin and retention rules in [graph section 25, CUT-1 to CUT-3](graph.md#25-coherence-unit).
  [helianthus-semreg:semreg/runtime/tree/tree.go]
- GraphQL serves the typed `Resource`, `Relation`, `Fact`, `Source`,
  `Capability`, `Operation` and typed outcome reads over SemReg, and driver
  namespaces through the generic `TreeNode`, `Attribute` and `Method` types. MCP
  addresses the identical keys. A detached read is not turned into a bus poll or
  a remote pairing grant. [items 6, 13]
- Supported GraphQL and MCP behaviour is preserved. The historical MCP tool names
  are removed with no alias, table or dual registration, and the old eBUS-typed
  GraphQL surface is deleted after Home Assistant is re-pointed to the driver's
  namespace, with no alias. [item 30; rule 15; D16; R3-117; item 56; R3-118]

### 8.1 Typed inputs for retained view fields

This proposed v1 addition is a 0.7 parity prerequisite while the corresponding
retained Gateway fields are available. The [ZS58 parity slice](https://github.com/Project-Helianthus/helianthus-ebusreg/issues/662)
records the gap between the public field arguments and the parameterless
retained member reads.

- A retained view field can declare optional named inputs and bind a pure
  projection supplied by the owning driver instance. The declaration pairs
  unique input names and types with a projection on the field's existing
  member. The initial input type is an optional signed 32-bit integer, which
  maps to nullable GraphQL `Int`. The host exposes the declared inputs through
  its generic view binding and validates them before invoking the projection.
- Omission and explicit null both reach the projection as absent. A supplied
  value must be an integer in the inclusive range `-2147483648` to
  `2147483647`. Zero and negative integers in range are present values. Reject
  undeclared or repeated arguments, wrong types and out-of-range values through
  the surface's argument error path, without truncation, clamping or fallback
  to absence. The driver owns the default selection for absence and the
  meaning of each valid signed value.
- Resolve the same member with the ordinary read authority, instance and
  generation. A pinned read uses the binding and retained value of its cut
  under the ordinary cut rules, including failures for unavailable cuts. The
  projection receives only the detached retained payload and the validated
  inputs for this invocation. Its result conforms to the field's output schema.
  The response carries the detached view payload with the original member
  identity, generation, timestamp, provenance and read status.
  A partial or last-known-good payload can be projected if the ordinary read
  would return it, with its status intact. If that read supplies no usable
  payload, preserve its unavailable result and skip the projection.
- For a given binding, payload and typed inputs, the projection gives the
  same result. Separate invocations, including aliases of one field in the
  same request, each receive their own inputs and cannot affect each other's
  results. The projection leaves the retained value and other reads intact.
  It introduces no command, transport call, mutable cache entry, new member
  identity or read of live instance state. Plain member reads and views with
  no declared inputs keep their existing behavior and output. A field without
  inputs rejects supplied arguments as undeclared.

For 0.7, the existing bus messages, periodicity and identification evidence
fields keep their public `limit: Int` argument and selection behavior. The
driver owns selection, ordering and returned metadata. The GraphQL type
describes only the shape. Existing MCP tool signatures are unaffected by this
addition.

The v1 parity baseline preserves the retained count across limits in all three
fields. For identification evidence, the driver selects by sequence before
ordering the selected records by address. [Contract issue #444](https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/444)

The synthetic example below has three retained records in address order `10`,
`20`, `30` and sequence selection order `30`, `10`, `20`.

| `limit` | Returned addresses, in order | Retained count |
| --- | --- | --- |
| `1` | `30` | `3` |
| `2` | `10`, `30` | `3` |

A named eBUS resolver in Gateway would duplicate that ordering in a consumer.
Passing arguments to the live reader would change the plain member contract in
section 7 and let a request bypass the retained value of a pinned read. The
instance-bound projection keeps selection with the driver and lets Gateway use
the same binding mechanism for each field.

The paired implementation belongs in the
[SemReg driver package](https://github.com/Project-Helianthus/helianthus-semreg/tree/main/semreg/v1/driver)
and the Gateway retained view binding. Companion projection tests should cover
absent, null, zero, signed bounds, invalid inputs, repeated invocations with
different inputs, and unavailable and pinned reads. A retained read before and
after projection should agree, including its identity, generation and status.
Use the [Gateway GraphQL parity fixture](https://github.com/Project-Helianthus/helianthus-gateway/blob/main/cmd/gateway/bus_graphql_parity_test.go)
to check selected items, their order and retained counts against the v1 baseline.
A changed count, a second invocation affected by the first, or a pinned read
that sees newer state would violate this contract.

### 8.2 Retained native observations

This proposed v1 addition exposes the tree's retained observation on the
public driver port. SemReg implementation and driver adoption are pending.

```go
type NativeObservation struct {
    Encoded      []byte
    Raw          []byte
    Verification string
    ReceivedAt   *v1.TimePoint
    Freshness    v1.Freshness
    Age          *v1.Uint64
    Revision     *v1.Uint64
    Derived      bool
    Name         string
    Absent       bool
}

type ObservedReader func(context.Context) (NativeObservation, error)

type ObservedNativeRegistry interface {
    NativeRegistry
    ObserveMember(NodeRef, MemberSpec, ObservedReader) error
}
```

These types belong in `semreg/v1/driver`. A driver that supplies full
observations obtains `ObservedNativeRegistry` from `Session.Native()` by
interface assertion and calls `ObserveMember` on its own registered node.
The host implements the port on the same instance and generation binding.
The tree can alias its observation and reader types to the public types and
retain one registration and read path. `NativeRegistry` and
`ReadMember(NodeRef, MemberSpec, NativeReader) error` remain available to
existing registries and scalar readers. `ReadMember` adapts its bytes to
`Encoded` and leaves metadata unset. A host without the optional port can
still serve scalar readers. Full observations are unavailable on that host.
[helianthus-semreg:semreg/v1/driver/namespace.go;
helianthus-semreg:semreg/runtime/tree/registry.go]

The callback returns one coherent, detached snapshot of the value already held.
Capture and tree reads may call it at the consumer's rate. Acquisition stays on
the driver's schedule and the callback performs no transport I/O or scheduling.

| Field | Contract |
| --- | --- |
| `Encoded` | Retained payload in the member's declared schema and units. A measured zero is an encoded value. |
| `Raw` | Optional native bytes for the same observation, preserved alongside the encoding. |
| `Verification` | The observation's verification level, when supplied. |
| `ReceivedAt` | Optional time of receipt of the held observation, with the original clock and uncertainty in `v1.TimePoint`. |
| `Freshness` | The driver's retained freshness state, using `v1.Freshness` (`fresh`, `stale`, `expired`, `unknown`). An unset state supplies no freshness evidence. |
| `Age` | Optional elapsed time since receipt of that observation, in nanoseconds. A pointer to zero is a known age of zero. |
| `Revision` | Optional driver snapshot revision. The tree pins a successful observation with a supplied revision at capture. |
| `Derived` | Marks an observation produced by derivation. |
| `Name` | Optional native name of a value whose interpretation is undefined. |
| `Absent` | Explicitly reports that the member holds no observation. Return it with a nil error and no payload, receipt time or held age. |

For a held observation, supply its receipt time or its held age when known.
If both are supplied, they describe the same receipt. Preserve the receipt
and freshness of each held value across partial updates, including when a
sibling fails to update. Capture, read and scrape time do not replace receipt
time or refresh the value. Leave unknown timing unset. A consumer using
receipt time to compute age needs a comparable clock. Age captured with a
pinned observation describes that capture.

The composed host uses `TreeCut.List` or `Describe` for the native attribute
reference and its declaration, and `TreeCut.Read` for the value on that
binding. The member descriptor keeps the schema and units. At capture the
tree detaches the observation, copying both byte slices and the pointed-to
receipt time, age and revision. It also detaches the result it hands to the
caller. Reads without a pinned observation use the existing live read and
change rules. A stale or expired observation returns `stale` with its metadata
and suppresses both payloads. An absent observation returns `absent`. A live
reader error or a withdrawn or replaced registration returns `unavailable`
with instance state. An unknown member remains `dangling_reference`. Both
registration forms validate the same declaration and use the same native key,
duplicate checks, instance scope and generation fence. An older cut cannot
read a successor's registration. GraphQL and MCP use the same tree keys.
[helianthus-semreg:semreg/runtime/tree/tree.go;
helianthus-semreg:semreg/runtime/tree/detach_test.go]

For native publication the driver binds the member to the owning native
contract's declared point. Use the existing node descriptor's `Contract` and
`NodeKind` (from `NodeSpec.Contract` and `NodeSpec.Kind`) with the member's local
ID and schema to resolve the point declaration. The device class comes from
that declaration. Use `NodeKind` as the class only where the native contract
declares that correspondence. The declaration supplies the canonical point
name and defines whether an instance index applies. When it applies, take the
index from the member's native binding under that declaration. Withhold an
ambiguous or unresolved declaration from the scrape.

The composed consumer uses the full scoped attribute reference as the opaque
native identity for label ownership. The driver registers distinct native
identities at distinct references, including when the published locators are
identical, and keeps that binding stable for the scrape target's lifetime.
The reference includes the instance and node path as well as the namespace
and member ID. Keep the reference and native selectors out of labels. Labels
use only the fields allowed by the native scrape contract, including the
stable instance component from the namespace registration. Raw evidence,
private identifiers and semantic subject links stay out of labels. Apply the
existing lifetime collision rule and point eligibility, SI conversion,
freshness and age rules for publication. Publication of a value needs explicit
`fresh` evidence from the observation. `current` and `live_only` describe the
tree read and supply no freshness evidence by themselves.
[Native point coverage](https://github.com/Project-Helianthus/helianthus-docs-ebus/blob/main/deployment/prometheus-semantic-coverage.md#native-point-coverage)

These synthetic examples use one otherwise eligible numeric member. The first
two reads show the same held sample at different ages.

| Callback result | Generic tree read | Native scrape |
| --- | --- | --- |
| `Encoded` holds `0`, `Freshness` is `fresh`, and `Age` is 2,000,000,000 ns. | Returns encoded zero and the supplied metadata. | Value zero and age 2 s. |
| The held encoding is still `0`, `Freshness` is `stale`, and `Age` is 90,000,000,000 ns. | Returns `stale` and the supplied metadata. | Age 90 s only. |
| `Absent` is true and payloads and timing are unset. | Returns `absent`. | Omits both value and age. |

A scalar reader returning the same encoding still serves that encoding. It
supplies no freshness or timing evidence for the native scrape. A stale value
sample, a fabricated age for an absent member, or a label reused for another
native identity violates this contract.

### 8.3 Sharing one retained source during a native tree capture

This proposed v1 addition lets a driver evaluate one retained source once for
all the native members that project it during a single capture. The SemReg
implementation and driver adoption are pending. It adds no wire format, policy
or protocol rule.

```go
func OncePerCapture[T any] (source func(context.Context) (T, error)) func(context.Context) (T, error)
```

The function belongs in `semreg/v1/driver`. It is optional. A driver that
projects one source into many members, through `ReadMember` or `ObserveMember`,
wraps that source once for the instance and has each projection call the
wrapped function. A host adds no registration form, argument or setting. The
member keys, schemas and GraphQL and MCP surfaces stay as they are.
[helianthus-semreg:semreg/runtime/tree/tree.go]

Without the wrapper, each projection samples the shared source on its own when
`Tree.Capture` takes the baseline. With many fields that repeats the same host
snapshot during an unrelated scrape, as in
[Gateway issue 1914](https://github.com/Project-Helianthus/helianthus-gateway/issues/1914).
It also lets two projections of one capture read different records of the
source, so the members of one cut disagree with each other.

#### Sharing rule

- One `Tree.Capture` creates one cut. Within that cut, the wrapped function
  evaluates its source at most once for each registering instance and
  generation. Every projection that calls the same wrapped function in that cut
  receives that single source result: the same value of `T` and the same error. A
  projection that arrives while the evaluation runs waits for it. It does not
  start another.
- The scope is the cut that the capture creates, not the context. A later
  `Capture` starts a new cut and evaluates again, even when the caller passes
  the same parent context. A cut keeps nothing from an earlier cut.
- Each call of `OncePerCapture` returns an independent wrapper. Two wrappers
  never share a result, including when they wrap the same function. A wrapper
  registered by two instances, or by two generations of one instance, evaluates
  once for each, so one instance's result never reaches another instance's
  members.
- A call outside a capture is live. An ordinary `Read`, `List` or `Describe`
  that reaches the wrapped function with no capture in progress evaluates the
  source on every call and keeps no result. The scope ends when `Capture`
  returns. The wrapper holds no result afterwards, and a read through the cut
  or the tree after that point is outside the scope.
- A source that is not wrapped behaves as before: each projection evaluates it.
  The wrapper changes how often a source is evaluated and nothing about what a
  member reports.

#### Baseline, pin and withdrawal

The shared source result exists only for the evaluation scope of the capture's
observation loop, which belongs to one wrapper, one registering driver instance
and one generation. `Capture` drops it when that scope ends. The cut keeps only
the individual detached observations of its members.

- A successful member observation that supplies `Revision` is that member's
  pin.
- A successful member observation without `Revision` is that member's
  comparison baseline. A later live read through the cut compares against it as
  section 8.2 states.
- A failed source, or a member reader that returns an error, supplies neither a
  pin nor a baseline for that member. A zero value returned next to an error is
  not a baseline. Successful absence is not an error. A later successful live
  read through a cut that has no baseline for the member cannot indicate a
  change against the failed sample.

A read through the cut checks the member's current registration and generation
before it serves anything, a pinned observation included. A missing, withdrawn
or replaced registration returns `unavailable`, with no fallback to a successor
and no stale pin. This leaves the independent observations of the other members
intact. Withdrawal does not promise to cancel work already in flight. The driver
supplies the `Revision` of each observation, and the wrapper neither assigns nor
changes it. `ReadMember` and `ObserveMember` keep their registration lifetime,
duplicate checks, generation fence and error mapping, and an unwrapped source
behaves as before.

Skipping every member without a revision at capture would also avoid repeated
sampling, but those members would have no baseline and a later change of their
value could not be detected. Sharing keeps every member sampled at capture from
one evaluation, so each takes its own baseline. Reuse that spans a request would
let two cuts see one older sample, which breaks the fresh start of a new cut.
Reuse for the whole process would outlive any change of the source, cross
instances and consumers, and need an invalidation rule that nothing here
defines. Per-capture scope is the narrowest scope in which all projections can
agree and in which a change between cuts is still seen.

#### Ownership, cancellation and failure

- The driver owns the source and the value of `T`. The tree owns the shared
  source result only for the evaluation scope of the capture and drops it when
  that scope ends. The cut retains only detached member observations. The
  wrapper owns no data of its own across captures.
- The driver supplies detached data that is safe to share. `T` is read by
  several projections, possibly together, and none of them may change it. A
  slice, map or pointer inside `T` is immutable after the source returns it.
  The tree does not copy `T`. Each projection copies what it returns, and the
  tree detaches observations as section 8.2 states.
- The evaluation runs under the capture's context. The wrapper checks that
  context once, before it calls the source. If the context has already been
  cancelled or has reached its deadline, the source is not called, the
  evaluation fails with the error that context reports, and that error is the
  final result for every projection of that wrapper, instance and generation in
  the cut. Once the source has been called, the wrapper commits exactly what the
  source returns, a value or an error, and does not look at the context again.
  A source that honours the context returns its context error and that error
  is committed. A source that completes anyway, with the cancellation arriving
  during or after its return, commits its success. The order in which a
  caller observes the return and the cancellation does not decide the outcome,
  because only the commit decides it.
  The wrapped function is called with the capture's context, so a projection
  has no deadline or cancellation of its own that could end its wait earlier.
  A projection forwards the reader context it was given and does not source a
  new one, such as a background context, for the wrapped function.
  A projection waits for the shared source result and receives it unchanged. It
  never substitutes its own context error, so the projections of one wrapper,
  instance and generation in a cut cannot receive different source errors or a
  success next to an error, and no second evaluation starts. The sharing is per
  wrapper, instance and generation. A cancellation therefore reaches only the
  wrappers that have not yet committed. An independent wrapper that has already
  committed keeps its final result, a success included, while another wrapper
  in the same cut that has not yet called its source fails with the context's
  error.
- The shared result becomes final at the commit, when the single evaluation
  returns with a value or an error. A cancellation or deadline that arrives
  after the commit does not change the result. A later projection of the same
  cut receives that final result unchanged, a cached success included, and
  neither a context error of its own nor a second evaluation. The result is
  dropped when `Capture` returns, so a projection that calls after that point
  is outside the scope.
- What a projection makes of the shared source result is its own. Its encoded
  bytes, absence, observation and any encoding or validation error of its member
  stay independent of its siblings. A successful sample does not guarantee that
  every member encodes it. A member whose encoding fails reports that error
  through the existing reader error handling. It does not start another
  evaluation and does not change the result its siblings receive, and it is not
  a failed sample of the source. The wrapper shares the source's `(T, error)`
  and nothing that a projection derives from it.
- A failed evaluation is a failed sample for that cut. Every projection of that
  wrapper, instance and generation in the cut receives the same source error, and the
  source is not tried again within the cut. Each member reports it through the
  existing reader error handling and gets neither a pin nor a baseline from it. The
  failure is not kept after the capture ends, so the next cut evaluates the
  source afresh.
- An absent sample is a successful evaluation. The source returns a value of
  `T` that its projections read as absent and a nil error, and the driver does
  not signal absence by an error. Every projection in the cut receives the same
  value. A projection registered with `ObserveMember` reports it as an
  observation with `Absent` set, as section 8.2 states. A projection
  registered with `ReadMember` supplies only encoded bytes and an error, and
  section 8.2 gives that form no way to report absence. Such a projection
  returns bytes or an error under the existing scalar rules, and this section
  adds no absence signal to it. A driver that needs its members to report
  absence from a shared source registers them with `ObserveMember`. An absent
  sample is not a failure and the source is not tried again within the cut.

#### Example

One instance wraps one source with one wrapper. Members `A` and `B` both project
that source. A counter records each evaluation of the source. The source holds
record `R1` and later `R2`.

| Step | Source evaluations | `A` sees | `B` sees |
| --- | --- | --- | --- |
| Capture 1 (cut 1) | 1 | `R1` | `R1` |
| The source changes to `R2` between captures | 1 | not read | not read |
| Capture 2 (cut 2), same parent context | 2 | `R2` | `R2` |
| Ordinary read of `A` outside a capture | 3 | `R2` | not read |
| Ordinary read of `B` outside a capture | 4 | not read | `R2` |

Without the wrapper, the same two captures give four evaluations, and a change
that arrives between the sample of `A` and the sample of `B` in one capture
lets `A` see `R1` and `B` see `R2`. With the wrapper, both members of a cut see
the record of that cut, and cut 2 starts without cut 1's result.

#### Unknown and out of scope

The behavior of a wrapper that is given a nil source, and of a source that
panics, is not established here. The tree's concurrency while it samples
members is not specified. The contract holds under either order. The page makes
no claim about the size of a source, a time limit for an evaluation, or any
retention beyond the capture.

A shared source result that differs between two projections of one wrapper,
instance and generation in one cut, a member encoding error that triggers a
second evaluation or reaches a sibling, a result kept past the end of its capture, a result passed to another wrapper,
instance or generation, a live read that returns a memoized result, or a
change to the observation, pin or withdrawal behavior of an unwrapped source
violates this contract.

### 8.4 Native event streams

This v1 addition lets a driver declare a named event stream on a node of its
instance and lets a host subscribe to it by key. It is additive:
`NativeRegistry` is unchanged, and drivers and hosts that use no stream need no
change. This section does not establish which drivers declare a stream or which
surfaces serve one.

The source of this section is the `helianthus-semreg` owner files it names, as
they stand at the result of the merged
[SemReg pull request #335](https://github.com/Project-Helianthus/helianthus-semreg/pull/335)
(merged 2026-12-22). The tests in
`helianthus-semreg:semreg/runtime/tree/streams_test.go` exercise the lifecycle
rules, including `TestSubscriptionEndsWhenTheReplacementChangesTheSchema` for a
replacement with another schema and
`TestReplacementDoesNotWaitForTheOldCallbackToReturn` for a replacement that
starts before the old callback returned.

```go
type NativeStream func(ctx context.Context, input []byte, emit func(event []byte)) error

type StreamingNativeRegistry interface {
    NativeRegistry
    Stream(NodeRef, MethodSpec, NativeStream) error
}
```

These types belong in `semreg/v1/driver`. A driver obtains
`StreamingNativeRegistry` from `Session.Native()` by interface assertion. A
registry without this optional port still serves the other facets.
[helianthus-semreg:semreg/v1/driver/namespace.go]

#### Declaration and stream entry

`Stream` takes a `MethodSpec`: the local id, schema, visibility and scope. The
local id, schema and scope are required. The schema states the encoding of the
subscriber's input and of each event. Registration refuses an invalid
declaration, a missing callback, a fenced generation, a node it cannot resolve
and a key that is already registered. A later generation may register a key
again once the earlier registration is withdrawn.

A stream key has the facet `streams` and exists only in the native domain:

```text
<node path>/streams/native/<key>
```

Its last segment holds the namespace and the stream's stable local id. `List`
and `Describe` return an entry of kind `stream`, with the namespace, instance,
local id, schema, visibility, scope and instance state, and mark a withdrawn
registration. `Resume` reports a stream registration as a change of kind
`stream`. [helianthus-semreg:semreg/runtime/tree/streams.go;
helianthus-semreg:semreg/runtime/tree/keys.go]

#### The `subscribe` verb and its names

In a driver namespace, the verbs an entry takes depend on its kind:

| Entry | Verbs |
| --- | --- |
| Attribute | `describe`, `read` |
| Method | `describe`, `prepare`, `call` |
| View | `describe` |
| Stream | `describe`, `subscribe` |

The names follow the existing rule: `<namespace>_<verb>` in GraphQL and
`<namespace>_v1_<verb>` in MCP, with the entry's tree key, unchanged, as the
argument of both. A stream therefore has `<namespace>_describe` and
`<namespace>_subscribe` in GraphQL, and `<namespace>_v1_describe` and
`<namespace>_v1_subscribe` in MCP. `DriverNames` gives the `subscribe` names
(`VerbSubscribe`) for a native stream key of that namespace only.

`subscribe` is not a tree verb. The tree verbs remain `capture`, `release`,
`list`, `describe`, `read`, `prepare`, `call`, `outcome` and `changes`, named
`tree_<verb>` in GraphQL and `tree_v1_<verb>` in MCP. There is no
`tree_subscribe` or `tree_v1_subscribe` name. How a GraphQL or MCP surface
carries the encoded input and delivers events is unknown here: the SemReg
namespace plan fixes the names and the key.
[helianthus-semreg:semreg/runtime/tree/plan.go;
helianthus-semreg:semreg/runtime/tree/namespace-plan.md]

#### Subscription and callback

A host subscribes with the runtime tree method:

```go
func (t *Tree) Subscribe(ctx context.Context, stream StreamRef, input Input, deliver func(event []byte)) error
```

It takes the stream key and the encoded input, and neither needs nor holds a
cut. It calls `deliver` on the calling goroutine, one event at a time, with each
event's bytes unchanged and in the order the driver emitted them. It returns
after the driver callbacks it started have returned.

The host makes one `NativeStream` call for each subscription and generation, so
two subscribers get separate calls. A call receives the subscriber's input and
runs only for an open subscription. The callback emits until its `ctx` ends and
then returns. The host ends that context when the subscriber leaves or the
generation is fenced. `emit` copies the event, so the driver may reuse its
buffer, and may be called from any goroutine. Events emitted after the context
ended or the callback returned are discarded. `Instance.Stop` can precede the
fence, so a driver whose `Stop` waits for its callbacks ends them itself.

`emit` never waits for the subscriber. Events the subscriber has not taken stay
in memory, with no size limit. A subscriber that falls behind therefore gets the
held events later, in order, while its subscription lasts: none is dropped or
coalesced for being slow, and no gap marker is produced. It holds up neither the
driver nor another subscriber. The contract bounds neither the memory used nor
the lag. When the caller's context ends, events not yet delivered are not
delivered.

#### End conditions

| Condition | Effect on the subscription | `Subscribe` result |
| --- | --- | --- |
| The key is not a valid stream key, or `deliver` is missing | It does not open. | An error. |
| The key names no stream | It does not open. | `dangling_reference`. |
| The stream is withdrawn when `Subscribe` is called | It does not open. | Unavailable (`ErrUnavailable`). |
| The caller's context ends | Delivery stops and the callbacks' contexts end. | The context's error. |
| The generation is fenced | The callback's context ends. The subscription stays open, also while no replacement exists. | No return yet. |
| A replacement registers the key with the same schema | Its callback continues the subscription, without waiting for the old callback to return. The old callback adds no more events. | No return yet. |
| A replacement registers the key with another schema | Its callback is not called for this subscription. The events already held are delivered, then it ends. A caller that wants the new schema subscribes again. | Unavailable (`ErrUnavailable`). |
| A callback returns before its context ends, with or without an error | It emits nothing more for its generation. The subscription stays open for the next generation. | No return yet. |

When the subscription ends, the error of the newest callback it started is
joined to the context's error or the schema-change error. A callback error that
is only the end of the callback's own context, plain or wrapped, is not added.
[helianthus-semreg:semreg/runtime/tree/streams.go;
helianthus-semreg:semreg/runtime/tree/registry.go]

A callback that waits for a subscriber, an event changed or reordered between
`emit` and `deliver`, an event dropped because a subscriber is slow, an open
subscription that calls a replacement of another schema, or a `tree_subscribe`
name violates this contract.

### 8.5 Typed and manual calls on one native method

This proposed v1 addition preserves an established typed operation and a
manual native call when both use one member key. In the eBUS consumer case,
the typed `set_ext_register` invocation has its own arguments. Sending it to
the manual handler makes it fail on required manual fields.
[Driver issue #849](https://github.com/Project-Helianthus/helianthus-ebusreg/issues/849)
and [Gateway issue #1276](https://github.com/Project-Helianthus/helianthus-gateway/issues/1276)
record the consumer case.

The SemReg baseline registers one `MethodSpec` and one `NativeMethod` per key.
`Tree.Prepare` resolves the native method in the cut and holds a copy of the
encoded input. `Tree.Call` reopens the cut, checks the live registration and
generation, claims the prepared call once, and invokes that callback with the
caller context. `Tree.Outcome` serves a detached native result and any recorded
callback error. The baseline has no alternate typed binding for one native
method. Semantic methods already have a separate dispatcher and retain their
finite-deadline rule.
[SemReg native registry](https://github.com/Project-Helianthus/helianthus-semreg/blob/main/semreg/v1/driver/namespace.go)
and [tree dispatch](https://github.com/Project-Helianthus/helianthus-semreg/blob/main/semreg/runtime/tree/tree.go).

#### Declaration and composition

An optional instance registry port supplies both bindings in one declaration.
The following Go shape specifies the proposed port for `semreg/v1/driver`.

```go
type TypedCallBinding struct {
    Schema SchemaRef
    Call   NativeMethod
}

type TypedNativeRegistry interface {
    NativeRegistry
    MethodWithTypedBinding(NodeRef, MethodSpec, NativeMethod, TypedCallBinding) error
}
```

- The driver registers the method once through its `Session.Native()` port.
  `MethodSpec` and the ordinary callback declare the manual method. The typed
  binding declares a schema for its encoded input and result and a separate
  callback. Both callbacks belong to the same method key, owner namespace,
  instance, scope and generation. Registration applies the ordinary node,
  ownership, duplicate and generation checks and requires both callbacks and
  schema references. An invalid pair publishes neither binding.
- At composition, the host binds each established entry point to its one
  declared contract and its driver-owned registration. The ordinary native
  `prepare` and `call` entry points use the manual declaration. An existing
  typed entry point that needs the alternate binding uses the typed declaration
  supplied by that registration. The runtime keeps that selection inside the
  host binding. A request can address a member within the entry point's scope.
  Payload shape, client flags, context values and member key spelling cannot
  select a different contract.
- The entry point validates its declared public arguments and returns its
  declared public result and errors. The driver owns the encoding and meaning
  of the arguments and results of each callback and validates them against
  that callback's schema. Typed entry points preserve their typed validation
  and result, including readback and partial outcomes where already required.
  Manual entry points preserve their native input, intent, confirmation,
  replay and outcome rules. Omission of manual fields in a typed request is
  ordinary. Their omission in a manual request is handled by the manual
  contract. A failed validation or callback never triggers the other binding.
- `NativeRegistry.Method` still registers one binding. Ordinary methods that
  need no alternative use that binding with their existing contract. If a
  typed entry point requires the alternate binding and its registry lacks the
  optional port or the instance lacks the binding, that typed entry is
  unavailable. A missing, withdrawn or replaced registration cannot supply a
  callable binding. The ordinary method remains usable under its own checks
  wherever its registration is current.

#### Admission and lifetime

- Prepare resolves the selected contract against the original cut and saves
  it with the key, admitted scope, instance, generation and detached input.
  Preparation sends nothing. A prepared call is usable once, under the same
  contract, scope and cut. On dispatch recheck the caller's authority, the
  open cut and the exact live registration and generation. A different
  instance or replacement under the same key cannot satisfy those checks.
  A missing method on the cut is `dangling_reference`. A withdrawn or replaced
  registration is unavailable. An already claimed prepare handle keeps the
  existing used-handle error. Existing cut errors and semantic-operation
  checks apply. A synchronous typed entry point makes the same checks without
  exposing a new prepare or call verb. A call can also require that its
  captured graph cut is still current
  ([section 8.6](#86-native-calls-that-depend-on-a-captured-graph-cut)).
- The binding uses only the native sources and executors of its registering
  instance within the admitted scope. The host resolves owner, instance and
  generation from composition and admission. Arguments with native meaning
  stay subject to the owner's validation and cannot grant use of another
  instance's source. If the operation uses the setting-owner router, the
  checks in [section 7](#7-consumers-that-are-also-drivers) still apply.
- Pass caller cancellation and deadlines through to the callback. A canceled
  call before dispatch sends nothing. The driver checks cancellation and
  generation at the native send. Fencing a generation ends its eligibility
  for new sends and cancels in-flight typed work for that generation. If a send
  already happened, return the outcome supported by its evidence under the
  original invocation. Cancellation cannot establish that the effect was
  absent or authorize a retry through another callback or generation.

The manual member remains one method in discovery, with its existing schema,
key and verbs. Existing GraphQL and MCP calls retain parity for the same
manual contract, principal and cut. There is no new MCP tool, alternate public
raw method or protocol resolver in the host. A manual read that requests a
device exchange is a call. A [retained view read](#81-typed-inputs-for-retained-view-fields)
only projects detached state. Capture and retained reads never invoke either
call binding or trigger a side effect.

#### Conformance examples

The examples use a synthetic driver. Counts are dispatches of the requested
operation after admission, excluding validation, replay lookups and any
readback already required by that operation. The stale case uses an open cut
with an unused prepare handle from the outgoing generation. The repeat uses
the same caller, member and generation for both requests.

| Case | Typed dispatches | Manual dispatches | Expected outcome |
| --- | ---: | ---: | --- |
| Typed call with valid typed arguments and no manual fields | 1 | 0 | Typed result and any required typed readback. |
| Manual read through the ordinary entry point | 0 | 1 | Encoded manual read result. |
| Manual mutation without required confirmation | 0 | 0 | Manual confirmation denial. |
| Confirmed manual mutation followed by the same request with the same idempotency key and scope, using a fresh prepare handle | 0 | 1 | First call has its ordinary manual outcome. The second follows the manual replay response with no second send. |
| Call of the old prepare handle after replacement under the same member key | 0 | 0 | Unavailable. Neither generation runs the call. |

#### Alternatives and implementation status

One handler selected by input shape makes malformed manual requests candidates
for the typed path and ties dispatch to field names that can change. One
handler selected through a context switch puts contract selection outside the
declared interface and gives the host no binding to check at composition. A
separate binding on the existing registration follows the ownership pattern of
the retained view input contract while preserving the method's own dispatch
and result. Both callbacks can share driver code behind their respective checks.

The proposed port and host selection still need SemReg and consumer adoption.
The manual owner's exact replay representation is outside this contract. The
companion tests should verify dispatch counts and the existing result shapes on
both interfaces. Selection by request data, a second send on a repeated manual
key, a send from a stale prepare handle or a send during a retained read would
violate this contract.

### 8.6 Native calls that depend on a captured graph cut

A caller can decide on a native call from a graph cut it captured. A publication
can replace that state after the caller's last read and before the dispatch.
[Gateway #2074](https://github.com/Project-Helianthus/helianthus-gateway/issues/2074)
is the consumer case. This section specifies an optional condition for such a
call: the runtime admits it only while the captured cut still matches the
committed graph. The SemReg implementation is pending.

**Current behavior.** The baseline is the source tree produced by the merge of
[SemReg pull request #374](https://github.com/Project-Helianthus/helianthus-semreg/pull/374).
Manual calls (`Tree.Call`) and typed calls (`TypedMethod.Invoke`) use the same
native call path. It checks that the prepared call is unused, that its capture is
open and that the live registration is the one the capture held. It does not
compare the graph. A capture stays open after a newer commit, so a call can be
dispatched after the graph changed. A host that captures again just before the
call makes the interval shorter but does not close it.
[SemReg native call path](https://github.com/Project-Helianthus/helianthus-semreg/blob/main/semreg/runtime/tree/method_binding.go)
and [tree dispatch](https://github.com/Project-Helianthus/helianthus-semreg/blob/main/semreg/runtime/tree/tree.go).

#### Pinned reads and new actions

- **A pinned read** is answered from exactly the cut it names, also after newer
  commits ([CUT-2](graph.md#25-coherence-unit)). Its success says what that cut
  contains. It does not say that the cut is still current.
- **A new action** takes effect after the capture. An open or retained cut gives
  it no evidence about the present graph. An action that depends on the cut uses
  the condition below.

#### The condition

A conditional call states an expected cut: its graph cut identifier
([graph section 11.3](graph.md#113-graph-cut-and-coherence)) and the effective
scope of the capture that returned it. The identifier alone does not state a
scope, because captures of different scopes can have the same members. The tree's
own capture handle is not a graph cut identifier.

The condition also names that capture. At capture, the runtime records the graph
cut identifier together with the effective scope. At admission, it checks the
stated identifier and scope against its record of the named capture. The caller
cannot establish the scope by stating it. If either value differs from the
record, or the runtime has no record of the capture, the cut is unverifiable and
the call is refused, also when the stated scope has the same members now. The
record does not keep a cut open or retained.

The condition holds when the current committed state of the same scope has the
same graph cut identifier. That means the same member assets, each with the same
snapshot identifier.

- **The scope is the effective scope of the capture.** This is the session scope
  of `SemanticInput(scope)`, narrowed by the asset filter of the capture. A
  capture without an asset filter has the whole session scope, and an asset
  outside that scope is not part of the comparison. Only when neither the session
  nor the filter selects assets is the scope the whole installation. An asset
  that joined later is then part of the comparison. The runtime does not narrow
  or widen the effective scope to obtain a match. If the caller is no longer
  authorized for the scope, the existing authorization refusal applies.
- **The comparison uses the committed state.** It does not use the newest
  captured or retained cut, and it needs no capture of the new state. It creates
  no capture, extends no retention and calls no native reader.
- **Only the identity counts.** The commit position can advance while every
  member of the scope keeps its snapshot, for example after a commit in another
  asset. The cut is then unchanged. The comparison does not look at the commits
  in between.
- **The identity has limits.** Completeness, omissions and findings are not part
  of the identifier. An excluded member stays in the member vector, so a change
  of its snapshot changes the identifier (vector G-POS-CUT-1). A match does not
  make an omitted asset known, a partial cut complete or a value fresh.
- **Omissions are decided again at admission.** A capture can omit an in-scope
  asset ([CUT-4](graph.md#25-coherence-unit)) that still has a committed
  snapshot. The compared member vector has exactly the members that a capture of
  the effective scope would have at the admission decision. An asset that such a
  capture would omit as `source_unavailable` or `publication_withheld` is not a
  member, even if it has a committed snapshot. An `excluded` or `ungraphed` asset
  stays a member. The runtime does not reuse the omission list of the named
  capture. An asset that is omitted both times does not change the cut. An asset
  with a committed snapshot that is omitted only at the capture or only at
  admission changes the cut, also without a new commit. The admission decision
  covers the omissions too: no change of them takes effect between the comparison
  and the claim. If the runtime cannot establish whether an asset is omitted, the
  cut is unverifiable. It is also unverifiable while the durable outcome of a
  commit in an omitted in-scope asset is uncertain.

The condition belongs to one call and is fixed before admission. The driver's
payload cannot set, change or remove it. Another call of the same operation, for
example a readback, does not inherit it: the first call can itself change the
graph.

#### Single admission point

Typed and manual native calls have one admission point in the runtime,
immediately before the callback is invoked. For a conditional call, one
indivisible decision there establishes all of the following and then claims the
call:

1. The checks of [section 8.5](#85-typed-and-manual-calls-on-one-native-method)
   pass: the caller's authority, the open capture, the unused prepared call, and
   the exact live method registration and generation.
2. The condition holds for the current committed state.

No commit in the scope and no withdrawal or replacement of the registration takes
effect between these checks and the claim. A commit whose
[visibility point](#24-staging-and-committing-related-host-publications) comes
before the decision is compared as a whole. A commit after it does not affect the
decision. A check during `Prepare` or in the host can refuse early, but it never
replaces this decision.

The two parts are independent. A registration can be replaced without a graph
commit, and a matching cut does not make a replaced registration valid. All other
authorization, freshness, confirmation, cancellation, deadline and lifecycle
checks also stay in force, with their existing errors.

**A repeat is not a new action.** The manual contract decides, as in section 8.5,
whether a request repeats an earlier one with the same idempotency key. The
condition has no part in that. When the manual contract has a replay response for
the request, the caller gets that response. The condition is not evaluated for
the repeat, and nothing is dispatched again. No early check and no admission
decision refuses a repeat because of its cut. The first call can itself have
changed the cut, and the caller can have lost its response. The caller's authority
and the other checks of section 8.5 still apply. A call that was refused before
dispatch left no replay response, so the same request is then checked as a new
action.

#### Refusal before dispatch

| Expected cut | Meaning | Result |
| --- | --- | --- |
| Unchanged | The identifiers are equal for the same scope. | The condition holds. The other checks decide. |
| Changed | The identifiers differ for the same scope. | Refused with `revision_conflict`, stated as a changed cut. |
| Unverifiable | The runtime cannot establish the comparison: the condition states no scope, its identifier and scope are not the ones recorded for the capture it names, or the current committed state of the scope cannot be determined, for example while the durable outcome of a commit in it is uncertain. | Refused with `revision_conflict`, stated as a cut that could not be verified. It is not reported as changed. |

A refusal comes before any effect of the call. The prepared call stays unused.
There is no receipt, no outcome, no recorded dispatch and no stored replay
result, and neither callback is invoked. A prepared call keeps its expected cut.
A caller that wants to act on the new state captures it, decides again and
prepares a new call. The runtime does not replace the expected cut or retry by
itself.

The call returns the refusal as not admitted, with nothing dispatched. An error
from the callback belongs to the outcome of an admitted call. A driver can return
an error with the same identifier, so the identifier alone does not separate the
two cases. Each host surface that offers the condition keeps the distinction, in
GraphQL and MCP alike.

#### After admission

- **A later publication does not retract the call.** It neither cancels an
  admitted call nor changes its outcome to a refusal, also when the driver has
  not sent anything yet.
- **A publication does not wait for the driver.** The admission decision ends
  before the callback is invoked. No commit waits for the callback or its I/O.
- **Replacement and cancellation keep their guarantees.** Fencing the generation
  ends its eligibility for new sends and cancels its in-flight typed work, and
  the driver checks cancellation and generation at the native send, as in
  section 8.5. This applies also when the fence arrives with a publication: the
  fence has this effect, not the changed cut. If a send may have happened, the
  outcome follows its evidence and is not reported as a refusal before dispatch.

#### Calls without the condition

A native call without the condition behaves as before. A newer commit alone does
not refuse it. The runtime does not add the condition because a call was prepared
on a capture. Semantic operations keep their own revision checks
([section 7](#7-consumers-that-are-also-drivers)).

#### Conditional call examples

The identifiers are synthetic. The expected cut has the scope `asset:heating`
with snapshot `S4`, unless the case states another scope. The last column counts
callback invocations. The cases apply to typed and manual calls. A synchronous
typed call has no prepared handle to keep. The repeat applies to manual calls
only, and its row counts the invocations for the second request.

| Case | Result | Prepared call | Invocations |
| --- | --- | --- | ---: |
| No commit since the capture | Admitted | Used | 1 |
| Only `asset:garage` has a new commit, and the commit position advanced | Admitted | Used | 1 |
| `asset:heating` is committed as `S5`, and nobody captured it | Refused: changed | Unused | 0 |
| The session scope is `asset:heating`, the capture has no asset filter, and `asset:garage` joined after the capture | Admitted | Used | 1 |
| Neither the session nor the capture selects assets, and `asset:garage` joined after the capture | Refused: changed | Unused | 0 |
| The scope is `asset:heating` and `asset:garage`, the capture omitted `asset:garage` as `source_unavailable` although it has a committed snapshot, and it is still unavailable | Admitted | Used | 1 |
| The scope and the capture are the same as in the previous case, and `asset:garage` is available again without a new commit | Refused: changed | Unused | 0 |
| The scope is `asset:heating` and `asset:garage`, the capture returned both, and `asset:garage` became unavailable without a new commit | Refused: changed | Unused | 0 |
| The durable outcome of a commit in `asset:heating` is uncertain | Refused: could not be verified | Unused | 0 |
| The condition gives an identifier without a scope | Refused: could not be verified | Unused | 0 |
| The capture covered the whole installation and returned only `asset:heating`, the condition states its identifier with the scope `asset:heating`, and `asset:garage` joined after the capture | Refused: could not be verified | Unused | 0 |
| The method registration was replaced, and `S4` is still current | Unavailable, as in section 8.5 | Unused | 0 |
| `S5` is committed after admission, while the callback runs | The call continues, and the commit does not wait | Used | 1 |
| The callback returns an error, also one named `revision_conflict` | Outcome of an admitted call, with the error | Used | 1 |
| A confirmed manual mutation was admitted and led to `S5`, its response was lost, and the same request is repeated with the same idempotency key and expected cut | The manual replay response of the first call | As in section 8.5 | 0 |
| `S5` is committed before a call without the condition | Admitted | Used | 1 |

Check these cases in SemReg through each entry point they apply to. Hold a
publication and a registration replacement on each side of the admission
decision. The contract is falsified if a conditional call is admitted against a
changed or unverifiable cut, if it is admitted with a scope that its capture did
not have, if a refusal uses the prepared call or leaves a receipt, if a change is
missed because nobody captured it, if a commit outside the effective scope causes
a refusal, if an asset omitted both at the capture and at admission causes a
refusal as changed, if a repeat with a replay response is refused for its cut or
sent again, or if a commit waits for a running callback.

**Open.** The Go signature that carries the condition and the type that carries
the refusal are open. This section adds no stable error, no cut identifier and no
tree verb. The SemReg version that first has the condition is unknown.

## 9. Host hooks

- The host exposes the hooks a driver needs for mandatory protocol procedures
  (eeBUS pairing, with SHIP's own trust as SHIP 1.0.1 section 12.3 and section
  13.4.4 define it) and for its portal and MCP elements. The driver implements
  them; the host serves them and holds no protocol logic. [items 1, 2; D4]

## 10. Row evaluator

- A native row needs no semantic binding. A read row instantiates a versioned
  fact key on the resolved subject with quality, time, source epoch, generation
  and evidence. An inverse row states the argument, bounds, quantization, target,
  the operation it serves and the readback that proves the effect. An accepted
  command is not an applied command. [design row evaluator; rule 4]
- A mapping a row cannot express is a compiled driver hook declared next to its
  row. `DetachedInputs` is a bounded, immutable set of payloads, qualifiers,
  receipts and instance coordinates; `DerivedValue` cites the inputs it used; no
  bus, clock, publisher or executor is passed to a hook. [rule 4]

  ```go
  type RowHook func(DetachedInputs, RowID, Direction, TypedValue) (DerivedValue, Reason)
  ```

  The verifying example is the Vaillant DHW mode and preset derivation over
  current and cached special-function inputs; polling, attempted-field merge and
  expiry stay code.
- The evaluator's acquired input carries a caller-supplied complete
  `v1.FactCandidate` metadata template and an explicit resolved subject-role map.
  It preserves the candidate id, origin id, binding id, revision, policy
  durations and version, all quality axes, source, epoch and generation, times
  and monotonic receipt, evidence and exact derivation supplied by the driver and
  runtime, and writes only the fields its matched row transforms. It invents no
  identity, clock, quality or omitted metadata, and returns the resolved subject
  beside the candidate because `FactCandidate` has no subject field. A subject
  role is validated against the supplied binding map and the referenced existing
  catalog definitions without copying a catalog. Missing required metadata or an
  unresolved role is a typed input error. Layout identifiers are validated
  against the native codec and layout descriptors the driver supplies; unknown
  codec, byte-order, word-order or bit-order identifiers fail table validation.
  No protocol-specific registry exists inside SemReg.
- Every key the device declares writable, and every in-scope setting the
  specification itself declares writable, gets its operation and its route in a
  second host where SemReg has the element, system mode included. A writable
  point with no SemReg counterpart is a registered driver method callable
  through MCP and GraphQL in the driver's namespace, with no semantic element
  invented. What the gateway wrote before the port keeps an operation. The
  setting-owner and dispatch checks stay. An operation does not wait for a
  hardware test or an evidence grade, and no default-deny or write-authority
  rule of our own applies. [items 48, 53; RESOLVE D3; SR36]
- A value's limits carry their origin: queried from the device at first
  population, in which case they apply over the specification's, else the
  specification's clause. There is no other limit. Codec checks of the wire
  representation stay. [item 54; D15]
  For a maximum power limit, the step of the setting route's value limits is the
  spacing of the values the device can hold, so a driver publishes it there.
  This applies to three operations: `pv.operation.set_active_power_limit`,
  `storage.operation.set_charge_limit` and
  `storage.operation.set_discharge_limit`.
  - A requested limit between two steps is taken down to the greatest value on
    the step that does not exceed the caller's value. The step counts from the
    route's minimum, or from zero without one. A value on the step is unchanged.
  - The route's minimum and maximum apply to the caller's value, not to the
    value taken down. A value that the pack or these bounds refuse stays
    refused.
  - The operation, the dispatch, the expected effect and the readback name the
    applied value. The caller's request is not modified.
  - For example, with no minimum, 3333 W on a step of 8 W gives 3328 W. A
    readback of 3333 W does not confirm that limit.
  - A route without a step, a release and every other operation keep the
    caller's value. A value that would be taken down is not sent when the step
    is not a positive quantity in the value's unit, when the minimum is not a
    valid quantity in that unit, or when no `Decimal` holds the result exactly.
- A published setting value is an observation, and a request with another value
  is admitted ([kernel
  rule](kernel.md#constraints-on-a-value-that-the-operation-sets)).
  - A zone temperature route without limits passes the value to the driver.
  - A room temperature that is not on the advertised step is sent as requested,
    because the room rounds it (Configuration of Room Heating Temperature
    V1.0.0, section 3.4.1).
  - A route's minimum and maximum still refuse a value outside them.
- Nothing is sent unless an operation is called. The runtime correctness checks
  stay: the participant actually present, configured against observed topology,
  codec and range checks against queried or specified limits, freshness,
  generation fences, SHIP trust and pairing, and the privacy of published
  identities. A failed check sends nothing. A write or added traffic on a real
  installation during development or tests needs the operator's word at that
  moment; that binds agents and tests and adds no product gate. [item 56; rules
  14, 16; D11]
- Values are SI in SemReg. [rule 21]
- Disagreement findings carry the sources, SI values, steps and the incomparable
  state, compared only for commensurate, contemporaneous SI samples with both
  steps known, and preserve the exact existing `v1.Conflict` identifiers.
  Bridge-to-link relays keep the `native_observation` basis; configuration
  supplies the durable identity, and measured and declared value provenance stay
  explicit. [item 21]

## 11. Element structure for the Matter and eeBUS union

The catalog rows themselves are not part of this page; this section states the
structure they follow.

- A resource dimension names a `resource_kind` or `anchor_classes`, a non-empty
  sorted unique subset of equipment, component, function and episode. A service
  names `subject_kind` or `subject_classes` the same way. A class-level fact is
  about any current resource whose kind has one of those anchor classes, and the
  kernel checks that class. Plane membership on each such dimension and service
  is diagnostic, energy or control. A class-level fact or capability can also be
  in provenance, as the identification, label and clock facts of the
  [equipment pack](packs/equipment-v1.md) are. [PE01 item 2; rule 7]
- `qualifiers` are sorted unique references to dimensions of role qualifier of
  the same pack. A qualifier's value kind is a quantity `unit.one`, text, or
  symbol with its symbol list. A key carries the resource dimension and exactly
  the declared qualifiers. An unresolved fact's subject is one qualifier
  dimension. A native extension fact of
  [graph section 10.6](graph.md#106-source-specific-extension) whose subject is
  not established can name none. An undeclared subject class or qualifier is
  rejected with a reason, never guessed.
- A series, curve, plan, forecast, schedule, tariff table or history is a set of
  facts keyed by subject plus slot or index qualifiers; slot start and duration
  are fields of the same series; a series has no value kind of its own. [PE01
  item 3]
- An `event` kind has a service, a trigger fact of the same pack on the service's
  subject, a condition `entered`, `left` or `changed`, symbols and a payload.
  `symbols` are required for `entered` and `left`, as a subset of the trigger's
  symbols, and absent for `changed`. Payload facts are facts of the same pack,
  each on the trigger's subject or on a resource one relation of that pack away;
  a payload fact of another pack, or a relation of another pack, fails the
  contract. Planes are the trigger's. The kernel publishes an event record where
  a source emits occurrences, and otherwise events are derived from consecutive
  retained revisions of the trigger fact. [PE01 item 4; R2-051; F4-192]
- Operation attributes carry the declared list of arguments, and `parameters`
  are optional sorted unique fields of the same pack. An operation with a
  pack-declared release case (`pv.operation.set_active_power_limit` and
  `evse.operation.set_allocated_current` each have a numeric set case and a
  boolean-false release case under the same operation id and owner route) is
  judged by the selected case. The set case supplies its numeric argument.
  For operations with optional parameters, the ordinary case supplies each
  parameter at most once; an omitted optional parameter is accepted. A repeated
  or undeclared field is rejected with a reason. The release intent supplies
  exactly one argument under the existing argument field ID, with the declared
  boolean `false`. It supplies no parameter, and a request mixing set and
  release arguments is rejected. The shared `effect_rule` identifies the
  operation and judges only the set case. [PE01 item 5; F4-112; F4-113;
  SR84; SR55]
  In the element catalog, these two operations declare the alternative in
  `attributes.release` beside `argument` and `effect_rule`. Its entire shape is
  `{"argument":{"value_kind":"boolean","value":false}}`. `release` and its
  `argument` are closed objects. The boolean is a command argument, not a new
  fact or an assertion about the existing fact's value. Release clears the
  limit on the subject of the existing `argument` fact, under the same
  `capability`, `effect_rule` and single setting-owner route. It takes no set
  argument or parameter and uses no numeric fallback. The numeric set case is
  unchanged. The [kernel release intent](kernel.md#type-expectedeffect) carries
  only the effect-rule reference, not a predicate. There is no readback; at best
  the outcome is `acknowledged_unverified`. The enabled state stays Unknown.
- The pack list is open: every pack the catalog defines is admitted, with no
  fixed count, and a Family row can name every accepted pack it maps to. [F4-107]
- The units the union adds are `unit.second`, `unit.cubic_metre`, `unit.metre`,
  `unit.ohm`, `unit.radian`, `unit.one`, `unit.volt_ampere_reactive_second`,
  `unit.volt_ampere_second`, `unit.kilogram_per_cubic_metre`,
  `unit.becquerel_per_cubic_metre`, `unit.kilogram_per_joule`,
  `unit.watt_per_square_metre`, `unit.metre_per_joule`, `unit.currency` and
  `unit.currency_per_joule`, with the currency named by an ISO 4217 text fact of
  the same subject. Unseen cases are marked as working readings. [PE01 item 7]
- Target rules. Matter feature bits, PowerMode, measured-value bounds, ranges,
  energy reset and scaled pressure are derived by the Matter driver from the
  catalogued SemReg elements, their declared field bounds and the kernel
  continuity where the target needs it. The current measurement alone does not
  give Min/MaxMeasuredValue. An equal numeric cumulative-energy sample after a
  documented counter discontinuity differs from a continuous sample for
  projection and reset; the binding uses the supplied continuity evidence, not a
  fabricated threshold. The derived target attributes do not become new catalog
  elements. An atomic write of presets or schedules is one operation.
  SetpointRaiseLower is a transformation to an absolute setpoint. AC voltage,
  current and power fields are RMS. For eeBUS, the value source and value state
  map measured to observed, calculated to derived, empirical to inferred, and out
  of range to validity suspect with the bound kept. eeBUS `HVACRoom` maps to a
  room resource kind and `HeatingZone` to `resource.zone`; rooms are not folded
  into zones. [PE01 item 8; F4-066; F4-120; F4-146; F4-191]
- The identification schemes are exactly `scheme.ieee.eui48` (issuer none; 12
  upper-case hexadecimal digits, no separators) and `scheme.ieee.eui64` (issuer
  none; 16 upper-case hexadecimal digits, no separators), arm `public_registry`.
  [F4-110]
- `unqualified` does not remove the northbound Matter payload. SS01 removes
  that northbound effect. Southbound Matter input guards stay. [D26]
- Matter clusters are a design input of SemReg. The 0.7 Matter output ships with
  development attestation using the SDK's test certificates, uncertified, and
  claims no certification. [items 3, 39, 51; F4-020]

## 12. Mapping records

- A mapping toward SemReg and any vendor or protocol family id live in the driver
  as data rows. A record is declared from its specification and names its source.
  No authority field of our own decides a write or an exposure. [items 1, 2;
  PA12; R2-052; R2-083]

## 13. Wire continuity

- Existing v1 fields keep their meaning: `Selection` is presentation only,
  `Conflict` has exact-value semantics, and a binding generation is not a device
  identity. Additions are in place, with no alias, migration step or revision
  bump. The [kernel](kernel.md), [graph](graph.md) and
  [serialization](serialization.md) contracts remain the definitions of the
  records they name. [rule 15; D16]
