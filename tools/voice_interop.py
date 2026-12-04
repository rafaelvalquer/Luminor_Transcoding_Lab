"""Compare lab encoders and check payload interchange with ITU Annex A binaries."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

if __package__:
    from .itu_annex_a import PAYLOAD_BYTES, PCM_FRAME_BYTES, SERIAL_FRAME, compare, engine_arg, read_serial, sha256
else:
    from itu_annex_a import PAYLOAD_BYTES, PCM_FRAME_BYTES, SERIAL_FRAME, compare, engine_arg, read_serial, sha256


def run(binary, *arguments):
    process = subprocess.run([str(binary), *map(str, arguments)], capture_output=True, timeout=90)
    if process.returncode:
        raise RuntimeError(f'{binary} returned {process.returncode}: '
                           f'{process.stderr[:4000].decode(errors="replace").strip()}')
    return process.stdout


def serial_payloads(data):
    result = bytearray()
    for offset in range(0, len(data), PAYLOAD_BYTES):
        frame = data[offset:offset + PAYLOAD_BYTES]
        bits = [0x81 if byte & (1 << bit) else 0x7f for byte in frame for bit in range(7, -1, -1)]
        result.extend(SERIAL_FRAME.pack(0x6b21, 80, *bits))
    return bytes(result)


def trial(audio, engines, ffmpeg, itu_encoder, itu_decoder, directory):
    if ffmpeg:
        pcm = run(ffmpeg, '-nostdin', '-v', 'error', '-i', audio, '-map', '0:a:0',
                  '-ac', '1', '-ar', '8000', '-f', 's16le', 'pipe:1')
    else:
        with wave.open(str(audio), 'rb') as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 8000):
                raise ValueError(f'{audio} must be mono PCM16 at 8 kHz when --ffmpeg is omitted')
            pcm = wav.readframes(wav.getnframes())
    frames, tail = divmod(len(pcm), PCM_FRAME_BYTES)
    if not frames or len(pcm) % 2:
        raise ValueError(f'Invalid PCM16 from {audio}')
    source = directory / 'speech.pcm'
    source.write_bytes(pcm[:frames * PCM_FRAME_BYTES])
    output = directory / 'lab-output.bin'
    serial = directory / 'itu.bit'
    run(itu_encoder, source, serial)
    packed, erased = read_serial(serial.read_bytes())
    if erased or len(packed) != frames * (PAYLOAD_BYTES + 1):
        raise ValueError(f'Unexpected erasure or frame count from the ITU encoder for {audio}')
    itu_payloads = b''.join(packed[i + 1:i + 1 + PAYLOAD_BYTES] for i in range(0, len(packed), PAYLOAD_BYTES + 1))
    itu_input = directory / 'itu-packed.bin'
    itu_input.write_bytes(packed)
    reference = None
    decoded_reference = None
    results = {}
    for name, engine in engines.items():
        run(engine, 'encode', source, output)
        payloads = output.read_bytes()
        if reference is None:
            reference = payloads
        comparison = compare(payloads, reference, PAYLOAD_BYTES)
        if comparison['frames'] != frames:
            raise ValueError(f'Unexpected frame count from {name} for {audio}')
        run(engine, 'decode', itu_input, output)
        decoded = output.read_bytes()
        if len(decoded) != frames * PCM_FRAME_BYTES:
            raise ValueError(f'{name} could not decode all ITU frames of {audio}')
        if decoded_reference is None:
            decoded_reference = decoded
        serial.write_bytes(serial_payloads(payloads))
        run(itu_decoder, serial, output)
        itu_decoded = output.read_bytes()
        if len(itu_decoded) != frames * PCM_FRAME_BYTES:
            raise ValueError(f'ITU decoder could not decode all {name} frames of {audio}')
        results[name] = {'lab_encode': comparison, 'lab_decode_itu': compare(decoded, decoded_reference, PCM_FRAME_BYTES),
                         'itu_encoder_difference': compare(payloads, itu_payloads, PAYLOAD_BYTES),
                         'payload_sha256': sha256(payloads), 'itu_decode_sha256': sha256(itu_decoded)}
    return {'utterance': audio.stem, 'input_sha256': sha256(audio.read_bytes()),
            'pcm_sha256': sha256(source.read_bytes()), 'frames': frames, 'discarded_samples': tail // 2,
            'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path, nargs='+')
    parser.add_argument('--ffmpeg', help='required for audio other than mono PCM16 WAV at 8 kHz')
    parser.add_argument('--itu-encoder', required=True, type=Path)
    parser.add_argument('--itu-decoder', required=True, type=Path)
    parser.add_argument('--engine', required=True, action='append', type=engine_arg,
                        help='first engine is the lab bit-exact reference')
    parser.add_argument('--approximate-encoder', action='append', default=[], metavar='ENGINE',
                        help='characterize encoder differences for this candidate')
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args()
    engines = dict(args.engine)
    if len(engines) < 2 or len(engines) != len(args.engine):
        parser.error('Provide a reference and at least one candidate, with distinct names')
    approximate = set(args.approximate_encoder)
    if approximate - set(list(engines)[1:]):
        parser.error('Approximate encoder names must be candidates')
    with TemporaryDirectory() as temp:
        rows = [trial(path, engines, args.ffmpeg, args.itu_encoder, args.itu_decoder, Path(temp)) for path in args.audio]
    report = {'lab_reference': next(iter(engines)),
              'approximate_encoders': sorted(approximate),
              'ffmpeg': run(args.ffmpeg, '-version').splitlines()[0].decode() if args.ffmpeg else None,
              'engine_sha256': {name: sha256(binary.read_bytes()) for name, binary in engines.items()},
              'itu_encoder_sha256': sha256(args.itu_encoder.read_bytes()),
              'itu_decoder_sha256': sha256(args.itu_decoder.read_bytes()), 'utterances': rows}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    print(f'{len(rows)} utterances, {sum(row["frames"] for row in rows)} frames')
    return int(any(not data['lab_decode_itu']['exact'] or (name not in approximate and not data['lab_encode']['exact'])
                   for row in rows for name, data in row['results'].items()))


if __name__ == '__main__':
    raise SystemExit(main())
