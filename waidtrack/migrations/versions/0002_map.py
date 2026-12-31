"""Reviergrenze und Einrichtungen

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # reines ADD COLUMN: die Tabelle nicht neu bauen, daran hängen Mitgliedschaften (ON DELETE CASCADE)
    op.add_column('territories', sa.Column('boundary', sa.JSON(), nullable=True))
    op.create_table(
        'facilities',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('territory_id', sa.Integer(), sa.ForeignKey('territories.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('lat', sa.Float(), nullable=False),
        sa.Column('lon', sa.Float(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_facilities_territory_id', 'facilities', ['territory_id'])


def downgrade() -> None:
    op.drop_table('facilities')
    op.drop_column('territories', 'boundary')
