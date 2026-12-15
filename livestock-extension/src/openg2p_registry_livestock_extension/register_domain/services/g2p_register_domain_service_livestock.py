import logging

from openg2p_registry_core.models import G2PRegisterChangeRequest
from openg2p_registry_core.services import G2PRegisterDomainService

from ...farmer_reference.profile import FarmerReferenceError, normalize_uid
from sqlalchemy import select

from .local_date import local_today
from .admin_area_sync import sync_admin_area
from .audit_snapshot import AuditSnapshotMixin

from .identifier_rules import title_case_label as _label
from .domain_validation_utils import (
    compose_farmer_name,
    is_blank,
    parse_date,
    sync_farmer_identity_to_livestock,
    validate_farmer_id,
    validate_mobile_number,
    validation_error,
)

_logger = logging.getLogger("g2p-register-domain-service")

# Livestock's own register_id and Farmer's, from g2p_register_definitions.sql.
# Livestock is a child register of Farmer (Livestock's master_register_id is
# Farmer's register_id). A Livestock record names its farmer by farmer_id (the
# Farmer Registry's Farmer ID), checked against the Farmer Registry at Submit
# (farmer_reference/validate.py). The platform's parent link,
# link_internal_record_id, is set only when this registry also holds that farmer.
LIVESTOCK_REGISTER_ID = "997676d3-7008-59f9-b23e-613ad79bbb08"
FARMER_REGISTER_ID = "f9c6a359-9563-5a43-b0fe-6c7e452037a3"


def _extension_models():
    """Import the extension's own models the same way the platform resolves
    the domain extension: through the "openg2p_registry_extensions" alias
    main.py points at this package's real module in sys.modules, not this
    package's own dotted name — see domain_validation_utils._animal_models's
    docstring for the full reasoning. Matters here specifically because
    G2PRegisterDomainFactory.get_domain_service (factory/g2p_register_domain_
    factory.py) resolves THIS service by importing
    "openg2p_registry_livestock_extension.register_domain.services" — the
    real name — so a plain "from ..models import ..." inside a method reached
    that way re-imports models.py under the real name too, and SQLAlchemy
    refuses the second declarative Table registration.
    """
    import importlib

    return importlib.import_module("openg2p_registry_extensions.register_domain.models")


def mark_verified(register_row) -> bool:
    """An approved intake reaching the register is VERIFIED, dated today.

    post_ingest runs once per approved intake on
    every channel (web, ODK, File Import), after the approval chain, which is
    the moment a holding is verified. An ARCHIVED holding and one already
    VERIFIED are left alone. True if the state changed.
    """
    enum = _extension_models().LivestockStateEnum
    if register_row.state in (enum.VERIFIED.value, enum.ARCHIVED.value):
        return False
    register_row.state = enum.VERIFIED.value
    register_row.state_date = local_today()
    return True


