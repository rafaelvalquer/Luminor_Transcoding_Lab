"""Compare synchronized workers and processes while holding CPU placement and channels constant."""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import subprocess
import time
from uuid import uuid4

if __package__:
    from .measure_research import digest, paired, summarize
else:
    from measure_research import digest, paired, summarize

SCENARIOS = ('shared', 'private', 'processes')
PLACEMENTS = ('smt', 'same-l3', 'cross-l3')


def placement_pairs(topology):
    l3_by_cpu = {cpu: cache_id for cache_id, cache in enumerate(topology['caches']) if cache['level'] == 3
                 for cpu in cache['shared_cpus']}
    pairs = {}
    for first in topology['cpus']:
        if first['core'] is None:
            continue
        options = {}
        for second in topology['cpus']:
            if first['id'] == second['id'] or second['core'] is None:
                continue
            if first['package'] != second['package'] or first['numa_node'] != second['numa_node']:
                continue
            if first['core'] == second['core']:
                placement = 'smt'
            elif first['id'] in l3_by_cpu and second['id'] in l3_by_cpu:
                placement = ('same-l3' if l3_by_cpu[first['id']] == l3_by_cpu[second['id']] else 'cross-l3')
            else:
                continue
            options.setdefault(placement, [first['id'], second['id']])
        if len(options) > len(pairs):
            pairs = options
        if len(pairs) == len(PLACEMENTS):
            break
    return pairs


