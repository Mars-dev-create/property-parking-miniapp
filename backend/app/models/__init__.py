"""SQLAlchemy models and shared governance mixins."""

from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.billing import (
    ParkingFeeBill,
    Payment,
    PaymentBatch,
    PropertyFeeBill,
    ShopFeeBill,
)
from app.models.buildings import (
    Building,
    BuildingFloor,
    BuildingUnit,
    Room,
    RoomCommunicationLog,
    RoomPropertyFeeYear,
)
from app.models.chat import (
    ChatMediaCheck,
    ChatMessage,
    ChatModerationRecord,
    ChatReadState,
    ChatReport,
)
from app.models.exports import ExportDownloadGrant, ExportJob
from app.models.files import FileBinding, StoredFile
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupResourceScope,
    Permission,
    PrivacyConsent,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
    UserSubjectBinding,
)
from app.models.imports import DataImportJob
from app.models.invitations import Invitation
from app.models.notifications import Notification, OutboxWorkerHeartbeat
from app.models.parking import (
    ParkingLedger,
    ParkingReservation,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)
from app.models.parking_map import ParkingMap, ParkingMapVersion
from app.models.people import RoomSubjectBinding, Subject, SubjectContact
from app.models.profile import UserSettings
from app.models.room_features import RoomFeatureRecord
from app.models.security import RateLimitBucket
from app.models.shops import Shop, ShopSubjectBinding
from app.models.statistics_snapshots import StatisticsMonthlySnapshot
from app.models.utilities import UtilityMeter, UtilityMeterReplacement, UtilityRecord
from app.models.vehicles import RoomVehicleBinding, Vehicle
from app.models.workspace_persistence import (
    IdempotencyRecord,
    Plan,
    Subscription,
    SubscriptionOrder,
    SubscriptionPaymentEvent,
    SubscriptionRefund,
)

__all__ = [
    "AuditLog",
    "Building",
    "ChatMediaCheck",
    "ChatMessage",
    "ChatModerationRecord",
    "ChatReadState",
    "ChatReport",
    "BuildingFloor",
    "BuildingUnit",
    "Community",
    "DataImportJob",
    "ExportDownloadGrant",
    "ExportJob",
    "FileBinding",
    "Group",
    "GroupMember",
    "GroupResourceScope",
    "IdempotencyRecord",
    "Invitation",
    "Notification",
    "OutboxEvent",
    "OutboxWorkerHeartbeat",
    "ParkingLedger",
    "ParkingReservation",
    "ParkingFeeBill",
    "ParkingSpace",
    "ParkingSubjectBinding",
    "ParkingVehicleBinding",
    "ParkingMap",
    "ParkingMapVersion",
    "Payment",
    "PaymentBatch",
    "Plan",
    "Permission",
    "PrivacyConsent",
    "PropertyFeeBill",
    "RateLimitBucket",
    "Role",
    "RolePermission",
    "Room",
    "RoomCommunicationLog",
    "RoomFeatureRecord",
    "RoomPropertyFeeYear",
    "RoomSubjectBinding",
    "RoomVehicleBinding",
    "Session",
    "Shop",
    "ShopFeeBill",
    "ShopSubjectBinding",
    "StoredFile",
    "Subscription",
    "SubscriptionOrder",
    "SubscriptionPaymentEvent",
    "SubscriptionRefund",
    "StatisticsMonthlySnapshot",
    "Subject",
    "SubjectContact",
    "Tenant",
    "UserSubjectBinding",
    "UserProfile",
    "UserSettings",
    "UtilityMeter",
    "UtilityMeterReplacement",
    "UtilityRecord",
    "Vehicle",
]
