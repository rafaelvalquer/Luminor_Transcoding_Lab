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
    parser.add_argument('--cpu-budget', type=float, default=85)
    parser.add_argument('--confirm-seconds', type=int, default=30)
    args = parser.parse_args()
    loads = sorted(set(args.calls))
    if loads[0] <= 0 or loads[-1] > 20000 or not 0 < args.cpu_budget <= 100:
        parser.error('Invalid loads or CPU budget')
    if not 5 <= args.confirm_seconds <= 3600:
        parser.error('Confirmation requires 5 to 3600 seconds')
    engines = {'baseline': args.baseline.resolve(), 'candidate': args.candidate.resolve()}
    args.output.mkdir(parents=True)
    corpus = None
    cpu_id = None

    def run(stage, name, calls, rep, seconds):
        nonlocal corpus, cpu_id
        command = [str(engines[name]), '--backend', 'baseline', '--mode', 'realtime', '--law', 'pcma',
                   '--direction', 'both', '--timer', 'native', '--traffic', 'staggered', '--ptime', '20',
                   '--audio', 'wav', '--wav', str(args.wav.resolve()), '--wav-spread', '1',
                   '--calls', str(calls), '--workers', '1', '--affinity', 'physical',
                   '--seconds', str(seconds), '--warmup', '1', '--seed', '174']
        log = args.output / f'{stage}-{calls}-{rep}-{name}.jsonl'
        proc = subprocess.run(command, capture_output=True, text=True, timeout=seconds + 40)
        log.write_text(proc.stdout + proc.stderr, encoding='utf-8')
        proc.check_returncode()
        event = next(e for e in map(json.loads, proc.stdout.splitlines()) if e['type'] == 'result')
        if corpus is None:
            corpus = event['corpus_fnv1a64']
        if event['corpus_fnv1a64'] != corpus:
            raise RuntimeError(f'Corpus mismatch in {log}')
        workers = event['workers']
        if len(workers) != 1 or not workers[0]['pinned'] or workers[0]['cpu_id'] is None:
            raise RuntimeError(f'Expected one pinned worker in {log}')
        if cpu_id is None:
            cpu_id = workers[0]['cpu_id']
        if workers[0]['cpu_id'] != cpu_id:
            raise RuntimeError(f'CPU changed within the paired experiment in {log}')
        if event['timer'] != 'native' or event['timer_fallbacks']:
            raise RuntimeError(f'Native timer did not run without fallback in {log}')
        # One packet every 20 ms in each of the two directions.
        if event['expected_packets'] != calls * seconds * 100:
            raise RuntimeError(f'Unexpected admitted workload in {log}')
        approved = (event['late'] == 0 and event['missing'] == 0 and
                    workers[0]['cpu_percent'] <= args.cpu_budget)
        return {'pass': approved, 'cpu_percent': event['cpu_percent_workers'],
                'expected_packets': event['expected_packets'], 'late': event['late'], 'missing': event['missing'],
                'p99_ms': event['p99_ms'], 'wake_p99_ms': event['wake_p99_ms'],
                'queue_p99_ms': event['queue_p99_ms'], 'service_p99_ms': event['service_p99_ms'],
                'max_ms': event['max_ms'],
                'log': log.name, 'checksum': event['checksum']}

    def sample(stage, calls, seconds):
        records = {name: [] for name in engines}
        for rep in range(1, 4):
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
                'wav_sha256': digest(args.wav), 'cpu_budget': args.cpu_budget, 'screen_seconds': 5,
                'confirmation_seconds': args.confirm_seconds, 'repetitions': 3, 'offered_calls': loads}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    screen = {calls: sample('screen', calls, 5) for calls in loads}
    validation = {}
    passed = dict.fromkeys(engines)
    for calls in reversed(loads):
        if all(value is not None for value in passed.values()):
            break
        if not any(passed[name] is None and all(row['pass'] for row in screen[calls][name]) for name in engines):
            continue
        records = sample('confirm', calls, args.confirm_seconds)
        validation[calls] = records
        for name, rows in records.items():
            if passed[name] is None and all(row['pass'] for row in rows):
                passed[name] = calls
    summary = {**manifest, 'corpus_fnv1a64': corpus, 'cpu_id': cpu_id, 'screen': screen, 'confirmation': validation,
               'confirmed_sustainable_calls': passed}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
