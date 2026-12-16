import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from host.gallery.model import LEGACY_MODEL, read_model
from host.gallery.snapshot import canonical_snapshot, validate_canonical_snapshot, HEADER, CANONICAL_RECORD


class CanonicalGalleryTests(unittest.TestCase):
    def people(self,count):
        return [dict(employee_id=f'employee-{index:02}',name=f'Person {index}',role='manager' if index==0 else 'employee',
                     version=3,template_version=7,embedding=[float(dimension==index) for dimension in range(512)])
                for index in range(count)]

    def test_fifty_versioned_templates_fit_without_mutating_input(self):
        people=self.people(50)
        before=[person['embedding'][:] for person in people]
        binary,members,revision=canonical_snapshot(people)
        self.assertEqual(len(binary),HEADER.size+50*CANONICAL_RECORD.size)
        self.assertLessEqual(len(binary),128*1024)
        self.assertEqual(binary[:8],b'MBF512V3')
        self.assertEqual(revision,hashlib.sha256(binary[72:]).hexdigest())
        self.assertEqual(members['employee-00'],dict(name='Person 0',role='manager',version=3,template_version=7))
        self.assertEqual([person['embedding'] for person in people],before)
        self.assertEqual(validate_canonical_snapshot(binary)[0],.5)
        for invalid in ([],self.people(51)):
            with self.assertRaises(ValueError):
                canonical_snapshot(invalid)

    def test_partial_corrupt_policy_and_model_snapshots_are_rejected(self):
        binary,_,_=canonical_snapshot(self.people(1))
        for invalid in (binary[:-1], b'MBF512V2'+binary[8:], binary[:100]+b'X'+binary[101:]):
            with self.assertRaises(ValueError):
                validate_canonical_snapshot(invalid)
        bad=bytearray(binary)
        struct.pack_into('<f',bad,72,float('nan'))
        with self.assertRaises(ValueError):
            validate_canonical_snapshot(bad)
        for changes in ({'role':'staff'},{'version':0},{'template_version':False},{'embedding':[1.,0.]}):
            person=self.people(1)[0]; person.update(changes)
            with self.assertRaises(ValueError):
                canonical_snapshot([person])

    def test_custom_snapshot_binds_model_and_requires_manager(self):
        model = 'custom_' + 'a' * 24
        people = self.people(50)
        binary, members, revision = canonical_snapshot(people, .75, .125, model=model)
        self.assertEqual(binary[:8], b'FACE5124')
        self.assertLessEqual(len(binary), 128 * 1024)
        self.assertEqual(members['employee-00']['model'], model)
        self.assertEqual(revision, hashlib.sha256(binary[72:]).hexdigest())
        self.assertEqual(validate_canonical_snapshot(binary, model=model, require_manager=True), (.75, .125))
        for candidate in (LEGACY_MODEL, 'custom_' + 'b' * 24):
            with self.assertRaises(ValueError):
                validate_canonical_snapshot(binary, model=candidate)
        without_manager, _, _ = canonical_snapshot(people[1:], model=model)
        with self.assertRaisesRegex(ValueError, 'Manager'):
            validate_canonical_snapshot(without_manager, model=model, require_manager=True)

    def test_model_config_verifies_binary_and_keeps_evaluation_off_server(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = struct.pack('<4sIII', b'EDL2', 0, 4, 0) + b'data'
            (root / 'model.espdl').write_bytes(binary)
            path = root / 'profile.json'
            checksum = hashlib.sha256(binary).hexdigest()
            path.write_text(json.dumps(dict(artifact='model.espdl', sha256=checksum, threshold=.75,
                                            margin=.125, evaluation_only=True)))
            self.assertEqual(read_model(path, {})[0], LEGACY_MODEL)
            self.assertEqual(read_model(path, {}, for_device=True),
                             ('custom_' + checksum[:24], binary, .75, .125, True))
            (root / 'model.espdl').write_bytes(binary + b'bad')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                read_model(path, {}, for_device=True)
