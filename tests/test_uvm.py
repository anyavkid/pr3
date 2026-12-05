import unittest
from src.uvm import (Instruction, VMError, assemble, byte_swap,
                     encode_instruction, execute, parse_source)

class EncodingTests(unittest.TestCase):
    def test_load_spec(self):
        self.assertEqual(encode_instruction(Instruction("load", 21, 198, 271)),
                         bytes.fromhex("95 31 00 78 08 00 00 00"))
    def test_read_spec(self):
        self.assertEqual(encode_instruction(Instruction("read", 26, 710, 294)),
                         bytes.fromhex("9A B1 00 30 09 00"))
    def test_write_spec(self):
        self.assertEqual(encode_instruction(Instruction("write", 9, 459, 984)),
                         bytes.fromhex("C9 72 00 C0 1E 00"))
    def test_bswap_spec(self):
        self.assertEqual(encode_instruction(Instruction("bswap", 48, 847, 177)),
                         bytes.fromhex("F0 D3 00 88 05 00"))
    def test_parser(self):
        self.assertEqual(len(parse_source("load(1, 2)\nread(1, 2)")), 2)

class ExecutionTests(unittest.TestCase):
    def test_read_and_indirect_write(self):
        source = ("load(10, 123)\nload(20, 30)\n"
                  "read(10, 11)\nwrite(11, 20)")
        _, binary = assemble(source)
        memory = execute(binary, 10, 30)
        self.assertEqual(memory[11], 123)
        self.assertEqual(memory[30], 123)
    def test_bswap_value(self):
        self.assertEqual(byte_swap(0x0102030405060708), 0x0807060504030201)
    def test_bswap_command(self):
        _, binary = assemble("load(100, 16909060)\nbswap(101, 100)")
        self.assertEqual(execute(binary, 101, 101)[101], 0x0403020100000000)
    def test_bad_statement(self):
        with self.assertRaises(VMError):
            parse_source("bad(1, 2)")

if __name__ == "__main__":
    unittest.main()
