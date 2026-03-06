from pydantic import BaseModel, EmailStr, field_validator
from typing import List, Optional
from datetime import datetime


class SportCategoryBase(BaseModel):
    name: str


class SportCategoryCreate(SportCategoryBase):
    pass


class SportCategory(SportCategoryBase):
    id: int

    class Config:
        from_attributes = True


class SportBase(BaseModel):
    name: str
    category_id: int


class SportCreate(SportBase):
    pass


class Sport(SportBase):
    id: int

    class Config:
        from_attributes = True


class ClubBase(BaseModel):
    name: str
    founded_year: int
    leader_lastname: str
    address: str


class ClubCreate(ClubBase):
    pass


class Club(ClubBase):
    id: int

    class Config:
        from_attributes = True


class AchievementBase(BaseModel):
    title: str
    year: int


class AchievementCreate(AchievementBase):
    veteran_id: int


class Achievement(AchievementBase):
    id: int
    veteran_id: int

    class Config:
        from_attributes = True


class VeteranBase(BaseModel):
    full_name: str
    gender: Optional[str] = None
    age_group: Optional[str] = None
    sport_id: int
    club_id: int


class VeteranCreate(BaseModel):
    full_name: str
    gender: Optional[str] = None
    age_group: Optional[str] = None
    sport_id: int
    club_id: int
    # photo будет обрабатываться отдельно через FormData


class Veteran(VeteranBase):
    id: int
    achievements: List[Achievement] = []

    class Config:
        from_attributes = True


# Для ответа при создании/обновлении без photo
class VeteranResponse(VeteranBase):
    id: int
    achievements: List[Achievement] = []

    class Config:
        from_attributes = True


class UserBase(BaseModel):
    username: str
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    middle_name: Optional[str] = None

class UserCreate(UserBase):
    password: str
    
    @field_validator('password')
    def password_must_be_strong(cls, v):
        if len(v) < 6:
            raise ValueError('Пароль должен содержать минимум 6 символов')
        return v

class UserUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    middle_name: Optional[str] = None
    email: Optional[EmailStr] = None

class ChangePassword(BaseModel):
    current_password: str
    new_password: str
    
    @field_validator('new_password')
    def new_password_must_be_strong(cls, v):
        if len(v) < 6:
            raise ValueError('Новый пароль должен содержать минимум 6 символов')
        return v

class UserSettings(BaseModel):
    default_pagination: int
    
    @field_validator('default_pagination')
    def pagination_must_be_valid(cls, v):
        if v not in [5, 10, 25, 50]:
            raise ValueError('Допустимые значения: 5, 10, 25, 50')
        return v

class User(UserBase):
    id: int
    is_active: bool
    is_superuser: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    default_pagination: int = 10
    
    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str
    user: User  # Добавляем информацию о пользователе

class TokenData(BaseModel):
    username: Optional[str] = None