"""community images

Revision ID: a1b2c3d4e5f6
Revises: 8373bad89142
"""
import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "8373bad89142"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("news_articles", sa.Column("image_name", sa.String(64)))
    op.add_column("news_articles", sa.Column("image_credit", sa.String(300)))
    op.add_column("forum_topics", sa.Column("image_name", sa.String(64)))
    op.add_column("forum_posts", sa.Column("image_name", sa.String(64)))


def downgrade() -> None:
    op.drop_column("forum_posts", "image_name")
    op.drop_column("forum_topics", "image_name")
    op.drop_column("news_articles", "image_credit")
    op.drop_column("news_articles", "image_name")
