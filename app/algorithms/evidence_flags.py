"""Pure deterministic anomaly/fraud-flag rule engine for FieldProof."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

Severity = Literal["info", "warn", "critical"]

DEFAULT_FIELDPROOF_SETTINGS: dict[str, Any] = {
    "area_vs_field_tolerance_pct": 15.0,
    "area_vs_gps_tolerance_pct": 15.0,
    "throughput_tolerance_pct": 50.0,
    "meter_gap_tolerance_hours": 0.3,
    "meter_clock_ratio_min": 0.5,
    "meter_clock_ratio_max": 1.1,
    "gps_radius_km": 3.0,
    "gps_min_accuracy_m": 50.0,
    "clock_skew_minutes": 10.0,
    "amend_window_minutes": 30,
    "required_photo_categories": ["field_after"],
}


@dataclass(frozen=True)
class EvidenceFlag:
    code: str
    severity: Severity
    message: str
    message_hi: str
    details: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "message_hi": self.message_hi,
            "details": self.details,
        }


@dataclass(frozen=True)
class FlagEvalInputs:
    billing_basis: str
    start_meter: Decimal
    end_meter: Decimal
    reported_area_acres: Decimal
    field_area_acres: Decimal
    service_throughput_acres_per_hour: Decimal
    machine_last_verified_end_meter: Decimal | None
    elapsed_clock_hours: float | None
    unbillable_downtime_hours: float
    gps_area_acres: float | None
    distance_to_field_km: float | None
    gps_present: bool
    max_gps_accuracy_m: float | None
    clock_skew_seconds: float | None
    evidence_categories: tuple[str, ...]
    duplicate_photo_count: int


def evaluate_evidence_flags(
    inputs: FlagEvalInputs,
    settings: dict[str, Any] | None = None,
) -> list[EvidenceFlag]:
    """Evaluate all deterministic FieldProof anomaly and evidence rules.

    Complexity: O(P + C) where P is uploaded evidence categories and C is rule count (constant).
    """
    cfg = {**DEFAULT_FIELDPROOF_SETTINGS, **(settings or {})}
    flags: list[EvidenceFlag] = []
    cats = set(inputs.evidence_categories)

    # 1. Required photo categories
    req_cats = [str(c) for c in cfg.get("required_photo_categories", ["field_after"])]
    missing_req = [c for c in req_cats if c not in cats]
    if missing_req:
        flags.append(
            EvidenceFlag(
                code="MISSING_REQUIRED_PHOTO",
                severity="critical",
                message=f"Missing required photo category: {', '.join(missing_req)}",
                message_hi=f"आवश्यक फ़ोटो श्रेणी अनुपस्थित है: {', '.join(missing_req)}",
                details={"missing_categories": missing_req},
            )
        )

    # 2. Missing meter photo (info) for hour-billed services
    if inputs.billing_basis == "hour" and not ("meter_start" in cats or "meter_end" in cats):
        flags.append(
            EvidenceFlag(
                code="MISSING_METER_PHOTO",
                severity="info",
                message="No hour-meter photo uploaded for hourly service",
                message_hi="घंटे वाली सेवा के लिए मीटर फ़ोटो अपलोड नहीं की गई",
                details={"billing_basis": inputs.billing_basis},
            )
        )

    # 3. Duplicate photo (critical)
    if inputs.duplicate_photo_count > 0:
        flags.append(
            EvidenceFlag(
                code="PHOTO_DUPLICATE",
                severity="critical",
                message="Uploaded photo matches a photo already used on another job",
                message_hi="अपलोड की गई फ़ोटो किसी अन्य काम की पुरानी फ़ोटो से मेल खाती है",
                details={"duplicate_count": inputs.duplicate_photo_count},
            )
        )

    # 4. Meter continuity gap vs last verified end_meter
    if inputs.machine_last_verified_end_meter is not None:
        gap = float(abs(inputs.start_meter - inputs.machine_last_verified_end_meter))
        tol = float(cfg["meter_gap_tolerance_hours"])
        if gap > tol:
            flags.append(
                EvidenceFlag(
                    code="METER_GAP",
                    severity="warn",
                    message=(
                        f"Start meter {inputs.start_meter} differs from last verified "
                        f"end meter {inputs.machine_last_verified_end_meter} by {gap:.2f}h"
                    ),
                    message_hi=f"शुरुआती मीटर और पिछले सत्यापित मीटर में {gap:.2f} घंटे का अंतर है",
                    details={
                        "start_meter": str(inputs.start_meter),
                        "last_verified_end_meter": str(inputs.machine_last_verified_end_meter),
                        "gap_hours": round(gap, 3),
                        "tolerance_hours": tol,
                    },
                )
            )

    # 5. Meter vs wall-clock ratio
    meter_hours = float(max(Decimal("0"), inputs.end_meter - inputs.start_meter))
    if (
        inputs.billing_basis == "hour"
        and inputs.elapsed_clock_hours is not None
        and inputs.elapsed_clock_hours > 0.05
        and meter_hours > 0
    ):
        net_elapsed = max(0.05, inputs.elapsed_clock_hours - inputs.unbillable_downtime_hours)
        ratio = meter_hours / net_elapsed
        r_min = float(cfg["meter_clock_ratio_min"])
        r_max = float(cfg["meter_clock_ratio_max"])
        if ratio < r_min or ratio > r_max:
            flags.append(
                EvidenceFlag(
                    code="METER_CLOCK_MISMATCH",
                    severity="warn",
                    message=(
                        f"Meter hours ({meter_hours:.2f}h) vs elapsed time ({net_elapsed:.2f}h) "
                        f"ratio {ratio:.2f} outside [{r_min}, {r_max}]"
                    ),
                    message_hi=f"मीटर घंटे ({meter_hours:.2f}) और समय अंतराल ({net_elapsed:.2f}) मेल नहीं खाते",
                    details={
                        "meter_hours": round(meter_hours, 2),
                        "net_elapsed_hours": round(net_elapsed, 2),
                        "ratio": round(ratio, 3),
                        "min_ratio": r_min,
                        "max_ratio": r_max,
                    },
                )
            )

    # 6. Throughput outlier
    svc_tp = float(inputs.service_throughput_acres_per_hour)
    rep_acres = float(inputs.reported_area_acres)
    if meter_hours > 0.05 and svc_tp > 0 and rep_acres > 0:
        actual_tp = rep_acres / meter_hours
        diff_pct = abs(actual_tp - svc_tp) / svc_tp * 100.0
        tp_tol = float(cfg["throughput_tolerance_pct"])
        if diff_pct > tp_tol:
            flags.append(
                EvidenceFlag(
                    code="THROUGHPUT_OUTLIER",
                    severity="warn",
                    message=(
                        f"Throughput {actual_tp:.2f} ac/h deviates {diff_pct:.1f}% "
                        f"from expected {svc_tp:.2f} ac/h"
                    ),
                    message_hi=f"कार्य गति {actual_tp:.2f} एकड़/घंटा अपेक्षित {svc_tp:.2f} से काफी अलग है",
                    details={
                        "actual_acres_per_hour": round(actual_tp, 3),
                        "expected_acres_per_hour": round(svc_tp, 3),
                        "diff_pct": round(diff_pct, 2),
                        "tolerance_pct": tp_tol,
                    },
                )
            )

    # 7. Reported area vs registered field area
    field_acres = float(inputs.field_area_acres)
    if field_acres > 0 and rep_acres > 0:
        area_diff_pct = abs(rep_acres - field_acres) / field_acres * 100.0
        area_tol = float(cfg["area_vs_field_tolerance_pct"])
        if area_diff_pct > area_tol:
            flags.append(
                EvidenceFlag(
                    code="AREA_VS_FIELD",
                    severity="warn",
                    message=(
                        f"Reported {rep_acres:.2f} ac differs {area_diff_pct:.1f}% "
                        f"from field record {field_acres:.2f} ac"
                    ),
                    message_hi=f"दर्ज रकबा ({rep_acres:.2f} एकड़) खेत के रिकॉर्ड से {area_diff_pct:.1f}% अलग है",
                    details={
                        "reported_acres": round(rep_acres, 4),
                        "field_acres": round(field_acres, 4),
                        "diff_pct": round(area_diff_pct, 2),
                        "tolerance_pct": area_tol,
                    },
                )
            )

    # 8. Reported area vs GPS polygon area
    if inputs.gps_area_acres is not None and inputs.gps_area_acres > 0 and rep_acres > 0:
        gps_diff_pct = abs(rep_acres - inputs.gps_area_acres) / inputs.gps_area_acres * 100.0
        gps_tol = float(cfg["area_vs_gps_tolerance_pct"])
        if gps_diff_pct > gps_tol:
            sev: Severity = "critical" if gps_diff_pct > 30.0 else "warn"
            flags.append(
                EvidenceFlag(
                    code="AREA_VS_GPS",
                    severity=sev,
                    message=(
                        f"Reported {rep_acres:.2f} ac vs GPS trace {inputs.gps_area_acres:.2f} ac "
                        f"({gps_diff_pct:.1f}% difference)"
                    ),
                    message_hi=f"दर्ज रकबा और GPS सीमा क्षेत्र में {gps_diff_pct:.1f}% का अंतर है",
                    details={
                        "reported_acres": round(rep_acres, 4),
                        "gps_area_acres": round(inputs.gps_area_acres, 4),
                        "diff_pct": round(gps_diff_pct, 2),
                        "tolerance_pct": gps_tol,
                    },
                )
            )

    # 9. Missing GPS / Outside Field / Low accuracy
    if not inputs.gps_present:
        flags.append(
            EvidenceFlag(
                code="MISSING_GPS",
                severity="warn",
                message="No GPS coordinates captured at job completion",
                message_hi="कार्य समाप्ति पर GPS स्थान दर्ज नहीं किया गया",
                details={},
            )
        )
    elif inputs.distance_to_field_km is not None:
        rad_km = float(cfg["gps_radius_km"])
        if inputs.distance_to_field_km > rad_km:
            sev_gps: Severity = "critical" if inputs.distance_to_field_km > 6.0 else "warn"
            flags.append(
                EvidenceFlag(
                    code="GPS_OUTSIDE_FIELD",
                    severity=sev_gps,
                    message=(
                        f"Completion GPS is {inputs.distance_to_field_km:.2f} km from "
                        f"field/village pin (limit {rad_km} km)"
                    ),
                    message_hi=f"GPS स्थान खेत/गांव से {inputs.distance_to_field_km:.2f} किमी दूर है",
                    details={
                        "distance_km": round(inputs.distance_to_field_km, 3),
                        "radius_km": rad_km,
                    },
                )
            )

    if inputs.max_gps_accuracy_m is not None:
        min_acc = float(cfg["gps_min_accuracy_m"])
        if inputs.max_gps_accuracy_m > min_acc:
            flags.append(
                EvidenceFlag(
                    code="GPS_LOW_ACCURACY",
                    severity="warn",
                    message=f"GPS accuracy {inputs.max_gps_accuracy_m:.1f}m exceeds {min_acc}m",
                    message_hi=f"GPS सटीकता कमजोर है ({inputs.max_gps_accuracy_m:.0f} मीटर)",
                    details={"accuracy_m": inputs.max_gps_accuracy_m, "limit_m": min_acc},
                )
            )

    # 10. Clock skew
    if inputs.clock_skew_seconds is not None:
        skew_limit_s = float(cfg["clock_skew_minutes"]) * 60.0
        if abs(inputs.clock_skew_seconds) > skew_limit_s:
            flags.append(
                EvidenceFlag(
                    code="CLOCK_SKEW",
                    severity="info",
                    message=f"Client clock differs from server time by {abs(inputs.clock_skew_seconds):.0f}s",
                    message_hi="फ़ोन की घड़ी और सर्वर समय में अंतर है",
                    details={
                        "skew_seconds": round(inputs.clock_skew_seconds, 1),
                        "limit_seconds": skew_limit_s,
                    },
                )
            )

    return flags
