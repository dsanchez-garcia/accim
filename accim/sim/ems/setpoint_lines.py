# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Erl lines that set the adaptive setpoints (ACST and AHST) of each comfort standard (ComfStand)
and comfort mode (ComfMod), as in accim 0.x.

The key ``(ComfStand, None)`` holds the lines of a comfort standard whose lines do not depend on
the comfort mode, or that it uses for the comfort modes without their own key. The lines of every
combination are followed by :data:`ROUNDING`.

``CurrentTime`` is the end of the timestep: 24 in the last one of the day, for which the setpoints by
hour of 0 and of comfort mode 1 of 1 and 2 have no line (``CurrentTime < 24``). In it, the zone keeps
its own setpoints of the timestep before, which are those of the same hours of the night: its program
``RunACCIS_<zone>`` gives them back to ACST and AHST.
"""

from typing import Dict, Optional, Tuple, Union

__all__ = ['ROUNDING', 'SETPOINT_LINES']


def _lines(text: str) -> Tuple[str, ...]:
    return tuple(text.strip('\n').split('\n'))


#: Lines of each (ComfStand, ComfMod), or (ComfStand, None).
SETPOINT_LINES: Dict[Tuple[int, Optional[Union[int, float]]], Tuple[str, ...]] = {
    (0, None): _lines("""
if (ComfStand == 0) && (CurrentTime < 8)
set ACST = 27+ACSTtol
set AHST = 17+AHSTtol
elseif (ComfStand == 0) && (CurrentTime < 16)
set ACST = 25+ACSTtol
set AHST = 20+AHSTtol
elseif (ComfStand == 0) && (CurrentTime < 23)
set ACST = 25+ACSTtol
set AHST = 20+AHSTtol
elseif (ComfStand == 0) && (CurrentTime < 24)
set ACST = 27+ACSTtol
set AHST = 17+AHSTtol
endif
"""),
    (1, 0): _lines("""
if CoolingSeason == 1
if (CAT==1)
set ACST = 25.5+ACSTtol
elseif (CAT==2)
set ACST = 26+ACSTtol
elseif (CAT==3)
set ACST = 27+ACSTtol
endif
else
if (CAT==1)
set ACST = 25+ACSTtol
elseif (CAT==2)
set ACST = 25+ACSTtol
elseif (CAT==3)
set ACST = 25+ACSTtol
endif
endif
if CoolingSeason == 1
if (CAT==1)
set AHST = 23.5+AHSTtol
elseif (CAT==2)
set AHST = 23+AHSTtol
elseif (CAT==3)
set AHST = 22+AHSTtol
endif
else
if (CAT==1)
set AHST = 21+AHSTtol
elseif (CAT==2)
set AHST = 20+AHSTtol
elseif (CAT==3)
set AHST = 18+AHSTtol
endif
endif
"""),
    (1, 1): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.33+18.8+ACSToffset+ACSTtol
elseif CurrentTime < 7
set ACST = 27+ACSTtol
elseif CurrentTime < 15
set ACST = 50
elseif CurrentTime < 23
set ACST = 25+ACSTtol
elseif CurrentTime < 24
set ACST = 27+ACSTtol
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.33+18.8+AHSToffset+AHSTtol
elseif CurrentTime < 7
set AHST = 17+AHSTtol
elseif CurrentTime < 23
set AHST = 20+AHSTtol
elseif CurrentTime < 24
set AHST = 17+AHSTtol
endif
"""),
    (1, 2): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.33+18.8+ACSToffset+ACSTtol
