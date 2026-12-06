"""Run paired research comparisons and save raw records, summaries, and manifests."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import statistics as stats
import subprocess
import uuid

if __package__:
    from .linux_scheduler_counters import snapshot as scheduler_snapshot, trial_delta as scheduler_delta
    from .compiler_matrix import (ADAPTIVE_INTERP_FAMILY, APPROXIMATE_FAMILIES, COMBINED_ENCODERS, COMBINED_FAMILIES,
                                  DECODER_BATCH_FAMILIES, PITCH_PARALLEL_FAMILIES, POSTFILTER_FAMILIES,
                                  PULSE_FAMILIES, PULSE_PAIRS_FAMILIES, WRAP_PAIRS_FAMILY, is_batched_decoder)
else:
    from linux_scheduler_counters import snapshot as scheduler_snapshot, trial_delta as scheduler_delta
    from compiler_matrix import (ADAPTIVE_INTERP_FAMILY, APPROXIMATE_FAMILIES, COMBINED_ENCODERS, COMBINED_FAMILIES,
                                 DECODER_BATCH_FAMILIES, PITCH_PARALLEL_FAMILIES, POSTFILTER_FAMILIES,
                                 PULSE_FAMILIES, PULSE_PAIRS_FAMILIES, WRAP_PAIRS_FAMILY, is_batched_decoder)

def digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def summarize(values):
    ordered = sorted(values)

    def quantile(fraction):
        index = (len(ordered) - 1) * fraction
        left = int(index)
        return ordered[left] + (index - left) * (ordered[min(left + 1, len(ordered) - 1)] - ordered[left])

    mean = stats.mean(ordered)
    median = stats.median(ordered)
    deviation = stats.stdev(ordered) if len(ordered) > 1 else None
    return {'n': len(ordered), 'mean': mean, 'median': median, 'sample_sd': deviation,
            'mad': stats.median(abs(x - median) for x in ordered),
            'cv': deviation / abs(mean) if deviation is not None and mean else None,
            'p50': quantile(.5), 'p95': quantile(.95), 'p99': quantile(.99), 'p999': quantile(.999)}


def paired(left, right, seed):
    savings = [(a - b) / a for a, b in zip(left, right, strict=True) if a > 0]
    if not savings:
        return None
    out = summarize(savings)
    if len(savings) >= 10:
        rng = random.Random(seed)
        boot = sorted(stats.median(rng.choices(savings, k=len(savings))) for _ in range(5000))
        out['exploratory_bootstrap_95'] = [boot[125], boot[4874]]
    return out


def compiler_trial_order(order, repetition, pattern):
    if pattern == 'alternating':
        return order if repetition % 2 else list(reversed(order))
    size = len(order)
    cycle, offset = divmod(repetition - 1, size)
    row = [order[offset]]
    for position in range(1, size):
        step = (position + 1) // 2
        index = offset + step if position % 2 else offset - step
        row.append(order[index % size])
    if size % 2 and cycle % 2:
        row.reverse()
    return row


def decoder_occupancy_cases(variant, calls, traffic='staggered', include_partial=False,
                            include_short_term_partial=False):
    builds = {'b1': 'baseline', 'c2': 'decoder-batch-avx2-pairs',
              'c6': 'postfilter-residual-avx2-pairs', 'persistent': 'decoder-batch-avx2-persistent'}
    if include_partial or include_short_term_partial:
        builds['partial'] = 'postfilter-residual-avx2-partial'
    if include_short_term_partial:
        builds.update({'short-term': 'postfilter-residual-avx2-short-term',
                       'short-term-partial': 'postfilter-residual-avx2-short-term-partial'})
    configs, contrasts = {}, []
    for ptime in (10, 20, 30):
        for batch in (1, 2, 4, 8):
            geometry = f'{ptime}ms-mc{batch}'
            for arm, family in builds.items():
                name = f'{arm}-{geometry}'
                configs[name] = dict(binary=f'lab-{family}-{variant}', mode='realtime',
                                     traffic=traffic, direction='decode', timer='native',
                                     calls=calls, ptime=ptime, batch=batch)
                if arm != 'b1':
                    contrasts.append((f'b1-{geometry}', name))
            contrasts.extend((f'c2-{geometry}', f'{arm}-{geometry}') for arm in ('c6', 'persistent'))
            if include_partial or include_short_term_partial:
                contrasts.append((f'c6-{geometry}', f'partial-{geometry}'))
            if include_short_term_partial:
                contrasts.extend((f'{control}-{geometry}', f'short-term-partial-{geometry}')
                                 for control in ('partial', 'short-term'))
    return configs, contrasts


def check_decoder_occupancy(trial, config, metrics, batched):
    ptime, batch = config['ptime'], config['batch']
    start = 1000 * config['warmup']
    end = start + 1000 * config['seconds']
    phases = ptime if config['traffic'] == 'staggered' else 1
    channels, extra_phases = divmod(config['calls'], phases)
    directions = 2 if config['direction'] == 'both' else 1
    planned = [0] * 9
    packets = 0
    for phase in range(phases):
        phase_channels = channels + (phase < extra_phases)
        arrivals = len(range(phase + ((start - phase + ptime - 1) // ptime) * ptime, end, ptime))
        packets += phase_channels * arrivals
        full, remainder = divmod(phase_channels, batch)
        planned[batch] += full * arrivals * (ptime // 10)
        if remainder:
            planned[remainder] += arrivals * (ptime // 10)
    if (metrics['timer'] != 'native' or metrics['expected_packets'] != packets * directions
            or metrics['packets'] + metrics['missing'] != metrics['expected_packets']
            or metrics['frames'] != metrics['packets'] * (ptime // 10)
            or not 0 <= metrics['late'] <= metrics['packets']):
        raise RuntimeError(f'{trial}: unexpected timer, packet accounting or deadline counts')
    if batched:
        actual = metrics['decoder_batch_hist']
        simd = metrics['decoder_simd_batches']
        min_width = metrics.get('decoder_simd_min_width', 8 if metrics['decoder_simd_available'] else 0)
        if min_width not in (0, 4, 8) or bool(min_width) != metrics['decoder_simd_available']:
            raise RuntimeError(f'{trial}: unexpected decoder SIMD width')
        simd_widths = range(min_width, len(actual)) if min_width else ()
        expected_simd = sum(actual[width] for width in simd_widths)
        expected_simd_frames = sum(width * actual[width] for width in simd_widths)
        if (metrics['decoder_planned_batch_hist'] != planned
                or any(done > offered for done, offered in zip(actual, planned, strict=True))
                or not metrics['missing'] and actual != planned
                or sum(actual) != metrics['decoder_batches']
                or actual[8] != metrics['decoder_full_batches']
                or sum(width * count for width, count in enumerate(actual)) != metrics['decodes']
                or metrics.get('decoder_simd_frames', expected_simd_frames) != expected_simd_frames
                or simd != expected_simd or simd + metrics['decoder_scalar_batches'] != sum(actual)):
            raise RuntimeError(f'{trial}: decoder occupancy differs from the paced workload')
        metrics['decoder_simd_frame_share'] = expected_simd_frames / metrics['decodes'] if metrics['decodes'] else None


def cases(group, machine):
    if group == 'soa':
        configs = {'baseline': {'binary': 'lab-lto', 'direction': 'encode'}}
        contrasts = []
        for width in (4, 8, 16):
            for backend in ('avx2-multi-fast', 'avx2-soa'):
                name = f'{backend}-mc{width}'
                configs[name] = {'binary': 'lab-candidate-native-lto', 'backend': backend,
                                 'batch': width, 'direction': 'encode'}
            contrasts += [('baseline', f'avx2-soa-mc{width}'),
                          (f'avx2-multi-fast-mc{width}', f'avx2-soa-mc{width}')]
        return configs, contrasts
    if group == 'scheduler':
        configs = {}
        contrasts = []
        for ptime, traffic, workers, work in ((10, 'aligned', 1, 0), (20, 'staggered', 1, 0),
                                              (20, 'staggered', 2, 200), (40, 'aligned', 2, 200)):
            if workers > machine.get('logical_cpus', 1):
                continue
            affinity = 'smt' if workers > machine.get('physical_cores', 1) else 'physical'
            scenario = f'{ptime}ms-{traffic}-{workers}w-work{work}'
            for timer in ('sleep', 'native', 'hybrid', 'adaptive', 'busy'):
                name = f'{scenario}-{timer}'
                configs[name] = {'pipeline': 'scheduler', 'mode': 'realtime', 'timer': timer,
                                 'ptime': ptime, 'traffic': traffic, 'workers': workers,
                                 'scheduler_work': work, 'checksum': False, 'affinity': affinity}
                if timer != 'native':
                    contrasts.append((f'{scenario}-native', name))
        return configs, contrasts
    if group == 'integrity':
        configs = {stage: {'pipeline': stage, 'telemetry': False, 'checksum': False}
                   for stage in ('codec', 'g711', 'channel', 'full')}
        configs.update({
            'full-telemetry': {'telemetry': True, 'checksum': False},
            'full-checksum': {'telemetry': False, 'checksum': True},
            'scheduler-native': {'pipeline': 'scheduler', 'mode': 'realtime', 'timer': 'native'},
            'scheduler-sleep': {'pipeline': 'scheduler', 'mode': 'realtime', 'timer': 'sleep'},
            'scheduler-hybrid': {'pipeline': 'scheduler', 'mode': 'realtime', 'timer': 'hybrid'},
            'scheduler-controlled': {'pipeline': 'scheduler', 'mode': 'realtime', 'scheduler_work': 200},
            'realtime-full': {'mode': 'realtime'},
        })
        return configs, [('full', 'full-telemetry'), ('full', 'full-checksum')]
    if group == 'compiler':
        pairs = {
            'baseline': ('lab-baseline', 'baseline'),
            'baseline-native': ('lab-native', 'baseline'),
            'baseline-lto': ('lab-lto', 'baseline'),
            'baseline-o3': ('lab-baseline-o3', 'baseline'),
            'baseline-native-control': ('lab-baseline-native', 'baseline'),
            'baseline-lto-control': ('lab-baseline-lto', 'baseline'),
            'baseline-native-lto': ('lab-baseline-native-lto', 'baseline'),
            'baseline-pgo-portable': ('lab-baseline-pgo-portable', 'baseline'),
            'baseline-pgo': ('lab-baseline-pgo', 'baseline'),
            'baseline-pgo-lto': ('lab-baseline-pgo-lto', 'baseline'),
            'scalar': ('lab-candidate', 'scalar'),
            'scalar-o3-control': ('lab-candidate-o3', 'scalar'),
            'scalar-static': ('lab-scalar-static-o3', 'scalar'),
            'pitch-static-native-lto': ('lab-pitch-static-native-lto', 'avx2-pitch'),
            'phi-hoist': ('lab-phi-hoist-o3', 'scalar'),
            'fixed-wrap': ('lab-fixed-wrap-o3', 'baseline'),
            'fixed-wrap-lto': ('lab-fixed-wrap-lto', 'baseline'),
            'phi-fused': ('lab-phi-fused-o3', 'baseline'),
            'fixed-wrap-native-lto': ('lab-fixed-wrap-native-lto', 'baseline'),
            'phi-fused-native-lto': ('lab-phi-fused-native-lto', 'baseline'),
            'combined': ('lab-candidate', 'avx2-combined'),
            'combined-static': ('lab-combined-static-o3', 'avx2-combined'),
            'combined-native-lto': ('lab-candidate-native-lto', 'avx2-combined'),
        }
        pulse_cases = [f'{family}-native-lto' for family in PULSE_FAMILIES]
        pulse_portable = [f'{family}-lto' for family in PULSE_PAIRS_FAMILIES]
        encoder_o3 = [f'{family}-o3' for family in COMBINED_ENCODERS]
        pitch_lto = [f'{family}-native-lto' for family in PITCH_PARALLEL_FAMILIES]
        pitch_portable = [f'{family}-lto' for family in PITCH_PARALLEL_FAMILIES]
        pitch_pgo = [f'{family}-pgo-lto' for family in PITCH_PARALLEL_FAMILIES]
        decoder_variants = (('o3', 'baseline-o3'), ('lto', 'baseline-lto-control'),
                            ('native-lto', 'baseline-native-lto'))
        decoder_cases = [f'{family}-{variant}' for family in (*DECODER_BATCH_FAMILIES, *POSTFILTER_FAMILIES,
                                                              WRAP_PAIRS_FAMILY, *COMBINED_FAMILIES)
                         for variant, _ in decoder_variants]
        wrap_controls = {'o3': 'fixed-wrap', 'lto': 'fixed-wrap-lto', 'native-lto': 'fixed-wrap-native-lto'}
        interpolation_cases = [f'{ADAPTIVE_INTERP_FAMILY}-{variant}' for variant, _ in decoder_variants]
        combined_contrasts = [
            (f'{left}-{variant}', f'{right}-{variant}')
            for variant, _ in decoder_variants
            for encoder in COMBINED_ENCODERS
            for left, right in (
                (encoder, f'{encoder}-decoder-pairs'),
                (encoder, f'{encoder}-residual'),
                (f'{encoder}-decoder-pairs', f'{encoder}-decoder-pairs-residual'),
                (f'{encoder}-residual', f'{encoder}-decoder-pairs-residual'),
                ('postfilter-residual-avx2-pairs', f'{encoder}-decoder-pairs-residual'),
                (f'{encoder}-decoder-pairs-residual', f'{encoder}-decoder-persistent-residual'),
                (f'{encoder}-decoder-pairs-residual', f'{encoder}-decoder-partial-residual'),
                (f'{encoder}-decoder-partial-residual', f'{encoder}-decoder-short-term-partial-residual'),
                (f'{encoder}-decoder-pairs-residual', f'{encoder}-decoder-short-term-partial-residual'),
                ('postfilter-residual-avx2-short-term-partial', f'{encoder}-decoder-short-term-partial-residual'),
                (WRAP_PAIRS_FAMILY, f'{encoder}-decoder-pairs'),
            )
        ]
        pairs.update({case: (f'lab-{case}', 'baseline') for case in
                      pulse_cases + pulse_portable + encoder_o3 + pitch_lto + pitch_portable + pitch_pgo
                      + decoder_cases + interpolation_cases})
        return ({name: {'binary': exe, 'backend': backend, 'direction': 'encode'}
                 for name, (exe, backend) in pairs.items()},
                [('baseline', x) for x in pairs if x != 'baseline']
                + [('scalar-o3-control', 'scalar-static'), ('scalar-o3-control', 'phi-hoist'),
                   ('fixed-wrap', 'phi-fused'),
                   ('fixed-wrap-native-lto', 'phi-fused-native-lto'),
                   ('baseline-lto', 'phi-fused-native-lto'),
                   ('combined', 'combined-static'),
                   ('baseline-lto', 'combined-native-lto')]
                + [(control, case) for control in ('baseline-lto', 'fixed-wrap-native-lto')
                   for case in pulse_cases + pitch_lto]
                + [('pitch-static-native-lto', case) for case in pitch_lto]
                + [('baseline-o3', f'baseline-{variant}') for variant in
                   ('native-control', 'lto-control', 'native-lto', 'pgo-portable', 'pgo', 'pgo-lto')]
                + [('baseline-lto-control', 'baseline-pgo-portable'),
                   ('baseline-pgo-portable', 'baseline-pgo')]
                + [('baseline-native-lto', case) for case in pitch_lto + pulse_cases]
                + [('baseline-o3', case) for case in encoder_o3]
                + [(control, case) for control in ('baseline-lto-control', 'fixed-wrap-lto')
                   for case in pitch_portable]
                + [('baseline-lto-control', 'fixed-wrap-lto'),
                   ('pitch-parallel-avx2-lto', 'pitch-parallel-avx2-madd-lto')]
                + [('pulse-combined-native-lto', 'pulse-pairs-avx2-native-lto')]
                + [(control, case) for control in ('baseline-lto-control', 'fixed-wrap-lto')
                   for case in pulse_portable]
                + [(f'pulse-pairs-{left}-{variant}', f'pulse-pairs-{right}-{variant}')
                   for variant in ('lto', 'native-lto')
                   for left, right in (('avx2', 'fused'), ('fused', 'direct'), ('fused', 'sparse'),
                                       ('fused', 'first'), ('fused', 'compact'), ('fused', 'indexed'),
                                       ('compact', 'indexed'), ('fused', 'target'), ('fused', 'indexed-target'),
                                       ('indexed', 'indexed-target'), ('target', 'indexed-target'),
                                       ('fused', 'bounded'), ('fused', 'gram-positive'), ('fused', 'global-seed'))]
                + [('baseline-pgo-lto', case) for case in pitch_pgo]
                + [(control, f'{family}-{variant}') for variant, control in decoder_variants
                   for family in (*DECODER_BATCH_FAMILIES, *POSTFILTER_FAMILIES, WRAP_PAIRS_FAMILY, *COMBINED_FAMILIES)]
                + combined_contrasts
                + [(wrap_controls[variant], f'{ADAPTIVE_INTERP_FAMILY}-{variant}') for variant, _ in decoder_variants]
                + [(f'decoder-batch-avx2-pairs-{variant}', f'{WRAP_PAIRS_FAMILY}-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'{WRAP_PAIRS_FAMILY}-{variant}', f'postfilter-residual-avx2-pairs-{variant}')
                   for variant, _ in decoder_variants]
                + [(control, wrap_controls[variant]) for variant, control in decoder_variants
                   if variant != 'lto']
                + [(wrap_controls[variant], f'postfilter-residual-avx2-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'postfilter-residual-avx2-{variant}', f'postfilter-residual-avx2-pairs-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'postfilter-residual-avx2-pairs-{variant}', f'postfilter-residual-avx2-partial-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'postfilter-residual-avx2-pairs-{variant}', f'postfilter-residual-avx2-short-term-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'postfilter-residual-avx2-{control}-{variant}', f'postfilter-residual-avx2-short-term-partial-{variant}')
                   for variant, _ in decoder_variants for control in ('partial', 'short-term')]
                + [(f'postfilter-residual-avx2-short-term-partial-{variant}',
                    f'postfilter-residual-avx2-short-term-partial-agc-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'decoder-batch-scalar-{variant}', f'decoder-batch-avx2-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'decoder-batch-avx2-{variant}', f'decoder-batch-avx2-pairs-{variant}')
                   for variant, _ in decoder_variants]
                + [(f'decoder-batch-avx2-pairs-{variant}', f'decoder-batch-avx2-persistent-{variant}')
                   for variant, _ in decoder_variants])
    configs = {'one': {'calls': 200}, 'physical-fixed-total': {'calls': 200, 'workers': 2},
               'physical-fixed-per-worker': {'calls': 400, 'workers': 2},
               'smt-fixed-total': {'calls': 200, 'workers': 2, 'affinity': 'smt'},
               'smt-fixed-per-worker': {'calls': 400, 'workers': 2, 'affinity': 'smt'},
               'unpinned-fixed-per-worker': {'calls': 400, 'workers': 2, 'affinity': 'none'}}
    if not machine.get('smt_visible'):
        configs = {k: v for k, v in configs.items() if not k.startswith('smt-')}
    return configs, [('one', label) for label in configs if label != 'one']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('group', choices=('topology', 'integrity', 'compiler', 'scheduler', 'soa', 'decoder-occupancy'))
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--environment', required=True,
                        choices=('windows-amd-5950x', 'docker-linux-amd-5950x', 'aws-intel-8259cl'))
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--start-repetition', type=int, default=1,
                        help='continue an interrupted series with the original trial numbers and order')
    parser.add_argument('--trial-order', choices=('alternating', 'balanced'), default='alternating',
                        help='balanced position and predecessor order for compiler contrasts')
    parser.add_argument('--capture-linux-counters', action='store_true',
                        help='include Linux CPU and cgroup counter deltas around each trial')
    parser.add_argument('--seconds', type=int, default=3)
    parser.add_argument('--warmup', type=int, default=1)
    parser.add_argument('--seed', type=int, default=174)
    parser.add_argument('--wav', type=lambda value: Path(value).resolve(),
                        help='PCM16 mono 8 kHz evaluation input')
    parser.add_argument('--wav-spread', action='store_true', help='distribute stream starts over the WAV')
    parser.add_argument('--decode-input', type=Path, help='use a fixed packed G.729 corpus for all engines')
    parser.add_argument('--characterize-approximate', action='store_true', help='explicitly time approximate encoder cases')
    parser.add_argument('--case', action='append', help='Repeat to select individual scenarios')
    parser.add_argument('--direction', choices=('encode', 'decode', 'both'), help='override the benchmark direction')
    parser.add_argument('--matrix-workers', type=int, choices=(1, 2), help='override the compiler matrix placement')
    parser.add_argument('--matrix-batch', type=int, choices=range(1, 9), help='set the compiler matrix batch limit')
    parser.add_argument('--soa-control', choices=('lab-lto', 'lab-baseline-lto'), default='lab-lto')
    parser.add_argument('--occupancy-variant', choices=('o3', 'lto', 'native-lto'), default='lto')
    parser.add_argument('--occupancy-calls', type=int, default=200)
    parser.add_argument('--occupancy-traffic', choices=('aligned', 'staggered'), default='staggered')
    parser.add_argument('--occupancy-partial', action='store_true', help='include the experimental partial SIMD family')
    parser.add_argument('--occupancy-short-term-partial', action='store_true',
                        help='include partial short-term synthesis and its two controls')
    parser.add_argument('--output', type=Path, default=Path('results'))
    parser.add_argument('--source-metadata', type=Path, help='Source manifest for an exported tree without Git')
    args = parser.parse_args()
    if args.trial_order == 'balanced' and args.group != 'compiler':
        parser.error('Balanced order is available for compiler comparisons')
    if min(args.repeat, args.start_repetition) < 1 or not 1 <= args.seconds <= 3600 or not 0 <= args.warmup <= 120:
        parser.error('Invalid repeat or duration')
    if args.wav and not args.wav.is_file():
        parser.error(f'WAV not found: {args.wav}')
    if args.wav_spread and not args.wav:
        parser.error('--wav-spread requires --wav')
    if (args.matrix_workers or args.matrix_batch) and args.group != 'compiler':
        parser.error('--matrix-workers and --matrix-batch require the compiler experiment')
    occupancy = args.group == 'decoder-occupancy'
    if occupancy and (not args.decode_input or args.direction == 'encode' or not 1 <= args.occupancy_calls <= 20000):
        parser.error('decoder-occupancy requires --decode-input, decode/both and 1 to 20000 calls')
    bin_dir = (args.build_dir / 'bin').resolve()
    suffix = '.exe' if os.name == 'nt' else ''

    def binary(name):
        return bin_dir / (name + suffix)

    machine = json.loads(subprocess.check_output([binary('lab-baseline'), '--info'], text=True))
    if occupancy:
        configs, contrasts = decoder_occupancy_cases(
            args.occupancy_variant, args.occupancy_calls, args.occupancy_traffic, args.occupancy_partial,
            args.occupancy_short_term_partial)
    else:
        configs, contrasts = cases(args.group, machine)
    variants = {'o3': 'baseline-o3', 'lto': 'baseline-lto-control', 'native-lto': 'baseline-native-lto'}
    approximate = {f'{family}-{variant}': control for family in APPROXIMATE_FAMILIES
                   for variant, control in variants.items() if f'{family}-{variant}' in (args.case or ())}
    if approximate:
        if args.group != 'compiler' or not args.characterize_approximate or not args.decode_input:
            parser.error('Approximate compiler cases require --characterize-approximate and --decode-input')
        if args.direction not in ('encode', 'both'):
            parser.error('Approximate encoders require --direction encode or both')
        configs.update({name: {'binary': f'lab-{name}', 'backend': 'baseline'} for name in approximate})
        contrasts.extend((control, name) for name, control in approximate.items())
        for variant in variants:
            reference = f'fixed-g1-rcm-{variant}'
            if reference in approximate:
                other_widths = (f'{family}-{variant}' for family in APPROXIMATE_FAMILIES
                                if family != 'fixed-g1-rcm')
                contrasts.extend((reference, name) for name in other_widths if name in approximate)
    decoder_prefixes = ('decoder-batch-', 'postfilter-residual-', f'{WRAP_PAIRS_FAMILY}-')
    if args.group == 'compiler' and args.direction not in ('decode', 'both'):
        if any(name.startswith(decoder_prefixes) for name in args.case or ()):
            parser.error('decoder comparisons require --direction decode or both')
        configs = {name: conf for name, conf in configs.items() if not name.startswith(decoder_prefixes)}
    if args.group == 'soa':
        configs['baseline']['binary'] = args.soa_control
    if args.case:
        unknown = set(args.case) - configs.keys()
        if unknown:
            parser.error(f'Unknown or unsupported cases: {", ".join(sorted(unknown))}')
        configs = {name: configs[name] for name in args.case}
    instructions = set(machine.get('instructions', []))
    unavailable_isa = {name for name in configs if name.startswith('pitch-parallel-') and (
        (name.startswith('pitch-parallel-avx2-') and not machine['avx2']) or
        (not name.startswith('pitch-parallel-avx2-') and not
         {'avx512f', 'avx512bw', 'avx512vl'} <= instructions))}
    if not machine['avx2']:
        unavailable_isa.update(name for name in configs if name.startswith('pulse-pairs-'))
        unavailable_isa.update(name for name in configs if name.startswith('decoder-batch-avx2-'))
        unavailable_isa.update(name for name in configs if name.startswith('postfilter-residual-'))
        unavailable_isa.update(name for name in configs if name.startswith(f'{ADAPTIVE_INTERP_FAMILY}-'))
        unavailable_isa.update(name for name in configs if name.startswith(f'{WRAP_PAIRS_FAMILY}-'))
    available = {name: conf for name, conf in configs.items()
                 if name not in unavailable_isa and binary(conf.get('binary', 'lab-baseline')).is_file()}
    if occupancy and configs.keys() - available.keys():
        parser.error('Missing decoder-occupancy binaries: ' +
                     ', '.join(sorted({configs[name]['binary'] for name in configs.keys() - available.keys()})))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run_id = stamp + '-' + uuid.uuid4().hex[:8]
    directory = args.output / args.environment / (args.group + '-' + run_id)
    directory.mkdir(parents=True)
    git = lambda *cmd: subprocess.check_output(['git', *cmd]).decode('utf-8').strip()
    if args.source_metadata:
        source = json.loads(args.source_metadata.read_text(encoding='utf-8'))
        provenance = {'commit': source['git_head'], 'workspace_changes': source['git_status'],
                      'snapshot_sha256': source['snapshot_sha256']}
    else:
        provenance = {'commit': git('rev-parse', 'HEAD'), 'workspace_changes': git('status', '--porcelain'),
                      'patch_sha256': hashlib.sha256(subprocess.check_output(
                          ['git', 'diff', 'HEAD'], stderr=subprocess.DEVNULL)).hexdigest()}
    manifest = {'group': args.group, 'seed': args.seed, 'environment': args.environment, 'machine': machine,
                **provenance,
                'skipped': sorted(configs.keys() - available.keys()),
                'unavailable_isa': sorted(unavailable_isa),
                'approximate_cases': sorted(approximate),
                'binaries': {exe: digest(binary(exe)) for exe in
                             sorted({v.get('binary', 'lab-baseline') for v in available.values()})}}
    if args.wav:
        manifest['dataset'] = {'path': str(args.wav), 'sha256': digest(args.wav)}
    if args.decode_input:
        args.decode_input = args.decode_input.resolve(strict=True)
        manifest['decode_input'] = {'path': str(args.decode_input), 'sha256': digest(args.decode_input)}
    cache = args.build_dir / 'CMakeCache.txt'
    if cache.is_file():
        manifest['cmake'] = {line.split('=', 1)[0]: line.split('=', 1)[1]
                             for line in cache.read_text(encoding='utf-8').splitlines()
                             if line.startswith(('CMAKE_BUILD_TYPE:', 'CMAKE_C_FLAGS', 'CMAKE_CXX_FLAGS',
                                                 'CMAKE_C_COMPILER:', 'CMAKE_CXX_COMPILER:', 'LAB_')) and '=' in line}
    rng = random.Random(args.seed)
    order = list(available)
    if occupancy:
        geometries = {}
        for name, config in available.items():
            geometries.setdefault((config['ptime'], config['batch']), []).append(name)
        blocks = list(geometries.values())
        rng.shuffle(blocks)
        for block in blocks:
            rng.shuffle(block)
        order = [name for block in blocks for name in block]
    else:
        rng.shuffle(order)
    manifest['trial_order'] = {'pattern': args.trial_order, 'initial': order,
                               'start_repetition': args.start_repetition, 'repeat': args.repeat}
    (directory / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    records = {}
    counters = ('fps', 'cpu_us_per_frame', 'cpu_percent_workers', 'p99_ms', 'p999_ms', 'late', 'missing')
    occupancy_fields = ('decoder_batches', 'decoder_full_batches', 'decoder_simd_batches', 'decoder_simd_frames',
                        'decoder_scalar_batches', 'decoder_cached_history_hits', 'decoder_simd_frame_share')
    if args.group == 'scheduler':
        counters = ('cpu_percent_workers', 'expected_packets', 'wake_p99_ms', 'queue_p99_ms',
                    'service_p99_ms', 'p99_ms', 'p999_ms', 'max_ms', 'late', 'missing', 'timer_fallbacks')
    if occupancy:
        counters += ('expected_packets', 'wake_p99_ms', 'queue_p99_ms', 'service_p99_ms', 'max_ms',
                     'timer_fallbacks', *occupancy_fields)
    out_csv = directory / 'metrics.csv'
    frozen_fingerprint = None
    occupancy_cpu_id = None
    with out_csv.open('w', newline='', encoding='utf-8') as target:
        writer = csv.writer(target)
        writer.writerow(('case', 'repetition', 'calls', 'workers', *counters))
        for rep in range(args.start_repetition, args.start_repetition + args.repeat):
            for name in compiler_trial_order(order, rep, args.trial_order):
                config = {'backend': 'baseline', 'calls': 200, 'workers': 1, 'seconds': args.seconds,
                          'warmup': args.warmup, 'direction': 'both', 'mode': 'throughput', 'law': 'pcma',
                          'traffic': 'staggered', 'audio': 'synthetic', 'ptime': 20, 'batch': 8,
                          'seed': args.seed, 'affinity': 'physical'}
                if args.wav:
                    config.update(audio='wav', wav=str(args.wav))
                    if args.wav_spread:
                        config['wav_spread'] = True
                if args.decode_input:
                    config['decode_input'] = str(args.decode_input)
                config.update(available[name])
                if args.direction:
                    config['direction'] = args.direction
                if args.matrix_workers:
                    config.update(workers=args.matrix_workers, calls=200 * args.matrix_workers,
                                  affinity='smt' if args.matrix_workers == 2 else 'physical')
                if args.matrix_batch:
                    config['batch'] = args.matrix_batch
                exe = config.pop('binary', 'lab-baseline')
                command = [str(binary(exe))]
                for key, value in config.items():
                    command += ['--' + key.replace('_', '-'), str(int(value) if type(value) is bool else value)]
                trial_id = f'{rep:02}-{name}'
                scheduler_before = scheduler_snapshot() if args.group == 'scheduler' or args.capture_linux_counters else None
                process = subprocess.run(command, capture_output=True, text=True,
                                         timeout=args.seconds + args.warmup + 40)
                scheduler_after = scheduler_snapshot() if scheduler_before is not None else None
                (directory / (trial_id + '.log')).write_text(process.stdout + process.stderr, encoding='utf-8')
                process.check_returncode()
                events = [json.loads(line) for line in process.stdout.splitlines()]
                metrics = next(event for event in events if event.pop('type', None) == 'result')
                if args.decode_input:
                    fingerprint = metrics.get('corpus_fnv1a64')
                    if frozen_fingerprint is None:
                        frozen_fingerprint = fingerprint
                    if not fingerprint or fingerprint != frozen_fingerprint:
                        raise RuntimeError(f'{trial_id}: frozen decode corpus fingerprint differs')
                if occupancy:
                    workers = metrics['workers']
                    if len(workers) != 1 or not workers[0]['pinned'] or workers[0]['cpu_id'] is None:
                        raise RuntimeError(f'{trial_id}: expected one pinned worker')
                    if occupancy_cpu_id is None:
                        occupancy_cpu_id = workers[0]['cpu_id']
                    if workers[0]['cpu_id'] != occupancy_cpu_id:
                        raise RuntimeError(f'{trial_id}: CPU changed within the occupancy experiment')
                    check_decoder_occupancy(trial_id, config, metrics, batched=not name.startswith('b1-'))
                    if (name.startswith('partial-') and machine['avx2']
                            and metrics.get('decoder_simd_min_width') != 4):
                        raise RuntimeError(f'{trial_id}: expected the four-lane SIMD dispatch')
                full_width_decode = (config['direction'] in ('decode', 'both') and config['batch'] >= 8
                                     and is_batched_decoder(name))
                if full_width_decode and not metrics.get('decoder_full_batches'):
                    raise RuntimeError(f'{trial_id}: no full decoder batches were measured')
                if full_width_decode and '-persistent-' in name and not metrics.get('decoder_cached_history_hits'):
                    raise RuntimeError(f'{trial_id}: no decoder history was reused between batches')
                if (name.startswith('postfilter-residual-avx2-partial-') and config['direction'] in ('decode', 'both')
                        and config['batch'] >= 4 and not metrics.get('decoder_simd_frames')):
                    raise RuntimeError(f'{trial_id}: partial SIMD decoder did not process frames')
                if (args.group == 'scheduler' or args.matrix_workers) and not all(
                        worker['pinned'] for worker in metrics['workers']):
                    raise RuntimeError(f"{trial_id}: {config['affinity']} affinity could not be applied")
                timestamp = datetime.now(timezone.utc).isoformat()
                engine = name if args.group == 'compiler' or occupancy else config['backend']
                record = {'id': run_id + '-' + trial_id,
                          'run_id': run_id if args.group == 'compiler' else run_id + '-' + name,
                          'timestamp': timestamp, 'version': '0.4.0', 'environment': args.environment,
                          'suite_id': run_id, 'engine': engine, 'preset_name': name,
                          'calls': config['calls'], 'repeat': rep, 'config': config, 'machine': machine,
                          'metrics': metrics, 'commit': manifest['commit'], 'build_sha256': manifest['binaries'][exe]}
                if args.wav:
                    record['dataset_sha256'] = manifest['dataset']['sha256']
                if scheduler_before is not None:
                    cpus = {worker['cpu_id'] for worker in metrics['workers'] if worker['pinned']}
                    record['linux_scheduler'] = scheduler_delta(scheduler_before, scheduler_after, cpus)
                if name in approximate:
                    record['validation'] = 'approximate-characterized'
                (directory / (trial_id + '.json')).write_text(json.dumps(record, indent=2), encoding='utf-8')
                records.setdefault(name, []).append(metrics)
                values = (metrics.get(k) if occupancy and k in occupancy_fields else metrics[k] for k in counters)
                writer.writerow((name, rep, config['calls'], config['workers'], *values))
                target.flush()
                if args.group == 'scheduler':
                    print(trial_id, metrics['wake_p99_ms'], metrics['cpu_percent_workers'], flush=True)
                else:
                    print(trial_id, metrics['fps'], metrics['cpu_us_per_frame'], flush=True)
    summaries = {name: {metric: summarize([r[metric] for r in runs if r.get(metric) is not None])
                        for metric in counters if any(r.get(metric) is not None for r in runs)}
                 for name, runs in records.items()}
    comparisons = {}
    for left, right in contrasts:
        if left not in records or right not in records:
            continue
        if args.group == 'scheduler':
            pairs = list(zip(records[left], records[right], strict=True))
            comparisons[f'{left} / {right}'] = {
                f'{key}_delta': summarize([b[key] - a[key] for a, b in pairs
                                          if a[key] is not None and b[key] is not None])
                for key in ('cpu_percent_workers', 'wake_p99_ms', 'p99_ms', 'late', 'missing')
                if any(a[key] is not None and b[key] is not None for a, b in pairs)}
            continue
        comparison = paired([r['cpu_us_per_frame'] for r in records[left]],
                            [r['cpu_us_per_frame'] for r in records[right]], args.seed)
        comparisons[f'{left} / {right}'] = {'cpu_savings_fraction': comparison}
        if occupancy:
            pairs = list(zip(records[left], records[right], strict=True))
            for metric in ('p99_ms', 'p999_ms', 'late', 'missing'):
                deltas = [b[metric] - a[metric] for a, b in pairs if a[metric] is not None and b[metric] is not None]
                if deltas:
                    comparisons[f'{left} / {right}'][f'{metric}_delta'] = summarize(deltas)
        if args.group in ('compiler', 'topology'):
            gains = [b['fps']/a['fps'] for a,b in zip(records[left], records[right], strict=True)]
            comparisons[f'{left} / {right}']['throughput_ratio'] = summarize(gains)
            if args.group == 'topology':
                comparisons[f'{left} / {right}']['two_worker_efficiency'] = summarize([g/2 for g in gains])
    (directory / 'summary.json').write_text(
        json.dumps({'cases': summaries, 'paired_comparisons': comparisons}, indent=2), encoding='utf-8')
    print(directory.resolve())


if __name__ == '__main__':
    main()
