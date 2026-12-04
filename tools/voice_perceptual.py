"""Render paired codec outputs and screen ViSQOL deltas by speaker and condition."""

import argparse
import csv
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path, PurePosixPath
import random
import re
import statistics
import struct
import subprocess

if __package__:
    from .voice_interop import PCM_FRAME_BYTES, PAYLOAD_BYTES, run
else:
    from voice_interop import PCM_FRAME_BYTES, PAYLOAD_BYTES, run


def path_argument(clip, source):
    path = (source.parent / clip['path']).resolve(strict=True)
    if sha256(path.read_bytes()).hexdigest() != clip['sha256']:
        raise ValueError(f'Audio hash mismatch for {path}')
    if not clip['license'] or not clip['source'] or not clip['speaker']:
        raise ValueError(f'Audio provenance is incomplete for {path}')
    return path


def add_noise(pcm, seed):
    samples = struct.unpack(f'<{len(pcm) // 2}h', pcm)
    signal_power = sum(x * x for x in samples)
    if not signal_power:
        raise ValueError('A silent clip cannot define a 20 dB speech/noise ratio')
    rng = random.Random(seed)
    noise = [rng.gauss(0, 1) for _ in samples]
    amplitude = math.sqrt(signal_power / (100 * sum(x * x for x in noise)))
    mixed = [round(a + amplitude * b) for a, b in zip(samples, noise, strict=True)]
    limited = [max(-32768, min(32767, value)) for value in mixed]
    clipped = sum(a != b for a, b in zip(mixed, limited, strict=True))
    measured_noise = sum((a - b) ** 2 for a, b in zip(samples, limited, strict=True))
    return struct.pack(f'<{len(samples)}h', *limited), 10 * math.log10(signal_power / measured_noise), clipped


def to_wav(ffmpeg, pcm, target):
    subprocess.run([str(ffmpeg), '-nostdin', '-v', 'error', '-f', 's16le', '-ar', '8000', '-ac', '1',
                    '-i', 'pipe:0', '-ar', '16000', '-c:a', 'pcm_s16le', str(target)],
                   input=pcm, check=True, timeout=90)


def render(args):
    clips = json.loads(args.manifest.read_text(encoding='utf-8'))['utterances']
    args.output.mkdir(parents=True)
    tools = {name: getattr(args, name).resolve(strict=True) for name in ('ffmpeg', 'baseline', 'candidate')}
    records = []
    seen = set()
    for clip in clips:
        language = clip['language']
        label = f'{language}-{clip["id"]}'
        if language not in {'en', 'pt'} or not re.fullmatch(r'[\w-]+', label, re.ASCII) or label in seen:
            raise ValueError(f'Invalid or duplicate utterance {label}')
        seen.add(label)
        audio = path_argument(clip, args.manifest)
        pcm = run(tools['ffmpeg'], '-nostdin', '-v', 'error', '-i', audio, '-map', '0:a:0',
                  '-ac', '1', '-ar', '8000', '-f', 's16le', 'pipe:1')
        frames = len(pcm) // PCM_FRAME_BYTES
        if frames < 300:
            raise ValueError(f'{label}: need at least 3 seconds of speech')
        pcm = pcm[:frames * PCM_FRAME_BYTES]
        directory = args.output / label
        directory.mkdir()
        reference = directory / 'ref.wav'
        to_wav(tools['ffmpeg'], pcm, reference)
        salt = int.from_bytes(sha256(label.encode()).digest()[:8], 'little')
        dirty, snr, clipped = add_noise(pcm, args.seed ^ salt)
        for condition, source, noise_db, clipping in (('clean', pcm, None, 0), ('noise20', dirty, snr, clipped)):
            raw, payload, packed, decoded = [directory / name for name in ('input.pcm', 'payload', 'packed', 'decoded.pcm')]
            raw.write_bytes(source)
            hashes, outputs = {}, {}
            for arm in ('baseline', 'candidate'):
                run(tools[arm], 'encode', raw, payload)
                bits = payload.read_bytes()
                if len(bits) != frames * PAYLOAD_BYTES:
                    raise ValueError(f'{label}/{condition}/{arm}: invalid encoded length')
                packed.write_bytes(b''.join(b'\x00' + bits[i:i + PAYLOAD_BYTES]
                                            for i in range(0, len(bits), PAYLOAD_BYTES)))
                run(tools['baseline'], 'decode', packed, decoded)
                result = decoded.read_bytes()
                if len(result) != len(source):
                    raise ValueError(f'{label}/{condition}/{arm}: invalid decoded length')
                target = directory / f'{condition}-{arm}.wav'
                to_wav(tools['ffmpeg'], result, target)
                outputs[arm] = target.relative_to(args.output).as_posix()
                hashes[arm] = {'bitstream': sha256(bits).hexdigest(), 'decoded_pcm': sha256(result).hexdigest(),
                               'output_wav': sha256(target.read_bytes()).hexdigest()}
            for path in (raw, payload, packed, decoded):
                path.unlink()
            records.append({'id': clip['id'], 'speaker': str(clip['speaker']), 'language': language,
                            'condition': condition, 'source_sha256': clip['sha256'], 'source': clip['source'],
                            'license': clip['license'], 'input_snr_db': noise_db, 'clipped_samples': clipping,
                            'frames': frames, 'reference': reference.relative_to(args.output).as_posix(),
                            'reference_sha256': sha256(reference.read_bytes()).hexdigest(),
                            'degraded': outputs, 'hashes': hashes})
    versions = {name: sha256(path.read_bytes()).hexdigest() for name, path in tools.items()}
    (args.output / 'render.json').write_text(json.dumps({'seed': args.seed, 'sha256': versions,
                                                         'utterances': records}, indent=2), encoding='utf-8')


