"""The coach uploads a few files into Luxor; they must be enough to run the check."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import coach
import luxor_sandbox


class PrototypeFilesTests(unittest.TestCase):
    def test_harness_runs_with_only_the_uploaded_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in coach.PROTOTYPE_FILES:
                (Path(folder) / name).write_bytes((coach.PROTOTYPE_DIR / name).read_bytes())
            harness = luxor_sandbox.SESSION_HARNESS.replace('/tmp/proto', Path(folder).as_posix())
            # -I keeps the project directory off the import path, as in the sandbox.
            run = subprocess.run([sys.executable, '-I', '-c', harness], cwd=folder,
                                 capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
