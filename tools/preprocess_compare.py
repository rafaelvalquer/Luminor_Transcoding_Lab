"""Compare the preprocessor outputs or LPC coefficients in bcg729 and ITU."""

import argparse
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

if __package__:
    from .itu_annex_a import PCM_FRAME_BYTES, sha256
    from .voice_interop import run
else:
    from itu_annex_a import PCM_FRAME_BYTES, sha256
    from voice_interop import run


DRIVER = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef ITU_REFERENCE
#include "typedef.h"
#include "ld8a.h"
_Static_assert(sizeof(Word16) == 2 && sizeof(Word32) == 4, "ITU integer widths");
#else
#include "typedef.h"
#include "preProcessing.h"
#include "computeLP.h"
#endif

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    FILE *input = fopen(argv[1], "rb"), *output = fopen(argv[2], "wb");
    if (!input || !output) return 1;
    int16_t frame[80];
#ifdef LPC_STAGE
    int16_t window[240] = {0};
#endif
#ifdef ITU_REFERENCE
    Init_Pre_Process();
#else
    bcg729EncoderChannelContextStruct state;
    initPreProcessing(&state);
#endif
    while (fread(frame, sizeof(frame), 1, input) == 1) {
#ifdef ITU_REFERENCE
        Pre_Process(frame, 80);
#else
        preProcessing(&state, frame, frame);
#endif
#ifdef LPC_STAGE
        memcpy(window + 160, frame, sizeof(frame));
        int16_t lpc[10];
#ifdef ITU_REFERENCE
        Word16 high[11], low[11], coefficients[11], reflection[4];
        Autocorr(window, 10, high, low);
        Lag_window(10, high, low);
        Levinson(high, low, coefficients, reflection);
        memcpy(lpc, coefficients + 1, sizeof(lpc));
#else
        int32_t reflection[10], correlations[11], no_lag[11];
        int8_t scale;
        computeLP(window, lpc, reflection, correlations, no_lag, &scale, 11);
#endif
        if (fwrite(lpc, sizeof(lpc), 1, output) != 1) return 1;
        memmove(window, window + 80, 160 * sizeof(window[0]));
#else
        if (fwrite(frame, sizeof(frame), 1, output) != 1) return 1;
#endif
    }
    return ferror(input) || fclose(output);
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path, nargs='+')
    parser.add_argument('--bcg729', type=Path, required=True)
    parser.add_argument('--itu', type=Path, required=True)
    parser.add_argument('--ffmpeg')
    parser.add_argument('--pcm16', action='store_true', help='input is raw mono 8 kHz little-endian PCM16')
    parser.add_argument('--cc', default='gcc')
    parser.add_argument('--stage', choices=('preprocess', 'lpc'), default='preprocess')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if not (args.pcm16 or args.ffmpeg):
        parser.error('Provide --ffmpeg to decode audio files or --pcm16 for raw Annex A input')
    library = args.bcg729 / 'src'
    with TemporaryDirectory() as directory:
        root = Path(directory)
        driver = root / 'driver.c'
        driver.write_text(DRIVER, encoding='ascii')
        bcg = root / 'bcg-preprocess.exe'
        itu = root / 'itu-preprocess.exe'
        is_lpc = args.stage == 'lpc'
        stage_flags = ['-DLPC_STAGE'] if is_lpc else []
        bcg_files = ('preProcessing.c', 'computeLP.c', 'codebooks.c', 'utils.c') if is_lpc else ('preProcessing.c',)
        run(args.cc, '-O2', *stage_flags, '-I', library, '-I', args.bcg729 / 'include',
            driver, *(library / name for name in bcg_files), '-o', bcg)
        # The reference header uses the Unix branch's 16-bit short / 32-bit int ABI.
        abi = ['-D__unix__'] if sys.platform == 'win32' else []
        itu_files = ('pre_proc.c', 'basic_op.c', 'oper_32b.c', 'tab_ld8a.c')
        if is_lpc:
            itu_files += ('lpc.c', 'dspfunc.c', 'util.c')
        run(args.cc, '-O2', '-fno-builtin-round', '-DITU_REFERENCE', *abi, *stage_flags, '-I', args.itu, driver,
            *(args.itu / name for name in itu_files), '-o', itu)
        pcm_path = root / 'speech.pcm'
        output = root / 'filtered.pcm'
        rows = []
        for audio in args.audio:
            pcm = (audio.read_bytes() if args.pcm16 else
                   run(args.ffmpeg, '-nostdin', '-v', 'error', '-i', audio, '-map', '0:a:0',
                       '-ac', '1', '-ar', '8000', '-f', 's16le', 'pipe:1'))
            if len(pcm) % 2:
                raise ValueError(f'Incomplete sample in {audio}')
            pcm = pcm[:len(pcm) // PCM_FRAME_BYTES * PCM_FRAME_BYTES]
            if not pcm:
                raise ValueError(f'No complete 80-sample frames in {audio}')
            pcm_path.write_bytes(pcm)
            run(bcg, pcm_path, output)
            bcg_output = output.read_bytes()
            run(itu, pcm_path, output)
            itu_output = output.read_bytes()
            values_per_frame = 10 if is_lpc else 80
            expected = len(pcm) // PCM_FRAME_BYTES * 2 * values_per_frame
            if len(bcg_output) != expected or len(itu_output) != expected:
                raise ValueError(f'{args.stage} output size mismatch for {audio}')
            differences = []
            for i, ((a,), (b,)) in enumerate(zip(struct.iter_unpack('<h', bcg_output),
                                               struct.iter_unpack('<h', itu_output), strict=True)):
                if a != b:
                    differences.append({'index': i % values_per_frame + 1, 'frame': i // values_per_frame + 1,
                                        'bcg729': a, 'itu': b})
            rows.append({'utterance': audio.stem, 'pcm_sha256': sha256(pcm), 'values': expected // 2,
                         'different_values': len(differences), 'first_difference': differences[0] if differences else None,
                         'maximum_absolute_difference': max((abs(d['bcg729'] - d['itu']) for d in differences), default=0)})
    with args.report.open('x', encoding='utf-8') as output_file:
        json.dump({'stage': args.stage, 'utterances': rows}, output_file, indent=2)
        output_file.write('\n')


if __name__ == '__main__':
    main()
