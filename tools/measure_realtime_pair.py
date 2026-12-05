"""Compare validated codec binaries on common real-time voice workloads."""

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--wav', type=Path, required=True)
    parser.add_argument('--calls', type=int, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resume', action='store_true', help='continue an existing run with the same inputs and settings')
    parser.add_argument('--cpu-budget', type=float, default=85)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--affinity', choices=('physical', 'smt', 'none'), default='physical')
    parser.add_argument('--cpus', help='Explicit logical CPU list shared by both arms')
    parser.add_argument('--screen-seconds', type=int, default=5)
    parser.add_argument('--warmup', type=int, default=1)
    parser.add_argument('--law', choices=('pcma', 'pcmu'), default='pcma')
    parser.add_argument('--worker-phase', choices=('sync', 'spread', 'compare'), default='sync',
                        help='spread phases in both arms, or only the candidate when comparing schedules')
    parser.add_argument('--confirm-seconds', type=int, default=30)
    parser.add_argument('--confirm-repetitions', type=int, default=3)
    args = parser.parse_args()
    loads = sorted(set(args.calls))
    if not 1 <= args.workers <= min(loads[0], 64) or loads[-1] > 20000 or not 0 < args.cpu_budget <= 100:
        parser.error('Invalid loads or CPU budget')
    if not 1 <= args.screen_seconds <= 3600 or not 5 <= args.confirm_seconds <= 3600 or not 1 <= args.confirm_repetitions <= 10:
        parser.error('Invalid screen or confirmation duration/repetition count')
    if not 0 <= args.warmup <= 120:
        parser.error('Warmup must be between 0 and 120 seconds')
    if args.cpus and args.affinity == 'none':
        parser.error('Explicit CPUs require pinned affinity')
    engines = {'baseline': args.baseline.resolve(), 'candidate': args.candidate.resolve()}
    spread = {'baseline': args.worker_phase == 'spread', 'candidate': args.worker_phase != 'sync'}
    args.output.mkdir(parents=True, exist_ok=args.resume)
    corpus = None
    cpu_ids = None

    def run(stage, name, calls, rep, seconds):
        nonlocal corpus, cpu_ids
        command = [str(engines[name]), '--backend', 'baseline', '--mode', 'realtime', '--law', args.law,
                   '--direction', 'both', '--timer', 'native', '--traffic', 'staggered', '--ptime', '20',
                   '--audio', 'wav', '--wav', str(args.wav.resolve()), '--wav-spread', '1',
                   '--calls', str(calls), '--workers', str(args.workers), '--affinity', args.affinity,
                   '--seconds', str(seconds), '--warmup', str(args.warmup), '--seed', '174']
        if args.cpus:
            command += ['--cpus', args.cpus]
        if spread[name]:
            command += ['--spread-worker-phases', '1']
        log = args.output / f'{stage}-{calls}-{rep}-{name}.jsonl'
        if args.resume and log.is_file():
            output = log.read_text(encoding='utf-8')
        else:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=seconds + args.warmup + 40)
            if proc.returncode:
                log.with_suffix('.failed.log').write_text(proc.stdout + proc.stderr, encoding='utf-8')
                proc.check_returncode()
            output = proc.stdout
            temporary = log.with_suffix('.tmp')
            temporary.write_text(output, encoding='utf-8')
            temporary.replace(log)
        events = [json.loads(line) for line in output.splitlines() if line.startswith('{')]
        results = [event for event in events if event.get('type') == 'result']
        if len(results) != 1:
            raise RuntimeError(f'Expected exactly one completed result in {log}')
        event, = results
        if corpus is None:
            corpus = event['corpus_fnv1a64']
        if event['corpus_fnv1a64'] != corpus:
            raise RuntimeError(f'Corpus mismatch in {log}')
        workers = event['workers']
        placement = tuple(worker['cpu_id'] for worker in workers)
        if len(workers) != args.workers:
            raise RuntimeError(f'Unexpected worker count in {log}')
        offsets = [worker.get('worker_phase_offset_us', 0) for worker in workers]
        expected_offsets = [1000 * index // args.workers if spread[name] else 0 for index in range(args.workers)]
        if offsets != expected_offsets:
            raise RuntimeError(f'Unexpected worker phase offsets in {log}')
        if args.affinity != 'none':
            if not all(worker['pinned'] for worker in workers) or None in placement or len(set(placement)) != args.workers:
                raise RuntimeError(f'Expected distinct pinned workers in {log}')
            if cpu_ids is None:
                cpu_ids = placement
            if placement != cpu_ids:
                raise RuntimeError(f'CPU placement changed within the paired experiment in {log}')
        if event['timer'] != 'native' or event['timer_fallbacks']:
            raise RuntimeError(f'Native timer did not run without fallback in {log}')
        # One packet every 20 ms in each of the two directions.
        if event['expected_packets'] != calls * seconds * 100:
            raise RuntimeError(f'Unexpected admitted workload in {log}')
        max_worker_cpu = max(worker['cpu_percent'] for worker in workers)
        approved = event['late'] == 0 and event['missing'] == 0 and max_worker_cpu <= args.cpu_budget
        return {'pass': approved, 'cpu_percent': event['cpu_percent_workers'],
                'max_worker_cpu_percent': max_worker_cpu, 'cpu_ids': placement,
                'expected_packets': event['expected_packets'], 'late': event['late'], 'missing': event['missing'],
                'p99_ms': event['p99_ms'], 'wake_p99_ms': event['wake_p99_ms'],
                'queue_p99_ms': event['queue_p99_ms'], 'service_p99_ms': event['service_p99_ms'],
                'p999_ms': event['p999_ms'], 'max_ms': event['max_ms'],
                'log': log.name, 'checksum': event['checksum']}

    def sample(stage, calls, seconds, repetitions):
        records = {name: [] for name in engines}
        for rep in range(1, repetitions + 1):
            order = list(engines)
            if rep % 2 == 0:
                order.reverse()
            for name in order:
                records[name].append(run(stage, name, calls, rep, seconds))
            a, b = (records[name][-1] for name in engines)
            if not (a['missing'] or b['missing']) and a['checksum'] != b['checksum']:
                raise RuntimeError(f'Output checksum mismatch at {stage}, {calls} calls, repetition {rep}')
        for name, rows in records.items():
            print(stage, calls, name, 'pass' if all(row['pass'] for row in rows) else 'fail',
                  round(statistics.median(row['cpu_percent'] for row in rows), 2), flush=True)
        return records

    manifest = {'engines': {name: digest(path) for name, path in engines.items()},
                'wav_sha256': digest(args.wav), 'cpu_budget': args.cpu_budget, 'screen_seconds': args.screen_seconds,
                'confirmation_seconds': args.confirm_seconds, 'repetitions': 3,
                'confirmation_repetitions': args.confirm_repetitions, 'workers': args.workers,
                'warmup_seconds': args.warmup, 'law': args.law,
                'affinity': args.affinity, 'requested_cpus': args.cpus, 'offered_calls': loads}
    if args.worker_phase != 'sync':
        manifest['worker_phase'] = args.worker_phase
    if args.worker_phase == 'compare' and len(set(manifest['engines'].values())) != 1:
        parser.error('A phase comparison requires the same executable in both arms')
    manifest_path = args.output / 'manifest.json'
    if args.resume:
        if not manifest_path.is_file() or json.loads(manifest_path.read_text(encoding='utf-8')) != manifest:
            parser.error('Existing manifest must match this run before resuming')
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    screen = {calls: sample('screen', calls, args.screen_seconds, 3) for calls in loads}
    validation = {}
    passed = dict.fromkeys(engines)
    for calls in reversed(loads):
        if all(value is not None for value in passed.values()):
            break
        if not any(passed[name] is None and all(row['pass'] for row in screen[calls][name]) for name in engines):
            continue
        records = sample('confirm', calls, args.confirm_seconds, args.confirm_repetitions)
        validation[calls] = records
        for name, rows in records.items():
            if passed[name] is None and all(row['pass'] for row in rows):
                passed[name] = calls
    summary = {**manifest, 'corpus_fnv1a64': corpus, 'cpu_id': cpu_ids[0] if cpu_ids and len(cpu_ids) == 1 else None,
               'cpu_ids': cpu_ids, 'screen': screen, 'confirmation': validation,
               'confirmed_sustainable_calls': passed}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
