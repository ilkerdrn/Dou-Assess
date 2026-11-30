"""ai/rule-based suggestions with explicit human decision

Revision ID: 0051_ai_suggestions
Revises: 0050_new_roles_executive_specialist
"""
from alembic import op
import sqlalchemy as sa

revision = "0051_ai_suggestions"
down_revision = "0050_new_roles_executive_specialist"
branch_labels = None
depends_on = None


def upgrade():
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "ai_suggestions" not in tables:
        op.create_table("ai_suggestions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("kind", sa.String(32), nullable=False),
            sa.Column("entity_type", sa.String(32), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=False),
            sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=True),
            sa.Column("proposed", sa.JSON(), nullable=False),
            sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
            sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
            sa.Column("source", sa.String(32), nullable=False, server_default="local-rules"),
            sa.Column("status", sa.String(16), nullable=False, server_default="proposed"),
            sa.Column("decided_by", sa.String(255), nullable=False, server_default=""),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("decision_note", sa.Text(), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('proposed','accepted','rejected')", name="ck_ai_suggestion_status"))
        op.create_index("ix_ai_suggestions_entity", "ai_suggestions", ["entity_type", "entity_id"])
        op.create_index("ix_ai_suggestions_status", "ai_suggestions", ["status"])
        op.create_index("ix_ai_suggestions_course", "ai_suggestions", ["course_id"])


def downgrade():
    for ix in ("ix_ai_suggestions_course", "ix_ai_suggestions_status", "ix_ai_suggestions_entity"):
        op.drop_index(ix, table_name="ai_suggestions")
    op.drop_table("ai_suggestions")
