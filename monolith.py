# monolith.py
import os
import sys
from dataclasses import dataclass

from PyQt5 import QtWidgets, QtCore
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QMessageBox, QSpinBox, QDoubleSpinBox
)

from sqlalchemy import create_engine, Integer, String, Float
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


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


@dataclass
class ProductInput:
    id: int
    name: str
    quantity: int
    price: float

def validate_input(p: ProductInput):
    if not p.name or not p.name.strip():
        raise ValueError("Name cannot be empty.")
    if p.id < 0:
        raise ValueError("ID must be a non-negative integer.")
    if p.quantity < 0:
        raise ValueError("Quantity cannot be negative.")
    if p.price < 0:
        raise ValueError("Price cannot be negative.")


def create_product(db, p: ProductInput):
    validate_input(p)
    if db.get(Product, p.id) is not None:
        raise ValueError(f"Product with ID {p.id} already exists.")
    prod = Product(id=p.id, name=p.name.strip(), quantity=p.quantity, price=p.price)
    db.add(prod)
    db.commit()

def get_product(db, product_id: int):
    return db.get(Product, product_id)

def list_products(db):
    return db.query(Product).order_by(Product.id).all()

def update_product(db, p: ProductInput):
    validate_input(p)
    prod = db.get(Product, p.id)
    if prod is None:
        raise ValueError(f"Product with ID {p.id} does not exist.")
    prod.name = p.name.strip()
    prod.quantity = p.quantity
    prod.price = p.price
    db.commit()

def delete_product(db, product_id: int):
    prod = db.get(Product, product_id)
    if prod is None:
        raise ValueError(f"Product with ID {product_id} does not exist.")
    db.delete(prod)
    db.commit()


class InventoryApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DataMart Inventory (Monolith)")
        self.resize(800, 500)

        self.db = SessionLocal()

        # Table
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "Quantity", "Price"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(self.table.SelectRows)
        self.table.setEditTriggers(self.table.NoEditTriggers)

        # Form inputs
        form = QFormLayout()
        self.id_input = QSpinBox(); self.id_input.setMaximum(10**9)
        self.name_input = QLineEdit()
        self.qty_input = QSpinBox(); self.qty_input.setMaximum(10**9)
        self.price_input = QDoubleSpinBox(); self.price_input.setDecimals(2); self.price_input.setMaximum(1e12)

        form.addRow("ID:", self.id_input)
        form.addRow("Name:", self.name_input)
        form.addRow("Quantity:", self.qty_input)
        form.addRow("Price:", self.price_input)

        # Buttons
        btn_row = QHBoxLayout()
        self.add_btn = QPushButton("Create")
        self.update_btn = QPushButton("Update")
        self.delete_btn = QPushButton("Delete")
        self.refresh_btn = QPushButton("Refresh")
        btn_row.addWidget(self.add_btn)
        btn_row.addWidget(self.update_btn)
        btn_row.addWidget(self.delete_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.refresh_btn)

        # Layout
        root = QVBoxLayout()
        root.addWidget(self.table)
        root.addLayout(form)
        root.addLayout(btn_row)
        self.setLayout(root)

        # Signals
        self.add_btn.clicked.connect(self.handle_create)
        self.update_btn.clicked.connect(self.handle_update)
        self.delete_btn.clicked.connect(self.handle_delete)
        self.refresh_btn.clicked.connect(self.load_table)
        self.table.itemSelectionChanged.connect(self.fill_form_from_selection)

        self.load_table()

    def show_error(self, msg: str):
        QMessageBox.critical(self, "Error", msg)

    def current_input(self) -> ProductInput:
        return ProductInput(
            id=int(self.id_input.value()),
            name=self.name_input.text(),
            quantity=int(self.qty_input.value()),
            price=float(self.price_input.value()),
        )

    def load_table(self):
        self.table.setRowCount(0)
        products = list_products(self.db)
        for prod in products:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(prod.id)))
            self.table.setItem(row, 1, QTableWidgetItem(prod.name))
            self.table.setItem(row, 2, QTableWidgetItem(str(prod.quantity)))
            self.table.setItem(row, 3, QTableWidgetItem(f"{prod.price:.2f}"))

    def fill_form_from_selection(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        self.id_input.setValue(int(self.table.item(row, 0).text()))
        self.name_input.setText(self.table.item(row, 1).text())
        self.qty_input.setValue(int(self.table.item(row, 2).text()))
        self.price_input.setValue(float(self.table.item(row, 3).text()))

    def handle_create(self):
        try:
            create_product(self.db, self.current_input())
            self.load_table()
        except Exception as e:
            self.show_error(str(e))

    def handle_update(self):
        try:
            update_product(self.db, self.current_input())
            self.load_table()
        except Exception as e:
            self.show_error(str(e))

    def handle_delete(self):
        try:
            pid = int(self.id_input.value())
            delete_product(self.db, pid)
            self.load_table()
        except Exception as e:
            self.show_error(str(e))


def main():
    app = QApplication(sys.argv)
    w = InventoryApp()
    w.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
