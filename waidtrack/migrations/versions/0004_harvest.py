"""Strecke

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'harvest',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('uid', sa.String(length=32), nullable=False, unique=True),
        sa.Column('territory_id', sa.Integer(), sa.ForeignKey('territories.id', ondelete='CASCADE'), nullable=False),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('species', sa.String(length=200), nullable=False),
        sa.Column('sex', sa.String(length=1), nullable=True),
        sa.Column('animal_type', sa.String(length=100), nullable=False),
        sa.Column('harvested_on', sa.Date(), nullable=False),
        sa.Column('harvested_at', sa.String(length=5), nullable=True),
        sa.Column('hunter', sa.String(length=200), nullable=False),
        sa.Column('facility_id', sa.Integer(), sa.ForeignKey('facilities.id', ondelete='SET NULL'), nullable=True),
        sa.Column('place', sa.String(length=200), nullable=False),
        sa.Column('shot_lat', sa.Float(), nullable=True),
        sa.Column('shot_lon', sa.Float(), nullable=True),
        sa.Column('lat', sa.Float(), nullable=True),
        sa.Column('lon', sa.Float(), nullable=True),
        sa.Column('dressed_weight_g', sa.Integer(), nullable=True),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('private', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    for column in ('territory_id', 'owner_id', 'facility_id', 'harvested_on'):
        op.create_index(f'ix_harvest_{column}', 'harvest', [column])
    op.create_table(
        'harvest_photos',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('harvest_id', sa.Integer(), sa.ForeignKey('harvest.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=32), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_harvest_photos_harvest_id', 'harvest_photos', ['harvest_id'])
    op.create_table(
        'harvest_shares',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('territory_id', sa.Integer(), sa.ForeignKey('territories.id', ondelete='CASCADE'), nullable=False),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('viewer_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.UniqueConstraint('territory_id', 'owner_id', 'viewer_id'),
    )
    op.create_index('ix_harvest_shares_viewer_id', 'harvest_shares', ['viewer_id'])


def downgrade() -> None:
    op.drop_table('harvest_shares')
    op.drop_table('harvest_photos')
    op.drop_table('harvest')
