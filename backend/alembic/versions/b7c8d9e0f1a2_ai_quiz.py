"""AI-generated quiz rounds

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
"""
import sqlalchemy as sa
from alembic import op

revision = "b7c8d9e0f1a2"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("quiz_questions", sa.Column("source", sa.String(10),
                                              server_default="bank", nullable=False))
    op.add_column("quiz_questions", sa.Column(
        "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_quiz_questions_owner_id", "quiz_questions", ["owner_id"])
    op.add_column("quiz_questions", sa.Column("kind", sa.String(10),
                                              server_default="choice", nullable=False))
    op.add_column("quiz_questions", sa.Column("difficulty", sa.String(10)))
    op.add_column("quiz_questions", sa.Column("image_key", sa.String(40)))
    op.add_column("quiz_questions", sa.Column("twist", sa.Text()))
    op.add_column("quiz_questions", sa.Column("option_explanations", sa.JSON()))
    op.add_column("quiz_questions", sa.Column("is_plot_twist", sa.Boolean(),
                                              server_default=sa.false(), nullable=False))


def downgrade() -> None:
    for column in ("is_plot_twist", "option_explanations", "twist", "image_key",
                   "difficulty", "kind"):
        op.drop_column("quiz_questions", column)
    op.drop_index("ix_quiz_questions_owner_id", "quiz_questions")
    op.drop_column("quiz_questions", "owner_id")
    op.drop_column("quiz_questions", "source")
