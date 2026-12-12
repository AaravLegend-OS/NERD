"""Standard da65 LABEL definitions for NES/2A03 hardware registers.

Kept as a plain string constant (rather than a bundled .info file) so it
always loads correctly whether NERD is run from source or installed via
pip, with no package-data configuration to get wrong.
"""

NES_STANDARD_LABELS = """\
# PPU Registers
LABEL { NAME "PPUCTRL";   ADDR $2000; };
LABEL { NAME "PPUMASK";   ADDR $2001; };
LABEL { NAME "PPUSTATUS"; ADDR $2002; };
LABEL { NAME "OAMADDR";   ADDR $2003; };
LABEL { NAME "OAMDATA";   ADDR $2004; };
LABEL { NAME "PPUSCROLL"; ADDR $2005; };
LABEL { NAME "PPUADDR";   ADDR $2006; };
LABEL { NAME "PPUDATA";   ADDR $2007; };

# APU and I/O Registers
LABEL { NAME "SQ1_VOL";    ADDR $4000; };
LABEL { NAME "SQ1_SWEEP";  ADDR $4001; };
LABEL { NAME "SQ1_LO";     ADDR $4002; };
LABEL { NAME "SQ1_HI";     ADDR $4003; };
LABEL { NAME "SQ2_VOL";    ADDR $4004; };
LABEL { NAME "SQ2_SWEEP";  ADDR $4005; };
LABEL { NAME "SQ2_LO";     ADDR $4006; };
LABEL { NAME "SQ2_HI";     ADDR $4007; };
LABEL { NAME "TRI_LINEAR"; ADDR $4008; };
LABEL { NAME "TRI_LO";     ADDR $400A; };
LABEL { NAME "TRI_HI";     ADDR $400B; };
LABEL { NAME "NOISE_VOL";  ADDR $400C; };
LABEL { NAME "NOISE_LO";   ADDR $400E; };
LABEL { NAME "NOISE_HI";   ADDR $400F; };
LABEL { NAME "DMC_FREQ";   ADDR $4010; };
LABEL { NAME "DMC_RAW";    ADDR $4011; };
LABEL { NAME "DMC_START";  ADDR $4012; };
LABEL { NAME "DMC_LEN";    ADDR $4013; };
LABEL { NAME "OAMDMA";     ADDR $4014; };
LABEL { NAME "SND_CHN";    ADDR $4015; };
LABEL { NAME "JOY1";       ADDR $4016; };
LABEL { NAME "JOY2";       ADDR $4017; };

# Hardware Interrupt Vectors
LABEL { NAME "NMI_Vector";   ADDR $FFFA; };
LABEL { NAME "RESET_Vector"; ADDR $FFFC; };
LABEL { NAME "IRQ_Vector";   ADDR $FFFE; };
"""
