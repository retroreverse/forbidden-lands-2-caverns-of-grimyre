"""Regression checks for rebuild-safe C naming and compiler identifier limits."""
import unittest
import verify_humanized as verify
from verify_humanized import names


class NamingTests(unittest.TestCase):
    def test_literal_and_comment_bytes_survive(self):
        old = 'sub_2_37e5'
        protected = '"' + old + '\\n\\\"" /* ' + old + ' */ // ' + old + '\n'
        self.assertEqual(names.rename_c(protected + old + '();'), protected + names.SYMBOLS[old] + '();')

    def test_character_literal_survives(self):
        self.assertEqual(names.rename_c("'x' '\\\'' '\\\\'"), "'x' '\\\'' '\\\\'")

    def test_every_name_fits_borland(self):
        values = list(names.SYMBOLS.values())
        self.assertEqual(len(values), len(set(v[:31] for v in values)))
        self.assertTrue(all(len(v) <= 31 for v in values))

    def test_generated_source_contract(self):
        verify.audit_sources()


if __name__ == '__main__':
    unittest.main()
