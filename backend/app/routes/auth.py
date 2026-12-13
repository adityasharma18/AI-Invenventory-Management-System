from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from typing import Optional
from ..database import get_db
from ..models import User, EmailVerification
from ..schemas import UserCreate, UserResponse
from .email_sender import (
    generate_otp,
    send_otp_email,
    send_admin_alert,
    send_password_changed_email,
    send_verification_email,
)
from .captcha import verify_captcha, captcha_enabled
from datetime import datetime, timedelta
import hashlib
import hmac
import bcrypt
import jwt
import os

router = APIRouter(prefix="/auth", tags=["Auth"])

# ── Config ─────────────────────────────────────────────────────────────────
JWT_SECRET         = os.getenv("JWT_SECRET", "change-this-in-production")
JWT_ALGO           = "HS256"
OTP_EXPIRE_MINUTES = 10
OTP_MAX_ATTEMPTS   = 5      # wrong guesses allowed before the OTP is thrown away
RESET_PURPOSE      = "password_reset"

VERIFY_EXPIRE_MINUTES   = 15
VERIFY_MAX_ATTEMPTS     = 5
VERIFY_RESEND_SECONDS   = 60     # minimum gap between code emails
UNVERIFIED_TTL_HOURS    = 24     # unverified sign-ups older than this are removed

# in-memory OTP store {email: {otp, expires, user_id, attempts}}
_otp_store: dict = {}


# ── Pydantic models ────────────────────────────────────────────────────────
class ForgotPasswordRequest(BaseModel):
    email: str

class VerifyOTPRequest(BaseModel):
    email: str
    otp:   str

class RegisterRequest(BaseModel):
    # no "role" field on purpose — self sign-up is always a viewer
    email:         EmailStr
    password:      str
    captcha_token: Optional[str] = None

class VerifyEmailRequest(BaseModel):
    email:    EmailStr
    code:     str
    password: str   # must match the sign-up password, so whoever owns the inbox keeps the password they chose

class ResendVerificationRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    reset_token:  str
    password:     str


# ── Password helpers ───────────────────────────────────────────────────────
def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()

def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


# ── JWT helpers ────────────────────────────────────────────────────────────
def create_token(user: User, remember_me: bool = False) -> str:
    expire = datetime.utcnow() + (timedelta(days=7) if remember_me else timedelta(hours=24))
    return jwt.encode(
        {"sub": str(user.id), "email": user.email, "role": user.role, "exp": expire},
        JWT_SECRET, algorithm=JWT_ALGO
    )

def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token.")


# ── Access control ─────────────────────────────────────────────────────────
ALLOWED_ROLES = {"admin", "manager", "staff", "viewer"}

# auto_error=False so we can return our own 401 message
bearer_scheme = HTTPBearer(auto_error=False)