elseif (RMOT < ACSTall) && (CAT==1)
set ACST = 25+ACSTtol
elseif (RMOT > ACSTaul) && (CAT==1)
set ACST = 25.5+ACSTtol
elseif (RMOT < ACSTall) && (CAT==2)
set ACST = 25+ACSTtol
elseif (RMOT > ACSTaul) && (CAT==2)
set ACST = 26+ACSTtol
elseif (RMOT < ACSTall) && (CAT==3)
set ACST = 25+ACSTtol
elseif (RMOT > ACSTaul) && (CAT==3)
set ACST = 27+ACSTtol
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.33+18.8+AHSToffset+AHSTtol
elseif (RMOT < AHSTall) && (CAT==1)
set AHST = 21+AHSTtol
elseif (RMOT > AHSTaul) && (CAT==1)
set AHST = 23.5+AHSTtol
elseif (RMOT < AHSTall) && (CAT==2)
set AHST = 20+AHSTtol
elseif (RMOT > AHSTaul) && (CAT==2)
set AHST = 23+AHSTtol
elseif (RMOT < AHSTall) && (CAT==3)
set AHST = 18+AHSTtol
elseif (RMOT > AHSTaul) && (CAT==3)
set AHST = 22+AHSTtol
endif
"""),
    (1, 3): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.33+18.8+ACSToffset+ACSTtol
elseif RMOT < ACSTall
set ACST = ACSTall*0.33+18.8+ACSToffset+ACSTtol
elseif RMOT > ACSTaul
set ACST = ACSTaul*0.33+18.8+ACSToffset+ACSTtol
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.33+18.8+AHSToffset+AHSTtol
elseif RMOT < AHSTall
set AHST = AHSTall*0.33+18.8+AHSToffset+AHSTtol
elseif RMOT > AHSTaul
set AHST = AHSTaul*0.33+18.8+AHSToffset+AHSTtol
endif
"""),
    (2, 0): _lines("""
if CoolingSeason == 1
if (CAT==80)
set ACST = 27+ACSTtol
elseif (CAT==90)
set ACST = 26+ACSTtol
endif
else
if (CAT==80)
set ACST = 25+ACSTtol
elseif (CAT==90)
set ACST = 24+ACSTtol
endif
endif
if CoolingSeason == 1
if (CAT==80)
set AHST = 22+AHSTtol
elseif (CAT==90)
set AHST = 23+AHSTtol
endif
else
if (CAT==80)
set AHST = 19+AHSTtol
elseif (CAT==90)
set AHST = 20+AHSTtol
endif
endif
"""),
    (2, 1): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.31+17.8+ACSToffset+ACSTtol
elseif CurrentTime < 7
set ACST = 27+ACSTtol
elseif CurrentTime < 15
set ACST = 50
elseif CurrentTime < 23
set ACST = 25+ACSTtol
elseif CurrentTime < 24
set ACST = 27+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.31+17.8+AHSToffset+AHSTtol
elseif CurrentTime < 7
set AHST = 17+AHSTtol
elseif CurrentTime < 23
set AHST = 20+AHSTtol
elseif CurrentTime < 24
set AHST = 17+AHSTtol
endif
"""),
    (2, 2): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.31+17.8+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 25+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 24+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.31+17.8+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 19+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (2, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.31+17.8+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.31+17.8+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.31+17.8+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.31+17.8+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.31+17.8+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.31+17.8+AHSToffset+AHSTtol
endif
"""),
    (3, 0): _lines("""
if (CAT==80)
set ACST = 28+ACSTtol
elseif (CAT==90)
set ACST = 27+ACSTtol
endif
if (CAT==80)
set AHST = 18+AHSTtol
elseif (CAT==90)
set AHST = 19+AHSTtol
endif
"""),
    (3, 1): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.48+14.4+ACSToffset+ACSTtol
