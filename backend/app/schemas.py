from pydantic import BaseModel, EmailStr, Field
from typing import Literal

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    model_config = {"from_attributes": True}

class ProfileIn(BaseModel):
    age: int = Field(ge=13, le=100)
    sex: Literal["male", "female", "other"]
    height_cm: float = Field(gt=80, le=250)
    weight_kg: float = Field(gt=20, le=350)
    activity_level: Literal["sedentary", "light", "moderate", "active", "very_active"] = "moderate"
    goal: Literal["fat_loss", "maintenance", "muscle_gain"] = "maintenance"

class FoodIn(BaseModel):
    food_name: str = Field(min_length=1, max_length=180)
    quantity_g: float = Field(gt=0, le=5000)
    portion_label: str | None = Field(default=None, max_length=80)
    calories: float = Field(ge=0, le=10000)
    protein_g: float = Field(ge=0, le=500)
    carbs_g: float = Field(ge=0, le=1000)
    fat_g: float = Field(ge=0, le=500)
    fibre_g: float = Field(default=0, ge=0, le=200)
    fibre_reported: bool = False

class WorkoutIn(BaseModel):
    activity: str = Field(min_length=2, max_length=120)
    duration_min: float = Field(gt=0, le=1440)
    intensity: Literal["light", "moderate", "vigorous"] = "moderate"

class CoachIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
