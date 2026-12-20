import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db import get_db
from app.security import decode_access_token

bearer = HTTPBearer()


async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
) -> dict:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
    )
    try:
        payload = decode_access_token(creds.credentials)
        user_id = ObjectId(payload["sub"])
    except (jwt.PyJWTError, KeyError, InvalidId):
        raise unauthorized

    user = await get_db().users.find_one({"_id": user_id})
    if user is None:
        raise unauthorized
    return user
async def get_owned_profile(profile_id: str, user: dict) -> dict:
    not_found = HTTPException(status_code=404, detail="Profile not found")
    try:
        oid = ObjectId(profile_id)
    except InvalidId:
        raise not_found
    doc = await get_db().family_profiles.find_one(
        {"_id": oid, "owner_id": user["_id"]}
    )
    if doc is None:
        raise not_found
    return doc