elseif CAT==80
if RMOT < ACSTall
set ACST = 28+ACSTtol
elseif RMOT > ACSTaul
set ACST = 28+ACSTtol
endif
elseif CAT==90
if RMOT < ACSTall
set ACST = 27+ACSTtol
elseif RMOT > ACSTaul
set ACST = 27+ACSTtol
endif
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.48+14.4+AHSToffset+AHSTtol
elseif CAT==80
if RMOT < AHSTall
set AHST = 18+AHSTtol
elseif RMOT > AHSTaul
set AHST = 18+AHSTtol
endif
elseif CAT==90
if RMOT < AHSTall
set AHST = 19+AHSTtol
elseif RMOT > AHSTaul
set AHST = 19+AHSTtol
endif
endif
"""),
    (3, 2): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.48+14.4+ACSToffset+ACSTtol
elseif CAT==80
if RMOT < ACSTall
set ACST = 25+ACSTtol
elseif RMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if RMOT < ACSTall
set ACST = 24+ACSTtol
elseif RMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.48+14.4+AHSToffset+AHSTtol
elseif CAT==80
if RMOT < AHSTall
set AHST = 19+AHSTtol
elseif RMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if RMOT < AHSTall
set AHST = 20+AHSTtol
elseif RMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (3, 3): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.48+14.4+ACSToffset+ACSTtol
elseif RMOT < ACSTall
set ACST = ACSTall*0.48+14.4+ACSToffset+ACSTtol
elseif RMOT > ACSTaul
set ACST = ACSTaul*0.48+14.4+ACSToffset+ACSTtol
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.48+14.4+AHSToffset+AHSTtol
elseif RMOT < AHSTall
set AHST = AHSTall*0.48+14.4+AHSToffset+AHSTtol
elseif RMOT > AHSTaul
set AHST = AHSTaul*0.48+14.4+AHSToffset+AHSTtol
endif
"""),
    # CHN GBT50785 Cold and HotMild (4 and 5; GB/T 50785-2012, 5.2.4): the lines of the upper (ACST) and lower (AHST)
    # limits of the indoor operative temperature in categories I and II, with the weighted mean outdoor temperature of
    # the 7 previous days (Tout_metric), kept within the limits of the indoor temperature of the standard, also out of
    # the applicability limits (comfort mode 3): 18 to 28 °C in category I, and in category II 18 to 30 °C the upper
    # line and 16 to 28 °C the lower one. In category I the band of the standard ends in one temperature, 18 °C in the
    # cold and 28 °C in the heat, which no thermostat can hold: accim keeps the setpoints 2 K apart, the width of the
    # band of category II at its ends (the cooling one is not below 20 °C, nor the heating one above 26 °C). Until
    # 2026-12-29, accim took those limits for limits of the outdoor temperature, so the setpoints had none, and read
    # PMOT (notes/comfort-standards-check-2026-12-22.md).
    (4, 3): _lines("""
if CAT == 1
set ACST = Tout_metric*0.77+12.04
if ACST < 20
set ACST = 20
elseif ACST > 28
set ACST = 28
endif
set ACST = ACST+ACSTtol
set AHST = Tout_metric*0.87+2.76
if AHST < 18
set AHST = 18
elseif AHST > 26
set AHST = 26
endif
set AHST = AHST+AHSTtol
elseif CAT == 2
set ACST = Tout_metric*0.73+15.28
if ACST < 18
set ACST = 18
elseif ACST > 30
set ACST = 30
endif
set ACST = ACST+ACSTtol
set AHST = Tout_metric*0.91-0.48
if AHST < 16
set AHST = 16
elseif AHST > 28
set AHST = 28
endif
set AHST = AHST+AHSTtol
endif
"""),
    (5, 3): _lines("""
if CAT == 1
set ACST = Tout_metric*0.77+9.34
if ACST < 20
set ACST = 20
elseif ACST > 28
set ACST = 28
endif
set ACST = ACST+ACSTtol
set AHST = Tout_metric*0.87-0.31
if AHST < 18
set AHST = 18
elseif AHST > 26
set AHST = 26
endif
set AHST = AHST+AHSTtol
elseif CAT == 2
set ACST = Tout_metric*0.73+12.72
if ACST < 18
set ACST = 18
elseif ACST > 30
set ACST = 30
endif
set ACST = ACST+ACSTtol
set AHST = Tout_metric*0.91-3.69
if AHST < 16
set AHST = 16
elseif AHST > 28
set AHST = 28
endif
set AHST = AHST+AHSTtol
endif
"""),
    (6, 2): _lines("""
if CAT==80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.30+25.9+ACSTtol
elseif Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.30+23.6+ACSTtol
elseif Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if CAT==80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.32+14.88+AHSTtol
elseif Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.31+17.14+AHSTtol
elseif Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (6, 3): _lines("""
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.30+25.9+ACSTtol
elseif (Tout_metric < ACSTall)
set ACST = ACSTall*0.30+25.9+ACSTtol
elseif (Tout_metric > ACSTaul)
set ACST = ACSTaul*0.30+25.9+ACSTtol
endif
elseif CAT == 90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.30+23.6+ACSTtol
elseif (Tout_metric < ACSTall)
set ACST = ACSTall*0.30+23.6+ACSTtol
elseif (Tout_metric > ACSTaul)
set ACST = ACSTaul*0.30+23.6+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.32+14.88+AHSTtol
elseif (Tout_metric < AHSTall)
set AHST = AHSTall*0.32+14.88+AHSTtol
elseif (Tout_metric > AHSTaul)
set AHST = AHSTaul*0.32+14.88+AHSTtol
endif
elseif CAT == 90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.31+17.14+AHSTtol
elseif (Tout_metric < AHSTall)
set AHST = AHSTall*0.31+17.14+AHSTtol
elseif (Tout_metric > AHSTaul)
set AHST = AHSTaul*0.31+17.14+AHSTtol
endif
endif
"""),
    # The static setpoints of the IND IMAC comfort standards and of IND Dhaka (7 to 11: comfort mode 0, and comfort mode
    # 1 out of the applicability limits): the neutral operative temperature of the
    # air-conditioned buildings of the National Building Code of India 2016 (Volume 2, Part 8, Section 3, 6.2 c), the
    # approach of the air temperature), 0.078·T + 23.25 with the 30-day outdoor running mean (PMOT) and ±1.5 K for
    # 90 % of acceptability; the line is equation 3 of Dhaka & Mathur (2017), Building and Environment 112, 296-307,
    # whose text gives 2.72 K as the half-width of 80 % (its Table 7, as the full width); that of 85 % (7 and 8 only),
    # 2.11 K, is the mean of 1.5 and 2.72 K (checked on 2026-11-18, section 4.2 of the detailed use)
    (7, 0): _lines("""
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==85
set ACST = PMOT*0.078+23.25+2.11+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==85
set AHST = PMOT*0.078+23.25-2.11+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
"""),
    (7, 1): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.54+12.83+ACSToffset+ACSTtol
else
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==85
set ACST = PMOT*0.078+23.25+2.11+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.54+12.83+AHSToffset+AHSTtol
else
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==85
set AHST = PMOT*0.078+23.25-2.11+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
endif
"""),
    (7, 2): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.54+12.83+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 25+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==85
