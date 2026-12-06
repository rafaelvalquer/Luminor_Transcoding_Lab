import contextlib
import io
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import unittest
from unittest.mock import patch

from tools import validate_real_codec_trace as gate


class RealCodecTraceTest(unittest.TestCase):
    def run_gate(self, mode, *, different_state=False, avx2=True):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input"
            source.write_bytes(b"input placeholder")
            captured = []

            def trace(command, **kwargs):
                captured.append(command)
                Path(command[-2]).write_bytes(bytes(161) * 2)
                state = b"B" if different_state and len(captured) == 2 else b"A"
                Path(command[-1]).write_bytes(state * 2)
                stdout = "corpus frames per channel: 1\n"
                if avx2 and len(captured) == 2:
                    stdout += "decoder AVX2 batches: 1\n"
                return CompletedProcess(command, 0, stdout, "")

            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(gate.subprocess, "run", side_effect=trace), contextlib.redirect_stdout(stdout), \
                    contextlib.redirect_stderr(stderr):
                result = gate.main(["--reference", "ref", "--candidate", "candidate", mode, str(source),
                                    "--channels", "2", "--require-decoder-avx2",
                                    *(["--vad"] if mode == "--pcm16le" else [])])
            self.assertEqual(captured[0][1:4], [mode, source.resolve(), "2"])
            self.assertEqual(captured[0][4], "vad" if mode == "--pcm16le" else "baseline")
            return result, stdout.getvalue(), stderr.getvalue()

    def test_voice_and_frozen_pairs(self):
        for mode in ("--pcm16le", "--g729-trace"):
            with self.subTest(mode=mode):
                result, stdout, stderr = self.run_gate(mode)
                self.assertEqual(result, 0, stderr)
                self.assertIn("PASS frames=2 state_bytes=2 channels=2", stdout)

    def test_state_difference(self):
        result, _, stderr = self.run_gate("--pcm16le", different_state=True)
        self.assertEqual(result, 1)
        self.assertIn("Decoder state differs at byte 0", stderr)

    def test_required_grouped_dispatch(self):
        result, _, stderr = self.run_gate("--g729-trace", avx2=False)
        self.assertEqual(result, 1)
        self.assertIn("did not exercise grouped decoder AVX2", stderr)

    def test_canonical_record_lengths(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "trace"
            trace.write_bytes(b"".join(bytes([length]) + bytes(160 + length) for length in (0, 2, 10)))
            self.assertEqual(gate.frame_count(trace), 3)
            for invalid in (bytes([3]) + bytes(163), bytes([10]) + bytes(169)):
                trace.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError, "Invalid canonical trace record 0"):
                    gate.frame_count(trace)
