"""Small official-opcode 6502 decoder and NESASM-compatible listing writer.

It deliberately leaves undocumented opcodes as .db. CDL marks are physical
PRG offsets; callers supply code offsets after applying the ROM's bank map.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

# opcode -> (mnemonic, addressing mode, length)
_ROWS = {
0x00:('BRK','imp',1),0x01:('ORA','izx',2),0x05:('ORA','zp',2),0x06:('ASL','zp',2),0x08:('PHP','imp',1),0x09:('ORA','imm',2),0x0A:('ASL','acc',1),0x0D:('ORA','abs',3),0x0E:('ASL','abs',3),
0x10:('BPL','rel',2),0x11:('ORA','izy',2),0x15:('ORA','zpx',2),0x16:('ASL','zpx',2),0x18:('CLC','imp',1),0x19:('ORA','aby',3),0x1D:('ORA','abx',3),0x1E:('ASL','abx',3),
0x20:('JSR','abs',3),0x21:('AND','izx',2),0x24:('BIT','zp',2),0x25:('AND','zp',2),0x26:('ROL','zp',2),0x28:('PLP','imp',1),0x29:('AND','imm',2),0x2A:('ROL','acc',1),0x2C:('BIT','abs',3),0x2D:('AND','abs',3),0x2E:('ROL','abs',3),
0x30:('BMI','rel',2),0x31:('AND','izy',2),0x35:('AND','zpx',2),0x36:('ROL','zpx',2),0x38:('SEC','imp',1),0x39:('AND','aby',3),0x3D:('AND','abx',3),0x3E:('ROL','abx',3),
0x40:('RTI','imp',1),0x41:('EOR','izx',2),0x45:('EOR','zp',2),0x46:('LSR','zp',2),0x48:('PHA','imp',1),0x49:('EOR','imm',2),0x4A:('LSR','acc',1),0x4C:('JMP','abs',3),0x4D:('EOR','abs',3),0x4E:('LSR','abs',3),
0x50:('BVC','rel',2),0x51:('EOR','izy',2),0x55:('EOR','zpx',2),0x56:('LSR','zpx',2),0x58:('CLI','imp',1),0x59:('EOR','aby',3),0x5D:('EOR','abx',3),0x5E:('LSR','abx',3),
0x60:('RTS','imp',1),0x61:('ADC','izx',2),0x65:('ADC','zp',2),0x66:('ROR','zp',2),0x68:('PLA','imp',1),0x69:('ADC','imm',2),0x6A:('ROR','acc',1),0x6C:('JMP','ind',3),0x6D:('ADC','abs',3),0x6E:('ROR','abs',3),
0x70:('BVS','rel',2),0x71:('ADC','izy',2),0x75:('ADC','zpx',2),0x76:('ROR','zpx',2),0x78:('SEI','imp',1),0x79:('ADC','aby',3),0x7D:('ADC','abx',3),0x7E:('ROR','abx',3),
0x81:('STA','izx',2),0x84:('STY','zp',2),0x85:('STA','zp',2),0x86:('STX','zp',2),0x88:('DEY','imp',1),0x8A:('TXA','imp',1),0x8C:('STY','abs',3),0x8D:('STA','abs',3),0x8E:('STX','abs',3),
0x90:('BCC','rel',2),0x91:('STA','izy',2),0x94:('STY','zpx',2),0x95:('STA','zpx',2),0x96:('STX','zpy',2),0x98:('TYA','imp',1),0x99:('STA','aby',3),0x9A:('TXS','imp',1),0x9D:('STA','abx',3),
0xA0:('LDY','imm',2),0xA1:('LDA','izx',2),0xA2:('LDX','imm',2),0xA4:('LDY','zp',2),0xA5:('LDA','zp',2),0xA6:('LDX','zp',2),0xA8:('TAY','imp',1),0xA9:('LDA','imm',2),0xAA:('TAX','imp',1),0xAC:('LDY','abs',3),0xAD:('LDA','abs',3),0xAE:('LDX','abs',3),
0xB0:('BCS','rel',2),0xB1:('LDA','izy',2),0xB4:('LDY','zpx',2),0xB5:('LDA','zpx',2),0xB6:('LDX','zpy',2),0xB8:('CLV','imp',1),0xB9:('LDA','aby',3),0xBA:('TSX','imp',1),0xBC:('LDY','abx',3),0xBD:('LDA','abx',3),0xBE:('LDX','aby',3),
0xC0:('CPY','imm',2),0xC1:('CMP','izx',2),0xC4:('CPY','zp',2),0xC5:('CMP','zp',2),0xC6:('DEC','zp',2),0xC8:('INY','imp',1),0xC9:('CMP','imm',2),0xCA:('DEX','imp',1),0xCC:('CPY','abs',3),0xCD:('CMP','abs',3),0xCE:('DEC','abs',3),
0xD0:('BNE','rel',2),0xD1:('CMP','izy',2),0xD5:('CMP','zpx',2),0xD6:('DEC','zpx',2),0xD8:('CLD','imp',1),0xD9:('CMP','aby',3),0xDD:('CMP','abx',3),0xDE:('DEC','abx',3),
0xE0:('CPX','imm',2),0xE1:('SBC','izx',2),0xE4:('CPX','zp',2),0xE5:('SBC','zp',2),0xE6:('INC','zp',2),0xE8:('INX','imp',1),0xE9:('SBC','imm',2),0xEA:('NOP','imp',1),0xEC:('CPX','abs',3),0xED:('SBC','abs',3),0xEE:('INC','abs',3),
0xF0:('BEQ','rel',2),0xF1:('SBC','izy',2),0xF5:('SBC','zpx',2),0xF6:('INC','zpx',2),0xF8:('SED','imp',1),0xF9:('SBC','aby',3),0xFD:('SBC','abx',3),0xFE:('INC','abx',3),
}

@dataclass(frozen=True)
class Instruction:
    offset:int; address:int; opcode:int; raw:bytes; text:str; target:int|None=None


def decode_one(data:bytes, offset:int, address:int)->Instruction:
    op=data[offset]; row=_ROWS.get(op)
    if row is None:
        return Instruction(offset,address,op,data[offset:offset+1],f".BYTE ${op:02X}")
    m,mode,n=row; raw=data[offset:offset+n]
    if len(raw)!=n:
        return Instruction(offset,address,op,data[offset:],".BYTE "+", ".join(f"${b:02X}" for b in data[offset:]))
    lo=raw[1] if n>1 else 0; word=(raw[1]|raw[2]<<8) if n>2 else 0; target=None
    fmt={
      'imp':'','acc':' A','imm':f' #${lo:02X}','zp':f' ${lo:02X}','zpx':f' ${lo:02X},X','zpy':f' ${lo:02X},Y',
      'abs':f' ${word:04X}','abx':f' ${word:04X},X','aby':f' ${word:04X},Y','ind':f' [${word:04X}]',
      'izx':f' [${lo:02X},X]','izy':f' [${lo:02X}],Y'}
    if mode=='rel':
        target=(address+2+(lo if lo<128 else lo-256))&0xffff; operand=f' ${target:04X}'
    else: operand=fmt[mode]
    if mode in ('abs','abx','aby') and m in ('JSR','JMP'):
        target=word
    return Instruction(offset,address,op,raw,m+operand,target)


def disassemble_cdl_bank(
    bank: bytes,
    cpu_start: int,
    physical_start: int,
    cdl: bytes | None = None,
) -> list[Instruction]:
    """Decode official 6502 instructions using physical-offset CDL marks.

    CDL bit 0 marks code. An instruction is decoded only when every byte in
    its encoding is marked as code; otherwise bytes remain .db. Without a CDL
    the function deliberately preserves bytes instead of guessing code/data.
    """
    out: list[Instruction] = []
    i = 0
    while i < len(bank):
        marked = cdl is not None and physical_start + i < len(cdl) and bool(cdl[physical_start + i] & 1)
        if not marked:
            out.append(Instruction(i, cpu_start + i, bank[i], bank[i:i + 1], f".BYTE ${bank[i]:02X}"))
            i += 1
            continue
        ins = decode_one(bank, i, cpu_start + i)
        fully_marked = (
            cdl is not None
            and len(ins.raw) > 1
            and physical_start + i + len(ins.raw) <= len(cdl)
            and all(cdl[physical_start + j] & 1 for j in range(i, i + len(ins.raw)))
        )
        if len(ins.raw) > 1 and not fully_marked:
            out.append(Instruction(i, cpu_start + i, bank[i], bank[i:i + 1], f".BYTE ${bank[i]:02X}"))
            i += 1
            continue
        out.append(ins)
        i += len(ins.raw)
    return out


def write_nesasm_listing(
    instructions: list[Instruction],
    path: Path,
    *,
    bank: int,
    cpu_start: int,
    mapper: str = "",
    slot: int | None = None,
) -> None:
    """Write a bank/window-scoped NESASM listing with safe local references.

    References are converted to labels only when their destination is present
    in this exact physical-bank/CPU-window listing. Cross-bank references stay
    numeric because their meaning depends on the mapper's runtime registers.
    """
    view = f"bank{bank:03d}_slot{slot if slot is not None else cpu_start:04X}"
    lines = [
        f"; NERD {mapper} physical PRG bank {bank}, CPU window ${cpu_start:04X}.",
        "; NESASM syntax: .ORG, .BYTE, labels, and standard 6502 mnemonics.",
        "; Bank-qualified labels are local to this physical-bank mapping view.",
        f"    .ORG ${cpu_start:04X}",
    ]
    addresses = {ins.address for ins in instructions}
    targets = {
        ins.target for ins in instructions
        if ins.target is not None and ins.target in addresses
    }
    labels = {a: f"{view}_loc_{a:04X}" for a in sorted(targets)}
    for ins in instructions:
        if ins.address in labels:
            lines.append(labels[ins.address])
        raw_hex = " ".join(f"{b:02X}" for b in ins.raw)
        lines.append(f"; PRG+${ins.offset:06X} CPU=${ins.address:04X} BYTES={raw_hex}")
        text = ins.text
        mnemonic = text.split(" ", 1)[0]
        if ins.target in labels and mnemonic in ("BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ", "JMP", "JSR"):
            text = mnemonic + " " + labels[ins.target]
        lines.append("    " + text)
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
