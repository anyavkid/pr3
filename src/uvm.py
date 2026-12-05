"""Assembler and interpreter for educational VM, variant 9."""
from __future__ import annotations
import argparse
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path

OPCODES = {"load": 21, "read": 26, "write": 9, "bswap": 48}
LAYOUTS = {"load": (6, 21, 30, 8), "read": (6, 21, 21, 6),
           "write": (6, 21, 21, 6), "bswap": (6, 21, 21, 6)}
MEMORY_SIZE = 1 << 21
UINT64_MASK = (1 << 64) - 1

class VMError(Exception):
    """Invalid assembly or virtual-machine execution."""

@dataclass(frozen=True)
class Instruction:
    """Decoded instruction and its three specification fields."""
    operation: str
    a: int
    b: int
    c: int

    def as_dict(self):
        """Return a readable intermediate representation."""
        return {"operation": self.operation, "A": self.a,
                "B": self.b, "C": self.c}

def check_field(value, width, name):
    """Validate an unsigned bit field."""
    if value < 0 or value >= (1 << width):
        raise VMError(f"{name}={value} does not fit in {width} bits")

def make_instruction(operation, b, c):
    """Build an instruction after checking its field widths."""
    if operation not in OPCODES:
        raise VMError(f"Unknown operation: {operation}")
    aw, bw, cw, _ = LAYOUTS[operation]
    a = OPCODES[operation]
    for value, width, name in ((a, aw, "A"), (b, bw, "B"), (c, cw, "C")):
        check_field(value, width, name)
    return Instruction(operation, a, b, c)

def parse_source(source):
    """Parse algebraic statements such as load(12, 345)."""
    result = []
    pattern = re.compile(
        r"^(load|read|write|bswap)\s*"
        r"\(\s*(\d+)\s*,\s*(\d+)\s*\)\s*;?$"
    )
    for number, line in enumerate(source.splitlines(), 1):
        content = line.split(";", 1)[0].strip()
        if not content:
            continue
        match = pattern.fullmatch(content)
        if not match:
            raise VMError(f"Line {number}: invalid statement: {line}")
        operation, b_text, c_text = match.groups()
        result.append(make_instruction(operation, int(b_text), int(c_text)))
    return result

def encode_instruction(item):
    """Pack A, B and C into the specified little-endian byte sequence."""
    aw, bw, cw, size = LAYOUTS[item.operation]
    packed = item.a | (item.b << aw) | (item.c << (aw + bw))
    if packed >= (1 << (size * 8)):
        raise VMError("Instruction fields exceed encoded size")
    return packed.to_bytes(size, "little")

def decode_instruction(data, offset=0):
    """Decode one instruction and return (instruction, byte_size)."""
    if offset >= len(data):
        raise VMError("Unexpected end of program")
    opcode = data[offset] & 0x3F
    operation = next((name for name, code in OPCODES.items()
                      if code == opcode), None)
    if operation is None:
        raise VMError(f"Unknown opcode {opcode} at byte {offset}")
    aw, bw, cw, size = LAYOUTS[operation]
    chunk = data[offset:offset + size]
    if len(chunk) != size:
        raise VMError(f"Truncated {operation} instruction at byte {offset}")
    packed = int.from_bytes(chunk, "little")
    a = packed & ((1 << aw) - 1)
    b = (packed >> aw) & ((1 << bw) - 1)
    c = (packed >> (aw + bw)) & ((1 << cw) - 1)
    if a != OPCODES[operation] or packed >> (aw + bw + cw):
        raise VMError(f"Invalid or non-zero reserved bits at byte {offset}")
    return Instruction(operation, a, b, c), size

def assemble(source):
    """Translate source text into intermediate and binary forms."""
    instructions = parse_source(source)
    return instructions, b"".join(map(encode_instruction, instructions))

def byte_swap(value):
    """Reverse the byte order of an unsigned 64-bit value."""
    value &= UINT64_MASK
    return int.from_bytes(value.to_bytes(8, "little"), "big")

def execute(binary, start, end):
    """Execute instructions in order and return the requested memory range."""
    if start < 0 or end < start or end >= MEMORY_SIZE:
        raise VMError("Invalid memory dump range")
    memory = [0] * MEMORY_SIZE
    offset = 0
    while offset < len(binary):
        item, size = decode_instruction(binary, offset)
        if item.operation == "load":
            memory[item.b] = item.c
        elif item.operation == "read":
            memory[item.c] = memory[item.b]
        elif item.operation == "write":
            destination = memory[item.c]
            if destination >= MEMORY_SIZE:
                raise VMError(f"Indirect destination {destination} is invalid")
            memory[destination] = memory[item.b]
        else:
            memory[item.b] = byte_swap(memory[item.c])
        offset += size
    return {address: memory[address] for address in range(start, end + 1)}

def write_dump(path, memory):
    """Save memory values as a CSV file."""
    with Path(path).open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(["address", "value"])
        writer.writerows(memory.items())

def main():
    """Parse CLI arguments and run assembler or interpreter."""
    parser = argparse.ArgumentParser(description="UVM variant 9")
    commands = parser.add_subparsers(dest="command", required=True)
    asm = commands.add_parser("assemble", help="assemble source file")
    asm.add_argument("source")
    asm.add_argument("output")
    asm.add_argument("-t", "--test", action="store_true")
    run = commands.add_parser("run", help="execute binary file")
    run.add_argument("binary")
    run.add_argument("dump")
    run.add_argument("start", type=int)
    run.add_argument("end", type=int)
    args = parser.parse_args()
    try:
        if args.command == "assemble":
            source = Path(args.source).read_text(encoding="utf-8")
            instructions, binary = assemble(source)
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_bytes(binary)
            if args.test:
                for item in instructions:
                    print(
                        f"{item.operation}: A={item.a}, "
                        f"B={item.b}, C={item.c}"
                    )
                print("Bytes:", " ".join(f"0x{x:02X}" for x in binary))
            print(f"Binary size: {len(binary)} bytes")
        else:
            binary = Path(args.binary).read_bytes()
            memory = execute(binary, args.start, args.end)
            write_dump(args.dump, memory)
            print(f"Memory dump written: {args.dump}")
    except (OSError, VMError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
