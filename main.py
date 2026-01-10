from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, DECIMAL, Date
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import date
import os

# --- CONFIGURACIÓN DE BASE DE DATOS ---

# Si existe DATABASE_URL (Render), la usa. Si no, usa localhost.
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:admin@localhost/econotic_db")

# Corrección para que Render use postgresql:// en lugar de postgres://
if SQLALCHEMY_DATABASE_URL and SQLALCHEMY_DATABASE_URL.startswith("postgres://"):
    SQLALCHEMY_DATABASE_URL = SQLALCHEMY_DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- MODELO 1: TRANSACCIONES ---
class TransactionDB(Base):
    __tablename__ = "transactions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    category = Column(String)
    amount = Column(DECIMAL)
    type = Column(String) 
    date = Column(Date)
    comment = Column(String)

# --- MODELO 2: USUARIOS (ACTUALIZADO) ---
class Users(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)  # <--- NUEVO: Guardamos el nombre real
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String)
# --- MODELO 3: MENSAJES DE CHAT ---
class MessageDB(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    role = Column(String)  # "user" o "model"
    content = Column(String)
    timestamp = Column(Date, default=date.today)
# Crea las tablas si no existen
Base.metadata.create_all(bind=engine)

app = FastAPI()

# --- ESQUEMAS DE DATOS ---
class GastoRequest(BaseModel):
    user_id: int
    category: str
    amount: float
    type: str 
    comment: str

class LoginRequest(BaseModel):
    email: str
    password: str
# Esquema para actualizar datos del usuario
class UserUpdate(BaseModel):
    name: str
    password: str
# [NUEVO] Esquema para el registro
class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
class MessageCreate(BaseModel):
    user_id: int
    role: str
    content: str
class UpdateRequest(BaseModel):
    amount: float
    comment: str

# --- ENDPOINT 1: REGISTRAR TRANSACCIÓN ---
@app.post("/transaction/")
def create_transaction(gasto: GastoRequest):
    db = SessionLocal()
    nuevo_gasto = TransactionDB(
        user_id=gasto.user_id,
        category=gasto.category,
        amount=gasto.amount,
        type=gasto.type,
        comment=gasto.comment,
        date=date.today()
    )
    db.add(nuevo_gasto)
    db.commit()
    db.refresh(nuevo_gasto)
    
    alerta = "Gasto normal"
    if gasto.amount > 50 and gasto.category.lower() == "comida":
        alerta = "⚠️ ALERTA IA: Estás gastando mucho en comida hoy."
        
    return {"status": "Gasto registrado", "alerta_ia": alerta, "id": nuevo_gasto.id}

# --- ENDPOINT 2: CONSULTAR GASTOS POR USUARIO ---
@app.get("/mis-gastos/{user_id}")
def leer_gastos(user_id: int):
    db = SessionLocal()
    gastos = db.query(TransactionDB).filter(TransactionDB.user_id == user_id).all()
    return gastos

# --- ENDPOINT 3: LOGIN ---
@app.post("/login/")
def login_user(login: LoginRequest):
    db = SessionLocal()
    user = db.query(Users).filter(Users.email == login.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if user.hashed_password != login.password:
        raise HTTPException(status_code=400, detail="Contraseña incorrecta")
    # Devolvemos el nombre real del usuario
    return {"status": "Login exitoso", "user_id": user.id, "name": user.name}

# --- [NUEVO] ENDPOINT 6: REGISTRO DE USUARIO ---
@app.post("/register/")
def register_user(request: RegisterRequest):
    db = SessionLocal()
    # 1. Verificar si el correo ya existe
    existe = db.query(Users).filter(Users.email == request.email).first()
    if existe:
        raise HTTPException(status_code=400, detail="Este correo ya está registrado")
    
    # 2. Crear nuevo usuario
    nuevo_usuario = Users(
        name=request.name,
        email=request.email,
        hashed_password=request.password # En un proyecto real, encripta esto
    )
    db.add(nuevo_usuario)
    db.commit()
    db.refresh(nuevo_usuario)

    # 3. Devolver lo mismo que el Login para entrar directo
    return {"status": "Registro exitoso", "user_id": nuevo_usuario.id, "name": nuevo_usuario.name}

# --- ENDPOINT 4: EDITAR ---
@app.put("/transaction/{id}")
def update_transaction(id: int, update: UpdateRequest):
    db = SessionLocal()
    gasto = db.query(TransactionDB).filter(TransactionDB.id == id).first()
    if not gasto:
        raise HTTPException(status_code=404, detail="Gasto no encontrado")
    
    gasto.amount = update.amount
    gasto.comment = update.comment
    db.commit()
    return {"status": "Actualizado"}

# --- ENDPOINT 5: BORRAR ---
@app.delete("/transaction/{id}")
def delete_transaction(id: int):
    db = SessionLocal()
    gasto = db.query(TransactionDB).filter(TransactionDB.id == id).first()
    if not gasto:
        raise HTTPException(status_code=404, detail="No encontrado")
    db.delete(gasto)
    db.commit()

    return {"status": "Eliminado"}

# --- ENDPOINT 7: GUARDAR MENSAJE ---
@app.post("/chat/save/")
def save_message(msg: MessageCreate):
    db = SessionLocal()
    nuevo_mensaje = MessageDB(
        user_id=msg.user_id,
        role=msg.role,
        content=msg.content,
        timestamp=date.today()
    )
    db.add(nuevo_mensaje)
    db.commit()
    return {"status": "Mensaje guardado"}

# --- ENDPOINT 8: OBTENER HISTORIAL ---
@app.get("/chat/history/{user_id}")
def get_chat_history(user_id: int):
    db = SessionLocal()
    # Traemos los mensajes ordenados por ID (cronológico)
    mensajes = db.query(MessageDB).filter(MessageDB.user_id == user_id).order_by(MessageDB.id).all()
    return mensajes

# --- ENDPOINT 9: ACTUALIZAR PERFIL USUARIO ---
@app.put("/users/{user_id}")
def update_user(user_id: int, user_update: UserUpdate):
    db = SessionLocal()
    usuario = db.query(Users).filter(Users.id == user_id).first()
    
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    usuario.name = user_update.name
    # En un caso real, aquí deberías encriptar la contraseña de nuevo
    usuario.hashed_password = user_update.password 
    
    db.commit()
    return {"status": "Usuario actualizado", "name": usuario.name}
