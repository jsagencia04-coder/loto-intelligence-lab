"""Fase 10: classificação das fontes, importação em lotes, Meus Jogos, conferência e notificações.

Somente acréscimos (colunas com valor padrão e tabelas novas); nenhum dado existente é removido.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("draws", sa.Column("validation_status", sa.String(30), nullable=False, server_default="aguardando_validacao"))
    op.add_column("draws", sa.Column("official_validated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("draws", sa.Column("official_source", sa.String(60), nullable=True))
    op.add_column("draws", sa.Column("official_detail", sa.String(255), nullable=True))
    op.add_column("draws", sa.Column("prizes", sa.JSON(), nullable=True))
    op.add_column("draws", sa.Column("prizes_source", sa.String(60), nullable=True))
    op.add_column("draws", sa.Column("location", sa.String(160), nullable=True))
    op.create_index("ix_draws_validation_status", "draws", ["validation_status"])
    # concursos já gravados por fonte oficial passam a constar como OFICIAL VALIDADO (sem alterar a proveniência)
    op.execute("UPDATE draws SET validation_status='oficial_validado', official_source=source, "
               "official_validated_at=imported_at WHERE source IN ('caixa_api','caixa_arquivo_oficial')")
    op.add_column("draw_observations", sa.Column("draw_order", sa.JSON(), nullable=True))
    op.add_column("draw_observations", sa.Column("prizes", sa.JSON(), nullable=True))

    op.create_table(
        "import_jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("lottery", sa.String(30), nullable=False, index=True),
        sa.Column("provider", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="history"),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("mode", sa.String(20)),
        sa.Column("expected_first", sa.Integer), sa.Column("expected_last", sa.Integer),
        sa.Column("batch_size", sa.Integer, nullable=False, server_default="500"),
        sa.Column("checkpoint_contest", sa.Integer, nullable=False, server_default="0"),
        *[sa.Column(c, sa.Integer, nullable=False, server_default="0") for c in ("processed", "inserted", "duplicates", "conflicts", "rejected")],
        sa.Column("rejections", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("report", sa.JSON), sa.Column("error", sa.Text),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", name="fk_import_jobs_user_id")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "user_games",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("lottery", sa.String(30), nullable=False),
        sa.Column("reference_contest", sa.Integer, nullable=False, index=True),
        sa.Column("numbers", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("record_type", sa.String(20), nullable=False),
        sa.Column("method", sa.String(60), nullable=False),
        sa.Column("strategy_record_id", sa.String(36), sa.ForeignKey("strategy_records.id")),
        sa.Column("algorithm_version", sa.String(60)),
        sa.Column("label", sa.String(120)),
        sa.Column("numbers_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("owner_id", "lottery", "reference_contest", "numbers_hash", "record_type", name="uq_user_game"),
        sa.CheckConstraint("record_type IN ('simulacao','aposta_informada')", name="ck_user_game_type"),
    )
    op.create_table(
        "game_checks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("game_id", sa.String(36), sa.ForeignKey("user_games.id"), nullable=False, index=True),
        sa.Column("contest", sa.Integer, nullable=False),
        sa.Column("draw_numbers", sa.JSON, nullable=False),
        sa.Column("draw_status", sa.String(30), nullable=False),
        sa.Column("draw_source", sa.String(60), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("preliminary", sa.Boolean, nullable=False),
        sa.Column("hits", sa.Integer, nullable=False),
        sa.Column("matched", sa.JSON, nullable=False), sa.Column("unmatched", sa.JSON, nullable=False),
        sa.Column("combos_by_tier", sa.JSON, nullable=False), sa.Column("estimate", sa.JSON),
        sa.Column("reason", sa.String(120), nullable=False, server_default="automática"),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("game_id", "fingerprint", name="uq_game_check"),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("link", sa.String(200)),
        sa.Column("lottery", sa.String(30)), sa.Column("contest", sa.Integer),
        sa.Column("dedup_key", sa.String(160), nullable=False),
        sa.Column("data", sa.JSON),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "dedup_key", name="uq_notification_dedup"),
    )
    op.create_table(
        "notification_prefs",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("categories", sa.JSON, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "system_state",
        sa.Column("key", sa.String(60), primary_key=True),
        sa.Column("value", sa.JSON, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    # registro original do jogo preservado também no banco
    op.execute("""
CREATE OR REPLACE FUNCTION forbid_game_change() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND (NEW.numbers::text <> OLD.numbers::text OR NEW.reference_contest <> OLD.reference_contest
      OR NEW.owner_id <> OLD.owner_id OR NEW.record_type <> OLD.record_type OR NEW.created_at <> OLD.created_at) THEN
    RAISE EXCEPTION 'registro original do jogo é imutável';
  END IF;
  IF TG_OP = 'DELETE' AND EXISTS (SELECT 1 FROM game_checks WHERE game_id = OLD.id) THEN
    RAISE EXCEPTION 'jogo já conferido não pode ser excluído';
  END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER user_games_immutable BEFORE UPDATE OR DELETE ON user_games FOR EACH ROW EXECUTE FUNCTION forbid_game_change();
""")


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS user_games_immutable ON user_games; DROP FUNCTION IF EXISTS forbid_game_change();")
    for t in ("system_state", "notification_prefs", "notifications", "game_checks", "user_games", "import_jobs"):
        op.drop_table(t)
    op.drop_column("draw_observations", "prizes")
    op.drop_column("draw_observations", "draw_order")
    op.drop_index("ix_draws_validation_status", "draws")
    for c in ("location", "prizes_source", "prizes", "official_detail", "official_source", "official_validated_at", "validation_status"):
        op.drop_column("draws", c)