if PMOT < ACSTall
set ACST = 24.5+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26.5+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 24+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.54+12.83+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 19+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==85
if PMOT < AHSTall
set AHST = 19.5+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22.5+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (7, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.54+12.83+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.54+12.83+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.54+12.83+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.54+12.83+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.54+12.83+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.54+12.83+AHSToffset+AHSTtol
endif
"""),
    (8, 0): _lines("""
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==85
set ACST = PMOT*0.078+23.25+2.11+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==85
set AHST = PMOT*0.078+23.25-2.11+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
"""),
    (8, 1): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.28+17.87+ACSToffset+ACSTtol
else
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==85
set ACST = PMOT*0.078+23.25+2.11+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.28+17.87+AHSToffset+AHSTtol
else
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==85
set AHST = PMOT*0.078+23.25-2.11+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
endif
"""),
    (8, 2): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.28+17.87+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 25+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==85
if PMOT < ACSTall
set ACST = 24.5+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26.5+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 24+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.28+17.87+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 19+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==85
if PMOT < AHSTall
set AHST = 19.5+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22.5+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (8, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.28+17.87+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.28+17.87+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.28+17.87+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.28+17.87+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.28+17.87+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.28+17.87+AHSToffset+AHSTtol
endif
"""),
    (9, 0): _lines("""
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==85
set ACST = PMOT*0.078+23.25+2.11+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==85
set AHST = PMOT*0.078+23.25-2.11+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
"""),
    # IND IMAC R 7DRM (9), comfort modes 1 to 3: the adaptive setpoints and their applicability read Tout_metric, the
    # arithmetic mean of the daily means of the 7 previous days that the EMS code of the outdoor metric calculates
    # (accim.sim.ems.standard_lines.BUILT_IN_METRICS; Rawal et al., 2022, model A), instead of PMOT, the mean of 30
    # days, as before accim 1.2.0. The static setpoints of the Indian building code keep PMOT, as in 7, 8 and 10; in
    # comfort mode 1, the heating setpoint out of the limits is 2.72 or 1.5 K below their line (it was above, the
    # values of the cooling setpoint; the decisions of 2026-11-12, notes/decisions.md).
    (9, 1): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.39+18.42+ACSToffset+ACSTtol
else
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.39+18.42+AHSToffset+AHSTtol
else
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
endif
"""),
    (9, 2): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.39+18.42+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.39+18.42+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (9, 3): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.39+18.42+ACSToffset+ACSTtol
elseif Tout_metric < ACSTall
set ACST = ACSTall*0.39+18.42+ACSToffset+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = ACSTaul*0.39+18.42+ACSToffset+ACSTtol
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.39+18.42+AHSToffset+AHSTtol
elseif Tout_metric < AHSTall
set AHST = AHSTall*0.39+18.42+AHSToffset+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = AHSTaul*0.39+18.42+AHSToffset+AHSTtol
endif
"""),
    (10, 0): _lines("""
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==85
set ACST = PMOT*0.078+23.25+2.11+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==85
set AHST = PMOT*0.078+23.25-2.11+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
"""),
    # IND IMAC R 30DRM (10), comfort modes 1 to 3: PMOT, the running mean of 30 days of EnergyPlus (Rawal et al., 2022,
    # model B), as its comfort temperature and its static setpoints; before accim 1.2.0 they read RMOT, the exponential
    # running mean of EnergyPlus (the decisions of 2026-11-12, notes/decisions.md).
    (10, 1): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.42+17.6+ACSToffset+ACSTtol
else
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.42+17.6+AHSToffset+AHSTtol
else
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
endif
"""),
    (10, 2): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.42+17.6+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 25+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 24+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.42+17.6+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 19+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (10, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.42+17.6+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.42+17.6+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.42+17.6+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.42+17.6+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.42+17.6+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.42+17.6+AHSToffset+AHSTtol
endif
"""),
    # IND Dhaka (11), comfort mode 0: the static setpoints of the National Building Code of India, those that its
    # comfort mode 1 has out of the applicability limits (since 2026-12-29)
    (11, 0): _lines("""
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
"""),
    (11, 1): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.75+5.37+ACSToffset+ACSTtol
else
if CAT==80
set ACST = PMOT*0.078+23.25+2.72+ACSTtol
elseif CAT==90
set ACST = PMOT*0.078+23.25+1.5+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.75+5.37+AHSToffset+AHSTtol
else
if CAT==80
set AHST = PMOT*0.078+23.25-2.72+AHSTtol
elseif CAT==90
set AHST = PMOT*0.078+23.25-1.5+AHSTtol
endif
endif
"""),
    (11, 2): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.75+5.37+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 25+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 24+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.75+5.37+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 19+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (11, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.75+5.37+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.75+5.37+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.75+5.37+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.75+5.37+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.75+5.37+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.75+5.37+AHSToffset+AHSTtol
endif
"""),
    (12, 0): _lines("""
if (CAT==80)
set ACST = 27+ACSTtol
elseif (CAT==90)
set ACST = 25.5+ACSTtol
endif
if (CAT==80)
set AHST = 20+AHSTtol
elseif (CAT==90)
set AHST = 21.5+AHSTtol
endif
"""),
    (12, 1): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.25+19.7+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 27+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 25.5+ACSTtol
elseif PMOT > ACSTaul
set ACST = 25.5+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.25+19.7+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 20+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 21.5+AHSTtol
elseif PMOT > AHSTaul
set AHST = 21.5+AHSTtol
endif
endif
"""),
    (12, 2): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.25+19.7+ACSToffset+ACSTtol
