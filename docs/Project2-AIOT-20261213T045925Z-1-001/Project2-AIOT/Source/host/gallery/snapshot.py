"""Server snapshot: one active MBF template per person, little endian float32."""
import hashlib
import json
import math
import struct
from .database import FaceDatabase, normalized
from .model import LEGACY_MODEL, valid_model_id

HEADER = struct.Struct('<8s64sffI')
RECORD = struct.Struct('<64s320s512f')
MAX_SAMPLES = 50
CANONICAL_RECORD = struct.Struct('<64s320sIIB3x512f')


def gallery(database, threshold=0.5, margin=0.05):
    if not math.isfinite(threshold) or not -1 <= threshold <= 1 or not math.isfinite(margin) or not 0 <= margin <= 2:
        raise ValueError('Invalid threshold/margin')
    with database.lock:
        data = json.loads(json.dumps(database.data))
    if len(data['people']) > 50:
        raise ValueError('Maximum 50 identities')
    records = []
    for person in data['people']:
        identity, name = person['id'].encode(), person['name'].encode('utf-8')
        if len(identity) > 63 or len(name) > 319 or not identity or b'\0' in identity or b'\0' in name:
            raise ValueError('ID/name too long or invalid for edge gallery')
        # Preserve archived enrollment samples on disk; only the latest is active (C04).
        person['samples'] = person['samples'][-1:]
        for sample in person['samples']:
            vector = sample['embedding']
            if len(vector) != 512:
                raise ValueError('Edge requires 512-dimensional MBF_S8_V1 embeddings')
            records.append(RECORD.pack(identity, name, *vector))
    raw = b''.join(records)
    revision = hashlib.sha256(struct.pack('<ffI', threshold, margin, len(records))+raw).hexdigest()
    binary = HEADER.pack(b'MBF512V2', revision.encode(), threshold, margin, len(records)) + raw
    if len(binary) > 128 * 1024:
        raise ValueError('Gallery exceeds 128 KiB')
    # Recognize against exactly the float32 vectors distributed to devices.
    trimmed = FaceDatabase.__new__(FaceDatabase)
    import threading
    trimmed.lock = threading.RLock()
    trimmed.data = data
    for person in trimmed.data['people']:
        for sample in person['samples']:
            sample['embedding'] = normalized(list(struct.unpack('<512f', struct.pack('<512f', *sample['embedding']))))
    return binary, trimmed, revision


def canonical_snapshot(people, threshold=0.5, margin=0.05, *, model=LEGACY_MODEL):
    """Custom snapshots bind the packed records and policy to the model version."""
    if not valid_model_id(model):
        raise ValueError('Invalid model version')
    if not math.isfinite(threshold) or not -1 <= threshold <= 1 or not math.isfinite(margin) or not 0 <= margin <= 2:
        raise ValueError('Invalid threshold/margin')
    if not 1 <= len(people) <= 50:
        raise ValueError('Canonical gallery requires 1–50 active employees')
    records, members = [], {}
    for person in sorted(people, key=lambda p: p['employee_id']):
        identity, name = person['employee_id'].encode(), person['name'].encode('utf-8')
        if not 1 <= len(identity) <= 63 or not 1 <= len(name) <= 319 or b'\0' in identity or b'\0' in name:
            raise ValueError('Invalid identity/name for gallery')
        if person['employee_id'] in members or person['role'] not in ('employee', 'manager'):
            raise ValueError('Duplicate identity or invalid role')
        if any(isinstance(person[key], bool) or not isinstance(person[key], int) or
               not 1 <= person[key] <= 0xffffffff for key in ('version', 'template_version')):
            raise ValueError('Invalid Employee/template version')
        vector = normalized(person['embedding'])
        if len(vector) != 512:
            raise ValueError('MBF_S8_V1 requires 512 dimensions')
        records.append(CANONICAL_RECORD.pack(identity, name, person['version'], person['template_version'],
                                            int(person['role'] == 'manager'), *vector))
        members[person['employee_id']] = {key: person[key] for key in ('name', 'role', 'version', 'template_version')}
        if model != LEGACY_MODEL:
            members[person['employee_id']]['model'] = model
    tag = b'' if model == LEGACY_MODEL else model.encode('ascii') + b'\0'
    raw = b''.join(records) + tag
    revision = hashlib.sha256(struct.pack('<ffI', threshold, margin, len(records)) + raw).hexdigest()
    binary = HEADER.pack(b'FACE5124' if tag else b'MBF512V3', revision.encode(), threshold, margin, len(records)) + raw
    if len(binary) > 128 * 1024:
        raise ValueError('Canonical gallery exceeds 128 KiB')
    return binary, members, revision


def validate_canonical_snapshot(binary, *, model=LEGACY_MODEL, require_manager=False):
    if not HEADER.size <= len(binary) <= 128 * 1024:
        raise ValueError('Invalid canonical snapshot size')
    magic, revision, threshold, margin, count = HEADER.unpack_from(binary)
    if not valid_model_id(model):
        raise ValueError('Invalid model version')
    tag = b'' if model == LEGACY_MODEL else model.encode('ascii') + b'\0'
    if (magic != (b'FACE5124' if tag else b'MBF512V3') or count > 50 or
            len(binary) != HEADER.size + count * CANONICAL_RECORD.size + len(tag) or
            (tag and (not count or not binary.endswith(tag)))):
        raise ValueError('Incompatible or partial canonical snapshot')
    if not math.isfinite(threshold) or not -1 <= threshold <= 1 or not math.isfinite(margin) or not 0 <= margin <= 2:
        raise ValueError('Invalid snapshot matching policy')
    if revision != hashlib.sha256(binary[72:]).hexdigest().encode():
        raise ValueError('Snapshot checksum mismatch')
    identities = set()
    has_manager = False
    for index in range(count):
        offset = HEADER.size + index * CANONICAL_RECORD.size
        identity, name, version, template_version, role, *vector = CANONICAL_RECORD.unpack_from(binary, offset)
        if b'\0' not in identity or b'\0' not in name or not identity[0] or not name[0]:
            raise ValueError('Invalid snapshot identity/name')
        identity = identity.split(b'\0', 1)[0].decode('utf-8')
        name.split(b'\0', 1)[0].decode('utf-8')
        if identity in identities or not version or not template_version or role not in (0, 1):
            raise ValueError('Invalid identity, role or version in snapshot')
        if binary[offset + 393:offset + 396] != b'\0\0\0':
            raise ValueError('Invalid snapshot reserved bytes')
        if any(not math.isfinite(value) for value in vector) or not .9 <= sum(value * value for value in vector) <= 1.1:
            raise ValueError('Invalid snapshot vector')
        identities.add(identity)
        has_manager |= role == 1
    if require_manager and not has_manager:
        raise ValueError('Custom attendance requires a canonical gallery with a Manager face')
    return threshold, margin
