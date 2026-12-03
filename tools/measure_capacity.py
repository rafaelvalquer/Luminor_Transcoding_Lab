"""Run the application's capacity search without starting its HTTP server."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import statistics
import sys
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--environment', required=True,
                        choices=('windows-amd-5950x', 'docker-linux-amd-5950x', 'aws-intel-8259cl'))
    parser.add_argument('--output', type=Path, default=Path('results'))
    parser.add_argument('--engine', default='baseline-lto')
    parser.add_argument('--timer', action='append', choices=('sleep', 'native', 'hybrid'))
    parser.add_argument('--calls', type=int, default=300)
    parser.add_argument('--max-calls', type=int, default=850)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--seconds', type=int, default=3)
    parser.add_argument('--warmup', type=int, default=1)
    parser.add_argument('--ptime', type=int, default=20)
    parser.add_argument('--traffic', choices=('aligned', 'staggered'), default='staggered')
    parser.add_argument('--wav', help='Optional PCM16 mono 8 kHz filename in datasets/')
    args = parser.parse_args()
    if args.timer and len(set(args.timer)) != len(args.timer):
        parser.error('Each timer may be selected once')

    os.environ['LUMINOR_BUILD_DIR'] = str(args.build_dir.resolve())
    os.environ['LUMINOR_ENVIRONMENT'] = args.environment
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import server

    options = {'calls': args.calls, 'max_calls': args.max_calls, 'workers': args.workers,
               'seconds': args.seconds, 'warmup': args.warmup, 'ptime': args.ptime,
               'traffic': args.traffic, 'affinity_policy': 'physical', 'engines': [args.engine],
               'repeat': 3, 'sweep': True}
    if args.wav:
        options.update(audio='wav', wav=args.wav)
    timers = args.timer or ['native', 'hybrid']
    try:
        configs = {timer: server.validate({**options, 'timer': timer}) for timer in timers}
    except ValueError as error:
        parser.error(str(error))
    baseline = server.binary('lab-baseline')
    binary = server.binary(server.BACKENDS[args.engine])
    if not all(path.is_file() for path in (baseline, binary)):
        parser.error(f'Build lab-baseline and {server.BACKENDS[args.engine]} before running this experiment')

    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    suite = f'{stamp}-{uuid.uuid4().hex[:8]}'
    directory = args.output.resolve() / args.environment / f'capacity-{suite}'
    server.RESULTS = directory
    machine = server.info()
    if machine.get('error'):
        raise RuntimeError(machine['error'])
    server.write_json(directory / 'manifest.json', {
        'commit': server.git_commit(), 'engine': args.engine, 'binary_sha256': server.file_sha256(binary),
        'machine': machine, 'configs': configs, 'dataset_sha256': server.file_sha256(server.DATA / args.wav)
        if args.wav else None,
    })
    print(directory, flush=True)

    # Offered calls stay fixed in the compute control. Its rate assumes no arrival deadlines.
    compute = dict(next(iter(configs.values())), sweep=False, mode='throughput', timer='native')
    compute_run = f'{suite}-compute'
    rates = []
    for repetition in range(1, 4):
        record = server.run_one(compute, args.engine, args.max_calls, repetition, compute_run, suite, 'Compute capacity')
        metrics = record['metrics']
        if not all(worker['pinned'] for worker in metrics['workers']):
            raise RuntimeError('Physical affinity could not be applied')
        rates.append({'id': record['id'], 'frames_per_second': metrics['fps'],
                      'bidirectional_equivalent_calls': metrics['equivalent_calls']})
    compute_summary = {'offered_calls': args.max_calls, 'trials': rates,
                       'median_bidirectional_equivalent_calls': statistics.median(
                           rate['bidirectional_equivalent_calls'] for rate in rates)}
    server.write_json(directory / 'compute.json', compute_summary)
    print('Compute equivalent calls:', compute_summary['median_bidirectional_equivalent_calls'], flush=True)

    real_time = {}
    for timer, config in configs.items():
        run_id = f'{suite}-{timer}'
        print(f'Starting real-time search: {timer}', flush=True)
        server.execute_capacity(config, args.engine, run_id, suite, f'Real-time capacity ({timer})')
        capacity = directory / 'capacity' / f'{run_id}-{args.engine}.json'
        result = json.loads(capacity.read_text(encoding='utf-8'))
        real_time[timer] = {'confirmed_calls': result['confirmed_calls'], 'report': str(capacity.relative_to(directory))}
        print(f"{timer}: {result['confirmed_calls']}", flush=True)
    server.write_json(directory / 'summary.json', {'compute_capacity': compute_summary, 'real_time_capacity': real_time})


if __name__ == '__main__':
    main()
