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
    from .compiler_matrix import (APPROXIMATE_FAMILIES, COMBINED_ENCODERS, COMBINED_FAMILIES,
                                  DECODER_BATCH_FAMILIES, PITCH_PARALLEL_FAMILIES, POSTFILTER_FAMILIES,
                                  PULSE_FAMILIES, PULSE_PAIRS_FAMILIES, WRAP_PAIRS_FAMILY, is_batched_decoder)
else:
    from linux_scheduler_counters import snapshot as scheduler_snapshot, trial_delta as scheduler_delta
    from compiler_matrix import (APPROXIMATE_FAMILIES, COMBINED_ENCODERS, COMBINED_FAMILIES,
                                 DECODER_BATCH_FAMILIES, PITCH_PARALLEL_FAMILIES, POSTFILTER_FAMILIES,
                                 PULSE_FAMILIES, PULSE_PAIRS_FAMILIES, WRAP_PAIRS_FAMILY, is_batched_decoder)
