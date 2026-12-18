from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class QueueTests(unittest.TestCase):
    def test_capacity_preservation_exact_ack_and_wraparound(self):
        project = Path(__file__).resolve().parents[1] / 'esp32s3-firmware'
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / 'queue-check'
            subprocess.run([shutil.which('c++'), '-std=c++17', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(project / 'main'), str(project / 'tests/detection_queue_check.cpp'),
                            '-o', str(executable)], check=True, capture_output=True)
            subprocess.run([str(executable)], check=True, capture_output=True)
