"""News and forums."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.deps import CurrentUser, DbSession
from app.models import ForumPost, ForumTopic, NewsArticle, PostLike, User
from app.schemas import (
    NewsDetailOut,
    NewsOut,
    PostCreate,
    PostOut,
    TopicCreate,
    TopicOut,
)
from app.services import media

router = APIRouter(tags=["community"])


@router.post("/media", status_code=status.HTTP_201_CREATED)
def upload_image(_: CurrentUser, file: UploadFile = File(...)) -> dict:
    """Store a photo to attach to a post. Location data is stripped."""
    name = media.save_upload(file)
    return {"image_name": name, "image_url": media.url(name)}


@router.get("/media/{name}")
def get_image(name: str) -> FileResponse:
    """Public: community photos are not health records, and names are random."""
    return FileResponse(media.path_for(name), media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=604800"})


def news_out(article: NewsArticle) -> dict:
    return {
        "id": article.id, "slug": article.slug, "title": article.title,
        "category": article.category, "summary": article.summary,
        "author": article.author, "published_at": article.published_at,
        "body": article.body, "image_url": media.url(article.image_name),
        "image_credit": article.image_credit,
        "read_minutes": max(1, round(len(article.body.split()) / 180)),
    }


# --------------------------------------------------------------------------- #
# News
# --------------------------------------------------------------------------- #


@router.get("/news", response_model=list[NewsOut])
def list_news(
    db: DbSession,
    category: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[dict]:
    query = select(NewsArticle).where(NewsArticle.is_published.is_(True))
    if category and category.lower() != "all":
        query = query.where(NewsArticle.category == category)
    rows = db.scalars(
        query.order_by(NewsArticle.published_at.desc()).limit(limit).offset(offset)
    ).all()
    return [news_out(row) for row in rows]


@router.get("/news/categories", response_model=list[str])
def news_categories(db: DbSession) -> list[str]:
    return list(db.scalars(
        select(NewsArticle.category)
        .where(NewsArticle.is_published.is_(True))
        .distinct()
        .order_by(NewsArticle.category)
    ).all())


@router.get("/news/{slug}", response_model=NewsDetailOut)
def get_article(slug: str, db: DbSession) -> dict:
    article = db.scalar(
        select(NewsArticle).where(
            NewsArticle.slug == slug, NewsArticle.is_published.is_(True)
        )
    )
    if article is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Article not found")
    return news_out(article)


# --------------------------------------------------------------------------- #
# Forums
# --------------------------------------------------------------------------- #


def _author_name(db: DbSession, author_id: uuid.UUID | None) -> str | None:
    if author_id is None:
        return None
    user = db.get(User, author_id)
    # First name plus initial: enough to follow a thread, without publishing a
    # full name or an email address next to someone's health question.
    return f"{user.first_name} {user.last_name[:1]}." if user else None


def _topic_out(db: DbSession, topic: ForumTopic, user: User) -> dict:
    return {
        "id": topic.id, "title": topic.title, "category": topic.category,
        "body": topic.body, "reply_count": topic.reply_count,
        "last_activity_at": topic.last_activity_at, "created_at": topic.created_at,
        "author_name": _author_name(db, topic.author_id),
        "image_url": media.url(topic.image_name), "is_mine": topic.author_id == user.id,
    }


@router.get("/forums/topics", response_model=list[TopicOut])
def list_topics(
    db: DbSession, user: CurrentUser, limit: int = Query(100, ge=1, le=200)
) -> list[dict]:
    topics = db.scalars(
        select(ForumTopic)
        .order_by(ForumTopic.last_activity_at.desc().nulls_last()).limit(limit)
    ).all()
    return [_topic_out(db, topic, user) for topic in topics]


@router.post("/forums/topics", response_model=TopicOut,
             status_code=status.HTTP_201_CREATED)
def create_topic(payload: TopicCreate, db: DbSession, user: CurrentUser) -> dict:
    topic = ForumTopic(
        title=payload.title.strip(), category=payload.category.strip(),
        body=payload.body.strip(), author_id=user.id,
        image_name=media.check(payload.image_name),
        last_activity_at=datetime.now(UTC),
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return _topic_out(db, topic, user)


@router.get("/forums/topics/{topic_id}/posts", response_model=list[PostOut])
def list_posts(
    topic_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> list[dict]:
    posts = db.scalars(
        select(ForumPost)
        .where(ForumPost.topic_id == topic_id)
        .order_by(ForumPost.created_at)
    ).all()
    liked = set(db.scalars(
        select(PostLike.post_id).where(
            PostLike.user_id == user.id,
            PostLike.post_id.in_([p.id for p in posts] or [uuid.uuid4()]),
        )
    ).all())
    return [
        {
            "id": p.id, "body": p.body, "like_count": p.like_count,
            "created_at": p.created_at, "parent_id": p.parent_id,
            "author_name": _author_name(db, p.author_id),
            "liked_by_me": p.id in liked,
            "image_url": media.url(p.image_name), "is_mine": p.author_id == user.id,
        }
        for p in posts
    ]


@router.post("/forums/topics/{topic_id}/posts", response_model=PostOut,
             status_code=status.HTTP_201_CREATED)
def create_post(
    topic_id: uuid.UUID, payload: PostCreate, db: DbSession, user: CurrentUser
) -> dict:
    topic = db.get(ForumTopic, topic_id)
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Topic not found")
    if payload.parent_id is not None:
        parent = db.get(ForumPost, payload.parent_id)
        if parent is None or parent.topic_id != topic_id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "That reply does not belong to this topic",
            )

    post = ForumPost(
        topic_id=topic_id, author_id=user.id,
        body=payload.body.strip(), parent_id=payload.parent_id,
        image_name=media.check(payload.image_name),
    )
    db.add(post)
    db.flush()
    # Recount rather than increment, so the denormalised value cannot drift.
    topic.reply_count = db.scalar(
        select(func.count(ForumPost.id)).where(ForumPost.topic_id == topic_id)
    ) or 0
    topic.last_activity_at = datetime.now(UTC)
    db.commit()
    db.refresh(post)
    return {
        "id": post.id, "body": post.body, "like_count": 0,
        "created_at": post.created_at, "parent_id": post.parent_id,
        "author_name": _author_name(db, user.id), "liked_by_me": False,
        "image_url": media.url(post.image_name), "is_mine": True,
    }


@router.post("/forums/posts/{post_id}/like")
def toggle_like(
    post_id: uuid.UUID, db: DbSession, user: CurrentUser
) -> dict:
    post = db.get(ForumPost, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")

    existing = db.scalar(
        select(PostLike).where(
            PostLike.post_id == post_id, PostLike.user_id == user.id
        )
    )
    if existing is None:
        db.add(PostLike(post_id=post_id, user_id=user.id))
        liked = True
    else:
        db.delete(existing)
        liked = False
    db.flush()
    post.like_count = db.scalar(
        select(func.count(PostLike.id)).where(PostLike.post_id == post_id)
    ) or 0
    db.commit()
    return {"liked": liked, "like_count": post.like_count}
