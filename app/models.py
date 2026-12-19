"""Central import of all SQLAlchemy models for Alembic metadata discovery."""

from app.core.database import Base
from app.modules.activity.models import ActivityEvent
from app.modules.agripulse.models import (
    AgriPulsePlan,
    AgriPulseRule,
    AgriPulseSetting,
    DemandEstimate,
    DemandTrigger,
    RainfallForecast,
    RainfallObservation,
    RainfallScenario,
    SimulationRun,
    WeatherCache,
)
from app.modules.auth.models import User
from app.modules.billing.models import Invoice, InvoiceLine, Payment, invoice_number_seq
from app.modules.bookings.models import Booking, BookingAllocation
from app.modules.fairqueue.models import (
    CropWindow,
    FairQueueConfig,
    FairQueueDecision,
    QueueOverride,
)
from app.modules.fieldproof.models import (
    EvidenceFile,
    FieldProofAnchor,
    FieldProofSetting,
    JobEvent,
    JobRecord,
)
from app.modules.fleet.models import (
    Breakdown,
    FuelLog,
    Machine,
    Operator,
    OperatorLeave,
    ServiceLog,
    ServiceLogPart,
    SparePart,
    ToolItem,
)
from app.modules.geo.models import Depot, GeoSetting, SpeedProfile, TravelTime, VillageRoad
from app.modules.intake.models import InboundRequest
from app.modules.jobs.models import Job, JobDowntime
from app.modules.master.models import (
    Farmer,
    FarmerGroup,
    Field,
    GroupRate,
    Service,
    ServiceRequirement,
    Village,
)
from app.modules.money.models import Expense, Loan, LoanPayment, Subsidy
from app.modules.notifications.models import AuditLog, Notification
from app.modules.reports.models import ReportShare
from app.modules.tools.models import ToolRental

__all__ = [
    "Base",
    "User",
    "Village",
    "FarmerGroup",
    "GroupRate",
    "Farmer",
    "Field",
    "Service",
    "ServiceRequirement",
    "Machine",
    "Operator",
    "OperatorLeave",
    "ToolItem",
    "FuelLog",
    "Breakdown",
    "ServiceLog",
    "SparePart",
    "ServiceLogPart",
    "Depot",
    "VillageRoad",
    "SpeedProfile",
    "GeoSetting",
    "TravelTime",
    "CropWindow",
    "FairQueueConfig",
    "QueueOverride",
    "FairQueueDecision",
    "EvidenceFile",
    "JobRecord",
    "JobEvent",
    "FieldProofAnchor",
    "FieldProofSetting",
    "InboundRequest",
    "Booking",
    "BookingAllocation",
    "Job",
    "JobDowntime",
    "ToolRental",
    "Invoice",
    "InvoiceLine",
    "Payment",
    "invoice_number_seq",
    "Expense",
    "Loan",
    "LoanPayment",
    "Subsidy",
    "Notification",
    "AuditLog",
    "ReportShare",
    "RainfallObservation",
    "RainfallForecast",
    "RainfallScenario",
    "SimulationRun",
    "AgriPulseRule",
    "DemandTrigger",
    "DemandEstimate",
    "AgriPulsePlan",
    "WeatherCache",
    "AgriPulseSetting",
    "ActivityEvent",
]
