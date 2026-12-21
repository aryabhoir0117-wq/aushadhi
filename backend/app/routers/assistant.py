from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db
from app.deps import get_current_user, get_owned_profile
from app.schemas_assistant import (
    ChatIn,
    ChatOut,
    ConversationOut,
    ConversationSummary,
    MessageOut,
    SourceOut,
)
from app.services.assistant import ask_assistant, gather_context
from app.services.extractor import ExtractionError
from app.services.safety import detect_emergency, disclaimer_text, emergency_text

router = APIRouter(prefix="/assistant", tags=["assistant"])

MAX_MESSAGES = 100


async def get_owned_conversation(conversation_id: str, user: dict) -> dict:
    not_found = HTTPException(status_code=404, detail="Conversation not found")
    try:
        oid = ObjectId(conversation_id)
    except InvalidId:
        raise not_found
    doc = await get_db().ai_conversations.find_one({"_id": oid, "owner_id": user["_id"]})
    if doc is None:
        raise not_found
    return doc


@router.post("/chat", response_model=ChatOut)
async def chat(data: ChatIn, user: dict = Depends(get_current_user)):
    message = data.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Message is empty")

    profile = await get_owned_profile(data.profile_id, user)
    language = data.language or user.get("language", "en")
    if language not in ("en", "hi", "mr"):
        language = "en"

    conv = None
    recent = []
    if data.conversation_id:
        conv = await get_owned_conversation(data.conversation_id, user)
        if conv["profile_id"] != profile["_id"]:
            raise HTTPException(status_code=400, detail="Conversation belongs to another profile")
        if len(conv["messages"]) >= MAX_MESSAGES:
            raise HTTPException(status_code=409, detail="This conversation is full. Please start a new one.")
        recent = conv["messages"][-6:]
    history = [{"role": m["role"], "text": m["text"]} for m in recent]
    history_ids = [i for m in recent for i in m.get("medicine_ids", [])]

    flag = detect_emergency(message)
    refs = {}
    used = []
    if flag:
        answer = emergency_text(flag, language)
        kind = "emergency"
    else:
        context, refs = await gather_context(user, profile, data.prescription_id, message, history_ids)
        try:
            reply = await ask_assistant(context, history, message, language, data.simple_language)
        except ExtractionError as exc:
            if exc.busy:
                raise HTTPException(
                    status_code=503,
                    detail="The assistant is busy right now. Please try again in a minute.",
                )
            raise HTTPException(status_code=502, detail="The assistant could not answer. Please try again.")
        kind = reply.kind
        answer = reply.answer.strip()
        used = [i for i in reply.sources_used if i in refs]
        if kind == "emergency":
            answer = emergency_text("medical", language)
        if not answer:
            raise HTTPException(status_code=502, detail="The assistant could not answer. Please try again.")

    now = datetime.now(timezone.utc)
    new_messages = [
        {"role": "user", "text": message, "created_at": now},
        {"role": "assistant", "text": answer, "kind": kind, "medicine_ids": used, "created_at": now},
    ]
    db = get_db()
    if conv is None:
        conv_id = ObjectId()
        await db.ai_conversations.insert_one(
            {
                "_id": conv_id,
                "owner_id": user["_id"],
                "profile_id": profile["_id"],
                "title": message[:60],
                "messages": new_messages,
                "created_at": now,
                "updated_at": now,
            }
        )
    else:
        conv_id = conv["_id"]
        await db.ai_conversations.update_one(
            {"_id": conv_id},
            {"$push": {"messages": {"$each": new_messages}}, "$set": {"updated_at": now}},
        )

    sources = [
        SourceOut(
            medicine_id=i,
            name=refs[i]["generic_name"],
            references=refs[i].get("sources", []),
            data_status=refs[i].get("data_status", "seed"),
        )
        for i in used
    ]
    return ChatOut(
        conversation_id=str(conv_id),
        answer=answer,
        kind=kind,
        language=language,
        emergency=flag is not None or kind == "emergency",
        sources=sources,
        disclaimer=disclaimer_text(language),
    )


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(profile_id: str | None = None, user: dict = Depends(get_current_user)):
    query: dict = {"owner_id": user["_id"]}
    if profile_id:
        profile = await get_owned_profile(profile_id, user)
        query["profile_id"] = profile["_id"]
    cursor = get_db().ai_conversations.find(query).sort("updated_at", -1).limit(50)
    return [
        ConversationSummary(
            id=str(d["_id"]),
            profile_id=str(d["profile_id"]),
            title=d["title"],
            message_count=len(d["messages"]),
            updated_at=d["updated_at"],
        )
        async for d in cursor
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def get_conversation(conversation_id: str, user: dict = Depends(get_current_user)):
    d = await get_owned_conversation(conversation_id, user)
    return ConversationOut(
        id=str(d["_id"]),
        profile_id=str(d["profile_id"]),
        title=d["title"],
        message_count=len(d["messages"]),
        updated_at=d["updated_at"],
        messages=[
            MessageOut(role=m["role"], text=m["text"], kind=m.get("kind"), created_at=m["created_at"])
            for m in d["messages"]
        ],
    )


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: str, user: dict = Depends(get_current_user)):
    d = await get_owned_conversation(conversation_id, user)
    await get_db().ai_conversations.delete_one({"_id": d["_id"]})