elseif CAT==80
if PMOT < ACSTall
set ACST = 25+ACSTtol
elseif PMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if PMOT < ACSTall
set ACST = 24+ACSTtol
elseif PMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.25+19.7+AHSToffset+AHSTtol
elseif CAT==80
if PMOT < AHSTall
set AHST = 19+AHSTtol
elseif PMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if PMOT < AHSTall
set AHST = 20+AHSTtol
elseif PMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (12, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.25+19.7+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.25+19.7+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.25+19.7+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.25+19.7+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.25+19.7+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.25+19.7+AHSToffset+AHSTtol
endif
"""),
    (13, None): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
"""),
    (13, 0.1): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 27+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 26+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (13, 0.2): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 26+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 25+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (13, 0.3): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 25+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 24+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (13, 0.4): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 24+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 23+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (13, 0.5): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (13, 1.1): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (13, 1.2): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (13, 1.3): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (13, 1.4): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (13, 1.5): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (13, 2): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (13, 3): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+15.9+ACSToffset+ACSTtol
elseif Tout_metric < ACSTall
set ACST = ACSTall*0.26+15.9+ACSToffset+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = ACSTaul*0.26+15.9+ACSToffset+ACSTtol
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+15.9+AHSToffset+AHSTtol
elseif Tout_metric < AHSTall
set AHST = AHSTall*0.26+15.9+AHSToffset+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = AHSTaul*0.26+15.9+AHSToffset+AHSTtol
endif
"""),
    (14, None): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
"""),
    (14, 0.1): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 27+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 26+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (14, 0.2): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 26+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 25+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (14, 0.3): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 25+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 24+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (14, 0.4): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 24+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 23+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (14, 0.5): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
if (CAT==80)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
elseif (CAT==90)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
"""),
    (14, 1.1): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (14, 1.2): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (14, 1.3): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (14, 1.4): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (14, 1.5): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if CAT == 80
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 27+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 23+ACSTtol
else
set ACST = 24+ACSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif (Tout_metric < ACSTall) || (Tout_metric > ACSTaul)
if (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.1)
set ACST = 26+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.2)
set ACST = 25+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.3)
set ACST = 24+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.4)
set ACST = 23+ACSTtol
elseif (CurrentTime > 6) && (CurrentTime < 23) && (ComfMod == 1.5)
set ACST = 22+ACSTtol
else
set ACST = 23+ACSTtol
endif
endif
endif
if CAT == 80
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 20+AHSTtol
else
set AHST = 18+AHSTtol
endif
endif
elseif CAT==90
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif (Tout_metric < AHSTall) || (Tout_metric > AHSTaul)
if CurrentTime > 6
set AHST = 21+AHSTtol
else
set AHST = 19+AHSTtol
endif
endif
endif
"""),
    (14, 2): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (14, 3): _lines("""
if (CAT==80)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 24+ACSTtol
endif
elseif (CAT==90)
if (CurrentTime > 6) && (CurrentTime < 23)
else
set ACST = 23+ACSTtol
endif
endif
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.26+16.75+ACSToffset+ACSTtol
elseif Tout_metric < ACSTall
set ACST = ACSTall*0.26+16.75+ACSToffset+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = ACSTaul*0.26+16.75+ACSToffset+ACSTtol
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.26+16.75+AHSToffset+AHSTtol
elseif Tout_metric < AHSTall
set AHST = AHSTall*0.26+16.75+AHSToffset+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = AHSTaul*0.26+16.75+AHSToffset+AHSTtol
endif
"""),
    (15, 0): _lines("""
if (CAT==80)
if PMOT < 20
set ACST = 23.5+ACSTtol
set AHST = 21+AHSTtol
else
set ACST = 25.5+ACSTtol
set AHST = 22.5+AHSTtol
endif
elseif (CAT==90)
if PMOT < 20
set ACST = 23+ACSTtol
set AHST = 21.5+AHSTtol
else
set ACST = 25+ACSTtol
set AHST = 23+AHSTtol
endif
endif
"""),
    (15, 1): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.56+12.74+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 23.5+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 25.5+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 23+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 25+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.56+12.74+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 21+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22.5+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 21.5+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (15, 2): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.56+12.74+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.56+12.74+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (15, 3): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.56+12.74+ACSToffset+ACSTtol