def _user_from_credentials(creds: HTTPAuthorizationCredentials | None, db: Session) -> User:
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=401, detail="Not logged in.")

    payload = decode_token(creds.credentials)
    try:
        user_id = int(payload.get("sub", ""))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active or not user.email_verified:
        raise HTTPException(status_code=401, detail="Account not found or disabled.")
    return user


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Any logged-in, active user. Role is read from the database, so role changes apply immediately."""
    return _user_from_credentials(creds, db)


def require_roles(*roles: str):
    """Dependency factory: allow only users whose role is in `roles`."""
    allowed = {r.lower() for r in roles}

    def checker(user: User = Depends(get_current_user)) -> User:
        if (user.role or "").lower() not in allowed:
            raise HTTPException(status_code=403, detail="You don't have permission to do this.")
        return user

    return checker


require_admin = require_roles("admin")


# ── Login ──────────────────────────────────────────────────────────────────
@router.post("/login")
def login(data: dict, db: Session = Depends(get_db)):

    email       = data.get("email", "").strip().lower()
    password    = data.get("password", "")
    remember_me = bool(data.get("remember_me", False))

    if not email or not password:
        raise HTTPException(status_code=400, detail="Email and password required")

    user = db.query(User).filter(User.email == email).first()

    if not user or not verify_password(password, user.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    # checked after the password, so this doesn't reveal which emails are registered
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="EMAIL_NOT_VERIFIED")

    return _login_response(user, remember_me, db)


def _login_response(user: User, remember_me: bool, db: Session) -> dict:
    user.last_login = datetime.utcnow()
    db.commit()
    return {
        "message":    "Login successful",
        "token":      create_token(user, remember_me),
        "expires_in": "7 days" if remember_me else "24 hours",
        "id":         user.id,
        "email":      user.email,
        "role":       user.role,
    }


# ── Verify token ───────────────────────────────────────────────────────────
@router.post("/verify-token")
def verify_token(data: dict):
    payload = decode_token(data.get("token", ""))
    # only login tokens are valid here (reset tokens have no "sub"/"role")
    if "sub" not in payload or "role" not in payload:
        raise HTTPException(status_code=401, detail="Invalid token.")
    return {"valid": True, "email": payload["email"], "role": payload["role"]}


# ── Forgot password — step 1: send OTP ────────────────────────────────────
@router.post("/forgot-password")
def forgot_password(data: ForgotPasswordRequest, background: BackgroundTasks, db: Session = Depends(get_db)):

    email = data.email.strip().lower()
    user  = db.query(User).filter(User.email == email, User.is_active == True).first()

    # always same response — don't leak whether email exists
    if not user:
        return {"message": "If that email is registered, an OTP has been sent."}

    # generate OTP and store with expiry
    otp     = generate_otp()
    expires = datetime.utcnow() + timedelta(minutes=OTP_EXPIRE_MINUTES)
    _otp_store[email] = {"otp": otp, "expires": expires, "user_id": user.id, "attempts": 0}

    # send emails in the background so the response is instant
    def _send_otp():
        if not send_otp_email(email, otp):
            # email not configured / failed — OTP is in server logs as fallback
            print(f"[OTP FALLBACK] {email}: {otp}")
    background.add_task(_send_otp)

    # notify all admins
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    admins    = db.query(User).filter(User.role == "admin", User.is_active == True).all()
    for admin in admins:
        background.add_task(send_admin_alert, admin.email, email, timestamp)

    return {"message": "If that email is registered, an OTP has been sent."}


# ── Forgot password — step 2: verify OTP ──────────────────────────────────
@router.post("/verify-otp")
def verify_otp(data: VerifyOTPRequest, db: Session = Depends(get_db)):

    email = data.email.strip().lower()
    otp   = data.otp.strip()

    record = _otp_store.get(email)
    if not record:
        raise HTTPException(status_code=400, detail="No OTP found. Request a new one.")

    if datetime.utcnow() > record["expires"]:
        del _otp_store[email]
        raise HTTPException(status_code=400, detail="OTP expired. Request a new one.")

    if not hmac.compare_digest(record["otp"], otp):
        record["attempts"] = record.get("attempts", 0) + 1
        left = OTP_MAX_ATTEMPTS - record["attempts"]
        if left <= 0:
            del _otp_store[email]
            raise HTTPException(status_code=400, detail="Too many wrong attempts. Request a new OTP.")
        raise HTTPException(status_code=400, detail=f"Incorrect OTP. {left} attempt(s) left.")

    # OTP is single-use
    del _otp_store[email]

    # issue a short-lived reset token
    reset_token = jwt.encode(
        {"user_id": record["user_id"], "email": email, "purpose": RESET_PURPOSE,
         "exp": datetime.utcnow() + timedelta(minutes=15)},
        JWT_SECRET, algorithm=JWT_ALGO
    )

    return {"message": "OTP verified.", "reset_token": reset_token}


# ── Forgot password — step 3: reset password ──────────────────────────────
@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, background: BackgroundTasks, db: Session = Depends(get_db)):

    if not data.reset_token or not data.password:
        raise HTTPException(status_code=400, detail="Reset token and new password required")

    if len(data.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    try:
        payload = jwt.decode(data.reset_token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=400, detail="Reset session expired. Start over.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="Invalid reset token.")

    # only accept tokens issued by /verify-otp (not login tokens)
    if payload.get("purpose") != RESET_PURPOSE or "user_id" not in payload:
        raise HTTPException(status_code=400, detail="Invalid reset token.")

    user = db.query(User).filter(User.id == payload["user_id"], User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.password = hash_password(data.password)
    db.commit()

    # confirm to user (background, so the response is instant)
    background.add_task(send_password_changed_email, user.email)

    return {"message": "Password reset successful. You can now log in."}


# ── Email verification helpers ─────────────────────────────────────────────
def _hash_code(code: str) -> str:
    # keyed hash, so a leaked database doesn't reveal pending codes
    return hmac.new(JWT_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()


def _client_ip(request: Request) -> Optional[str]:
    # behind Render's proxy the real client is the first X-Forwarded-For entry
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else None)


def _remove_stale_signups(db: Session) -> None:
    cutoff = datetime.utcnow() - timedelta(hours=UNVERIFIED_TTL_HOURS)
    stale = db.query(User).filter(User.email_verified == False, User.created_at < cutoff).all()  # noqa: E712
    for u in stale:
        db.query(EmailVerification).filter(EmailVerification.user_id == u.id).delete()
        db.delete(u)
    if stale:
        db.commit()


def _issue_code(user: User, db: Session, background: BackgroundTasks) -> None:
    """Create (or replace) the user's code and email it in the background."""
    code = generate_otp()
    now  = datetime.utcnow()
    rec  = db.query(EmailVerification).filter(EmailVerification.user_id == user.id).first()
    if rec is None:
        rec = EmailVerification(user_id=user.id)
        db.add(rec)
    rec.code_hash    = _hash_code(code)
    rec.expires_at   = now + timedelta(minutes=VERIFY_EXPIRE_MINUTES)
    rec.attempts     = 0
    rec.last_sent_at = now
    db.commit()

    email = user.email
    def _send():
        if not send_verification_email(email, code):
            # email not configured / failed — code is in server logs as fallback
            print(f"[VERIFY CODE FALLBACK] {email}: {code}")
    background.add_task(_send)


