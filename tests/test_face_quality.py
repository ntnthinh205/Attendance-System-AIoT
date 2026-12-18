import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from host.gallery.database import FaceDatabase
from host.gallery.snapshot import canonical_snapshot

ROOT = Path(__file__).resolve().parents[1] / 'esp32s3-firmware'


class QualityTests(unittest.TestCase):
    def test_native_quality_gates(self):
        with tempfile.TemporaryDirectory() as directory:
            executable=Path(directory)/'check-quality'
            compile_result=subprocess.run([shutil.which('c++'), '-std=c++17', '-I'+str(ROOT/'main'), str(ROOT/'tests/face_quality_check.cpp'), '-o', str(executable)], capture_output=True, text=True)
            self.assertEqual(compile_result.returncode,0,compile_result.stderr)
            result=subprocess.run([str(executable)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_quality_configuration_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            quality=json.loads((ROOT/'face_quality.json').read_text())
            path=folder/'quality.json'
            binary, _, _ = canonical_snapshot([dict(employee_id='person-a',name='An',role='employee',version=1,
                template_version=1,embedding=[1.]+[0.]*511)])
            snapshot = folder/'gallery_snapshot.bin'
            snapshot.write_bytes(binary)
            config = folder/'config.json'
            config.write_text(json.dumps({'server_url':'https://localhost:8766'}))
            command=[sys.executable,str(ROOT/'tools/prepare_hybrid.py'),'--snapshot',str(snapshot),'--config',str(folder/'config.json'),'--quality',str(path),'--output',str(folder/'generated')]
            path.write_text(json.dumps(quality))
            result=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue((folder/'generated/face_quality_settings.h').exists())
            settings = folder/'generated/edge_settings.h'
            self.assertIn('EDGE_DEVICE_NAME = "ESP32-S3"', settings.read_text())
            config.write_text(json.dumps({'server_url':'https://localhost:8766', 'device_name':'Cửa chính'}))
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('EDGE_DEVICE_NAME = "Cửa chính"', settings.read_text())
            config.write_text(json.dumps({'server_url':'https://localhost:8766', 'device_name':'\n'}))
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('device_name', result.stderr)
            config.write_text(json.dumps({'server_url':'https://localhost:8766'}))
            quality['max_roll_degrees']=-1
            path.write_text(json.dumps(quality))
            result=subprocess.run(command,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Invalid quality threshold',result.stderr)

    def test_rejected_quality_never_registers_or_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            db=FaceDatabase(Path(directory)/'faces.json')
            valid=dict(model='MBF_S8_V1',faces=1,dimensions=2,embedding=[1.,0.])
            db.enroll('An',valid)
            rejected=dict(valid,quality=dict(accepted=False,status='too_far'))
            with self.assertRaisesRegex(ValueError,'lại gần'):
                db.enroll('Binh',rejected)
            self.assertEqual(db.recognize(rejected)['status'],'unavailable')
            self.assertEqual(len(db.people()),1)
