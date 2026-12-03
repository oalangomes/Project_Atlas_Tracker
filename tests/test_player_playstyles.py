"""FC26 masks, source absence, hidden traits and bounded binary reads."""
import unittest
from struct import pack_into

from atlas.fc26_save_playstyles import FIELDS, IDENTITY_FIELDS, read_saved_playstyles
from atlas.player_playstyles import compare_playstyles, decode_playstyles


def binary_save(rows, include_identity=False):
    definitions = FIELDS | IDENTITY_FIELDS if include_identity else FIELDS
    fields = list(definitions)
    stride = max(16, (sum(width for _, width in definitions.values()) + 7) // 8)
    table = bytearray(36 + len(fields) * 16 + len(rows) * stride)
    pack_into('<I', table, 4, stride)
    pack_into('<H', table, 18, len(rows))
    table[24] = len(fields)
    bit = 0
    for i, field in enumerate(fields):
        width = definitions[field][1]
        pack_into('<II4sI', table, 36 + i * 16, 3, bit, field.encode(), width)
        bit += width
    for i, row in enumerate(rows):
        value, bit = 0, 0
        for field in fields:
            value |= row.get(definitions[field][0], 0) << bit
            bit += definitions[field][1]
        start = 36 + len(fields) * 16 + i * stride
        table[start:start + stride] = value.to_bytes(stride, 'little')
    db = bytearray(36) + table
    db[:8] = b'DB\0\x08\0\0\0\0'
    pack_into('<I', db, 8, len(db))
    pack_into('<I', db, 16, 1)
    db[24:28] = b'CZUM'
    return b'FBCHUNKS' + bytes(db)


class PlayStyleTests(unittest.TestCase):
    def test_regular_plus_goalkeepers_and_hidden_traits_are_separate(self):
        value = decode_playstyles({'trait1': '65', 'trait2': str(2 | 64 | 8192),
                                  'icontrait1': str(1 << 29), 'icontrait2': '16'})
        self.assertEqual(value['regular']['items'], ['Finesse Shot', 'Low Driven Shot', 'GK Footwork'])
        self.assertEqual(value['plus']['items'], ['Enforcer+', 'GK Far Reach+'])
        self.assertEqual(value['regular']['excludedBits'], 64 | 8192)

    def test_absence_partial_and_observed_zero_are_distinct(self):
        self.assertEqual(decode_playstyles({})['regular']['state'], 'absent')
        self.assertEqual(decode_playstyles({'trait1': 0})['regular']['state'], 'partial')
        result = decode_playstyles({'trait1': 0, 'trait2': 0})
        self.assertEqual(result['regular']['state'], 'recorded')
        self.assertEqual(result['regular']['items'], [])
        self.assertEqual(result['plus']['state'], 'absent')

    def test_invalid_masks_are_not_zero_or_wrapped_bits(self):
        for bad in (-1, True, 1.5, '1.0', '1e3', str(1 << 30), '9' * 5000):
            self.assertEqual(decode_playstyles({'trait1': bad})['regular']['state'], 'absent')

    def test_gains_losses_and_promotion_to_plus_require_complete_observations(self):
        before = {'trait1': 1, 'trait2': 0, 'icontrait1': 0, 'icontrait2': 0}
        after = {'trait1': 64, 'trait2': 0, 'icontrait1': 1, 'icontrait2': 0}
        value = compare_playstyles(before, after, True)
        self.assertEqual(value['regular']['removed'], ['Finesse Shot'])
        self.assertEqual(value['regular']['added'], ['Low Driven Shot'])
        self.assertEqual(value['plus']['added'], ['Finesse Shot+'])
        for initial, current, comparable in (({}, after, True), (before, {}, True), (before, after, False)):
            self.assertIsNone(compare_playstyles(initial, current, comparable)['regular']['added'])

    def test_binary_ids_and_masks_are_lossless_and_invalid_layouts_fail_closed(self):
        save = binary_save([{'player_id': 231747, 'trait1': 65, 'trait2': 256, 'icontrait1': 1}])
        row = read_saved_playstyles(save)[0]
        self.assertEqual(row['player_id'], 231747)
        self.assertEqual(row['trait2'], 256)
        self.assertEqual(row['playStyles']['regular']['items'], ['Finesse Shot', 'Low Driven Shot'])
        for invalid in (save[:-1], b'BAD' + save, save + save[8:],
                        save.replace(b'juxV', b'bad!'),
                        binary_save([{'player_id': 7}, {'player_id': 7}])):
            self.assertIsNone(read_saved_playstyles(invalid))


if __name__ == '__main__':
    unittest.main()