def score(args):
    manifest = json.loads(args.renders.read_text(encoding='utf-8'))
    renders = args.renders.resolve().parent
    tool, model = args.visqol.resolve(strict=True), args.model.resolve(strict=True)
    args.output.mkdir(parents=True)
    pairs = args.output / 'pairs.csv'
    result = args.output / 'scores.csv'
    observations = {}
    for row in manifest['utterances']:
        reference = renders / PurePosixPath(row['reference'])
        if sha256(reference.read_bytes()).hexdigest() != row['reference_sha256']:
            raise ValueError(f'Reference WAV changed for {row["id"]}')
        for arm, relative_path in row['degraded'].items():
            degraded = renders / PurePosixPath(relative_path)
            if sha256(degraded.read_bytes()).hexdigest() != row['hashes'][arm]['output_wav']:
                raise ValueError(f'Decoded WAV changed for {row["id"]}/{arm}')
            observations[str(reference), str(degraded)] = row, arm
    with pairs.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(('reference', 'degraded'))
        writer.writerows(observations)
    command = [str(tool), '--batch_input_csv', str(pairs.resolve()), '--results_csv', str(result.resolve()),
               '--use_speech_mode', '--similarity_to_quality_model', str(model)]
    process = subprocess.run(command, capture_output=True, text=True, timeout=1800)
    (args.output / 'visqol.log').write_text(process.stdout + process.stderr, encoding='utf-8')
    process.check_returncode()
    with result.open(newline='', encoding='utf-8') as stream:
        for item in csv.DictReader(stream):
            row, arm = observations.pop((item['reference'], item['degraded']))
            value = float(item['moslqo'])
            if not 1 <= value <= 5:
                raise ValueError(f'Invalid MOS-LQO from ViSQOL for {row["id"]}/{arm}')
            row.setdefault('moslqo', {})[arm] = value
    if observations:
        raise ValueError('ViSQOL output omitted utterance scores')

    groups = defaultdict(lambda: defaultdict(list))
    for row in manifest['utterances']:
        scores = row['moslqo']
        row['delta'] = scores['candidate'] - scores['baseline']
        groups[row['language'], row['condition']][row['speaker']].append(row['delta'])
    rng = random.Random(manifest['seed'])
    screening = []
    for (language, condition), speakers in sorted(groups.items()):
        averages = [statistics.mean(speakers[speaker]) for speaker in sorted(speakers)]
        limit = None
        if len(averages) >= 10:
            means = sorted(statistics.mean(rng.choices(averages, k=len(averages))) for _ in range(10_000))
            limit = means[499]
        screening.append({'language': language, 'condition': condition, 'speakers': len(averages),
                          'mean_delta': statistics.mean(averages), 'lower_one_sided_95': limit,
                          'clips_losing_over_0_30': sum(delta < -0.30 for values in speakers.values() for delta in values),
                          'passed': limit is not None and limit >= -0.10})
    manifest['viSQOL'] = {'sha256': sha256(tool.read_bytes()).hexdigest(), 'model_sha256': sha256(model.read_bytes()).hexdigest(),
                          'screening': screening, 'screen_pass': len(screening) == 4 and all(r['passed'] for r in screening)}
    (args.output / 'quality.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(required=True)
    render_args = modes.add_parser('render')
    for name in ('manifest', 'ffmpeg', 'baseline', 'candidate', 'output'):
        render_args.add_argument(f'--{name}', type=Path, required=True)
    render_args.add_argument('--seed', type=int, default=61721)
    render_args.set_defaults(action=render)
    score_args = modes.add_parser('score')
    for name in ('renders', 'visqol', 'model', 'output'):
        score_args.add_argument(f'--{name}', type=Path, required=True)
    score_args.set_defaults(action=score)
    args = parser.parse_args()
    args.action(args)


if __name__ == '__main__':
    main()
