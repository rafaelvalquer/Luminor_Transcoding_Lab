"""Compare Annex A codec binaries with the ITU G.729 (06/2012) vectors."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from zipfile import ZipFile

ARCHIVE_SHA256 = '979680ff3b52b13a5701453178efd32b53e340114638fd330fdb6669eec86620'
VECTOR_DIR = 'Software/G729_Release3/g729AnnexA/test_vectors/'
SERIAL_FRAME = struct.Struct('<82H')
PCM_FRAME_BYTES = 160
PAYLOAD_BYTES = 10
PARAMETER_WIDTHS = (
    ('L0', 1), ('L1', 7), ('L2', 5), ('L3', 5), ('P1', 8), ('P0', 1),
    ('C1', 13), ('S1', 4), ('GA1', 3), ('GB1', 4),
    ('P2', 5), ('C2', 13), ('S2', 4), ('GA2', 3), ('GB2', 4),
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_serial(data):
    packed = bytearray()
    erasures = 0
    for index, (sync, length, *bits) in enumerate(SERIAL_FRAME.iter_unpack(data)):
        if sync != 0x6b21 or length != 80 or any(bit not in (0, 0x7f, 0x81) for bit in bits):
            raise ValueError(f'invalid Annex A serial frame {index + 1}')
        erased = 0 in bits
        erasures += erased
        packed.append(erased)
        for start in range(0, length, 8):
            byte = 0
            for bit in bits[start:start + 8]:
                byte = (byte << 1) | (bit == 0x81)
            packed.append(byte)
    return bytes(packed), erasures


def fixtures(archive):
    members = {Path(name).name.upper(): name for name in archive.namelist()
               if name.startswith(VECTOR_DIR) and name.count('/') == VECTOR_DIR.count('/')}
    for member in sorted(name for name in members if name.endswith('.BIT')):
        stem = member[:-4]
        packed, erasures = read_serial(archive.read(members[member]))
        frames = len(packed) // (PAYLOAD_BYTES + 1)
        reference_pcm = archive.read(members[stem + '.PST'])
        if not frames or len(reference_pcm) != frames * PCM_FRAME_BYTES:
            raise ValueError(f'{stem}: frame count differs between BIT and PST')
        yield stem, 'decode', packed, reference_pcm, PCM_FRAME_BYTES, erasures, 0

        if stem + '.IN' in members:
            pcm = archive.read(members[stem + '.IN'])
            tail = len(pcm) % PCM_FRAME_BYTES
            if tail % 2 or erasures or len(pcm) // PCM_FRAME_BYTES != frames:
                raise ValueError(f'{stem}: invalid IN size or erased encoder reference')
            # The reference encoder processes only complete 80-sample frames.
            payloads = b''.join(packed[i + 1:i + 1 + PAYLOAD_BYTES]
                               for i in range(0, len(packed), PAYLOAD_BYTES + 1))
            yield (stem, 'encode', pcm[:len(pcm) - tail], payloads, PAYLOAD_BYTES, 0, tail // 2)


def first_difference(actual, expected, frame_bytes):
    if frame_bytes == PAYLOAD_BYTES:
        actual_bits = int.from_bytes(actual, 'big')
        expected_bits = int.from_bytes(expected, 'big')
        remaining = PAYLOAD_BYTES * 8
        parameters = []
        for name, width in PARAMETER_WIDTHS:
            remaining -= width
            mask = (1 << width) - 1
            actual_value = (actual_bits >> remaining) & mask
            expected_value = (expected_bits >> remaining) & mask
            if actual_value != expected_value:
                parameters.append({'parameter': name, 'actual': actual_value, 'expected': expected_value})
        return {'parameters': parameters}
    pcm_actual = struct.unpack('<80h', actual)
    pcm_expected = struct.unpack('<80h', expected)
    for index, (actual_value, expected_value) in enumerate(zip(pcm_actual, pcm_expected), 1):
        if actual_value != expected_value:
            return {'sample': index, 'actual': actual_value, 'expected': expected_value}
    raise ValueError('different frames must contain at least one different sample')


def compare(output, reference, frame_bytes):
    if len(output) != len(reference):
        raise ValueError(f'output size {len(output)} differs from reference size {len(reference)}')
    differences = [offset // frame_bytes + 1 for offset in range(0, len(reference), frame_bytes)
                   if output[offset:offset + frame_bytes] != reference[offset:offset + frame_bytes]]
    result = {
        'exact': not differences,
        'frames': len(reference) // frame_bytes,
        'different_frames': len(differences),
        'first_different_frame': differences[0] if differences else None,
    }
    if differences:
        start = (differences[0] - 1) * frame_bytes
        end = start + frame_bytes
        result['first_difference'] = first_difference(output[start:end], reference[start:end], frame_bytes)
    return result


def engine_arg(spec):
    name, sep, value = spec.partition('=')
    path = Path(value).resolve()
    if not sep or not re.fullmatch(r'[A-Za-z0-9_-]+', name) or not path.is_file():
        raise argparse.ArgumentTypeError('engine must be NAME=PATH to a built Annex A adapter')
    return name, path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--engine', action='append', type=engine_arg, required=True,
                        help='first engine is the lab reference for cross-build comparisons')
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--require-itu-match', action='store_true')
    parser.add_argument('--approximate-encoder', action='append', default=[], metavar='ENGINE',
                        help='characterize encoder differences for this candidate')
    args = parser.parse_args()
    engines = dict(args.engine)
    if len(engines) != len(args.engine):
        parser.error('engine names must be unique')
    approximate = set(args.approximate_encoder)
    if approximate - set(list(engines)[1:]):
        parser.error('Approximate encoder names must be candidates')
    digest = sha256(args.archive.read_bytes())
    if digest != ARCHIVE_SHA256:
        parser.error(f'unexpected archive SHA-256 {digest}')

    report = {
        'archive_sha256': digest,
        'reference_engine': next(iter(engines)),
        'engines': {name: sha256(path.read_bytes()) for name, path in engines.items()},
        'approximate_encoders': sorted(approximate),
        'cases': [],
    }
    with ZipFile(args.archive) as archive, tempfile.TemporaryDirectory() as directory:
        input_path = Path(directory) / 'input.bin'
        output_path = Path(directory) / 'output.bin'
        for name, direction, payload, expected, frame_bytes, erasures, tail in fixtures(archive):
            input_path.write_bytes(payload)
            matches = {}
            baseline = None
            for engine, binary in engines.items():
                process = subprocess.run([str(binary), direction, str(input_path), str(output_path)],
                                         capture_output=True, text=True, timeout=60)
                if process.returncode:
                    raise RuntimeError(f'{engine}/{name}/{direction}: {process.stderr.strip()}')
                actual = output_path.read_bytes()
                matches[engine] = {
                    'itu': compare(actual, expected, frame_bytes),
                    'engine_reference': compare(actual, baseline, frame_bytes) if baseline is not None else None,
                    'sha256': sha256(actual),
                }
                certified = re.search(r'^pulse_subframes_offered=(\d+) pulse_subframes_certified=(\d+)$',
                                      process.stderr, re.MULTILINE)
                if certified:
                    matches[engine]['pulse_gram'] = {'offered': int(certified[1]), 'certified': int(certified[2])}
                passes = re.search(r'^pulse_passes_offered=(\d+) pulse_passes_eligible=(\d+) '
                                   r'pulse_passes_would_skip=(\d+) pulse_passes_failed_audit=(\d+) '
                                   r'pulse_passes_eligible_nonwinners=(\d+)$', process.stderr, re.MULTILINE)
                if passes:
                    fields = ('offered', 'eligible', 'would_skip', 'failed_audit', 'eligible_nonwinners')
                    matches[engine]['pulse_passes'] = dict(zip(fields, map(int, passes.groups())))
                seeded = re.search(r'^pulse_seed_passes=(\d+) pulse_seed_seeded=(\d+) '
                                   r'pulse_seed_replays=(\d+) pulse_seed_scalar_candidates=(\d+)$',
                                   process.stderr, re.MULTILINE)
                if seeded:
                    fields = ('passes', 'seeded', 'replays', 'scalar_candidates')
                    matches[engine]['pulse_seed'] = dict(zip(fields, map(int, seeded.groups())))
                if baseline is None:
                    baseline = actual
            report['cases'].append({
                'vector': name, 'direction': direction, 'erased_frames': erasures,
                'trailing_pcm_samples': tail, 'expected_sha256': sha256(expected), 'matches': matches,
            })

    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    results = [result for case in report['cases'] for result in case['matches'].values()]
    if any(r['engine_reference'] is not None and not r['engine_reference']['exact']
           for case in report['cases'] for name, r in case['matches'].items()
           if case['direction'] != 'encode' or name not in approximate):
        return 1
    if args.require_itu_match and any(not r['itu']['exact'] for r in results):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
