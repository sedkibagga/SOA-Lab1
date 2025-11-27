# soap_app.py
import os
from decimal import Decimal, InvalidOperation

from spyne import Application, rpc, ServiceBase, Integer, Unicode, Decimal as SDecimal, ComplexModel
from spyne import Fault
from spyne.protocol.soap import Soap11
from spyne.server.wsgi import WsgiApplication

from sqlalchemy import create_engine, Integer as SAInteger, String, Float
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

# -------------------- Config / DB --------------------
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
    id: Mapped[int] = mapped_column(SAInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(SAInteger, nullable=False, default=0)
    price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

Base.metadata.create_all(engine)

# ------------------ SOAP Data Model ------------------
class ProductType(ComplexModel):
    __namespace__ = "spyne.inventory.soap"
    id = Integer
    name = Unicode
    quantity = Integer
    price = SDecimal(precision=18, scale=2)  # SOAP Decimal; we'll map to float for DB

# ------------------ Validation Helpers ----------------
def validate_new_product(id: int, name: str, quantity: int, price: Decimal):
    if id is None or id < 0:
        raise Fault(faultcode="Client.Validation", faultstring="ID must be a non-negative integer.")
    if not name or not name.strip():
        raise Fault(faultcode="Client.Validation", faultstring="Name cannot be empty.")
    if quantity is None or quantity < 0:
        raise Fault(faultcode="Client.Validation", faultstring="Quantity cannot be negative.")
    try:
        if price is None or Decimal(price) < 0:
            raise Fault(faultcode="Client.Validation", faultstring="Price cannot be negative.")
    except (InvalidOperation, TypeError):
        raise Fault(faultcode="Client.Validation", faultstring="Price must be a valid decimal number.")

def validate_existing_id(id: int):
    if id is None or id < 0:
        raise Fault(faultcode="Client.Validation", faultstring="ID must be a non-negative integer.")

# -------------------- Service -------------------------
class InventoryService(ServiceBase):
    @rpc(Integer, Unicode, Integer, SDecimal(precision=18, scale=2), _returns=Unicode, _out_variable_name="message")
    def CreateProduct(ctx, id, name, quantity, price):
        """Create a product. Returns a short success message."""
        validate_new_product(id, name, quantity, price)
        db = SessionLocal()
        try:
            if db.get(Product, id) is not None:
                raise Fault("Client.Exists", f"Product with ID {id} already exists.")
            p = Product(
                id=int(id),
                name=name.strip(),
                quantity=int(quantity),
                price=float(price),
            )
            db.add(p)
            db.commit()
            return f"Created product {id}"
        except Fault:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            raise Fault("Server.Error", f"Create failed: {e}")
        finally:
            db.close()

    @rpc(Integer, _returns=ProductType, _out_variable_name="product")
    def GetProduct(ctx, id):
        """Fetch a product by ID."""
        validate_existing_id(id)
        db = SessionLocal()
        try:
            p = db.get(Product, id)
            if p is None:
                raise Fault("Client.NotFound", f"Product {id} not found.")
            return ProductType(id=p.id, name=p.name, quantity=p.quantity, price=Decimal(str(p.price)))
        except Fault:
            raise
        except Exception as e:
            raise Fault("Server.Error", f"Get failed: {e}")
        finally:
            db.close()

    @rpc(Integer, Unicode, Integer, SDecimal(precision=18, scale=2), _returns=Unicode, _out_variable_name="message")
    def UpdateProduct(ctx, id, name, quantity, price):
        """Update an existing product."""
        validate_new_product(id, name, quantity, price)
        db = SessionLocal()
        try:
            p = db.get(Product, id)
            if p is None:
                raise Fault("Client.NotFound", f"Product {id} not found.")
            p.name = name.strip()
            p.quantity = int(quantity)
            p.price = float(price)
            db.commit()
            return f"Updated product {id}"
        except Fault:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            raise Fault("Server.Error", f"Update failed: {e}")
        finally:
            db.close()

    @rpc(Integer, _returns=Unicode, _out_variable_name="message")
    def DeleteProduct(ctx, id):
        """Delete by ID."""
        validate_existing_id(id)
        db = SessionLocal()
        try:
            p = db.get(Product, id)
            if p is None:
                raise Fault("Client.NotFound", f"Product {id} not found.")
            db.delete(p)
            db.commit()
            return f"Deleted product {id}"
        except Fault:
            db.rollback()
            raise
        except Exception as e:
            db.rollback()
            raise Fault("Server.Error", f"Delete failed: {e}")
        finally:
            db.close()

# -------------------- App / WSDL ----------------------
soap_app = Application(
    services=[InventoryService],
    tns="spyne.inventory.soap",
    in_protocol=Soap11(validator="lxml"),
    out_protocol=Soap11(),
)
wsgi_app = WsgiApplication(soap_app)

# -------------- Development Server (WSGI) --------------
if __name__ == "__main__":
    from wsgiref.simple_server import make_server
    host, port = "0.0.0.0", 8000
    print(f"Serving SOAP on http://{host}:{port}  (WSDL at /?wsdl)")
    with make_server(host, port, wsgi_app) as server:
        server.serve_forever()
