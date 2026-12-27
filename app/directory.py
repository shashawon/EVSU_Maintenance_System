"""Maintenance Secretary management of personnel and departments."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Department, Personnel
from app.security import ADMIN, require_roles

router = APIRouter(tags=["Administration"], dependencies=[Depends(require_roles(ADMIN))])
DB = Annotated[Session, Depends(get_db)]
FullName = Annotated[str, Field(min_length=1, max_length=200)]
DepartmentName = Annotated[str, Field(min_length=1, max_length=150)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NewPerson(Input):
    full_name: FullName


class NewDepartment(Input):
    name: DepartmentName


class Changes(Input):
    is_active: StrictBool | None = None

    @model_validator(mode="after")
    def check_changes(self):
        if not self.model_fields_set or None in self.model_dump(exclude_unset=True).values():
            raise ValueError("Supply a name or an active flag without null values")
        return self


class PersonChanges(Changes):
    full_name: FullName | None = None


class DepartmentChanges(Changes):
    name: DepartmentName | None = None


def find_record(db, model, record_id, lock=False):
    row = db.get(model, record_id, with_for_update=lock or None)
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


def save(db, row, data):
    values = data.model_dump(exclude_unset=True)
    if "name" in values:
        # Serialize case-insensitive duplicate checks without changing the schema.
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("LOCK TABLE departments IN SHARE ROW EXCLUSIVE MODE"))
        name = " ".join(values["name"].split())
        for key, existing in db.execute(select(Department.id, Department.name)):
            if key != row.id and " ".join(existing.split()).casefold() == name.casefold():
                raise HTTPException(409, "Department name already exists")
        values["name"] = name
    for field, value in values.items():
        setattr(row, field, value)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Record conflicts with existing data") from None
    db.refresh(row)
    return row


@router.get("/personnel")
def personnel(db: DB):
    return db.scalars(select(Personnel).order_by(Personnel.full_name, Personnel.id)).all()


@router.get("/personnel/{person_id}")
def person(person_id: int, db: DB):
    return find_record(db, Personnel, person_id)


@router.post("/personnel", status_code=201)
def create_person(data: NewPerson, db: DB):
    return save(db, Personnel(), data)


@router.patch("/personnel/{person_id}")
def edit_person(person_id: int, data: PersonChanges, db: DB):
    return save(db, find_record(db, Personnel, person_id, lock=True), data)


@router.get("/departments")
def departments(db: DB):
    return db.scalars(select(Department).order_by(Department.name)).all()


@router.get("/departments/{department_id}")
def department(department_id: int, db: DB):
    return find_record(db, Department, department_id)


@router.post("/departments", status_code=201)
def create_department(data: NewDepartment, db: DB):
    return save(db, Department(), data)


@router.patch("/departments/{department_id}")
def edit_department(department_id: int, data: DepartmentChanges, db: DB):
    return save(db, find_record(db, Department, department_id, lock=True), data)
