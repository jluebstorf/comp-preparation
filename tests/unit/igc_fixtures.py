"""Synthetic IGC flights with known truth (climb rates, wind, engine runs) for spec 002 tests.

No real flight data: positions are simulated around Rieti from simple kinematics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

LAT0, LON0 = 42.4297, 12.8489  # Rieti airfield
EARTH_R = 6_371_000.0
GEOID = 48.0
ISA_P0, ISA_H, ISA_N = 1013.25, 44_330.77, 5.255_88


def qnh_to_pressure_altitude(alt_m: float, qnh: float) -> float:
    """Inverse of comp_prep.flights.altitude.pressure_to_qnh_altitude."""
    pressure = qnh * (1 - alt_m / ISA_H) ** ISA_N
    return float(ISA_H * (1 - (pressure / ISA_P0) ** (1 / ISA_N)))


@dataclass
class Sim:
    """Builds a flight second by second. Wind is (from_deg, km/h) and drifts the glider."""

    qnh: float = 1014.0
    wind_from_deg: float = 270.0
    wind_kmh: float = 0.0
    warm_air_m_per_km: float = 0.0  # GPS height minus true pressure height, per km above field
    t: int = 12 * 3600
    x: float = 0.0
    y: float = 0.0
    alt: float = 390.0
    heading: float = 160.0
    rows: list[tuple[int, float, float, float, float, int, int]] = field(default_factory=list)

    def _wind(self) -> tuple[float, float]:
        toward = math.radians(self.wind_from_deg + 180)
        speed = self.wind_kmh / 3.6
        return speed * math.sin(toward), speed * math.cos(toward)

    def _record(self, enl: int, mop: int) -> None:
        lat = LAT0 + math.degrees(self.y / EARTH_R)
        lon = LON0 + math.degrees(self.x / (EARTH_R * math.cos(math.radians(LAT0))))
        gps = self.alt + self.warm_air_m_per_km * max(self.alt - 390.0, 0.0) / 1000.0
        self.rows.append((self.t, lat, lon, self.alt, gps, enl, mop))

    def step(
        self,
        airspeed: float,
        vario: float,
        turn_deg_s: float,
        enl: int = 5,
        mop: int = 5,
        drift: bool = True,
    ) -> None:
        self.heading = (self.heading + turn_deg_s) % 360
        wx, wy = self._wind() if drift else (0.0, 0.0)
        self.x += airspeed * math.sin(math.radians(self.heading)) + wx
        self.y += airspeed * math.cos(math.radians(self.heading)) + wy
        self.alt += vario
        self.t += 1
        self._record(enl, mop)

    def ground(self, seconds: int, enl: int = 5) -> Sim:
        for _ in range(seconds):
            self.step(0.0, 0.0, 0.0, enl=enl, drift=False)
        return self

    def tow(self, seconds: int, vario: float = 3.0) -> Sim:
        for i in range(seconds):
            self.step(32.0, vario if i > 20 else 0.0, 0.0, enl=700 if i < 15 else 5)
        return self

    def glide(self, seconds: int, sink: float = 1.0, airspeed: float = 40.0) -> Sim:
        for _ in range(seconds):
            self.step(airspeed, -sink, 0.0)
        return self

    def circle(self, seconds: int, climb: float, period_s: float = 30.0) -> Sim:
        for _ in range(seconds):
            self.step(25.0, climb, 360.0 / period_s)
        return self

    def engine(self, seconds: int, climb: float = 2.0) -> Sim:
        for _ in range(seconds):
            self.step(30.0, climb, 0.0, enl=900, mop=900)
        return self

    def land(self, seconds: int = 90) -> Sim:
        """Quiet final descent to the field, then the landing roll with airbrake/ground noise."""
        while self.alt > 420.0:
            self.step(30.0, -min(4.0, self.alt - 420.0), 0.0, drift=False)
        for i in range(seconds):
            self.step(
                max(25.0 - i, 0.0),
                -min(1.5, max(self.alt - 390.0, 0.0)),
                0.0,
                enl=650 if i < 30 else 5,
                drift=False,
            )
        return self

    def igc(self, ddmmyy: str = "150826", cid: str = "AA", glider: str = "JS3 15m") -> str:
        lines = [
            "AXXXTEST:1",
            f"HFDTE{ddmmyy}",
            "HFPLTPILOTINCHARGE:Test Pilot",
            f"HFGTYGLIDERTYPE:{glider}",
            f"HFCIDCOMPETITIONID:{cid}",
            "HFALGALTGPS:ELL",
            "I033638FXA3941ENL4244MOP",
        ]
        for t, lat, lon, alt, gps, enl, mop in self.rows:
            hh, mm, ss = t // 3600, t % 3600 // 60, t % 60
            lat_txt = f"{int(lat):02d}{round((lat % 1) * 60_000):05d}N"
            lon_txt = f"{int(lon):03d}{round((lon % 1) * 60_000):05d}E"
            pressure = 0 if math.isnan(alt) else round(qnh_to_pressure_altitude(alt, self.qnh))
            gps_txt = round(gps + GEOID)
            lines.append(
                f"B{hh:02d}{mm:02d}{ss:02d}{lat_txt}{lon_txt}A{pressure:05d}{gps_txt:05d}"
                f"010{enl:03d}{mop:03d}"
            )
        return "\n".join(lines) + "\n"


def standard_flight(
    *,
    qnh: float = 1014.0,
    wind_from_deg: float = 270.0,
    wind_kmh: float = 0.0,
    warm_air_m_per_km: float = 0.0,
) -> Sim:
    """Tow to ~1250 m, glide, two thermals (2.0 and 1.5 m/s), glide, land."""
    sim = Sim(
        qnh=qnh,
        wind_from_deg=wind_from_deg,
        wind_kmh=wind_kmh,
        warm_air_m_per_km=warm_air_m_per_km,
    )
    return (
        sim.ground(60)
        .tow(300)
        .glide(120)
        .circle(300, 2.0)
        .glide(300)
        .circle(240, 1.5)
        .glide(400)
        .land()
    )
