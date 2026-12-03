"""Exercise the native metrics protocol against a built lab-baseline executable."""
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


def main(binary):
    for ptime in (10, 20, 30, 40):
        scheduler = run(binary, pipeline='scheduler', ptime=ptime, telemetry=1)
        expected = 4 * math.ceil(1000 / ptime)
        assert scheduler['expected_packets'] == expected, scheduler
        assert scheduler['packets'] + scheduler['missing'] == expected, scheduler
        assert scheduler['missing_frames'] == scheduler['missing'] * (ptime // 10), scheduler
        assert scheduler['simulated_frames'] == scheduler['packets'] * (ptime // 10), scheduler
        assert scheduler['drain_packets'] <= scheduler['packets'], scheduler
        assert scheduler['encodes'] == scheduler['decodes'] == scheduler['fps'] == 0, scheduler
        assert scheduler['timer'] == 'native' and 0 <= scheduler['timer_fallbacks'] <= expected, scheduler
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
    print('PASS native timing, packet/frame accounting, and codec controls')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
