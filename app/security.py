from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import current_app, g, request

from .db import get_db
from .services import ApiError


def make_token(user):
    exp = datetime.now(timezone.utc) + timedelta(hours=current_app.config["TOKEN_HOURS"])
    return jwt.encode({"sub": str(user["id"]), "role": user["role"], "exp": exp},
                      current_app.config["SECRET_KEY"], algorithm="HS256")


def auth_required(*roles):
    """Wajib login; jika roles diisi, hanya peran tersebut yang boleh (RBAC)."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            h = request.headers.get("Authorization", "")
            if not h.startswith("Bearer "):
                raise ApiError("Belum login", 401)
            try:
                data = jwt.decode(h[7:], current_app.config["SECRET_KEY"], algorithms=["HS256"])
            except jwt.PyJWTError:
                raise ApiError("Sesi tidak valid atau kedaluwarsa", 401)
            user = get_db().execute("SELECT * FROM users WHERE id=?", (int(data["sub"]),)).fetchone()
            if not user:
                raise ApiError("Pengguna tidak ditemukan", 401)
            if roles and user["role"] not in roles:
                raise ApiError("Peran Anda tidak memiliki akses ke fitur ini", 403)
            g.user = user
            return fn(*a, **kw)
        return wrapper
    return deco
