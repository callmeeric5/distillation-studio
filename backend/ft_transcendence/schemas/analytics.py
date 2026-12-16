from pydantic import BaseModel

from .organisations import Category, OrganisationOut


class LevelCounts(BaseModel):
    low: int = 0
    medium: int = 0
    high: int = 0


class TypeStat(BaseModel):
    type: Category
    count: int
    average_risk: int


class YearStat(BaseModel):
    year: int
    count: int


class Summary(BaseModel):
    total: int
    average_risk: int
    dormant: int
    levels: LevelCounts
    types: list[TypeStat]
    years: list[YearStat]
    top: list[OrganisationOut]