elseif Tout_metric < ACSTall
set ACST = ACSTall*0.56+12.74+ACSToffset+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = ACSTaul*0.56+12.74+ACSToffset+ACSTtol
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.56+12.74+AHSToffset+AHSTtol
elseif Tout_metric < AHSTall
set AHST = AHSTall*0.56+12.74+AHSToffset+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = AHSTaul*0.56+12.74+AHSToffset+AHSTtol
endif
"""),
    (16, 0): _lines("""
if (CAT==80)
if PMOT < 20
set ACST = 23.5+ACSTtol
set AHST = 21+AHSTtol
else
set ACST = 25.5+ACSTtol
set AHST = 22.5+AHSTtol
endif
elseif (CAT==90)
if PMOT < 20
set ACST = 23+ACSTtol
set AHST = 21.5+AHSTtol
else
set ACST = 25+ACSTtol
set AHST = 23+AHSTtol
endif
endif
"""),
    (16, 1): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.09+22.32+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 23.5+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 25.5+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 23+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 25+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.09+22.32+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 21+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22.5+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 21.5+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (16, 2): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.09+22.32+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.09+22.32+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (16, 3): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.09+22.32+ACSToffset+ACSTtol
elseif Tout_metric < ACSTall
set ACST = ACSTall*0.09+22.32+ACSToffset+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = ACSTaul*0.09+22.32+ACSToffset+ACSTtol
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.09+22.32+AHSToffset+AHSTtol
elseif Tout_metric < AHSTall
set AHST = AHSTall*0.09+22.32+AHSToffset+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = AHSTaul*0.09+22.32+AHSToffset+AHSTtol
endif
"""),
    (17, 0): _lines("""
set ACST = 25+ACSTtol
set AHST = 20+AHSTtol
"""),
    (17, 1): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.48+13.9+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.59+9.6+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.48+13.9+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.59+9.6+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
endif
"""),
    (17, 2): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.48+13.9+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.59+9.6+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.48+13.9+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.59+9.6+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
endif
"""),
    (17, 3): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.48+13.9+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.48+13.9+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.48+13.9+ACSToffset+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.59+9.6+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.59+9.6+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.59+9.6+ACSToffset+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.48+13.9+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.48+13.9+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.48+13.9+AHSToffset+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.59+9.6+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.59+9.6+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.59+9.6+AHSToffset+AHSTtol
endif
endif
"""),
    (18, 0): _lines("""
set ACST = 25+ACSTtol
set AHST = 20+AHSTtol
"""),
    (18, 1): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.84+5.3+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.96-3.6+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.84+5.3+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.96-3.6+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
endif
"""),
    (18, 2): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.84+5.3+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.96-3.6+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.84+5.3+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.96-3.6+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
endif
"""),
    (18, 3): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.84+5.3+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.84+5.3+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.84+5.3+ACSToffset+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.96-3.6+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.96-3.6+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.96-3.6+ACSToffset+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.84+5.3+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.84+5.3+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.84+5.3+AHSToffset+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.96-3.6+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.96-3.6+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.96-3.6+AHSToffset+AHSTtol
endif
endif
"""),
    (19, 0): _lines("""
set ACST = 25+ACSTtol
set AHST = 20+AHSTtol
"""),
    (19, 1): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.27+17.9+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.53+10.3+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.27+17.9+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.53+10.3+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
endif
"""),
    (19, 2): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.27+17.9+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.53+10.3+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.27+17.9+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.53+10.3+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
endif
"""),
    (19, 3): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.27+17.9+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.27+17.9+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.27+17.9+ACSToffset+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.53+10.3+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.53+10.3+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.53+10.3+ACSToffset+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.27+17.9+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.27+17.9+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.27+17.9+AHSToffset+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.53+10.3+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.53+10.3+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.53+10.3+AHSToffset+AHSTtol
endif
endif
"""),
    (20, 0): _lines("""
set ACST = 25+ACSTtol
set AHST = 20+AHSTtol
"""),
    (20, 1): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.38+15.7+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.47+9.07+ACSToffset+ACSTtol
else
set ACST = 25+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.38+15.7+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.47+9.07+AHSToffset+AHSTtol
else
set AHST = 20+AHSTtol
endif
endif
"""),
    (20, 2): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.38+15.7+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.47+9.07+ACSToffset+ACSTtol
