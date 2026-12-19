"""Hindi templates and notification / audit query services."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.auth.models import User, UserRole
from app.modules.notifications.models import AuditLog, Notification

HINDI_TEMPLATES: dict[str, str] = {
    "booking_scheduled": (
        "नमस्ते {farmer_name}, आपकी {service_name} की बुकिंग दिनांक {date} "
        "को समय {start_time} से {end_time} के लिए तय हो गई है।"
    ),
    "booking_breakdown_reschedule": (
        "नमस्ते {farmer_name}, मशीन में खराबी के कारण आपकी {service_name} "
        "की बुकिंग पुनः शेड्यूल की जाएगी। असुविधा के लिए खेद है।"
    ),
    "mechanic_breakdown_alert": ("सूचना: मशीन {machine_code} में खराबी दर्ज की गई है: {description}"),
    "job_completed_confirm": (
        "नमस्ते {farmer_name}, आपकी {service_name} का काम पूरा हो गया है। कृपया ऐप में काम की पुष्टि करें।"
    ),
    "invoice_issued": (
        "नमस्ते {farmer_name}, आपका बिल नंबर {invoice_number} राशि ₹{amount} का जारी हो गया है। "
        "कृषि मशीन किराये पर GST लागू नहीं है (0%)।"
    ),
    "straw_reaper_followup": (
        "नमस्ते {farmer_name}, कम्बाइन कटाई पूरी होने पर पराली न जलाने हेतु "
        "आपके खेत '{field_name}' के लिए स्ट्रॉ रीपर की लंबित बुकिंग स्वतः बनाई गई है।"
    ),
    "payment_received": (
        "नमस्ते {farmer_name}, बिल {invoice_number} के विरुद्ध ₹{amount} का भुगतान प्राप्त हुआ। "
        "शेष राशि: ₹{balance}।"
    ),
    "job_reminder_day_before": (
        "स्मरण: नमस्ते {farmer_name}, कल दिनांक {date} को समय {start_time} पर "
        "आपकी {service_name} सेवा तय है।"
    ),
    "payment_overdue_reminder": (
        "स्मरण: नमस्ते {farmer_name}, आपका बिल {invoice_number} राशि ₹{balance} "
        "देय तिथि {due_date} से लंबित है। कृपया शीघ्र भुगतान करें।"
    ),
    "tool_overdue_alert": (
        "स्मरण: नमस्ते {farmer_name}, आपका किराये का उपकरण {tool_code} वापसी तिथि {due_date} से लंबित है।"
    ),
    "service_due_alert": ("रखरखाव सूचना: मशीन {machine_code} की सर्विस {remaining_hours} घंटे में देय है।"),
    "agripulse_trigger_alert": (
        "AgriPulse सूचना ({kind}): ग्राम {village_name} में नियम '{rule_name}' सक्रिय हुआ "
        "(वर्षा {cumulative_mm}/{threshold_mm} मिमी, अवधि प्रारंभ {window_start})।"
    ),
    "agripulse_farmer_outreach": (
        "नमस्ते {farmer_name}, आपके ग्राम {village_name} में मौसम के अनुसार {service_name} की उपयुक्त अवधि "
        "{window_start} से {window_end} तक है। समय पर स्लॉट हेतु ऐप या फ़ोन से बुकिंग करें।"
    ),
}


def render_template(template_key: str, **kwargs: object) -> str:
    template = HINDI_TEMPLATES.get(template_key, "{message}")
    return template.format(**kwargs)


def list_notifications(
    db: Session,
    *,
    current_user: User,
    farmer_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Notification], int]:
    stmt = select(Notification)
    if current_user.role in {UserRole.FARMER.value, UserRole.OPERATOR.value}:
        stmt = stmt.where(Notification.user_id == current_user.id)
    elif farmer_id is not None:
        stmt = stmt.where(Notification.farmer_id == farmer_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Notification.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def list_audit_logs(
    db: Session,
    *,
    entity: str | None = None,
    entity_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditLog], int]:
    stmt = select(AuditLog)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.at.desc()).limit(limit).offset(offset)).all()
    return list(rows), total
