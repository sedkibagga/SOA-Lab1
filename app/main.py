# main.py
import os
from typing import List
from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, Field, validator
from sqlalchemy import create_engine, Integer, String, Float
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://inventory:inventory@localhost:5432/inventory"
)

engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

class Base(DeclarativeBase):
    pass

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

Base.metadata.create_all(engine)

class ProductIn(BaseModel):
    name: str = Field(..., min_length=1)
    quantity: int = Field(..., ge=0)
    price: float = Field(..., ge=0)

    @validator("name")
    def strip_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("name cannot be empty")
        return v.strip()

class ProductOut(ProductIn):
    id: int

app = FastAPI(title="Inventory REST API", version="0.1.0")

def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/products", response_model=List[ProductOut])
def list_products(db: Session = Depends(get_db)):
    return db.query(Product).order_by(Product.id).all()

@app.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductIn, db: Session = Depends(get_db)):
    p = Product(name=payload.name, quantity=payload.quantity, price=payload.price)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p

@app.put("/products/{pid}", response_model=ProductOut)
def update_product(pid: int, payload: ProductIn, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(status_code=404, detail=f"Product {pid} not found")
    p.name = payload.name
    p.quantity = payload.quantity
    p.price = payload.price
    db.commit()
    db.refresh(p)
    return p

@app.delete("/products/{pid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(pid: int, db: Session = Depends(get_db)):
    p = db.get(Product, pid)
    if not p:
        raise HTTPException(status_code=404, detail=f"Product {pid} not found")
    db.delete(p)
    db.commit()
    return None
