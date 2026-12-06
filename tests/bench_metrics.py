"""Exercise the native metrics protocol against built lab executables."""
import json
import math
from pathlib import Path
import subprocess
import sys


def run(binary, **options):
    config = dict(calls=2, workers=1, seconds=1, warmup=0, audio='silence',
                  traffic='aligned', telemetry=0, checksum=0)
    config.update(options)
    args = [str(binary)]
    for key, value in config.items():
        args.extend(('--' + key.replace('_', '-'), str(value)))
    process = subprocess.run(args, check=True, capture_output=True, text=True, timeout=20)
    events = [json.loads(line) for line in process.stdout.splitlines()]
    return next(event for event in events if event['type'] == 'result')


def check_decoder_occupancy(binary, partial=False):
    # One second gives 50 packets per channel and two codec frames per packet.
    # Aligned has three groups of eight. Staggered has 16 single and four double phases.
    cases = [('aligned', 24, [0, 0, 0, 0, 0, 0, 0, 0, 300]),
             ('staggered', 24, [0, 1600, 400, 0, 0, 0, 0, 0, 0])]
    if partial:
        cases.append(('staggered', 120, [0, 0, 0, 0, 0, 0, 2000, 0, 0]))
    for traffic, calls, planned in cases:
        result = run(binary, calls=calls, direction='decode', mode='realtime',
                     ptime=20, batch=8, traffic=traffic)
        actual = result['decoder_batch_hist']
        assert result['decoder_planned_batch_hist'] == planned, result
        # CI can lose paced work, but completed batches must preserve the planned grouping.
        assert all(done <= total for done, total in zip(actual, planned, strict=True)), result
        assert result['expected_packets'] == result['packets'] + result['missing'] == calls * 50, result
        frames = sum(width * count for width, count in enumerate(actual))
        assert frames == result['decodes'] == 2 * result['packets'], result
        assert result['decoder_full_batches'] == actual[8], result
        assert result['decoder_batches'] == sum(actual), result
        min_width = (4 if partial else 8) if result['decoder_simd_available'] else 0
        assert result.get('decoder_simd_min_width', min_width) == min_width, result
        simd = sum(actual[min_width:]) if min_width else 0
        assert result['decoder_simd_batches'] == simd, result
        assert result['decoder_scalar_batches'] + simd == sum(actual), result
        if not result['missing']:
            assert actual == planned, result
    print('PASS planned and realized decoder batch occupancy')


def check_paced_checksum(baseline, candidate):
    options = dict(calls=40, direction='both', mode='realtime', ptime=20,
                   traffic='staggered', audio='synthetic', checksum=1)
    scalar = run(baseline, **options)
    batched = run(candidate, batch=8, **options)
    for result in (scalar, batched):
        assert result['expected_packets'] == result['packets'] == 4000, result
    assert batched['decoder_batch_hist'][2] == 2000, batched
    assert scalar['checksum'] == batched['checksum'] and scalar['checksum'], (scalar, batched)
    print('PASS paced checksum across single-channel and paired traversal')


def check_wake_accounting(result, scheduled_by_worker):
    workers = [worker['wake_diagnostics'] for worker in result['workers']]
    total = result['wake_diagnostics']
    assert [worker['scheduled_phases'] for worker in workers] == scheduled_by_worker, result
    for record in [total, *workers]:
        before, after = record['already_due'], record['started_before_due']
        assert record['scheduled_phases'] == record['visited_phases'] + record['unvisited_phases'], record
        assert record['visited_phases'] == before['phases'] + after['phases'], record
        assert after['phases'] == after['returned_late_phases'] + after['returned_on_time_phases'], record
        assert record['unvisited_phases'] >= 0, record
        for group in (before, after):
            if group['phases']:
                assert 0 <= group['p50_ms'] <= group['p99_ms'] <= group['p999_ms'] <= group['max_ms'], group
            else:
                assert all(group[key] is None for key in ('p50_ms', 'p99_ms', 'p999_ms', 'max_ms')), group
            assert 0 <= group['overflow'] <= group['phases'], group
    for key in ('scheduled_phases', 'visited_phases', 'unvisited_phases'):
        assert total[key] == sum(worker[key] for worker in workers), result
    assert total['already_due']['phases'] == sum(worker['already_due']['phases'] for worker in workers), result
    for key in ('phases', 'returned_late_phases', 'returned_on_time_phases'):
        assert total['started_before_due'][key] == sum(worker['started_before_due'][key] for worker in workers), result