def _resend_wait(rec: Optional[EmailVerification]) -> int:
    """Seconds left before another code may be sent (0 = can send now)."""
    if rec is None:
        return 0
    elapsed = (datetime.utcnow() - rec.last_sent_at).total_seconds()
    return max(0, int(VERIFY_RESEND_SECONDS - elapsed))


# ── Public config for the sign-up form ─────────────────────────────────────
@router.get("/signup-config")
def signup_config():
    return {"captcha_enabled": captcha_enabled(), "verification_minutes": VERIFY_EXPIRE_MINUTES}


# ── Self sign-up (public) ──────────────────────────────────────────────────
@router.post("/register", status_code=201)
def register(data: RegisterRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Anyone can create an account, but it is always a read-only viewer and must
    confirm its email with a 6-digit code before it can log in.
    An admin can upgrade the role later from the Users page."""

    verify_captcha(data.captcha_token, _client_ip(request))

    email = data.email.strip().lower()

    # the first account must be the admin (via /auth/create-user), otherwise nobody could manage users
    if db.query(User).count() == 0:
        raise HTTPException(status_code=403, detail="Sign-up is not open yet. The first account must be created by the administrator.")

    if len(data.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    _remove_stale_signups(db)

    user = db.query(User).filter(User.email == email).first()
    if user and user.email_verified:
        raise HTTPException(status_code=409, detail="Email already registered")

    if user:
        # an earlier, unverified sign-up for this address: whoever proves they own the
        # inbox wins, so update the password and send a fresh code
        user.password = hash_password(data.password)
        db.commit()
    else:
        user = User(
            email          = email,
            password       = hash_password(data.password),
            role           = "viewer",
            is_active      = True,
            email_verified = False,
            created_at     = datetime.utcnow(),
        )
        db.add(user); db.commit(); db.refresh(user)

    rec = db.query(EmailVerification).filter(EmailVerification.user_id == user.id).first()
    if _resend_wait(rec) == 0:
        _issue_code(user, db, background)

    return {
        "message": f"We sent a 6-digit code to {email}. Enter it to finish creating your account.",
        "email": email,
        "verification_required": True,
        "expires_in_minutes": VERIFY_EXPIRE_MINUTES,
    }


# ── Confirm email with the code → logs the user in ─────────────────────────
@router.post("/verify-email")
def verify_email(data: VerifyEmailRequest, db: Session = Depends(get_db)):

    email = data.email.strip().lower()
    code  = data.code.strip()
    invalid = HTTPException(status_code=400, detail="Invalid or expired code. Request a new one.")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise invalid
    if user.email_verified:
        raise HTTPException(status_code=400, detail="This email is already verified. Please sign in.")

    rec = db.query(EmailVerification).filter(EmailVerification.user_id == user.id).first()
    if not rec or datetime.utcnow() > rec.expires_at or rec.attempts >= VERIFY_MAX_ATTEMPTS:
        raise invalid

    if not hmac.compare_digest(rec.code_hash, _hash_code(code)):
        rec.attempts += 1
        db.commit()
        left = VERIFY_MAX_ATTEMPTS - rec.attempts
        if left <= 0:
            raise HTTPException(status_code=400, detail="Too many wrong attempts. Request a new code.")
        raise HTTPException(status_code=400, detail=f"Incorrect code. {left} attempt(s) left.")

    # someone may have re-registered this unverified email with a different password
    # after you did; never verify an account whose password isn't yours
    if not verify_password(data.password, user.password):
        rec.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="This sign-up was changed after you started it. Please sign up again with your password.")

    user.email_verified = True
    db.delete(rec)
    db.commit()
    return _login_response(user, False, db)


# ── Send a new code ────────────────────────────────────────────────────────
@router.post("/resend-verification")
def resend_verification(data: ResendVerificationRequest, background: BackgroundTasks, db: Session = Depends(get_db)):

    email = data.email.strip().lower()
    generic = {"message": "If that account is waiting for verification, a new code has been sent."}

    user = db.query(User).filter(User.email == email, User.email_verified == False).first()  # noqa: E712
    if not user:
        return generic

    rec  = db.query(EmailVerification).filter(EmailVerification.user_id == user.id).first()
    wait = _resend_wait(rec)
    if wait > 0:
        raise HTTPException(status_code=429, detail=f"Please wait {wait} seconds before requesting another code.")

    _issue_code(user, db, background)
    return generic


# ── Create user ────────────────────────────────────────────────────────────
@router.post("/create-user", response_model=UserResponse)
def create_user(
    data: UserCreate,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    # The very first account can be created without logging in (and is always an admin).
    # After that, only an admin can create accounts.
    is_first_user = db.query(User).count() == 0
    if not is_first_user:
        current = _user_from_credentials(creds, db)
        if (current.role or "").lower() != "admin":
            raise HTTPException(status_code=403, detail="Only an admin can create users.")

    role = "admin" if is_first_user else (data.role or "viewer").lower()
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail=f"Role must be one of {sorted(ALLOWED_ROLES)}")

    existing = db.query(User).filter(User.email == data.email.strip().lower()).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email          = data.email.strip().lower(),
        password       = hash_password(data.password),
        role           = role,
        is_active      = True,
        email_verified = True,    # created by an admin, who vouches for it
        created_at     = datetime.utcnow(),
    )
    db.add(user); db.commit(); db.refresh(user)
    return user


# ── Get all users ──────────────────────────────────────────────────────────
@router.get("/users", response_model=list[UserResponse])
def get_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return db.query(User).filter(User.is_active == True).all()


# ── Update user ────────────────────────────────────────────────────────────
@router.put("/users/{user_id}", response_model=UserResponse)
def update_user(user_id: int, data: dict, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if "email"     in data: user.email     = data["email"].strip().lower()
    if "role"      in data:
        role = str(data["role"]).lower()
        if role not in ALLOWED_ROLES:
            raise HTTPException(status_code=400, detail=f"Role must be one of {sorted(ALLOWED_ROLES)}")
        user.role = role
    if "password"  in data and data["password"]:
        user.password  = hash_password(data["password"])
    if "is_active" in data:
        user.is_active = bool(data["is_active"])

    db.commit(); db.refresh(user)
    return user


# ── Delete user ────────────────────────────────────────────────────────────
@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = False
    db.commit()
    return {"message": f"User {user.email} deactivated"}