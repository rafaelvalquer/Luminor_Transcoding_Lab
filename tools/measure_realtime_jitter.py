"""Compare Linux timer and nice policy on frozen transcoding binaries."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from measure_research import digest


def machine_counters(cpu):
    fields = next(line.split() for line in Path('/proc/stat').read_text().splitlines()
                  if line.startswith(f'cpu{cpu} '))
    cpu_ticks = dict(zip(('user', 'nice', 'system', 'idle', 'iowait', 'irq', 'softirq', 'steal'),
                         map(int, fields[1:9]), strict=True))
    counters = {'cpu_ticks': cpu_ticks, 'cpu_pressure': Path('/proc/pressure/cpu').read_text()}
    group = next((line.split('::', 1)[1] for line in Path('/proc/self/cgroup').read_text().splitlines()
                  if line.startswith('0::')), '')
    if group:
        limits = Path('/sys/fs/cgroup') / group.lstrip('/')
        counters['cgroup'] = {str(parent): {name: (parent / name).read_text()
                                             for name in ('cpu.max', 'cpu.stat') if (parent / name).is_file()}
                              for parent in (limits, *limits.parents) if parent.is_relative_to('/sys/fs/cgroup')}
    return counters


def main():
    available = {'native-low': ('native', 15), 'native-normal': ('native', 0), 'adaptive-normal': ('adaptive', 0)}
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'candidate', 'wav', 'output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--calls', type=int, action='append', required=True)
    parser.add_argument('--seconds', type=int, default=30)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--cpu', type=int, default=0)
    parser.add_argument('--policy', action='append', choices=available)
    args = parser.parse_args()
    if min(args.seconds, args.repeats, *args.calls) < 1 or args.cpu < 0:
        parser.error('Invalid load, duration or logical CPU')
    if os.nice(0) != 0 or args.cpu not in os.sched_getaffinity(0):
        parser.error('Use a normal-priority shell with access to the selected CPU')

    engines = {name: getattr(args, name).resolve(strict=True) for name in ('baseline', 'candidate')}
    wav = args.wav.resolve(strict=True)
    policies = [available[name] for name in dict.fromkeys(args.policy or available)]
    args.output.mkdir(parents=True)
    manifest = {'binary_sha256': {name: digest(binary) for name, binary in engines.items()},
                'wav_sha256': digest(wav), 'policies': policies, 'arguments': vars(args)}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2, default=str), encoding='utf-8')

    results = []
    fingerprints = set()
    checksums = {}
    for calls in dict.fromkeys(args.calls):
        for rep in range(1, args.repeats + 1):
            for timer, priority in (policies if rep % 2 else reversed(policies)):
                for arm in (list(engines) if rep % 2 else list(reversed(engines))):
                    label = f'{calls}-{rep}-{timer}-nice{priority}-{arm}'
                    cmd = ['nice', '-n', str(priority), str(engines[arm]), '--mode', 'realtime',
                           '--direction', 'both', '--law', 'pcma', '--traffic', 'staggered', '--ptime', '20',
                           '--timer', timer, '--workers', '1', '--calls', str(calls), '--affinity', 'manual',
                           '--cpus', str(args.cpu), '--audio', 'wav', '--wav', str(wav), '--wav-spread', '1',
                           '--seconds', str(args.seconds), '--warmup', '5']
                    before = machine_counters(args.cpu)
                    run = subprocess.run(cmd, capture_output=True, text=True, timeout=args.seconds + 45)
                    after = machine_counters(args.cpu)
                    (args.output / f'{label}.jsonl').write_text(run.stdout + run.stderr, encoding='utf-8')
                    run.check_returncode()
                    result = next(row for row in map(json.loads, run.stdout.splitlines()) if row['type'] == 'result')
                    worker, = result['workers']
                    if (not worker['pinned'] or worker['cpu_id'] != str(args.cpu)
                            or result['timer'] != timer or result['timer_fallbacks']
                            or result['expected_packets'] != calls * args.seconds * 100
                            or result['packets'] + result['missing'] != result['expected_packets']):
                        raise RuntimeError(f'{label}: invalid pacing observation')
                    fingerprints.add(result['corpus_fnv1a64'])
                    if len(fingerprints) != 1:
                        raise RuntimeError(f'{label}: corpus mismatch')
                    if not result['missing']:
                        expected = checksums.setdefault(calls, result['checksum'])
                        if not expected or result['checksum'] != expected:
                            raise RuntimeError(f'{label}: checksum mismatch')
                    approved = result['late'] == result['missing'] == 0 and worker['cpu_percent'] <= 85
                    entry = {'label': label, 'cmd': cmd, 'arm': arm, 'calls': calls, 'priority': priority,
                             'timer': timer, 'trial': rep, 'approved': approved, 'before': before,
                             'after': after, 'metrics': result}
                    (args.output / f'{label}.json').write_text(json.dumps(entry, indent=2), encoding='utf-8')
                    results.append({'label': label, 'approved': approved, 'late': result['late'],
                                    'missing': result['missing'], 'cpu_percent': worker['cpu_percent'],
                                    'wake_p99_ms': result['wake_p99_ms'], 'max_ms': result['max_ms']})
                    print(results[-1], flush=True)
    (args.output / 'summary.json').write_text(json.dumps(results, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
