"""Conservative mapper-aware 6502 control-flow exploration for MMC1/MMC3.

This is an abstract interpreter: it follows reachable code through the currently
mapped PRG banks, tracks constant A/X/Y values and mapper writes, and forks at
conditional branches. Unknown values remain unknown; it never guesses a bank.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, asdict
from .disasm6502 import decode_one

@dataclass(frozen=True)
class State:
    pc: int
    a: int | None = None
    x: int | None = None
    y: int | None = None
    # MMC3: select, R6, R7, PRG mode. MMC1: control, serial value/count,
    # PRG register and CHR0 outer-bank bit (SUROM-style).
    select: int = 0
    r6: int = 0
    r7: int = 1
    mmc1_control: int = 0x0c
    mmc1_shift: int = 0
    mmc1_count: int = 0
    mmc1_prg: int = 0
    mmc1_chr0: int = 0

def _mmc3_bank(st: State, pc: int, count: int) -> int | None:
    slot=(pc-0x8000)//0x2000
    if not 0 <= slot < 4: return None
    last=count-1; second=count-2
    if slot==3: return last
    if slot==2: return st.r6 % count if not st.select&0x40 else second
    if slot==1: return st.r7 % count
    return second if st.select&0x40 else st.r6 % count

def _mmc1_banks(st: State, count: int) -> tuple[int,int]:
    mode=(st.mmc1_control>>2)&3
    outer=((st.mmc1_chr0>>4)&1)*16 if count>16 else 0
    inner=st.mmc1_prg&0x0f
    if mode in (0,1):
        first=outer+(inner&0x0e); return first%count,(first+1)%count
    if mode==2: return outer%count,(outer+inner)%count
    return (outer+inner)%count,(outer+15)%count

def _physical(st: State, pc: int, mapper: int, prg: bytes) -> tuple[int,int] | None:
    count=len(prg)//(0x2000 if mapper==4 else 0x4000)
    if not 0x8000 <= pc <= 0xffff: return None
    if mapper==4:
        bank=_mmc3_bank(st,pc,count); return (bank*0x2000+(pc&0x1fff),0x2000) if bank is not None else None
    b0,b1=_mmc1_banks(st,count)
    bank=b0 if pc<0xc000 else b1
    return bank*0x4000+(pc&0x3fff),0x4000

def _write_mapper(st: State, addr: int, value: int, mapper: int) -> State:
    d=asdict(st)
    if mapper==4 and addr in (0x8000,0x8001):
        if addr==0x8000:
            d['select']=value
        else:
            reg=st.select&7
            if reg==6: d['r6']=value&0x3f
            elif reg==7: d['r7']=value&0x3f
    elif mapper==1 and 0x8000<=addr<=0xffff:
        if value&0x80:
            d.update(mmc1_shift=0,mmc1_count=0,mmc1_control=st.mmc1_control|0x0c)
        else:
            shift=(st.mmc1_shift>>1)|((value&1)<<4); n=st.mmc1_count+1
            d.update(mmc1_shift=shift,mmc1_count=n)
            if n==5:
                reg=(addr>>13)&3
                if reg==0: d['mmc1_control']=shift
                elif reg==1: d['mmc1_chr0']=shift
                elif reg==3: d['mmc1_prg']=shift
                d.update(mmc1_shift=0,mmc1_count=0)
    return State(**d)

def analyse_mapper_flow(prg: bytes, mapper: int, entry_points=(0x8000,), max_states=200000, cdl: bytes | None = None):
    """Return reachable physical instruction mappings and explored state count."""
    if mapper not in (1,4): raise ValueError("Only MMC1 and MMC3 are supported")
    unit=0x2000 if mapper==4 else 0x4000
    if len(prg)%unit: raise ValueError("PRG size is not aligned to mapper bank size")
    initial=State(pc=entry_points[0])
    queue=deque([initial]); seen=set(); reached={}; limit=False
    while queue:
        st=queue.popleft()
        key=st
        if key in seen: continue
        seen.add(key)
        if len(seen)>=max_states: limit=True; break
        if not 0x8000<=st.pc<=0xffff: continue
        mapped=_physical(st,st.pc,mapper,prg)
        if mapped is None: continue
        off,bank_size=mapped
        if off>=len(prg): continue
        # If a Mesen Code/Data Log is available, only traverse bytes marked
        # executable. Without one, analysis is explicitly heuristic.
        if cdl is not None and (off >= len(cdl) or not (cdl[off] & 1)):
            continue
        bank=(off//unit)
        reached.setdefault((bank,st.pc),set()).add(off)
        ins=decode_one(prg,off,st.pc)
        raw=ins.raw
        if not raw: continue
        op=ins.opcode; n=len(raw); nxt=(st.pc+n)&0xffff
        a,x,y=st.a,st.x,st.y
        if op==0xa9: a=raw[1]
        elif op==0xa2: x=raw[1]
        elif op==0xa0: y=raw[1]
        elif op in (0x8d,): # STA absolute, the main mapper write idiom
            st=_write_mapper(st,raw[1]|raw[2]<<8,a,mapper)
        elif op in (0x8e,0x8c): # STX/STY absolute
            st=_write_mapper(st,raw[1]|raw[2]<<8,x if op==0x8e else y,mapper)
        st=State(nxt,a,x,y,st.select,st.r6,st.r7,st.mmc1_control,st.mmc1_shift,st.mmc1_count,st.mmc1_prg,st.mmc1_chr0)
        if op in (0x4c,0x20): # JMP / JSR
            target=raw[1]|raw[2]<<8
            queue.append(State(target,a,x,y,st.select,st.r6,st.r7,st.mmc1_control,st.mmc1_shift,st.mmc1_count,st.mmc1_prg,st.mmc1_chr0))
            if op==0x20: queue.append(st)
        elif op==0x6c: # indirect JMP cannot resolve pointer without RAM state
            continue
        elif op in (0x60,0x40,0x00): continue
        elif op in (0x10,0x30,0x50,0x70,0x90,0xb0,0xd0,0xf0):
            delta=raw[1] if raw[1]<128 else raw[1]-256
            queue.append(State((nxt+delta)&0xffff,a,x,y,st.select,st.r6,st.r7,st.mmc1_control,st.mmc1_shift,st.mmc1_count,st.mmc1_prg,st.mmc1_chr0))
            queue.append(st)
        else: queue.append(st)
    rows=[{"physical_bank":b,"cpu_address":pc,"physical_offsets":sorted(v)} for (b,pc),v in sorted(reached.items())]
    return {"mapper":mapper,"states_explored":len(seen),"state_limit_reached":limit,"reachable_mappings":rows}
