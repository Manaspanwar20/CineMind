import os
import json
import secrets
import hashlib
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel, EmailStr

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERS_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "users.json"))

# --- Helper Functions for User Data Storage ---

def load_users_data() -> dict:
    """Load users database from JSON file."""
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"users": {}, "sessions": {}}
    return {"users": {}, "sessions": {}}

def save_users_data(data: dict) -> None:
    """Save users database to JSON file."""
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

# Ensure file exists on module import
if not os.path.exists(USERS_FILE):
    save_users_data({"users": {}, "sessions": {}})

# --- Password Hashing Utilities ---

def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    """Hashes a password using PBKDF2 HMAC SHA256 with a unique salt."""
    if not salt:
        salt_bytes = secrets.token_bytes(16)
        salt = salt_bytes.hex()
    else:
        salt_bytes = bytes.fromhex(salt)
    
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt_bytes,
        100000
    )
    return key.hex(), salt

def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    """Verifies a plain password against stored PBKDF2 hash and salt."""
    calculated_hash, _ = hash_password(password, salt)
    return secrets.compare_digest(calculated_hash, stored_hash)

# --- Pydantic Schemas ---

class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str

class LoginRequest(BaseModel):
    username_or_email: str
    password: str

class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    created_at: str

class AuthSuccessResponse(BaseModel):
    message: str
    user: UserResponse
    token: str

# --- API Endpoints ---

@router.post("/register", response_model=AuthSuccessResponse)
def register_user(req: RegisterRequest):
    username = req.username.strip()
    email = req.email.strip().lower()
    password = req.password

    # Input Validation
    if not username or len(username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters long.")
    if not email or "@" not in email or "." not in email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if not password or len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long.")

    data = load_users_data()
    users = data.get("users", {})

    # Check for duplicate username or email
    for existing_user in users.values():
        if existing_user["username"].lower() == username.lower():
            raise HTTPException(status_code=400, detail="Username is already taken.")
        if existing_user["email"].lower() == email:
            raise HTTPException(status_code=400, detail="Email is already registered.")

    # Create new user
    user_id = f"user_{secrets.token_hex(6)}"
    pwd_hash, salt = hash_password(password)
    created_at = datetime.utcnow().isoformat() + "Z"

    user_entry = {
        "id": user_id,
        "username": username,
        "email": email,
        "password_hash": pwd_hash,
        "salt": salt,
        "created_at": created_at
    }

    users[user_id] = user_entry

    # Create active session token
    token = secrets.token_hex(32)
    sessions = data.get("sessions", {})
    sessions[token] = user_id

    data["users"] = users
    data["sessions"] = sessions
    save_users_data(data)

    user_response = UserResponse(
        id=user_id,
        username=username,
        email=email,
        created_at=created_at
    )

    return AuthSuccessResponse(
        message="Registration successful!",
        user=user_response,
        token=token
    )

@router.post("/login", response_model=AuthSuccessResponse)
def login_user(req: LoginRequest):
    identifier = req.username_or_email.strip().lower()
    password = req.password

    if not identifier or not password:
        raise HTTPException(status_code=400, detail="Username/Email and password are required.")

    data = load_users_data()
    users = data.get("users", {})

    # Find user by username or email
    target_user = None
    for u in users.values():
        if u["username"].lower() == identifier or u["email"].lower() == identifier:
            target_user = u
            break

    if not target_user:
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")

    # Verify password
    if not verify_password(password, target_user["password_hash"], target_user["salt"]):
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")

    # Generate session token
    token = secrets.token_hex(32)
    sessions = data.get("sessions", {})
    sessions[token] = target_user["id"]
    data["sessions"] = sessions
    save_users_data(data)

    user_response = UserResponse(
        id=target_user["id"],
        username=target_user["username"],
        email=target_user["email"],
        created_at=target_user["created_at"]
    )

    return AuthSuccessResponse(
        message="Login successful!",
        user=user_response,
        token=token
    )

@router.get("/me", response_model=UserResponse)
def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header.")
    
    token = authorization.replace("Bearer ", "").strip()
    data = load_users_data()
    sessions = data.get("sessions", {})
    user_id = sessions.get(token)

    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    users = data.get("users", {})
    user_entry = users.get(user_id)
    if not user_entry:
        raise HTTPException(status_code=404, detail="User not found.")

    return UserResponse(
        id=user_entry["id"],
        username=user_entry["username"],
        email=user_entry["email"],
        created_at=user_entry["created_at"]
    )

@router.post("/logout")
def logout_user(authorization: Optional[str] = Header(None)):
    if authorization:
        token = authorization.replace("Bearer ", "").strip()
        data = load_users_data()
        sessions = data.get("sessions", {})
        if token in sessions:
            del sessions[token]
            data["sessions"] = sessions
            save_users_data(data)
    return {"message": "Logged out successfully."}

def get_user_id_from_token(authorization: str = None) -> str | None:
    """Resolve a session token to a user_id. Returns None if invalid/missing."""
    if not authorization:
        return None
    token = authorization.replace("Bearer ", "").strip()
    if not token:
        return None
    data = load_users_data()
    return data.get("sessions", {}).get(token)
