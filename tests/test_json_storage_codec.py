import hashlib
import json
import struct
import unittest
from unittest.mock import patch
import zlib

from atlas.json_storage_codec import (
    MAGIC, MAX_RAW_BYTES, JsonStorageCodecError, load_json_payload, pack_json_text, unpack_json_text,
)


class JsonStorageCodecTests(unittest.TestCase):
    def test_exact_text_round_trip_including_unicode_whitespace_and_empty_text(self):
        for text in ('', '{}', ' { "nome": "João ⚽", "n": null, "zero": 0 }\r\n',
                     '[0,false,null,"\\u00e3"]', '"text"', 'null'):
            with self.subTest(text=text):
                packed = pack_json_text(text)
                self.assertTrue(packed.startswith(MAGIC))
                self.assertEqual(unpack_json_text(packed), text)
                self.assertEqual(unpack_json_text(memoryview(packed)), text)
                self.assertEqual(unpack_json_text(bytearray(packed)), text)
                self.assertEqual(unpack_json_text(text), text)

    def test_mixed_legacy_text_and_envelopes_produce_the_same_json_values(self):
        for text in ('{}', '{"value":0,"flag":false,"missing":null}', '[1,2]', '"value"', 'null'):
            self.assertEqual(load_json_payload(text), json.loads(text))
            self.assertEqual(load_json_payload(pack_json_text(text)), json.loads(text))
        self.assertEqual(load_json_payload(None), {})
        self.assertEqual(load_json_payload(''), {})
        with self.assertRaises(json.JSONDecodeError):
            load_json_payload('not json')

    def test_invalid_blobs_versions_sizes_trailing_data_and_checksum_fail_explicitly(self):
        original = pack_json_text('{"value":1}')
        checksum = bytearray(original); checksum[8] ^= 1
        oversize = bytearray(original); oversize[4:8] = (MAX_RAW_BYTES + 1).to_bytes(4,'big')
        corpus = (b'', b'{}', zlib.compress(b'{}'), original[:20], original[:-1],
                  original + b'extra', original + original, b'XYZ\x01' + original[4:],
                  b'ATJ\x02' + original[4:], bytes(checksum), bytes(oversize))
        for blob in corpus:
            with self.subTest(blob=blob[:8]):
                with self.assertRaises(JsonStorageCodecError):
                    unpack_json_text(blob)
                with self.assertRaises(JsonStorageCodecError):
                    load_json_payload(blob)

    def test_declared_size_limits_expansion_and_utf8_is_validated(self):
        raw = b'x' * 4096
        undersized = struct.pack('>4sI32s', MAGIC, 1, hashlib.sha256(raw).digest()) + zlib.compress(raw)
        with self.assertRaises(JsonStorageCodecError):
            unpack_json_text(undersized)
        invalid_utf8 = b'\xff'
        blob = struct.pack('>4sI32s', MAGIC, 1, hashlib.sha256(invalid_utf8).digest()) + zlib.compress(invalid_utf8)
        with self.assertRaisesRegex(JsonStorageCodecError, 'UTF-8'):
            unpack_json_text(blob)
        with patch('atlas.json_storage_codec.MAX_RAW_BYTES', 16):
            with self.assertRaises(JsonStorageCodecError):
                pack_json_text('⚽' * 6)  # limit is UTF-8 bytes, not characters
        with self.assertRaises(TypeError):
            pack_json_text(b'{}')

    def test_binary_errors_escape_legacy_fallback_and_bad_json_is_not_empty_history(self):
        def legacy_fallback(value):
            try:
                return load_json_payload(value)
            except (TypeError, ValueError):
                return {}
        for blob in (b'', pack_json_text(''), pack_json_text('not json')):
            with self.assertRaises(JsonStorageCodecError):
                legacy_fallback(blob)


if __name__ == '__main__':
    unittest.main()
