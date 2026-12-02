import struct,hashlib
PAYLOAD_BASE=0x25c
def complement_sum(data):
    return (~sum(data)) & 0xffffffff

def parse_sections(data):
    if len(data) < PAYLOAD_BASE or struct.unpack_from('<I', data)[0] != 3:
        raise ValueError('Not this inspected type-3 container')
    entries = []
    for label, offset_field, length_field, checksum_field, inverted in (
        ('main', 0x23c, 0x240, 0x20c, True),
        ('trailing_1', 0x244, 0x248, 0x24c, False),
        ('trailing_2', 0x250, 0x254, 0x258, False),
    ):
        relative, length, checksum = [struct.unpack_from('<I', data, p)[0]
                                      for p in (offset_field, length_field, checksum_field)]
        start = PAYLOAD_BASE+relative
        if not length or start < PAYLOAD_BASE or start+length > len(data):
            raise ValueError(f'Out of bounds: {label}')
        disk_bytes = data[start:start+length]
        decoded = bytes(x ^ 255 for x in disk_bytes) if inverted else disk_bytes
        entries.append({'name': label, 'offset': start, 'length': length,
                        'checksum_field': checksum_field, 'stored_checksum': checksum,
                        'calculated_checksum': complement_sum(decoded),
                        'checksum_valid': checksum == complement_sum(decoded),
                        'inverted': inverted, 'decoded_sha256': hashlib.sha256(decoded).hexdigest(),
                        'data': decoded})
    for left, right in zip(entries, entries[1:]):
        if left['offset']+left['length'] != right['offset']:
            raise ValueError('Unexpected section gap/overlap in this W3 file')
    if entries[-1]['offset']+entries[-1]['length'] != len(data):
        raise ValueError('Unexpected trailing data')
    return entries
