"""ANIMAL lines — a child of LIVESTOCK.

Mirrors `g2p.livestock.registry.line`: the individual animal profile carrying the ear
tag that makes it traceable. Species and breed are attribute lookups so the catalogue
can grow without a migration; sex, health and vaccination status are closed sets.
"""

from openg2p_registry_core.models.g2p_intake_form import G2PIntakeForm
from openg2p_registry_core.models import G2PRegister, G2PRegisterHistory
from sqlalchemy import Date, Integer, Numeric, String, select
from sqlalchemy.orm import Mapped, mapped_column

from ..services import G2PRegisterDomainServiceAnimal
from .enums import (
    AnimalStateEnum, GenderEnum, HealthStatusEnum, VaccinationStatusEnum,
)


class G2PAnimal:

    ear_tag_id: Mapped[str] = mapped_column(String, nullable=True)
    secondary_identifier: Mapped[str] = mapped_column(String, nullable=True)
    animal_name: Mapped[str] = mapped_column(String, nullable=True)
    species: Mapped[str] = mapped_column(String, nullable=True)   # Attribute lookup (LIVESTOCK_SPECIES)
    breed: Mapped[str] = mapped_column(String, nullable=True)     # Attribute lookup (LIVESTOCK_BREED)
    colour: Mapped[str] = mapped_column(String, nullable=True)
    # Head count for a species recorded as a group rather than one row per
    # individual (poultry, beehive — see G2PRegisterDomainServiceAnimal's
    # _FLOCK_SPECIES). Unused/blank for an individually-tracked animal, where
    # one row already *is* one animal. secondary_identifier on a flock row
    # names the flock/batch/hive, not a single bird.
    quantity: Mapped[int] = mapped_column(Integer, nullable=True)
    gender: Mapped[GenderEnum] = mapped_column(String, nullable=True)  # GenderEnum
    date_of_birth: Mapped[str] = mapped_column(Date, nullable=True)
    age: Mapped[str] = mapped_column(String, nullable=True)
    weight: Mapped[float] = mapped_column(Numeric, nullable=True)
    health_status: Mapped[HealthStatusEnum] = mapped_column(String, nullable=True)  # HealthStatusEnum
    vaccination_status: Mapped[VaccinationStatusEnum] = mapped_column(String, nullable=True)  # VaccinationStatusEnum
    registration_date: Mapped[str] = mapped_column(Date, nullable=True)
    state: Mapped[AnimalStateEnum] = mapped_column(String, nullable=True)  # AnimalStateEnum


# All Register classes should have the prefix G2PRegister
class G2PRegisterAnimal(G2PRegister, G2PAnimal):
    __tablename__ = "g2p_register_animals"

    # G2R-135 mandatory constraints — overridden non-nullable here rather than
    # on G2PAnimal itself: the mixin is shared with G2PIntakeFormAnimal, where
    # a legitimate partial draft (saved mid-entry, filled in later) can't be
    # forced to have these yet. Only the approved register — the one entity
    # this requirement is actually about — enforces them at the DB level.
    #
    # ear_tag_id is NOT in this list: which identifier is mandatory now
    # depends on species (see G2PRegisterDomainServiceAnimal's
    # _EAR_TAG_EXEMPT_SPECIES) — poultry/beehive use secondary_identifier
    # instead, since they have no ear to tag — so it can no longer be a
    # blanket NOT NULL at the DB level. That "one of the two, which one
    # depends on species" rule is enforced in the domain service
    # (_validate_identifier_required), the same place species/breed-scoped
    # uniqueness on either identifier is enforced.
    species: Mapped[str] = mapped_column(String, nullable=False)   # Attribute lookup (LIVESTOCK_SPECIES)
    gender: Mapped[GenderEnum] = mapped_column(String, nullable=False)  # GenderEnum

    def get_search_text_fields(self) -> str:
        """Return animal fields used to build search_text."""
        return G2PRegisterDomainServiceAnimal().construct_search_text(self.to_dict())

    def get_record_name_fields(self) -> str:
        """Return animal record_name from domain service implementation."""
        return G2PRegisterDomainServiceAnimal().construct_record_name(self.to_dict())


# All Register History classes should have the prefix G2PRegisterHistory
class G2PRegisterHistoryAnimal(G2PRegisterHistory, G2PAnimal):
    __tablename__ = "g2p_register_history_animals"


# All Intake Form classes should have the prefix G2PIntakeForm
class G2PIntakeFormAnimal(G2PIntakeForm, G2PRegister, G2PAnimal):
    __tablename__ = "g2p_intake_form_animals"

    def get_search_text_fields(self) -> str:
        """Return animal fields used to build search_text."""
        return G2PRegisterDomainServiceAnimal().construct_search_text(self.to_dict())

    def get_record_name_fields(self) -> str:
        """Return animal record_name from domain service implementation."""
        return G2PRegisterDomainServiceAnimal().construct_record_name(self.to_dict())
