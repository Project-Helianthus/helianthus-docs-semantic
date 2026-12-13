"""Finite agreement between the capture-sharing section and its worked example.

A tiny reference model of the documented sharing rule is run on the example
read from the document. The outcomes are compared with independently written
expectations, and broken variants of the model are shown to be rejected. No
runtime code, wire format or bus access is involved.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'api/v1/driver-contract.md'

START = '### 8.3 Sharing one retained source during a native tree capture'
END = '## 9. Host hooks'

# Independent expectations for the worked example, written out by hand.
EXPECTED_COUNTS = [1, 1, 2, 3, 4]
EXPECTED_SEES = [('R1', 'R1'), (None, None), ('R2', 'R2'), ('R2', None), (None, 'R2')]
EXPECTED_UNWRAPPED_COUNT = 4
EXPECTED_STEPS = ['Capture 1 (cut 1)', 'The source changes to `R2` between captures',
                  'Capture 2 (cut 2), same parent context',
                  'Ordinary read of `A` outside a capture',
                  'Ordinary read of `B` outside a capture']


def section_text():
    text = DOC.read_text()
    start = text.index(START)
    return text[start:text.index(END, start)]


def example_steps():
    """Return the step column of the example table."""
    return [row[0] for row in table_cells()]


def table_cells():
    text = section_text()
    block = text[text.index('#### Example'):text.index('#### Unknown and out of scope')]
    rows = []
    for line in block.splitlines():
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if len(cells) != 4 or not cells[1].isdigit():
            continue
        rows.append(cells)
    return rows


def example_rows():
    """Return (evaluations, a_sees, b_sees) for each step of the example table."""
    return [(int(cells[1]), seen(cells[2]), seen(cells[3])) for cells in table_cells()]


def seen(cell):
    match = re.fullmatch(r'`(R[0-9]+)`', cell)
    return match.group(1) if match else None


class CancelledError(Exception):
    """The error a cancelled capture context reports."""


class Context:
    def __init__(self, error=None):
        self.error = error


class Source:
    """A retained source that counts evaluations and can change its record."""

    def __init__(self, during=None, honours=False):
        self.count = 0
        self.record = 'R1'
        # during runs inside the evaluation, after it started and before it returns.
        self.during = during
        self.honours = honours

    def evaluate(self, ctx):
        if ctx.error:
            raise ctx.error
        self.count += 1
        if self.during:
            self.during()
        if self.honours and ctx.error:
            raise ctx.error
        return self.record


class Model:
    """Reference model of the documented rule, with optional deliberate faults.

    fault is None for the documented rule, or one of: doubled (evaluates twice
    per cut), process (result outlives the cut), shared_instance (instances
    share a result), shared_wrapper (wrappers share a result), retry (a failed
    evaluation is tried again), own_context (a projection sources a new context),
    recheck (every projection re-reads the context, so a cached success turns
    into an error after a later cancellation).
    """

    def __init__(self, fault=None):
        self.fault = fault
        self.cut = None
        self.cuts = 0
        self.results = {}

    def begin_capture(self):
        self.cuts += 1
        self.cut = self.cuts
        if self.fault != 'process':
            self.results = {}

    def end_capture(self):
        self.cut = None
        if self.fault != 'process':
            self.results = {}

    def key(self, wrapper, instance, generation):
        wrapper_part = 0 if self.fault == 'shared_wrapper' else wrapper
        instance_part = (0, 0) if self.fault == 'shared_instance' else (instance, generation)
        return (wrapper_part, instance_part)

    def read(self, source, wrapper, instance, generation, ctx):
        """One projection calls the wrapped function with the context it was given."""
        if self.fault == 'own_context':
            ctx = Context()
        if self.cut is None:
            return outcome(source, ctx)
        key = self.key(wrapper, instance, generation)
        if self.fault == 'recheck' and ctx.error:
            return ('error', ctx.error)
        if key not in self.results:
            self.results[key] = outcome(source, ctx)
            if self.fault == 'doubled':
                source.evaluate(ctx)
        elif self.fault == 'retry' and self.results[key][0] == 'error':
            self.results[key] = outcome(source, ctx)
        return self.results[key]


def outcome(source, ctx):
    try:
        return ('value', source.evaluate(ctx))
    except CancelledError as error:
        return ('error', error)


def value_of(result):
    return result[1] if result[0] == 'value' else None


def run_example(model, wrapped=True):
    """Run the worked example and return per-step (count, a_sees, b_sees)."""
    source = Source()
    ctx = Context()
    steps = []

    def read(name_wrapper, context):
        return value_of(model.read(source, name_wrapper, 'inst', 1, context))

    def read_member(member):
        # Without the wrapper each member is its own source call.
        return read(member if not wrapped else 'w', ctx)

    model.begin_capture()
    first = (read_member('A'), read_member('B'))
    model.end_capture()
    steps.append((source.count, *first))
    source.record = 'R2'
    steps.append((source.count, None, None))
    model.begin_capture()
    second = (read_member('A'), read_member('B'))
    model.end_capture()
    steps.append((source.count, *second))
    seen_a = read_member('A')
    steps.append((source.count, seen_a, None))
    seen_b = read_member('B')
    steps.append((source.count, None, seen_b))
    return steps


def example_violations(model):
    return [(index, step) for index, step in enumerate(run_example(model))
            if (step[0], step[1], step[2]) != (EXPECTED_COUNTS[index], *EXPECTED_SEES[index])]


class DocumentExampleTest(unittest.TestCase):
    def test_document_table_matches_independent_expectation(self):
        self.assertEqual(example_steps(), EXPECTED_STEPS)
        rows = example_rows()
        self.assertEqual([row[0] for row in rows], EXPECTED_COUNTS)
        self.assertEqual([(row[1], row[2]) for row in rows], EXPECTED_SEES)

    def test_model_reproduces_document_example(self):
        steps = run_example(Model())
        self.assertEqual(steps, [
            (count, *seen_pair) for count, seen_pair in zip(EXPECTED_COUNTS, EXPECTED_SEES)])
        self.assertEqual(steps, example_rows())

    def test_unwrapped_count_is_four_for_two_captures(self):
        steps = run_example(Model(), wrapped=False)
        self.assertEqual(steps[2][0], EXPECTED_UNWRAPPED_COUNT)
        self.assertIn('the same two captures give four evaluations', ' '.join(section_text().split()))

    def test_doubled_count_is_rejected(self):
        self.assertTrue(example_violations(Model('doubled')))

    def test_reuse_across_scopes_is_rejected(self):
        self.assertTrue(example_violations(Model('process')))
        self.assertEqual(example_violations(Model()), [])


class IsolationTest(unittest.TestCase):
    def evaluations(self, model, calls):
        source = Source()
        model.begin_capture()
        for wrapper, instance, generation in calls:
            model.read(source, wrapper, instance, generation, Context())
        model.end_capture()
        return source.count

    def test_instances_and_generations_evaluate_once_each(self):
        calls = [('w', 'one', 1), ('w', 'one', 1), ('w', 'two', 1), ('w', 'one', 2), ('w', 'two', 1)]
        self.assertEqual(self.evaluations(Model(), calls), 3)

    def test_independent_wrappers_evaluate_once_each(self):
        self.assertEqual(self.evaluations(Model(), [('w1', 'i', 1), ('w2', 'i', 1), ('w1', 'i', 1)]), 2)

    def test_shared_instance_or_wrapper_result_is_rejected(self):
        instances = [('w', 'one', 1), ('w', 'two', 1), ('w', 'one', 2)]
        wrappers = [('w1', 'i', 1), ('w2', 'i', 1)]
        self.assertNotEqual(self.evaluations(Model('shared_instance'), instances), 3)
        self.assertNotEqual(self.evaluations(Model('shared_wrapper'), wrappers), 2)

    def test_document_states_the_isolation_rules(self):
        text = ' '.join(section_text().split())
        for phrase in ('Two wrappers never share a result',
                       'evaluates once for each',
                       "one instance's result never reaches another instance's members",
                       'A later `Capture` starts a new cut'):
            self.assertIn(phrase, text)


class CancellationTest(unittest.TestCase):
    def test_cancelled_capture_gives_every_projection_one_error(self):
        model = Model()
        source = Source()
        cancelled = Context(CancelledError('capture cancelled'))
        model.begin_capture()
        results = [model.read(source, 'w', 'i', 1, cancelled) for _ in range(3)]
        model.end_capture()
        self.assertEqual({result[0] for result in results}, {'error'})
        self.assertEqual(len({id(result[1]) for result in results}), 1)
        self.assertEqual(source.count, 0)

    def test_cancellation_reaches_only_the_wrapper_still_sampling(self):
        # Wrapper A returned a value, then the capture is cancelled before the
        # independent wrapper B has sampled. A keeps its final success and B
        # fails with the cancellation error.
        model = Model()
        source = Source()
        ctx = Context()
        model.begin_capture()
        first = model.read(source, 'a', 'i', 1, ctx)
        ctx.error = CancelledError('capture cancelled')
        again = model.read(source, 'a', 'i', 1, ctx)
        other = model.read(source, 'b', 'i', 1, ctx)
        model.end_capture()
        self.assertEqual(first, ('value', 'R1'))
        self.assertEqual(again, first)
        self.assertEqual(other[0], 'error')
        self.assertEqual(source.count, 1)

    def test_cancellation_during_the_evaluation_commits_what_the_source_returns(self):
        # The cancellation arrives while wrapper W is in flight. A source that
        # completes anyway commits its success, and both projections of the same
        # wrapper receive it, whatever order the return and cancellation were seen in.
        ctx = Context()
        source = Source(during=lambda: setattr(ctx, 'error', CancelledError('capture cancelled')))
        model = Model()
        model.begin_capture()
        first = model.read(source, 'w', 'i', 1, ctx)
        second = model.read(source, 'w', 'i', 1, ctx)
        model.end_capture()
        self.assertEqual(first, ('value', 'R1'))
        self.assertEqual(second, first)
        self.assertEqual(source.count, 1)

    def test_in_flight_cancellation_with_a_source_that_honours_it_is_one_error(self):
        ctx = Context()
        source = Source(during=lambda: setattr(ctx, 'error', CancelledError('capture cancelled')),
                        honours=True)
        model = Model()
        model.begin_capture()
        results = [model.read(source, 'w', 'i', 1, ctx) for _ in range(3)]
        model.end_capture()
        self.assertEqual({result[0] for result in results}, {'error'})
        self.assertEqual(len({id(result[1]) for result in results}), 1)
        self.assertEqual(source.count, 1)

    def test_success_next_to_error_for_one_wrapper_is_rejected(self):
        ctx = Context()
        source = Source(during=lambda: setattr(ctx, 'error', CancelledError('capture cancelled')))
        for fault, uniform in ((None, True), ('recheck', False)):
            ctx.error = None
            model = Model(fault)
            model.begin_capture()
            results = [model.read(source, 'w', 'i', 1, ctx) for _ in range(2)]
            model.end_capture()
            self.assertEqual(results[0] == results[1], uniform)

    def test_failure_is_final_within_a_cut_and_dropped_after_it(self):
        model = Model()
        source = Source()
        ctx = Context()
        model.begin_capture()
        ctx.error = CancelledError('late')
        first = model.read(source, 'w', 'i', 1, Context())
        second = model.read(source, 'w', 'i', 1, ctx)
        model.end_capture()
        # A success cached before a later cancellation is returned unchanged.
        self.assertEqual(first, ('value', 'R1'))
        self.assertEqual(second, first)
        self.assertEqual(source.count, 1)
        model.begin_capture()
        fresh = model.read(source, 'w', 'i', 1, Context())
        model.end_capture()
        self.assertEqual(fresh, ('value', 'R1'))
        self.assertEqual(source.count, 2)

    def test_failed_evaluation_is_not_retried_within_the_cut(self):
        for fault, retried in ((None, False), ('retry', True)):
            model = Model(fault)
            source = Source()
            failing = Context(CancelledError('failed'))
            model.begin_capture()
            first = model.read(source, 'w', 'i', 1, failing)
            failing.error = None
            second = model.read(source, 'w', 'i', 1, failing)
            model.end_capture()
            self.assertEqual(second[0] == 'value', retried)
            self.assertEqual(first[0], 'error')

    def test_projection_forwards_the_reader_context(self):
        for fault, forwarded in ((None, True), ('own_context', False)):
            model = Model(fault)
            source = Source()
            model.begin_capture()
            result = model.read(source, 'w', 'i', 1, Context(CancelledError('capture cancelled')))
            model.end_capture()
            self.assertEqual(result[0] == 'error', forwarded)

    def test_document_states_the_cancellation_rules(self):
        text = ' '.join(section_text().split())
        for phrase in ('The wrapper checks that context once, before it calls the source',
                       'the wrapper commits exactly what the source returns',
                       'does not look at the context again',
                       'only the commit decides it',
                       'An independent wrapper that has already committed keeps its final result',
                       'A projection forwards the reader context it was given and does not '
                       'source a new one',
                       'does not change the result',
                       'the source is not tried again within the cut'):
            self.assertIn(phrase, text)


class ProjectionErrorTest(unittest.TestCase):
    """One successful source, two projections: one member encoding fails."""

    def project(self, model, source, ctx, resample_on_error=False):
        def encode_bad(record):
            raise ValueError('member cannot encode ' + record)

        def encode_good(record):
            return record.encode()

        results = {}
        for name, encode in (('bad', encode_bad), ('good', encode_good)):
            shared = model.read(source, 'w', 'i', 1, ctx)
            try:
                results[name] = ('bytes', encode(shared[1]))
            except ValueError as error:
                results[name] = ('error', str(error))
                if resample_on_error:
                    source.evaluate(ctx)
        return results

    def test_member_encoding_error_stays_local(self):
        model = Model()
        source = Source()
        model.begin_capture()
        results = self.project(model, source, Context())
        model.end_capture()
        self.assertEqual(results['good'], ('bytes', b'R1'))
        self.assertEqual(results['bad'], ('error', 'member cannot encode R1'))
        self.assertEqual(source.count, 1)

    def test_member_error_that_resamples_is_rejected(self):
        model = Model()
        source = Source()
        model.begin_capture()
        self.project(model, source, Context(), resample_on_error=True)
        model.end_capture()
        self.assertNotEqual(source.count, 1)

    def test_document_states_the_member_error_rule(self):
        text = ' '.join(section_text().split())
        for phrase in ('stay independent of its siblings',
                       'A successful sample does not guarantee that every member encodes it',
                       'does not start another evaluation and does not change the result '
                       'its siblings receive',
                       'shares the source\'s `(T, error)` and nothing that a projection '
                       'derives from it'):
            self.assertIn(phrase, text)


def cut_read(pinned, registered, fault=None):
    """Read one member through a cut: the pinned observation needs its registration."""
    if not registered and fault != 'serve_withdrawn':
        return 'unavailable'
    return pinned


class WithdrawalTest(unittest.TestCase):
    def test_document_states_withdrawn_pinned_member_is_unavailable(self):
        text = ' '.join(section_text().split())
        self.assertIn('A missing, withdrawn or replaced registration returns `unavailable`', text)
        self.assertIn('with no fallback to a successor and no stale pin', text)
        self.assertIn('checks the member\'s current registration and generation before it '
                      'serves anything', text)
        self.assertIn('leaves the independent observations of the other members intact', text)
        self.assertIn('Withdrawal does not promise to cancel work already in flight', text)

    def test_document_does_not_say_the_cut_holds_the_shared_result(self):
        text = ' '.join(section_text().split())
        for phrase in ('the cut still holds', 'result the cut already holds',
                       'Each member without a pinned observation still takes'):
            self.assertNotIn(phrase, text)
        self.assertIn('The cut keeps only the individual detached observations', text)

    def test_document_states_pin_baseline_and_failed_sample_rules(self):
        text = ' '.join(section_text().split())
        for phrase in ('A successful member observation that supplies `Revision` is that '
                       "member's pin",
                       'A successful member observation without `Revision` is that '
                       "member's comparison baseline",
                       'supplies neither a pin nor a baseline for that member',
                       'A zero value returned next to an error is not a baseline',
                       'Successful absence is not an error',
                       'cannot indicate a change against the failed sample'):
            self.assertIn(phrase, text)

    def test_withdrawn_member_reads_unavailable_while_sibling_keeps_its_pin(self):
        self.assertEqual(cut_read('R1', registered=True), 'R1')
        self.assertEqual(cut_read('R1', registered=False), 'unavailable')

    def test_serving_a_withdrawn_pin_is_rejected(self):
        self.assertNotEqual(cut_read('R1', registered=False, fault='serve_withdrawn'),
                            'unavailable')


class LiveReadTest(unittest.TestCase):
    def test_reads_outside_capture_stay_live(self):
        model = Model()
        source = Source()
        for _ in range(3):
            model.read(source, 'w', 'i', 1, Context())
        self.assertEqual(source.count, 3)

    def test_process_wide_reuse_is_rejected_for_live_reads(self):
        model = Model('process')
        source = Source()
        model.begin_capture()
        model.read(source, 'w', 'i', 1, Context())
        model.end_capture()
        source.record = 'R2'
        model.begin_capture()
        self.assertEqual(model.read(source, 'w', 'i', 1, Context()), ('value', 'R1'))
        model.end_capture()


if __name__ == '__main__':
    unittest.main()
