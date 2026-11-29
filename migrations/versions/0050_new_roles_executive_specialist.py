"""allow executive and assessment_specialist roles

Revision ID: 0050_new_roles_executive_specialist
Revises: 0049_response_second_scores
"""
from alembic import op

revision = "0050_new_roles_executive_specialist"
down_revision = "0049_response_second_scores"
branch_labels = None
depends_on = None

OLD = "role IN ('admin','quality','instructor','program_head','department_head','faculty_admin')"
NEW = "role IN ('admin','quality','instructor','program_head','department_head','faculty_admin','executive','assessment_specialist')"


def upgrade():
    with op.batch_alter_table("user_role_assignments") as batch:
        batch.drop_constraint("ck_user_role_valid", type_="check")
        batch.create_check_constraint("ck_user_role_valid", NEW)


def downgrade():
    with op.batch_alter_table("user_role_assignments") as batch:
        batch.drop_constraint("ck_user_role_valid", type_="check")
        batch.create_check_constraint("ck_user_role_valid", OLD)
