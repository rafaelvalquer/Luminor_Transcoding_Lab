import csv
import json
from pathlib import Path
import tempfile
import unittest

from tools.archive_research_evidence import export


PRIVATE = "/home/private-test-host/audio.wav"
COMMIT = "a" * 40
DATASET = "b" * 64
BINARIES = {"baseline": "c" * 64, "candidate": "d" * 64}


def write_run(path, rows, start):
    path.mkdir()
    manifest = {"group": "compiler", "seed": 123, "commit": COMMIT,
                "binaries": BINARIES, "workspace_changes": PRIVATE,
                "dataset": {"path": PRIVATE, "sha256": DATASET}, "machine": {"host": PRIVATE},
                "trial_order": {"pattern": "alternating", "initial": ["candidate", "baseline"],
                                "start_repetition": start, "repeat": 3}}
    (path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with (path / "metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("case", "repetition", "fps"))
        for case, repeat in rows:
            writer.writerow((case, repeat, 9596.01))
            trial = {"repeat": repeat, "preset_name": case, "commit": COMMIT,
                     "build_sha256": BINARIES[case], "dataset_sha256": DATASET,
                     "config": {"direction": "both", "mode": "throughput", "law": "pcma",
                                "traffic": "staggered", "audio": "wav", "affinity": "physical",
                                "calls": 200, "wav": PRIVATE},
                     "metrics": {"fps": 9596.01, "workers": [{"cpu_id": "0", "pinned": True}],
                                 "corpus_fnv1a64": "abcd", "private": PRIVATE},
                     "linux_scheduler": {"pinned_host_cpus": {"0": {"steal_ticks": 11}},
                                         "host_pressure_us": {"some": 1},
                                         "launch_cgroups": {PRIVATE: {"nr_periods": 50}}}}
            (path / f"{repeat:02}-{case}.json").write_text(json.dumps(trial), encoding="utf-8")


class ResearchEvidenceTests(unittest.TestCase):
    def test_resume_preserves_order_values_and_provenance_without_private_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first"
            resumed = Path(directory) / "resumed"
            write_run(first, [("candidate", 1), ("baseline", 1), ("baseline", 2)], 1)
            write_run(resumed, [("baseline", 2), ("candidate", 2), ("candidate", 3)], 2)

            targets = {case: case for case in BINARIES}
            result = export([first, resumed], targets)
            trials = result["trials"]
            self.assertEqual([trial["case"] for trial in trials],
                             ["candidate", "baseline", "baseline", "candidate"])
            self.assertEqual([trial["position"] for trial in trials], [1, 2, 1, 2])
            self.assertEqual(result["incomplete_rounds"], [3, 4])
            self.assertEqual(result["provenance"]["dataset_sha256"], DATASET)
            self.assertEqual(trials[0]["metrics"]["fps"], 9596.01)
            self.assertEqual(trials[0]["linux_scheduler"]["launch_cgroups"], [{"nr_periods": 50}])
            self.assertNotIn(PRIVATE, json.dumps(result))

            with self.assertRaisesRegex(ValueError, "overlap"):
                export([first, first], targets)
            with self.assertRaisesRegex(ValueError, "every planned round"):
                export([first, resumed], targets, expected_rounds=3)
            path = resumed / "02-baseline.json"
            trial = json.loads(path.read_text(encoding="utf-8"))
            trial["metrics"]["fps"] = 9700
            path.write_text(json.dumps(trial), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "disagree on fps"):
                export([first, resumed], targets)
            trial["metrics"]["fps"] = 9596.01
            trial["build_sha256"] = BINARIES["candidate"]
            path.write_text(json.dumps(trial), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "binary does not match"):
                export([first, resumed], targets)