def run_trial(binary, directory, label, cpus, scenario, args):
    launch_ns = time.perf_counter_ns() + args.lead_ms * 1_000_000
    shared_args = [
        binary, '--backend', 'baseline', '--mode', 'throughput', '--direction', 'both',
        '--law', 'pcma', '--ptime', '20', '--seed', str(args.seed), '--affinity', 'manual',
        '--telemetry', '0', '--checksum', '0', '--sync-start-ns', str(launch_ns),
        '--seconds', str(args.seconds), '--warmup', str(args.warmup),
    ]
    if scenario == 'processes':
        commands = [
            [*shared_args, '--cpus', cpu, '--workers', '1', '--calls', str(args.calls_per_worker),
             '--channel-offset', str(worker), '--channel-stride', '2']
            for worker, cpu in enumerate(cpus)
        ]
    else:
        commands = [[*shared_args, '--cpus', ','.join(cpus), '--workers', '2',
                     '--calls', str(2 * args.calls_per_worker),
                     '--private-corpus', '1' if scenario == 'private' else '0']]

    processes = []
    raw_paths = []
    with ExitStack() as stack:
        try:
            for index, command in enumerate(commands):
                stdout = directory / f'{label}-{index}.ndjson'
                stderr = directory / f'{label}-{index}.stderr.log'
                raw_paths.append(stdout)
                output = stack.enter_context(stdout.open('x', encoding='utf-8'))
                error = stack.enter_context(stderr.open('x', encoding='utf-8'))
                processes.append(subprocess.Popen(command, stdout=output, stderr=error))
            timeout = args.warmup + args.seconds + args.lead_ms / 1000 + 10
            for index, process in enumerate(processes):
                if process.wait(timeout=timeout):
                    raise RuntimeError(f'Runner failed, see {directory / f"{label}-{index}.stderr.log"}')
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    outputs = []
    for path in raw_paths:
        events = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
        outputs.append(next(event for event in events if event['type'] == 'result'))
    workers = [worker for result in outputs for worker in result['workers']]
    if [worker['cpu_id'] for worker in workers] != cpus:
        raise RuntimeError(f'Worker CPU IDs differ from requested placement: {workers}')
    start = launch_ns + args.warmup * 1_000_000_000
    if any(abs(result['measurement_start_ns'] - start) > 1_000 for result in outputs):
        raise RuntimeError('Runners did not use the requested common time origin')
    fingerprints = {result['corpus_fnv1a64'] for result in outputs}
    if len(fingerprints) != 1:
        raise RuntimeError('Runner corpus fingerprints differ')
    workload_ns = args.seconds * 1_000_000_000
    starts = [worker['first_group_ns'] for worker in workers]
    ends = [worker['last_completion_ns'] for worker in workers]
    overlap = min(ends) - max(starts)
    frames = sum(result['frames'] for result in outputs)
    cpu_seconds = sum(result['cpu_seconds'] for result in outputs)
    elapsed_ns = max(result['measurement_end_ns'] for result in outputs) - start
    if any(worker['frames'] <= 0 for worker in workers) or elapsed_ns <= 0:
        raise RuntimeError('A runner completed without a valid worker measurement')
    valid_overlap = overlap >= workload_ns - args.max_skew_ms * 1_000_000
    return {
        'commands': [[str(arg) for arg in command] for command in commands],
        'corpus_fnv1a64': fingerprints.pop(),
        'workers': workers,
        'frames': frames,
        'worker_overlap_seconds': overlap / 1e9,
        'first_group_skew_ms': (max(starts) - min(starts)) / 1e6,
        'valid_overlap': valid_overlap,
        'fps': frames * 1e9 / elapsed_ns,
        'cpu_us_per_frame': cpu_seconds * 1e6 / frames,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=lambda value: Path(value).resolve())
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--placement', action='append', choices=PLACEMENTS)
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--warmup', type=int, default=1)
    parser.add_argument('--seconds', type=int, default=3)
    parser.add_argument('--calls-per-worker', type=int, default=200)
    parser.add_argument('--lead-ms', type=int, default=1250)
    parser.add_argument('--max-skew-ms', type=int, default=10)
    parser.add_argument('--seed', type=int, default=174)
    parser.add_argument('--source-metadata', type=Path, help='source.json from an exported lab snapshot')
    args = parser.parse_args()
    if (not args.binary.is_file() or args.repeat < 1 or not 0 <= args.warmup <= 120
            or not 1 <= args.seconds <= 3600 or not 1 <= args.calls_per_worker <= 10000
            or not 50 <= args.lead_ms <= 10000 or not 1 <= args.max_skew_ms < 1000):
        parser.error('Invalid binary, workload or synchronized timing parameters')
    before = time.perf_counter_ns()
    native = int(subprocess.check_output([args.binary, '--clock-ns']))
    after = time.perf_counter_ns()
    if not before <= native <= after:
        parser.error('Native and Python monotonic clocks do not share the same epoch')
    topology = json.loads(subprocess.check_output([args.binary, '--info']))
    available = placement_pairs(topology)
    placements = list(dict.fromkeys(args.placement or available))
    if not placements or any(name not in available for name in placements):
        parser.error(f'Requested CPU placement unavailable; discovered {available}')

    directory = args.output / f'process-topology-{uuid4().hex[:10]}'
    directory.mkdir(parents=True)
    report = {
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'arguments': vars(args),
        'binary_sha256': digest(args.binary),
        'parent_clock': time.get_clock_info('perf_counter').implementation,
        'topology': topology,
        'pairs': {name: available[name] for name in placements},
    }
    if args.source_metadata:
        source = json.loads(args.source_metadata.read_text(encoding='utf-8'))
        report.update(commit=source['git_head'], source_snapshot_sha256=source['snapshot_sha256'])
    else:
        report.update(commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                      tracked_patch_sha256=hashlib.sha256(subprocess.check_output(
                          ['git', 'diff', 'HEAD'], stderr=subprocess.DEVNULL)).hexdigest())
    (directory / 'manifest.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    print(directory.resolve(), flush=True)
    rng = random.Random(args.seed)
    order = [(name, mode) for name in placements for mode in SCENARIOS]
    rng.shuffle(order)
    observations = {name: {mode: {} for mode in SCENARIOS} for name in placements}
    for repeat in range(1, args.repeat + 1):
        for name, mode in order if repeat % 2 else reversed(order):
            label = f'{repeat:02d}-{name}-{mode}'
            trial = run_trial(args.binary, directory, label, available[name], mode, args)
            (directory / f'{label}.json').write_text(json.dumps(trial, indent=2), encoding='utf-8')
            observations[name][mode][repeat] = trial
        print(f'{repeat}/{args.repeat} complete', flush=True)

    summary = {}
    for name, modes in observations.items():
        complete = [i for i in range(1, args.repeat + 1)
                    if all(mode[i]['valid_overlap'] for mode in modes.values())]
        entry = {'paired_repeats': complete, 'excluded_repeats': sorted(set(range(1, args.repeat + 1)) - set(complete))}
        if complete:
            entry['scenarios'] = {
                mode: {metric: summarize([data[i][metric] for i in complete])
                       for metric in ('fps', 'cpu_us_per_frame', 'first_group_skew_ms')}
                for mode, data in modes.items()
            }
            shared = modes['shared']
            entry['vs_shared'] = {
                mode: {
                    'cpu_savings_fraction': paired([shared[i]['cpu_us_per_frame'] for i in complete],
                                                    [data[i]['cpu_us_per_frame'] for i in complete], args.seed),
                    'throughput_ratio': summarize([data[i]['fps'] / shared[i]['fps'] for i in complete]),
                }
                for mode, data in modes.items() if mode != 'shared'
            }
        summary[name] = entry
    (directory / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return int(any(not entry['paired_repeats'] for entry in summary.values()))


if __name__ == '__main__':
    raise SystemExit(main())
