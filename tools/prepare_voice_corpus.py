"""Concatenate licensed clips as frame-aligned mono PCM for the voice benchmark."""

import argparse
import json
from pathlib import Path
import wave

if __package__:
    from .itu_annex_a import PCM_FRAME_BYTES, sha256
    from .voice_interop import run
else:
    from itu_annex_a import PCM_FRAME_BYTES, sha256
    from voice_interop import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', nargs='+', type=Path)
    parser.add_argument('--ffmpeg', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()

    clips = []
    pcm_frames = bytearray()
    for audio in args.audio:
        pcm = run(args.ffmpeg, '-nostdin', '-v', 'error', '-i', audio, '-map', '0:a:0',
                  '-ac', '1', '-ar', '8000', '-f', 's16le', 'pipe:1')
        frames, tail = divmod(len(pcm), PCM_FRAME_BYTES)
        if not frames or len(pcm) % 2:
            raise ValueError(f'Invalid PCM16 from {audio}')
        clips.append({'file': audio.name, 'sha256': sha256(audio.read_bytes()),
                      'start_frame': len(pcm_frames) // PCM_FRAME_BYTES,
                      'frames': frames, 'discarded_samples': tail // 2})
        pcm_frames.extend(pcm[:frames * PCM_FRAME_BYTES])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as wav_file, wave.open(wav_file, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(pcm_frames)
    manifest = {'ffmpeg': run(args.ffmpeg, '-version').splitlines()[0].decode(),
                'wav_sha256': sha256(args.output.read_bytes()),
                'frames': len(pcm_frames) // PCM_FRAME_BYTES, 'clips': clips}
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as output:
        json.dump(manifest, output, indent=2)
        output.write('\n')
    print(f'{args.output}: {manifest["frames"]} frames from {len(clips)} clips')


if __name__ == '__main__':
    main()
