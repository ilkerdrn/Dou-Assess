"""second grader scores for classic responses

Revision ID: 0049_response_second_scores
Revises: 0048_question_bank_versions
"""
from alembic import op
import sqlalchemy as sa

revision = "0049_response_second_scores"
down_revision = "0048_question_bank_versions"
branch_labels = None
depends_on = None


def upgrade():
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "response_second_scores" not in tables:
        op.create_table("response_second_scores",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("response_id", sa.Integer(), sa.ForeignKey("responses.id", ondelete="CASCADE"), nullable=False),
            sa.Column("grader_email", sa.String(255), nullable=False),
            sa.Column("rubric_scores", sa.JSON(), nullable=False),
            sa.Column("awarded_points", sa.Float(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("response_id", "grader_email", name="uq_response_second_grader"))
        op.create_index("ix_response_second_scores_response", "response_second_scores", ["response_id"])


def downgrade():
    op.drop_index("ix_response_second_scores_response", table_name="response_second_scores")
    op.drop_table("response_second_scores")