elseif PMOT < ACSTall
if CAT == 90
set ACST = 24+ACSTtol
elseif CAT == 80
set ACST = 25+ACSTtol
endif
elseif PMOT > ACSTaul
if CAT == 90
set ACST = 26+ACSTtol
elseif CAT == 80
set ACST = 27+ACSTtol
endif
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.38+15.7+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.47+9.07+AHSToffset+AHSTtol
elseif PMOT < AHSTall
if CAT == 90
set AHST = 20+AHSTtol
elseif CAT == 80
set AHST = 19+AHSTtol
endif
elseif PMOT > AHSTaul
if CAT == 90
set AHST = 23+AHSTtol
elseif CAT == 80
set AHST = 22+AHSTtol
endif
endif
endif
"""),
    (20, 3): _lines("""
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.38+15.7+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.38+15.7+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.38+15.7+ACSToffset+ACSTtol
endif
else
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*0.47+9.07+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*0.47+9.07+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*0.47+9.07+ACSToffset+ACSTtol
endif
endif
if (DayOfYear <= 121) || (DayOfYear > 295)
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.38+15.7+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.38+15.7+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.38+15.7+AHSToffset+AHSTtol
endif
else
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*0.47+9.07+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*0.47+9.07+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*0.47+9.07+AHSToffset+AHSTtol
endif
endif
"""),
    (21, 2): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.678+13.51+ACSToffset+ACSTtol
elseif CAT==80
if Tout_metric < ACSTall
set ACST = 25+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if Tout_metric < ACSTall
set ACST = 24+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.678+13.51+AHSToffset+AHSTtol
elseif CAT==80
if Tout_metric < AHSTall
set AHST = 19+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if Tout_metric < AHSTall
set AHST = 20+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (21, 3): _lines("""
if (Tout_metric >= ACSTall) && (Tout_metric <= ACSTaul)
set ACST = Tout_metric*0.678+13.51+ACSToffset+ACSTtol
elseif Tout_metric < ACSTall
set ACST = ACSTall*0.678+13.51+ACSToffset+ACSTtol
elseif Tout_metric > ACSTaul
set ACST = ACSTaul*0.678+13.51+ACSToffset+ACSTtol
endif
if (Tout_metric >= AHSTall) && (Tout_metric <= AHSTaul)
set AHST = Tout_metric*0.678+13.51+AHSToffset+AHSTtol
elseif Tout_metric < AHSTall
set AHST = AHSTall*0.678+13.51+AHSToffset+AHSTtol
elseif Tout_metric > AHSTaul
set AHST = AHSTaul*0.678+13.51+AHSToffset+AHSTtol
endif
"""),
    (22, None): _lines("""
if CoolingSeason == 1
if (CAT==3)
set ACST = 24.5+2.5+ACSTtol
elseif (CAT==2)
set ACST = 24.5+1.5+ACSTtol
elseif (CAT==1)
set ACST = 24.5+1+ACSTtol
endif
else
if (CAT==3)
set ACST = 22+3+ACSTtol
elseif (CAT==2)
set ACST = 22+2+ACSTtol
elseif (CAT==1)
set ACST = 22+1+ACSTtol
endif
endif
if CoolingSeason == 1
if (CAT==3)
set AHST = 24.5-2.5+AHSTtol
elseif (CAT==2)
set AHST = 24.5-1.5+AHSTtol
elseif (CAT==1)
set AHST = 24.5-1+AHSTtol
endif
else
if (CAT==3)
set AHST = 22-3+AHSTtol
elseif (CAT==2)
set AHST = 22-2+AHSTtol
elseif (CAT==1)
set AHST = 22-1+AHSTtol
endif
endif
"""),
    # JPN Aqilah 2025 (Aqilah, Rijal, Yoshida & Nicol, 2025, equation 8): 0.38·RMOT + 16.9, with the static setpoints of
    # comfort modes 0 and 1 of the inputs StaticAHST and StaticACST of the zone (20 and 28 °C by default, a choice of
    # the user: decision D2 of the brief of 1.2.0, accim.sim.ems.static_setpoints), and those of ISO 7730 of the
    # categories 80 and 90 in comfort mode 2, as the other comfort standards
    (23, 0): _lines("""
set ACST = StaticACST+ACSTtol
set AHST = StaticAHST+AHSTtol
"""),
    (23, 1): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.38+16.9+ACSToffset+ACSTtol
elseif RMOT < ACSTall
set ACST = StaticACST+ACSTtol
elseif RMOT > ACSTaul
set ACST = StaticACST+ACSTtol
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.38+16.9+AHSToffset+AHSTtol
elseif RMOT < AHSTall
set AHST = StaticAHST+AHSTtol
elseif RMOT > AHSTaul
set AHST = StaticAHST+AHSTtol
endif
"""),
    (23, 2): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.38+16.9+ACSToffset+ACSTtol
