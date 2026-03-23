from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    full_name: str | None = Field(default=None, max_length=128)


class UserPublic(BaseModel):
    username: str
    full_name: str | None = None
    is_active: bool
