"""Measure paired bidirectional scaling on the real L3 and SMT topology."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
import subprocess

if __package__:
    from .measure_research import digest, paired, summarize
else:
    from measure_research import digest, paired, summarize


def placements(topology):
    cores = defaultdict(list)
    for cpu in topology['cpus']:
        if cpu['core'] is not None:
            cores[cpu['package'], cpu['core']].append(cpu['id'])
    caches = [set(cache['shared_cpus']) for cache in topology['caches'] if cache['level'] == 3]
    groups = [[siblings for siblings in cores.values() if siblings[0] in cache] for cache in caches]
    if len(groups) != 2 or any(len(group) != 8 for group in groups):
        raise ValueError('Expected two L3 groups with eight physical cores each')
    if any(len(siblings) != 2 for group in groups for siblings in group):
        raise ValueError('Expected two logical CPUs per core')

    physical = [[siblings[0] for siblings in group] for group in groups]
    spread = [cpu for pair in zip(*physical, strict=True) for cpu in pair]
    smt = [[siblings[1] for siblings in group] for group in groups]
    schedule = {'1w': spread[:1]}
    for workers in (2, 4, 8):
        schedule[f'{workers}w-ccd0'] = physical[0][:workers]
        schedule[f'{workers}w-spread'] = spread[:workers]
    schedule['16w'] = spread
    schedule['24w'] = spread + [cpu for pair in zip(*smt, strict=True) for cpu in pair][:8]
    schedule['32w'] = spread + [cpu for pair in zip(*smt, strict=True) for cpu in pair]
    return schedule


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'candidate', 'wav', 'output'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=8)
    parser.add_argument('--warmup', type=int, default=2)
    parser.add_argument('--repeat', type=int, default=6)
    parser.add_argument('--calls-per-worker', type=int, default=200)
    args = parser.parse_args()
    if min(args.seconds, args.calls_per_worker, args.repeat) < 1 or args.warmup < 0:
        parser.error('Duration, calls, and repeats must be positive. Warm-up may be zero.')

    engines = {name: getattr(args, name).resolve(strict=True) for name in ('baseline', 'candidate')}
    wav = args.wav.resolve(strict=True)
    topology = json.loads(subprocess.check_output([engines['baseline'], '--info']))
    schedule = placements(topology)
    args.output.mkdir(parents=True)
    manifest = {'sha256': {name: digest(path) for name, path in engines.items()}, 'wav_sha256': digest(wav),
                'topology': topology, 'placements': schedule, 'arguments': vars(args)}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2, default=str), encoding='utf-8')

    records = defaultdict(list)
    fingerprint = None
    case_index = {case: i for i, case in enumerate(schedule)}
    for repetition in range(1, args.repeat + 1):
        cases = list(schedule)
        if repetition % 2 == 0:
            cases.reverse()
        for case in cases:
            cpus = schedule[case]
            order = list(engines)
            if (repetition + case_index[case]) % 2 == 0:
                order.reverse()
            for arm in order:
                cmd = [str(engines[arm]), '--mode', 'throughput', '--direction', 'both', '--law', 'pcma',
                       '--affinity', 'manual', '--cpus', ','.join(cpus), '--workers', str(len(cpus)),
                       '--calls', str(len(cpus) * args.calls_per_worker), '--ptime', '20', '--timer', 'native',
                       '--audio', 'wav', '--wav', str(wav), '--wav-spread', '1',
                       '--seconds', str(args.seconds), '--warmup', str(args.warmup)]
                label = f'{repetition:02}-{case}-{arm}'
                run = subprocess.run(cmd, text=True, capture_output=True,
                                     timeout=args.seconds + args.warmup + 90)
                (args.output / f'{label}.log').write_text(run.stdout + run.stderr, encoding='utf-8')
                run.check_returncode()
                metrics = next(event for event in map(json.loads, run.stdout.splitlines()) if event['type'] == 'result')
                workers = metrics['workers']
                if [worker['cpu_id'] for worker in workers if worker['pinned']] != cpus:
                    raise RuntimeError(f'{label}: affinity mismatch')
                if fingerprint is None:
                    fingerprint = metrics['corpus_fnv1a64']
                if metrics['corpus_fnv1a64'] != fingerprint or not metrics['encodes'] or not metrics['decodes']:
                    raise RuntimeError(f'{label}: workload mismatch')
                (args.output / f'{label}.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
                records[case, arm].append(metrics)
                print(label, metrics['fps'], metrics['cpu_us_per_frame'], flush=True)

    output = {}
    for case, cpus in schedule.items():
        unique_cores = {(cpu['package'], cpu['core']) for cpu in topology['cpus'] if cpu['id'] in cpus}
        arms = {arm: {metric: summarize([row[metric] for row in records[case, arm]])
                      for metric in ('fps', 'cpu_us_per_frame', 'cpu_percent_workers', 'p99_ms')}
                for arm in engines}
        for arm in engines:
            single_fps = summarize([row['fps'] for row in records['1w', arm]])['median']
            arms[arm]['speedup'] = arms[arm]['fps']['median'] / single_fps
            arms[arm]['physical_efficiency'] = arms[arm]['speedup'] / len(unique_cores)
        baseline = records[case, 'baseline']
        candidate = records[case, 'candidate']
        savings = paired([row['cpu_us_per_frame'] for row in baseline],
                         [row['cpu_us_per_frame'] for row in candidate], 29177)
        ratios = summarize([b['fps'] / a['fps'] for a, b in zip(baseline, candidate, strict=True)])
        output[case] = {'arms': arms, 'physical_cores': len(unique_cores),
                        'paired_cpu_savings': savings, 'paired_throughput_ratio': ratios}
    (args.output / 'summary.json').write_text(json.dumps(output, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