def check_worker_phases(binary):
    options = dict(calls=82, workers=4, direction='both', mode='realtime', ptime=30,
                   traffic='staggered', audio='synthetic', checksum=1, warmup=1)
    synchronous = run(binary, **options)
    distributed = run(binary, spread_worker_phases=1, diagnose_wake=1, **options)
    # From 1,000 to 2,000 ms these channel phases admit 33 or 34 packets.
    scheduled = [sum(math.ceil((2000 - phase) / 30) - math.ceil((1000 - phase) / 30)
                     for phase in range(count)) for count in (21, 21, 20, 20)]
    expected = 2 * sum(scheduled)
    assert synchronous['expected_packets'] == distributed['expected_packets'] == expected
    assert synchronous['packets'] == distributed['packets'] == expected
    assert synchronous['checksum'] == distributed['checksum']
    assert [worker['worker_phase_offset_us'] for worker in synchronous['workers']] == [0] * 4
    assert [worker['worker_phase_offset_us'] for worker in distributed['workers']] == [0, 250, 500, 750]
    assert 'wake_diagnostics' not in synchronous, synchronous
    assert all('wake_diagnostics' not in worker for worker in synchronous['workers']), synchronous
    assert distributed['wake_p99_ms'] is None, distributed
    check_wake_accounting(distributed, scheduled)
    print('PASS staggered worker phases preserve packet counts and checksum')


def main(binary):
    for ptime in (10, 20, 30, 40):
        scheduler = run(binary, pipeline='scheduler', ptime=ptime, telemetry=1, diagnose_wake=int(ptime == 20))
        expected = 4 * math.ceil(1000 / ptime)
        assert scheduler['expected_packets'] == expected, scheduler
        assert scheduler['packets'] + scheduler['missing'] == expected, scheduler
        assert scheduler['missing_frames'] == scheduler['missing'] * (ptime // 10), scheduler
        assert scheduler['simulated_frames'] == scheduler['packets'] * (ptime // 10), scheduler
        assert scheduler['drain_packets'] <= scheduler['packets'], scheduler
        assert scheduler['encodes'] == scheduler['decodes'] == scheduler['fps'] == 0, scheduler
        assert scheduler['timer'] == 'native' and 0 <= scheduler['timer_fallbacks'] <= expected, scheduler
        if ptime == 20:
            check_wake_accounting(scheduler, [50])
    for timer in ('adaptive', 'busy'):
        result = run(binary, pipeline='scheduler', timer=timer, scheduler_work=200, telemetry=1)
        assert result['timer'] == timer and result['wake_p99_ms'] is not None, result
        assert result['expected_packets'] == result['packets'] + result['missing'] == 200, result
        assert result['encodes'] == result['decodes'] == 0, result
        if timer == 'busy':
            assert result['timer_fallbacks'] == 0, result
    control = run(binary, pipeline='codec', mode='throughput', direction='decode', law='pcmu')
    pipeline = run(binary, mode='throughput', law='pcmu', ptime=30)
    assert control['frames'] == control['decodes'] > 0 and not control['packets'], control
    assert pipeline['frames'] == pipeline['packets'] * 3, pipeline
    assert control['corpus_fnv1a64'] == pipeline['corpus_fnv1a64'], (control, pipeline)
    for result in (control, pipeline):
        frames = result['encodes'] + result['decodes']
        elapsed = result['measurement_wall_seconds']
        assert elapsed >= result['admission_seconds'], result
        start, end = result['measurement_start_ns'], result['measurement_end_ns']
        assert math.isclose(elapsed, (end - start) / 1e9, abs_tol=1e-8), result
        for worker in result['workers']:
            assert start <= worker['first_group_ns'] <= worker['last_completion_ns'] <= end, result
        assert math.isclose(result['fps'], frames / elapsed, rel_tol=1e-9), result
        assert math.isclose(result['cpu_us_per_frame'], 1e6 * result['cpu_seconds'] / frames, rel_tol=1e-9), result
        assert result['p99_ms'] is None and result['checksum'] is None, result
        assert 'wake_diagnostics' not in result, result
    rejected = subprocess.run([str(binary), '--mode', 'throughput', '--diagnose-wake', '1'],
                              capture_output=True, text=True, timeout=5)
    assert rejected.returncode and 'Wake diagnostics require realtime mode' in rejected.stderr, rejected
    print('PASS native timing, packet/frame accounting, and codec controls')


if __name__ == '__main__':
    baseline = Path(sys.argv[1]).resolve()
    main(baseline)
    check_worker_phases(baseline)
    if len(sys.argv) > 2:
        check_decoder_occupancy(Path(sys.argv[2]).resolve())
        check_paced_checksum(baseline, Path(sys.argv[2]).resolve())
    if len(sys.argv) > 3:
        check_decoder_occupancy(Path(sys.argv[3]).resolve(), partial=True)