elseif CAT==80
if RMOT < ACSTall
set ACST = 25+ACSTtol
elseif RMOT > ACSTaul
set ACST = 27+ACSTtol
endif
elseif CAT==90
if RMOT < ACSTall
set ACST = 24+ACSTtol
elseif RMOT > ACSTaul
set ACST = 26+ACSTtol
endif
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.38+16.9+AHSToffset+AHSTtol
elseif CAT==80
if RMOT < AHSTall
set AHST = 19+AHSTtol
elseif RMOT > AHSTaul
set AHST = 22+AHSTtol
endif
elseif CAT==90
if RMOT < AHSTall
set AHST = 20+AHSTtol
elseif RMOT > AHSTaul
set AHST = 23+AHSTtol
endif
endif
"""),
    (23, 3): _lines("""
if (RMOT >= ACSTall) && (RMOT <= ACSTaul)
set ACST = RMOT*0.38+16.9+ACSToffset+ACSTtol
elseif RMOT < ACSTall
set ACST = ACSTall*0.38+16.9+ACSToffset+ACSTtol
elseif RMOT > ACSTaul
set ACST = ACSTaul*0.38+16.9+ACSToffset+ACSTtol
endif
if (RMOT >= AHSTall) && (RMOT <= AHSTaul)
set AHST = RMOT*0.38+16.9+AHSToffset+AHSTtol
elseif RMOT < AHSTall
set AHST = AHSTall*0.38+16.9+AHSToffset+AHSTtol
elseif RMOT > AHSTaul
set AHST = AHSTaul*0.38+16.9+AHSToffset+AHSTtol
endif
"""),
    # INT Sun2026 SET (comfort standard 24; Sun, Brager & Schiavon, 2026): its setpoints are those of a hook of the
    # backend of the Python API of EnergyPlus, or of the feedback of the EMS that follows them
    # (accim.sim.comfort_hooks.apply_sun2026_setpoints, accim.sim.ems.set_feedback), which the program
    # ApplyHookSetpoints_<zone> gives to the ACCIS right after these lines. These are the setpoints of the timesteps in
    # which neither gives them (the first one of each environment, and those with an activity level of 0): the static
    # setpoints of the inputs StaticAHST and StaticACST of the zone (20 and 28 °C by default, a choice of the user:
    # accim.sim.ems.static_setpoints), whatever the comfort mode is. Only the models that AddAccis prepares for comfort
    # standard 24 have them (since 2026-12-10: accim.sim.ems.setast.HOOK_COMFORT_MODES)
    (24, None): _lines("""
set ACST = StaticACST+ACSTtol
set AHST = StaticAHST+AHSTtol
"""),
    (99, 3): _lines("""
if (PMOT >= ACSTall) && (PMOT <= ACSTaul)
set ACST = PMOT*m+n+ACSToffset+ACSTtol
elseif PMOT < ACSTall
set ACST = ACSTall*m+n+ACSToffset+ACSTtol
elseif PMOT > ACSTaul
set ACST = ACSTaul*m+n+ACSToffset+ACSTtol
endif
if (PMOT >= AHSTall) && (PMOT <= AHSTaul)
set AHST = PMOT*m+n+AHSToffset+AHSTtol
elseif PMOT < AHSTall
set AHST = AHSTall*m+n+AHSToffset+AHSTtol
elseif PMOT > AHSTaul
set AHST = AHSTaul*m+n+AHSToffset+AHSTtol
endif
"""),
}

#: Rounding of the setpoints to the accuracy SetpointAcc (cooling setpoints down, heating setpoints up).
ROUNDING = _lines("""
set ACSTx2 = ACST*SetpointAcc
set AHSTx2 = AHST*SetpointAcc
set roundedACSTx2 = @Round ACSTx2
set roundedAHSTx2 = @Round AHSTx2
if roundedACSTx2 - ACSTx2 < 0
set ACSTroundedUp = 0
else
set ACSTroundedUp = 1
endif
if roundedAHSTx2 - AHSTx2 < 0
set AHSTroundedUp = 0
else
set AHSTroundedUp = 1
endif
if ACSTroundedUp == 0
set roundedACST = roundedACSTx2 / SetpointAcc
else
set roundedACST = (roundedACSTx2 - 1) / SetpointAcc
endif
if AHSTroundedUp == 0
set roundedAHST = (roundedAHSTx2 + 1) / SetpointAcc
else
set roundedAHST = roundedAHSTx2 / SetpointAcc
endif
""")
