import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.chat.service import stream_chat_events
from app.config import settings
from app.db import get_session
from app.models import ChatMessageModel, ChatSessionModel
from app.schemas import (
    ChatMessageResponse,
    ChatRequest,
    ChatSessionListResponse,
    ChatSessionResponse,
    ChatSessionUpdateRequest,
)

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(
    request: ChatRequest,
    raw_request: Request,
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    return StreamingResponse(
        stream_chat_events(request, session, raw_request=raw_request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


def _session_response(s: ChatSessionModel, messages: list[ChatMessageResponse] | None = None) -> ChatSessionResponse:
    return ChatSessionResponse(
        id=s.id,
        title=s.title,
        title_source=s.title_source,
        pinned=s.pinned,
        archived=s.archived,
        created_at=s.created_at.isoformat(),
        updated_at=s.updated_at.isoformat(),
        messages=messages or [],
    )


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/sessions", response_model=ChatSessionListResponse)
async def list_sessions(
    q: str | None = Query(default=None, max_length=200, description="Match against titles and message text."),
    archived: bool = Query(default=False, description="List archived sessions instead of active ones."),
    session: AsyncSession = Depends(get_session),
):
    stmt = select(ChatSessionModel).where(
        ChatSessionModel.user_id == settings.default_user_id,
        ChatSessionModel.archived.is_(archived),
    )
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        in_messages = (
            select(ChatMessageModel.id)
            .where(
                ChatMessageModel.session_id == ChatSessionModel.id,
                ChatMessageModel.role.in_(("user", "assistant")),
                ChatMessageModel.content.ilike(pattern, escape="\\"),
            )
            .exists()
        )
        stmt = stmt.where(or_(ChatSessionModel.title.ilike(pattern, escape="\\"), in_messages))
    stmt = stmt.order_by(ChatSessionModel.pinned.desc(), ChatSessionModel.updated_at.desc())
    result = await session.execute(stmt)
    return ChatSessionListResponse(sessions=[_session_response(s) for s in result.scalars().all()])


@router.post("/sessions", response_model=ChatSessionResponse)
async def create_session(session: AsyncSession = Depends(get_session)):
    now = datetime.now(timezone.utc)
    new_session = ChatSessionModel(
        id=str(uuid.uuid4()),
        user_id=settings.default_user_id,
        title="New Chat",
        title_source="default",
        pinned=False,
        archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(new_session)
    await session.commit()
    return _session_response(new_session)


@router.get("/sessions/{session_id}", response_model=ChatSessionResponse)
async def get_session_detail(session_id: str, session: AsyncSession = Depends(get_session)):
    stmt = select(ChatSessionModel).where(
        ChatSessionModel.id == session_id,
        ChatSessionModel.user_id == settings.default_user_id
    )
    result = await session.execute(stmt)
    chat_session = result.scalar_one_or_none()
    
    if not chat_session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    msg_stmt = (
        select(ChatMessageModel)
        .where(ChatMessageModel.session_id == session_id)
        .order_by(ChatMessageModel.created_at.asc())
    )
    msg_result = await session.execute(msg_stmt)
    messages = msg_result.scalars().all()
    
    return _session_response(
        chat_session,
        [
            ChatMessageResponse(
                id=m.id,
                role=m.role,
                content=m.content,
                thinking=m.thinking,
                blocks_json=m.blocks_json,
                tool_calls=m.tool_calls,
                tool_call_id=m.tool_call_id,
                tool_name=m.tool_name,
                created_at=m.created_at.isoformat()
            ) for m in messages
        ],
    )


@router.patch("/sessions/{session_id}", response_model=ChatSessionResponse)
async def update_session(
    session_id: str, 
    update_data: ChatSessionUpdateRequest, 
    session: AsyncSession = Depends(get_session)
):
    stmt = select(ChatSessionModel).where(
        ChatSessionModel.id == session_id,
        ChatSessionModel.user_id == settings.default_user_id
    )
    result = await session.execute(stmt)
    chat_session = result.scalar_one_or_none()
    
    if not chat_session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Pinning and archiving leave updated_at alone so a session keeps its place by date.
    if update_data.title is not None:
        chat_session.title = update_data.title.strip()
        chat_session.title_source = "user"
    if update_data.pinned is not None:
        chat_session.pinned = update_data.pinned
    if update_data.archived is not None:
        chat_session.archived = update_data.archived
        if update_data.archived:
            chat_session.pinned = False
    await session.commit()
    return _session_response(chat_session)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str, 
    session: AsyncSession = Depends(get_session)
):
    stmt = select(ChatSessionModel).where(
        ChatSessionModel.id == session_id,
        ChatSessionModel.user_id == settings.default_user_id
    )
    result = await session.execute(stmt)
    chat_session = result.scalar_one_or_none()
    
    if not chat_session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # Delete associated messages
    msg_stmt = select(ChatMessageModel).where(ChatMessageModel.session_id == session_id)
    msg_result = await session.execute(msg_stmt)
    for m in msg_result.scalars().all():
        await session.delete(m)
        
    await session.delete(chat_session)
    await session.commit()
    return None