class G2PRegisterDomainServiceLivestock(AuditSnapshotMixin, G2PRegisterDomainService):

    async def validate_domain_attributes(self, records: list[dict]):
        from .field_rules import validate_record_fields
        await validate_record_fields(records)
        for record in records:
            # NOT required here, unlike the Farmer register's own copy of
            # these two fields: the "Farmer Details" section's farmer_id/
            # fayda_fan_id are a display-only mirror of the linked Farmer and
            # are never actually populated through this per-section save (see
            # g2p_intake_form_livestocks — 0/23 rows have ever had a
            # non-blank farmer_id here); they get copied over from the Farmer
            # register at finalize/approval time instead. Requiring them here
            # blocked every Livestock intake at this section regardless of
            # what the user typed.
            self._validate_farmer_id(record)
            self._validate_fayda_fan_id(record)
            self._validate_mobile_number(record, "surveyor_mobile_number")
            self._validate_mobile_number(record, "supervisor_mobile_number")
            self._validate_not_in_future(record, "registration_date")

    def _validate_farmer_id(self, record: dict) -> None:
        validate_farmer_id(record)

    def _validate_fayda_fan_id(self, record: dict) -> None:
        value = record.get("fayda_fan_id")
        if value is None or str(value).strip() == "":
            return
        try:
            record["fayda_fan_id"] = normalize_uid(value)
        except FarmerReferenceError:
            validation_error("Fayda ID (FAN): enter exactly 16 digits, optionally spaced in four groups. Use the FIN field for a 12-digit FIN")

    def _validate_mobile_number(self, record: dict, field: str) -> None:
        validate_mobile_number(record, field)

    def _validate_not_in_future(self, record: dict, field: str) -> None:
        value = parse_date(record.get(field))
        if value is not None and value > local_today():
            validation_error(f"{_label(field)}: the date cannot be in the future")

    async def post_intake_upsert(self, rows: list, session) -> None:
        """Right after a Livestock-register section (Survey Personnel, Location)
        is saved: if the Farmer section was saved earlier, copy the farmer's
        identity onto these Livestock intake row(s) — the mirror of the Farmer
        service's hook, so the copy happens whichever section comes first. See
        sync_farmer_identity_to_livestock."""
        by_ref: dict[str, list] = {}
        for row in rows:
            await sync_admin_area(row)
            ref = getattr(row, "application_reference", None)
            if ref:
                by_ref.setdefault(str(ref), []).append(row)
        for ref, group in by_ref.items():
            await sync_farmer_identity_to_livestock(session, ref, livestock_rows=group)

    async def post_approve(self, change_request: G2PRegisterChangeRequest, session) -> None:
        """Copy the linked Farmer's identity onto this Livestock record —
        see validate_domain_attributes' comment above: farmer_id/fayda_fan_id/
        farmer_name here are meant to be "a display-only mirror ... copied
        over from the Farmer register at finalize/approval time", but nothing
        had ever actually performed that copy (hence "0/23 rows have ever had
        a non-blank farmer_id here"). Covers editing an already-approved
        Livestock record; see post_ingest, below, for a still-draft record's
        first approval.
        """
        if change_request.section_register_id != LIVESTOCK_REGISTER_ID:
            return

        G2PRegisterLivestock = _extension_models().G2PRegisterLivestock

        livestock = (
            await session.execute(
                select(G2PRegisterLivestock).where(
                    G2PRegisterLivestock.internal_record_id == change_request.internal_record_id
                )
            )
        ).scalar_one_or_none()
        if not livestock:
            return
        # A Location edit writes the dropdowns' ids; refresh the names from them.
        await sync_admin_area(livestock)
        await self._link_local_farmer(livestock, session)

    async def post_ingest(self, register_id: str, register_row, session) -> None:
        if register_id != LIVESTOCK_REGISTER_ID:
            return
        mark_verified(register_row)
        await sync_admin_area(register_row)
        await self._link_local_farmer(register_row, session)
        from .domain_validation_utils import refresh_total_animals

        await refresh_total_animals(session, register_row.internal_record_id)

    async def _link_local_farmer(self, livestock, session) -> None:
        from ...farmer_reference.link import fill_farmer_name, link_local_farmer
        farmer_model = _extension_models().G2PRegisterFarmer
        await link_local_farmer(session, farmer_model, livestock)
        await fill_farmer_name(session, farmer_model, livestock)

    def construct_search_text(self, payload: dict, extra: list[str] = None) -> str:
        _logger.info("Constructing search text for livestock record")

        keys = [
            "functional_record_id",
            "oan_id",
            "farmer_name",
            "farmer_id",
            "fayda_fan_id",
            "secondary_identifier",
            "status",
            "state",
            "source_system",
            "surveyor_name",
            "supervisor_name",
            "region",
            "zone",
            "woreda",
            "kebele",
            "country_code",
        ]
        search_text = []
        if extra:
            search_text.extend(str(item).strip() for item in extra if str(item).strip())
        search_text.extend(
            str(payload.get(key) or "").strip()
            for key in keys
            if str(payload.get(key) or "").strip()
        )

        return " ".join(search_text).strip()

    def construct_record_name(self, payload: dict, extra: list[str] = None) -> str:
        _logger.info("Constructing record name for livestock record")

        # Farmer name only. Appending the OAN id here put the name and a long
        # identifier on one line in the register list, where the id is already
        # shown as its own column.
        keys = ["farmer_name"]
        record_name = []
        if extra:
            record_name.extend(str(item).strip() for item in extra if str(item).strip())
        record_name.extend(
            str(payload.get(key) or "").strip()
            for key in keys
            if str(payload.get(key) or "").strip()
        )

        return " ".join(record_name).strip()

    def compute_deduplication_score_for_register(
        self, change_request_id, register_id, incoming_data, session
    ):
        """Score each intake row once per (submission, register), not once per
        form section.

        Workaround for the platform's deduplication_intake_forms_vs_register
        worker: it loops over every section of the form whose register has
        purpose REGISTER and, for each, loads the whole intake row and asks
        this method to score it. The Livestock form has three such sections
        (Farmer Details, Survey Personnel, Location) all backed by this one
        register, so the same row was scored three times and the same match
        was written three times — showing one duplicate as three cards with a
        "03" badge in the intake dedup tab. The score itself is right; only
        the repeats are dropped here. The worker uses one session for the
        whole task, so noting "already scored" on session.info is scoped to
        exactly one worker run. Keyed on the row's own id as well, so a
        register section with several rows still scores each row.

        The proper fix is for the worker to visit each register once,
        regardless of how many sections point at it; drop this override once
        the platform does that.
        """
        if self._already_scored_in_this_run(
            "livestock_dedup_scored_vs_register", change_request_id, register_id, incoming_data, session
        ):
            return []
        return super().compute_deduplication_score_for_register(
            change_request_id, register_id, incoming_data, session
        )

    def compute_deduplication_score_for_change_request(
        self, change_request_id, register_id, incoming_data, other_change_requests, session
    ):
        """Same workaround as compute_deduplication_score_for_register, above,
        for the intake-vs-intake path: deduplication_intake_forms_vs_intake_
        forms_worker walks the same three sections and asked for the same row
        to be scored three times, so the "Intake Possible Duplicates" tab
        showed one other submission as three cards. Its own "best score per
        candidate" pass only runs within one call, not across the three. The
        change-request worker also calls this method, once per change
        request, so nothing is skipped on that path.
        """
        if self._already_scored_in_this_run(
            "livestock_dedup_scored_vs_intake", change_request_id, register_id, incoming_data, session
        ):
            return []
        return super().compute_deduplication_score_for_change_request(
            change_request_id, register_id, incoming_data, other_change_requests, session
        )

    @staticmethod
    def _already_scored_in_this_run(bucket, change_request_id, register_id, incoming_data, session) -> bool:
        key = (
            str(change_request_id),
            str(register_id),
            str((incoming_data or {}).get("internal_record_id")),
        )
        scored = session.info.setdefault(bucket, set())
        if key in scored:
            _logger.info(
                "Skipping repeat dedup scoring of the same row for submission "
                f"{change_request_id}, register {register_id} ({bucket})"
            )
            return True
        scored.add(key)
        return False
