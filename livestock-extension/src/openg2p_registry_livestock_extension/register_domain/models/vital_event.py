"""VITAL EVENT lines — a child of LIVESTOCK.

Mirrors `g2p.livestock.vital.event`: births, mortalities and notifiable disease
episodes. The Odoo model overloads this record with the diagnosis fields for the
`disease` type and the offspring fields for `birth`, and both sets are kept here so a
single table still covers all three event types.
"""

from openg2p_registry_core.models.g2p_intake_form import G2PIntakeForm
from openg2p_registry_core.models import G2PRegister, G2PRegisterHistory
from sqlalchemy import Boolean, Date, Float, Integer, String, Text, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..services import G2PRegisterDomainServiceVitalEvent
from .enums import EventLocationEnum, GenderEnum, VitalEventCauseEnum, VitalEventTypeEnum


class G2PVitalEvent:

    ear_tag_id: Mapped[str] = mapped_column(String, nullable=True)
    species: Mapped[str] = mapped_column(String, nullable=True)  # Attribute lookup (LIVESTOCK_SPECIES)
    age: Mapped[str] = mapped_column(String, nullable=True)  # Copied from the animal at Ear Tag autofill time (G2R-57)
    event_type: Mapped[VitalEventTypeEnum] = mapped_column(String, nullable=True)  # VitalEventTypeEnum
    event_date: Mapped[str] = mapped_column(Date, nullable=True)
    cause: Mapped[VitalEventCauseEnum] = mapped_column(String, nullable=True)  # VitalEventCauseEnum
    location: Mapped[EventLocationEnum] = mapped_column(String, nullable=True)  # EventLocationEnum
    location_details: Mapped[str] = mapped_column(String, nullable=True)

    # Disease-type detail.
    disease_type: Mapped[list[str]] = mapped_column(JSONB, nullable=True)  # Attribute lookup (LIVESTOCK_DISEASE), several allowed
    date_onset: Mapped[str] = mapped_column(Date, nullable=True)
    date_resolution: Mapped[str] = mapped_column(Date, nullable=True)
    treatment: Mapped[str] = mapped_column(Text, nullable=True)
    veterinarian_name: Mapped[str] = mapped_column(String, nullable=True)
    is_notifiable: Mapped[bool] = mapped_column(Boolean, nullable=True)

    # Birth-type detail.
    offspring_count: Mapped[int] = mapped_column(Integer, nullable=True)
    offspring_ear_tag_prefix: Mapped[str] = mapped_column(String, nullable=True)
    # Sex of the newborn(s) — captured here because G2PRegisterAnimal.gender is
    # G2R-135 mandatory (see G2PRegisterDomainServiceAnimal._REQUIRED_FIELDS)
    # and nothing else on a Birth event can supply it: unlike species/breed,
    # a newborn's sex isn't the dam's, so it can't be copied off her Animal
    # row the way _create_offspring_profiles copies breed in the Odoo module.
    offspring_gender: Mapped[GenderEnum] = mapped_column(String, nullable=True)  # GenderEnum
    # Optional. A cross-bred litter (an improved sire on a local dam) is not the
    # dam's breed; left blank, the offspring take the dam's breed as before.
    offspring_breed: Mapped[str] = mapped_column(String, nullable=True)  # Attribute lookup (LIVESTOCK_BREED)
    # Optional birth weight (kg), copied onto each newborn's Animal row.
    offspring_weight: Mapped[float] = mapped_column(Float, nullable=True)
    # Set once post_approve has generated this Birth event's offspring Animal
    # rows, so re-approving (or re-running post_approve) never double-creates
    # them — mirrors g2p.livestock.vital.event.created_offspring_ids, simplified
    # to a flag since gen2 has no M2M field type to point back at the new rows.
    offspring_generated: Mapped[bool] = mapped_column(Boolean, nullable=True)
    # Comma-separated ear tag(s) reserved for the newborn(s) the moment this
    # row is saved as part of an intake-form section (the "Next" step) — see
    # G2PRegisterDomainServiceVitalEvent.post_intake_upsert — well before the
    # submission is approved/ingested. _create_offspring_animals reuses these
    # exact tags at that later point instead of generating fresh ones, so
    # what staff see here is guaranteed to be what the offspring end up with.
    offspring_ear_tags: Mapped[str] = mapped_column(String, nullable=True)

    reporting_officer: Mapped[str] = mapped_column(String, nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)


# All Register classes should have the prefix G2PRegister
class G2PRegisterVitalEvent(G2PRegister, G2PVitalEvent):
    __tablename__ = "g2p_register_vital_events"

    def get_search_text_fields(self) -> str:
        """Return vital event fields used to build search_text."""
        return G2PRegisterDomainServiceVitalEvent().construct_search_text(self.to_dict())

    def get_record_name_fields(self) -> str:
        """Return vital event record_name from domain service implementation."""
        return G2PRegisterDomainServiceVitalEvent().construct_record_name(self.to_dict())


# All Register History classes should have the prefix G2PRegisterHistory
class G2PRegisterHistoryVitalEvent(G2PRegisterHistory, G2PVitalEvent):
    __tablename__ = "g2p_register_history_vital_events"


# All Intake Form classes should have the prefix G2PIntakeForm
class G2PIntakeFormVitalEvent(G2PIntakeForm, G2PRegister, G2PVitalEvent):
    __tablename__ = "g2p_intake_form_vital_events"

    def get_search_text_fields(self) -> str:
        """Return vital event fields used to build search_text."""
        return G2PRegisterDomainServiceVitalEvent().construct_search_text(self.to_dict())

    def get_record_name_fields(self) -> str:
        """Return vital event record_name from domain service implementation."""
        return G2PRegisterDomainServiceVitalEvent().construct_record_name(self.to_dict())
