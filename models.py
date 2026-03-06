from sqlalchemy import Column, Integer, String, ForeignKey, LargeBinary, Boolean, DateTime
from sqlalchemy.orm import relationship
from database import Base
from sqlalchemy.sql import func




# категории спорта
class SportCategory(Base):
    __tablename__ = "sport_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)

    sports = relationship(
        "Sport",
        back_populates="category",
        passive_deletes=True
    )


# виды спорта
class Sport(Base):
    __tablename__ = "sports"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)

    category_id = Column(
        Integer,
        ForeignKey("sport_categories.id", ondelete="RESTRICT"),
        nullable=False
    )

    category = relationship("SportCategory", back_populates="sports")
    veterans = relationship(
        "Veteran",
        back_populates="sport",
        passive_deletes=True
    )


# клубы ветеранов спорта
class Club(Base):
    __tablename__ = "clubs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    founded_year = Column(Integer)
    leader_lastname = Column(String)
    address = Column(String)

    veterans = relationship(
        "Veteran",
        back_populates="club",
        passive_deletes=True
    )


# ветераны спорта
class Veteran(Base):
    __tablename__ = "veterans"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String, nullable=False)
    gender = Column(String)
    age_group = Column(String)

    # храним фото прямо в БД
    photo = Column(LargeBinary, nullable=True)

    sport_id = Column(
        Integer,
        ForeignKey("sports.id", ondelete="RESTRICT"),
        nullable=False
    )

    club_id = Column(
        Integer,
        ForeignKey("clubs.id", ondelete="RESTRICT"),
        nullable=False
    )

    sport = relationship("Sport", back_populates="veterans")
    club = relationship("Club", back_populates="veterans")

    achievements = relationship(
        "Achievement",
        back_populates="veteran",
        cascade="all, delete",
        passive_deletes=True
    )


# рекорды ветеранов
class Achievement(Base):
    __tablename__ = "achievements"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    year = Column(Integer, nullable=False)

    veteran_id = Column(
        Integer,
        ForeignKey("veterans.id", ondelete="CASCADE"),
        nullable=False
    )

    veteran = relationship("Veteran", back_populates="achievements")


# пользователи
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    first_name = Column(String)
    last_name = Column(String)
    middle_name = Column(String)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # настройки пользователя
    default_pagination = Column(Integer, default=10)
