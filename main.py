from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi.responses import Response
from fastapi import UploadFile, File, Form
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
import hashlib

from fastapi.middleware.cors import CORSMiddleware

import models
import schemas
from database import engine, get_db, SessionLocal


# создаём таблицы
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Veterans Sport API",
    description="REST API для учета ветеранов спорта",
    version="1.0.0"
)

origins = [
    "http://localhost:9000",
    "http://127.0.0.1:9000",
    "http://localhost:5173",  # Vite dev server
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Настройки аутентификации
SECRET_KEY = "09d25e094faa6ca2556c818166b7a9563b93f7099f6f0f4caa6cf63b88e8d3e7"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


def get_password_hash(password: str) -> str:
    # Используем SHA256 с солью для простоты
    salt = "veterans_sport_salt"
    return hashlib.sha256((password + salt).encode()).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return get_password_hash(plain_password) == hashed_password


def authenticate_user(db: Session, username: str, password: str) -> Optional[models.User]:
    user = db.query(models.User).filter(models.User.username == username).first()
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta 
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> models.User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Невалидные учетные данные",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(models.User).filter(models.User.username == username).first()
    if user is None:
        raise credentials_exception
    return user


async def get_current_active_user(
    current_user: models.User = Depends(get_current_user)
) -> models.User:
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Пользователь неактивен")
    return current_user


# Создание администратора при первом запуске
def create_admin_user():
    db = SessionLocal()
    try:
        admin = db.query(models.User).filter(models.User.username == "admin").first()
        if not admin:
            hashed_password = get_password_hash("admin123")
            admin = models.User(
                username="admin",
                email="admin@example.com",
                first_name="Администратор",
                last_name="Системы",
                hashed_password=hashed_password,
                is_superuser=True
            )
            db.add(admin)
            db.commit()
            print("Создан администратор: логин - admin, пароль - admin123")
    finally:
        db.close()


# Аутентификация и пользователи
@app.post("/auth/register", response_model=schemas.User)
def register(user: schemas.UserCreate, db: Session = Depends(get_db)):
    # Проверяем, существует ли пользователь
    db_user = db.query(models.User).filter(
        (models.User.username == user.username) | (models.User.email == user.email)
    ).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Пользователь с таким логином или email уже существует")

    # Создаем нового пользователя
    hashed_password = get_password_hash(user.password)
    db_user = models.User(
        username=user.username,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        middle_name=user.middle_name,
        hashed_password=hashed_password
    )

    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


@app.post("/auth/login", response_model=schemas.Token)
async def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": schemas.User.from_orm(user)
    }


@app.get("/auth/me", response_model=schemas.User)
async def read_users_me(
    current_user: models.User = Depends(get_current_active_user)
):
    return current_user


@app.put("/auth/me", response_model=schemas.User)
async def update_user_me(
    user_update: schemas.UserUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if user_update.email:
        # Проверяем, не занят ли email другим пользователем
        existing_user = db.query(models.User).filter(
            models.User.email == user_update.email,
            models.User.id != current_user.id
        ).first()
        if existing_user:
            raise HTTPException(status_code=400, detail="Email уже используется другим пользователем")

    # Обновляем поля
    for field, value in user_update.dict(exclude_unset=True).items():
        if value is not None:
            setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)
    return current_user


