"""Physical PRG-ROM bank to CPU-window mappings for MMC1 and MMC3.

The functions enumerate *possible* physical-bank/CPU-window placements. They
are not a claim that all banks are simultaneously visible: MMC1/MMC3 change
these mappings at runtime.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class BankWindow:
    cpu_start: int
    cpu_end: int
    bank: int
    bank_offset: int = 0

    @property
    def size(self) -> int:
        return self.cpu_end - self.cpu_start + 1


def mmc3_windows(
    prg_size: int, *, bank_select: int = 0, bank6: int = 0, bank7: int = 1
) -> list[BankWindow]:
    """Return one MMC3 register-state mapping (four 8 KiB CPU windows)."""
    bank_size = 0x2000
    count = prg_size // bank_size
    if count < 2 or prg_size % bank_size:
        raise ValueError("MMC3 PRG-ROM must contain complete 8 KiB banks (at least two)")
    b6, b7 = bank6 % count, bank7 % count
    last, second_last = count - 1, count - 2
    banks = ([second_last, b7, b6, last] if bank_select & 0x40
             else [b6, b7, second_last, last])
    return [BankWindow(0x8000 + slot * bank_size,
                       0x8000 + (slot + 1) * bank_size - 1, bank)
            for slot, bank in enumerate(banks)]


def all_mmc3_windows(prg_size: int) -> list[BankWindow]:
    """Enumerate every legal bank placement in MMC3's $8000-$E000 slots.

    R6 and R7 are six-bit bank registers. The two fixed slots are always the
    last and second-last 8 KiB banks. Each switchable physical bank can occupy
    $8000/$C000 (R6) or $A000 (R7), depending on PRG mode.
    """
    bank_size = 0x2000
    count = prg_size // bank_size
    if count < 2 or prg_size % bank_size:
        raise ValueError("MMC3 PRG-ROM must contain complete 8 KiB banks (at least two)")
    last, second_last = count - 1, count - 2
    placements: set[BankWindow] = set()
    for bank in range(count):
        # R6: either $8000 or $C000; R7: always $A000.
        placements.add(BankWindow(0x8000, 0x9FFF, bank))
        placements.add(BankWindow(0xC000, 0xDFFF, bank))
        placements.add(BankWindow(0xA000, 0xBFFF, bank))
    placements.add(BankWindow(0xC000, 0xDFFF, second_last))
    placements.add(BankWindow(0xE000, 0xFFFF, last))
    return sorted(placements)


def mmc1_windows(prg_size: int, *, control: int = 0x0C, prg_bank: int = 0, prg_bank_high: int = 0) -> list[BankWindow]:
    """Return the two 16 KiB CPU windows for an MMC1 register state."""
    bank_size = 0x4000
    count = prg_size // bank_size
    if count < 2 or prg_size % bank_size:
        raise ValueError("MMC1 PRG-ROM must contain complete 16 KiB banks (at least two)")
    mode = (control >> 2) & 3
    # Some MMC1 boards (notably SUROM) use a CHR register bit as an outer
    # PRG bank bit, extending the 4-bit PRG register to 512 KiB. The fixed
    # bank in modes 2/3 is relative to that selected 256 KiB outer region.
    outer_base = ((prg_bank_high & 1) * 16) if count > 16 else 0
    inner = prg_bank & 0x0F
    if mode in (0, 1):
        first = outer_base + (inner & 0x0E)
        banks = [first % count, (first + 1) % count]
    elif mode == 2:
        banks = [outer_base % count, (outer_base + inner) % count]
    else:
        banks = [(outer_base + inner) % count, (outer_base + 15) % count]
    return [BankWindow(0x8000, 0xBFFF, banks[0]),
            BankWindow(0xC000, 0xFFFF, banks[1])]


def all_mmc1_windows(prg_size: int) -> list[BankWindow]:
    """Enumerate all physical-bank placements in MMC1's 16 KiB windows."""
    count = prg_size // 0x4000
    if count < 2 or prg_size % 0x4000:
        raise ValueError("MMC1 PRG-ROM must contain complete 16 KiB banks (at least two)")
    placements: set[BankWindow] = set()
    outer_bits = 2 if count > 16 else 1
    for mode in range(4):
        control = (mode << 2) | 0x0C
        for high in range(outer_bits):
            for selected in range(min(16, count)):
                for window in mmc1_windows(prg_size, control=control, prg_bank=selected, prg_bank_high=high):
                    placements.add(window)
    return sorted(placements)


def mapper_name(mapper: int) -> str:
    return {1: "MMC1", 4: "MMC3"}.get(mapper, f"Mapper {mapper}")
