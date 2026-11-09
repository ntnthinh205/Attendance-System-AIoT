import hashlib
import struct
import unittest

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
