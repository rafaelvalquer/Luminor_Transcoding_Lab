import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import measure_realtime_pair


class RealtimePairResumeTests(unittest.TestCase):
    def test_resume_keeps_completed_trials_and_requires_same_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('baseline', 'candidate', 'voice.wav'):
                (root / name).write_text(name, encoding='utf-8')
            output = root / 'output'
            arguments = ['measure_realtime_pair.py', '--baseline', str(root / 'baseline'),
                         '--candidate', str(root / 'candidate'), '--wav', str(root / 'voice.wav'),
                         '--calls', '1', '--affinity', 'none', '--output', str(output)]
            metrics = {'type': 'result', 'corpus_fnv1a64': 'corpus', 'checksum': 'result',
                       'workers': [{'cpu_id': None, 'cpu_percent': 20}],
                       'timer': 'native', 'timer_fallbacks': 0, 'expected_packets': 500,
                       'late': 1, 'missing': 0, 'cpu_percent_workers': 20,
                       'p99_ms': 3, 'wake_p99_ms': 2, 'queue_p99_ms': 2,
                       'service_p99_ms': 1, 'p999_ms': 21, 'max_ms': 21}
            raw = json.dumps(metrics) + '\n'
            process = subprocess.CompletedProcess([], 0, stdout=raw, stderr='')
            with patch.object(sys, 'argv', arguments), patch.object(measure_realtime_pair.subprocess, 'run',
                                                                   side_effect=[process, TimeoutError()]):
                with self.assertRaises(TimeoutError):
                    measure_realtime_pair.main()
            completed = output / 'screen-1-1-baseline.jsonl'
            self.assertEqual(completed.read_text(encoding='utf-8'), raw)
            with patch.object(sys, 'argv', [*arguments, '--resume']), \
                    patch.object(measure_realtime_pair.subprocess, 'run', return_value=process) as run, \
                    redirect_stdout(StringIO()):
                measure_realtime_pair.main()
            self.assertEqual(run.call_count, 5)
            self.assertEqual(completed.read_text(encoding='utf-8'), raw)
            summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
            self.assertEqual(len(summary['screen']['1']['baseline']), 3)
            self.assertEqual(summary['confirmed_sustainable_calls'], {'baseline': None, 'candidate': None})
            with patch.object(sys, 'argv', [*arguments, '--resume', '--law', 'pcmu']), \
                    patch.object(measure_realtime_pair.subprocess, 'run') as run, redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit):
                    measure_realtime_pair.main()
                run.assert_not_called()
            comparison = [str(output.parent / 'phase'), '--worker-phase', 'compare']
            with patch.object(sys, 'argv', [*arguments, '--output', *comparison]), \
                    patch.object(measure_realtime_pair.subprocess, 'run') as run, redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit):
                    measure_realtime_pair.main()
                run.assert_not_called()
