"""organizations (multi-organization isolation root)

Revision ID: 0052_organizations
Revises: 0051_ai_suggestions
"""
from alembic import op
import sqlalchemy as sa

revision = "0052_organizations"
down_revision = "0051_ai_suggestions"
branch_labels = None
depends_on = None


def upgrade():
    insp = sa.inspect(op.get_bind())
    if "organizations" not in set(insp.get_table_names()):
        op.create_table("organizations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(64), nullable=False, unique=True),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    for table in ("app_users", "programs"):
        cols = {c["name"] for c in insp.get_columns(table)}
        if "organization_id" not in cols:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="RESTRICT", name=f"fk_{table}_organization"), nullable=True))
                batch.create_index(f"ix_{table}_organization_id", ["organization_id"])


def downgrade():
    for table in ("programs", "app_users"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_organization_id")
            batch.drop_column("organization_id")
    op.drop_table("organizations")
