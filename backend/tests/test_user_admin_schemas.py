"""Validation for account settings and user management requests."""

import pytest
from pydantic import ValidationError

from app.schemas.user_admin import DepartmentUpdate, PasswordChange, UserCreate, UserUpdate

VALID = {
    "employee_id": "WM-2001",
    "full_name": "Test Worker",
    "email": "test.worker@urbanatc.demo",
    "role": "FIELD_WORKER",
    "department": "WATER",
    "password": "Worker2026",
}


def test_employee_id_and_email_are_normalised() -> None:
    body = UserCreate.model_validate(
        {**VALID, "employee_id": " wm-2001 ", "email": " Test.Worker@UrbanATC.demo "}
    )
    assert body.employee_id == "WM-2001"
    assert body.email == "test.worker@urbanatc.demo"


@pytest.mark.parametrize("employee_id", ["", "-WM", "WM 2001", "W", "X" * 21])
def test_bad_employee_ids_are_rejected(employee_id: str) -> None:
    with pytest.raises(ValidationError):
        UserCreate.model_validate({**VALID, "employee_id": employee_id})


@pytest.mark.parametrize("email", ["no-at-sign", "a@b", "two@@urbanatc.demo", "a b@c.de"])
def test_bad_emails_are_rejected(email: str) -> None:
    with pytest.raises(ValidationError):
        UserCreate.model_validate({**VALID, "email": email})


@pytest.mark.parametrize("password", ["short1", "lettersonly", "12345678", "x" * 129])
def test_weak_passwords_are_rejected(password: str) -> None:
    with pytest.raises(ValidationError):
        UserCreate.model_validate({**VALID, "password": password})
    with pytest.raises(ValidationError):
        PasswordChange.model_validate({"current_password": "old", "new_password": password})


def test_update_tracks_only_the_fields_sent() -> None:
    body = UserUpdate.model_validate({"department": None, "is_active": False})
    assert body.model_fields_set == {"department", "is_active"}


def test_department_reason_is_optional_in_the_schema() -> None:
    # The service requires it when deactivating; renaming needs none.
    assert DepartmentUpdate.model_validate({"name": "Water Services"}).reason is None