@app.post("/auth/me/change-password")
async def change_password(
    password_data: schemas.ChangePassword,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Проверяем текущий пароль
    if not verify_password(password_data.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Текущий пароль неверен")

    # Обновляем пароль
    current_user.hashed_password = get_password_hash(password_data.new_password)
    db.commit()
    return {"message": "Пароль успешно обновлен"}


@app.put("/auth/me/settings", response_model=schemas.User)
async def update_user_settings(
    settings: schemas.UserSettings,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    current_user.default_pagination = settings.default_pagination
    db.commit()
    db.refresh(current_user)
    return current_user


# CATEGORIES (защищенные endpoints)
@app.post("/categories", response_model=schemas.SportCategory)
def create_category(
    category: schemas.SportCategoryCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_category = models.SportCategory(name=category.name)
    db.add(db_category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Category already exists")

    db.refresh(db_category)
    return db_category


@app.get("/categories", response_model=list[schemas.SportCategory])
def get_categories(db: Session = Depends(get_db)):
    return db.query(models.SportCategory).all()


@app.put("/categories/{category_id}", response_model=schemas.SportCategory)
def update_category(
    category_id: int,
    category: schemas.SportCategoryCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_category = db.get(models.SportCategory, category_id)
    if not db_category:
        raise HTTPException(status_code=404, detail="Category not found")

    db_category.name = category.name
    db.commit()
    db.refresh(db_category)
    return db_category


@app.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_category = db.get(models.SportCategory, category_id)
    if not db_category:
        raise HTTPException(
            status_code=404,
            detail="Category not found"
        )

    try:
        db.delete(db_category)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete category due to related records"
        )


# SPORTS (защищенные endpoints)
@app.post("/sports", response_model=schemas.Sport)
def create_sport(
    sport: schemas.SportCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_sport = models.Sport(**sport.dict())
    db.add(db_sport)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid category reference")

    db.refresh(db_sport)
    return db_sport


@app.get("/sports", response_model=list[schemas.Sport])
def get_sports(db: Session = Depends(get_db)):
    return db.query(models.Sport).all()


@app.put("/sports/{sport_id}", response_model=schemas.Sport)
def update_sport(
    sport_id: int,
    sport: schemas.SportCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_sport = db.get(models.Sport, sport_id)
    if not db_sport:
        raise HTTPException(status_code=404, detail="Sport not found")

    db_sport.name = sport.name
    db_sport.category_id = sport.category_id

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid category reference")

    db.refresh(db_sport)
    return db_sport


@app.delete(
    "/sports/{sport_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_sport(
    sport_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_sport = db.get(models.Sport, sport_id)
    if not db_sport:
        raise HTTPException(
            status_code=404,
            detail="Sport not found"
        )

    try:
        db.delete(db_sport)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete sport due to related records"
        )


# CLUBS (защищенные endpoints)
@app.post("/clubs", response_model=schemas.Club)
def create_club(
    club: schemas.ClubCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_club = models.Club(**club.dict())
    db.add(db_club)
    db.commit()
    db.refresh(db_club)
    return db_club


@app.get("/clubs", response_model=list[schemas.Club])
def get_clubs(db: Session = Depends(get_db)):
    return db.query(models.Club).all()


@app.put("/clubs/{club_id}", response_model=schemas.Club)
def update_club(
    club_id: int,
    club: schemas.ClubCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_club = db.get(models.Club, club_id)
    if not db_club:
        raise HTTPException(status_code=404, detail="Club not found")

    db_club.name = club.name
    db_club.founded_year = club.founded_year
    db_club.leader_lastname = club.leader_lastname
    db_club.address = club.address

    db.commit()
    db.refresh(db_club)
    return db_club


@app.delete(
    "/clubs/{club_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_club(
    club_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_club = db.get(models.Club, club_id)
    if not db_club:
        raise HTTPException(
            status_code=404,
            detail="Club not found"
        )

    try:
        db.delete(db_club)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete club due to related records"
        )


# VETERANS (защищенные endpoints)
@app.post("/veterans", response_model=schemas.VeteranResponse)
async def create_veteran(
    full_name: str = Form(...),
    gender: str | None = Form(None),
    age_group: str | None = Form(None),
    sport_id: int = Form(...),
    club_id: int = Form(...),
    photo: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    photo_bytes = await photo.read() if photo else None

    db_veteran = models.Veteran(
        full_name=full_name,
        gender=gender,
        age_group=age_group,
        sport_id=sport_id,
        club_id=club_id,
        photo=photo_bytes
    )

    try:
        db.add(db_veteran)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid sport or club reference")

    db.refresh(db_veteran)

    # Возвращаем без поля photo
    response = schemas.VeteranResponse.from_orm(db_veteran)
    response.achievements = db_veteran.achievements

    return response


@app.get("/veterans", response_model=list[schemas.VeteranResponse])
def get_veterans(db: Session = Depends(get_db)):
    veterans = db.query(models.Veteran).all()
    return [
        schemas.VeteranResponse.from_orm(vet) for vet in veterans
    ]


@app.get("/veterans/{veteran_id}", response_model=schemas.VeteranResponse)
def get_veteran(veteran_id: int, db: Session = Depends(get_db)):
    db_veteran = db.get(models.Veteran, veteran_id)
    if not db_veteran:
        raise HTTPException(status_code=404, detail="Veteran not found")

    response = schemas.VeteranResponse.from_orm(db_veteran)
    response.achievements = db_veteran.achievements

    return response


@app.put("/veterans/{veteran_id}", response_model=schemas.VeteranResponse)
async def update_veteran(
    veteran_id: int,
    full_name: str = Form(...),
    gender: str | None = Form(None),
    age_group: str | None = Form(None),
    sport_id: int = Form(...),
    club_id: int = Form(...),
    photo: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_veteran = db.get(models.Veteran, veteran_id)
    if not db_veteran:
        raise HTTPException(status_code=404, detail="Veteran not found")

    db_veteran.full_name = full_name
    db_veteran.gender = gender
    db_veteran.age_group = age_group
    db_veteran.sport_id = sport_id
    db_veteran.club_id = club_id

    if photo:
        db_veteran.photo = await photo.read()

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid sport or club reference")

    db.refresh(db_veteran)

    response = schemas.VeteranResponse.from_orm(db_veteran)
    response.achievements = db_veteran.achievements

    return response


@app.get("/veterans/{veteran_id}/photo")
def get_veteran_photo(veteran_id: int, db: Session = Depends(get_db)):
    db_veteran = db.get(models.Veteran, veteran_id)
    if not db_veteran or not db_veteran.photo:
        raise HTTPException(status_code=404, detail="Photo not found")
    return Response(content=db_veteran.photo, media_type="image/jpeg")


@app.delete("/veterans/{veteran_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_veteran(
    veteran_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_veteran = db.get(models.Veteran, veteran_id)
    if not db_veteran:
        raise HTTPException(status_code=404, detail="Veteran not found")

    try:
        db.delete(db_veteran)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Cannot delete veteran due to related records")


# ACHIEVEMENTS (защищенные endpoints)
@app.post("/achievements/", response_model=schemas.Achievement)
def create_achievement(
    achievement: schemas.AchievementCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_achievement = models.Achievement(**achievement.dict())

    try:
        db.add(db_achievement)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Invalid veteran reference"
        )

    db.refresh(db_achievement)
    return db_achievement


@app.get("/achievements", response_model=list[schemas.Achievement])
def get_achievements(db: Session = Depends(get_db)):
    return db.query(models.Achievement).all()


@app.put("/achievements/{achievement_id}", response_model=schemas.Achievement)
def update_achievement(
    achievement_id: int,
    achievement: schemas.AchievementCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_achievement = db.get(models.Achievement, achievement_id)
    if not db_achievement:
        raise HTTPException(status_code=404, detail="Achievement not found")

    db_achievement.title = achievement.title
    db_achievement.year = achievement.year
    db_achievement.veteran_id = achievement.veteran_id

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid veteran reference")

    db.refresh(db_achievement)
    return db_achievement


@app.delete(
    "/achievements/{achievement_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_achievement(
    achievement_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_active_user)
):
    db_achievement = db.get(models.Achievement, achievement_id)
    if not db_achievement:
        raise HTTPException(status_code=404, detail="Achievement not found")

    db.delete(db_achievement)
    db.commit()


# Создание администратора при запуске
create_admin_user()