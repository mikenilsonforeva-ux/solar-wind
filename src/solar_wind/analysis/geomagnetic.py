"""Расчётные геомагнитные показатели (тип данных — derived, не измерение)."""

from __future__ import annotations

G_SCALE_TEXT = {
    0: "Нет бури",
    1: "G1 · слабая буря",
    2: "G2 · умеренная буря",
    3: "G3 · сильная буря",
    4: "G4 · жёсткая буря",
    5: "G5 · экстремальная буря",
}


def kp_to_g_scale(kp: float | None) -> int | None:
    """Ориентировочная шкала NOAA G по Kp: G1 = Kp 5, …, G5 = Kp 9.

    Kp 9- (8.67) относится к G4, G5 требует Kp = 9.
    """
    if kp is None or not 0 <= kp <= 9:
        return None
    if kp >= 9.0:
        return 5
    if kp >= 7.67:
        return 4
    if kp >= 6.67:
        return 3
    if kp >= 5.67:
        return 2
    if kp >= 4.67:
        return 1
    return 0
