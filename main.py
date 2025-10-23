from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional
import json
import os
import shutil
from pathlib import Path
import uuid

app = FastAPI(title="IngroupStS")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Создаем директории для хранения данных
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
DATA_FILE = "data.json"

# Pydantic модели с валидацией


class PersonBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100,
                      description="Имя человека")

    @field_validator('name')
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError('Имя не может быть пустым')
        return v.strip()


class Person(PersonBase):
    id: str = Field(..., description="Уникальный идентификатор")
    photo_url: str = Field(..., description="URL фотографии")


class PersonUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)

    @field_validator('name')
    def validate_name(cls, v):
        if v is not None and not v.strip():
            raise ValueError('Имя не может быть пустым')
        return v.strip() if v else v

# Функции для работы с данными


def load_data() -> List[dict]:
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def save_data(data: List[dict]):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# Инициализация данных при старте


@app.lifespan("startup")
async def startup_event():
    if not os.path.exists(DATA_FILE):
        initial_data = [
            {"id": str(uuid.uuid4()), "name": "Иван Иванов",
             "photo_url": "/uploads/default.jpg"},
            {"id": str(uuid.uuid4()), "name": "Мария Петрова",
             "photo_url": "/uploads/default.jpg"},
            {"id": str(uuid.uuid4()), "name": "Алексей Сидоров",
             "photo_url": "/uploads/default.jpg"},
        ]
        save_data(initial_data)

# API endpoints


@app.get("/api/persons", response_model=List[Person])
async def get_persons():
    """Получить список всех людей"""
    data = load_data()
    return data


@app.get("/api/persons/{person_id}", response_model=Person)
async def get_person(person_id: str):
    """Получить информацию о конкретном человеке"""
    data = load_data()
    person = next((p for p in data if p["id"] == person_id), None)
    if not person:
        raise HTTPException(status_code=404, detail="Человек не найден")
    return person


@app.post("/api/persons", response_model=Person, status_code=201)
async def create_person(person: PersonBase):
    """Создать новую запись"""
    data = load_data()
    new_person = {
        "id": str(uuid.uuid4()),
        "name": person.name,
        "photo_url": "/uploads/default.jpg"
    }
    data.append(new_person)
    save_data(data)
    return new_person


@app.put("/api/persons/{person_id}", response_model=Person)
async def update_person(person_id: str, person_update: PersonUpdate):
    """Обновить имя человека"""
    data = load_data()
    person = next((p for p in data if p["id"] == person_id), None)
    if not person:
        raise HTTPException(status_code=404, detail="Человек не найден")

    if person_update.name is not None:
        person["name"] = person_update.name

    save_data(data)
    return person


@app.post("/api/persons/{person_id}/photo")
async def upload_photo(person_id: str, file: UploadFile = File(...)):
    """Загрузить фотографию для человека"""
    # Валидация типа файла
    allowed_types = ["image/jpeg", "image/png", "image/jpg", "image/gif"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Неподдерживаемый тип файла. Разрешены: {', '.join(allowed_types)}"
        )

    # Проверка размера файла (макс 5MB)
    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)
    if file_size > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=400, detail="Размер файла не должен превышать 5MB")

    data = load_data()
    person = next((p for p in data if p["id"] == person_id), None)
    if not person:
        raise HTTPException(status_code=404, detail="Человек не найден")

    # Удаляем старое фото если оно не default
    if person["photo_url"] != "/uploads/default.jpg":
        old_photo_path = person["photo_url"].lstrip("/")
        if os.path.exists(old_photo_path):
            os.remove(old_photo_path)

    # Сохраняем новое фото
    file_extension = file.filename.split(".")[-1]
    new_filename = f"{person_id}.{file_extension}"
    file_path = UPLOAD_DIR / new_filename

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    person["photo_url"] = f"/uploads/{new_filename}"
    save_data(data)

    return {"message": "Фото успешно загружено", "photo_url": person["photo_url"]}


@app.delete("/api/persons/{person_id}")
async def delete_person(person_id: str):
    """Удалить человека"""
    data = load_data()
    person = next((p for p in data if p["id"] == person_id), None)
    if not person:
        raise HTTPException(status_code=404, detail="Человек не найден")

    # Удаляем фото если оно не default
    if person["photo_url"] != "/uploads/default.jpg":
        photo_path = person["photo_url"].lstrip("/")
        if os.path.exists(photo_path):
            os.remove(photo_path)

    data = [p for p in data if p["id"] != person_id]
    save_data(data)

    return {"message": "Человек успешно удален"}

# Статические файлы
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
