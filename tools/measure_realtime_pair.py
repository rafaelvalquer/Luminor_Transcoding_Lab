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

    def run(stage, name, calls, rep, seconds):
        nonlocal corpus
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
        if event['corpus_fnv1a64'] != corpus or not all(w['pinned'] for w in event['workers']):
            raise RuntimeError(f'Corpus or affinity mismatch in {log}')
        approved = (event['late'] == 0 and event['missing'] == 0 and
                    all(w['cpu_percent'] <= args.cpu_budget for w in event['workers']))
        return {'pass': approved, 'cpu_percent': event['cpu_percent_workers'],
                'late': event['late'], 'missing': event['missing'], 'p99_ms': event['p99_ms'],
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
    summary = {**manifest, 'corpus_fnv1a64': corpus, 'screen': screen, 'confirmation': validation,
               'confirmed_sustainable_calls': passed}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
