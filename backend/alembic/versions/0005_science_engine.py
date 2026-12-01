"""Fase 11: LOTO SCIENCE ENGINE (hipóteses, registro de experimentos, fila científica, cache).

Somente tabelas novas; nada existente é alterado ou removido.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "science_hypotheses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), index=True),
        sa.Column("lottery", sa.String(30), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("statement", sa.Text, nullable=False),
        sa.Column("template", sa.String(40), nullable=False),
        sa.Column("params", sa.JSON, nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("alternative", sa.String(12), nullable=False, server_default="two-sided"),
        sa.Column("alpha", sa.String(10), nullable=False, server_default="0.05"),
        sa.Column("discovery_from", sa.Integer, nullable=False), sa.Column("discovery_to", sa.Integer, nullable=False),
        sa.Column("confirmation_from", sa.Integer), sa.Column("confirmation_to", sa.Integer),
        sa.Column("confirmation_min_draws", sa.Integer, nullable=False, server_default="100"),
        sa.Column("prospective", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("last_contest_at_registration", sa.Integer, nullable=False),
        sa.Column("spec_hash", sa.String(64), nullable=False),
        sa.Column("is_public", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(30), nullable=False, server_default="registrada"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('exploratoria','pre_registrada')", name="ck_hyp_kind"),
        sa.CheckConstraint("confirmation_from IS NULL OR confirmation_from > discovery_to", name="ck_hyp_disjoint"),
    )
    op.create_table(
        "science_experiments",
        sa.Column("seq", sa.Integer, primary_key=True),
        sa.Column("id", sa.String(36), nullable=False, unique=True),
        sa.Column("lottery", sa.String(30), nullable=False, index=True),
        sa.Column("kind", sa.String(30), nullable=False, index=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("hypothesis", sa.Text, nullable=False), sa.Column("null_hypothesis", sa.Text, nullable=False),
        sa.Column("method", sa.Text, nullable=False), sa.Column("params", sa.JSON, nullable=False),
        sa.Column("seed", sa.Integer), sa.Column("algorithm_version", sa.String(40), nullable=False),
        sa.Column("sample", sa.JSON, nullable=False), sa.Column("period", sa.JSON, nullable=False),
        sa.Column("result", sa.JSON, nullable=False), sa.Column("ci", sa.JSON), sa.Column("effect_size", sa.JSON),
        sa.Column("correction", sa.JSON), sa.Column("limitations", sa.Text, nullable=False),
        sa.Column("outcome", sa.String(30), nullable=False),
        sa.Column("evidence_class", sa.String(30), nullable=False, index=True),
        sa.Column("evidence_score", sa.Integer, nullable=False), sa.Column("evidence_breakdown", sa.JSON, nullable=False),
        sa.Column("stage", sa.String(20), nullable=False),
        sa.Column("hypothesis_id", sa.String(36), sa.ForeignKey("science_hypotheses.id"), index=True),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id", ondelete="RESTRICT"), index=True),
        sa.Column("is_public", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("data_version", sa.String(64), nullable=False), sa.Column("result_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer, nullable=False, server_default="0"),
        sa.Column("prev_hash", sa.String(64), nullable=False), sa.Column("hash", sa.String(64), nullable=False, unique=True),
    )
    op.create_table(
        "science_tasks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False), sa.Column("lottery", sa.String(30), nullable=False),
        sa.Column("params", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("priority", sa.Integer, nullable=False, server_default="5"),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued", index=True),
        sa.Column("dedup_key", sa.String(160)),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer, nullable=False, server_default="3"),
        sa.Column("checkpoint", sa.JSON), sa.Column("result_ref", sa.String(80)), sa.Column("error", sa.Text),
        sa.Column("requested_by", sa.Integer, sa.ForeignKey("users.id", name="fk_science_tasks_user")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("heartbeat_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("cpu_seconds", sa.Integer), sa.Column("peak_rss_mb", sa.Integer), sa.Column("duration_ms", sa.Integer),
    )
    # uma tarefa ativa por chave de deduplicação
    op.create_index("uq_science_task_active", "science_tasks", ["dedup_key"], unique=True,
                    postgresql_where=sa.text("status IN ('queued','running') AND dedup_key IS NOT NULL"))
    op.create_table(
        "science_cache",
        sa.Column("key", sa.String(160), primary_key=True),
        sa.Column("kind", sa.String(40), nullable=False), sa.Column("lottery", sa.String(30), nullable=False),
        sa.Column("data_version", sa.String(64), nullable=False), sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer, nullable=False, server_default="0"),
    )
    op.execute("""
CREATE OR REPLACE FUNCTION forbid_experiment_change() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'science_experiments é append-only (registro imutável)'; END $$ LANGUAGE plpgsql;
CREATE TRIGGER science_experiments_immutable BEFORE UPDATE OR DELETE ON science_experiments
  FOR EACH ROW EXECUTE FUNCTION forbid_experiment_change();
CREATE OR REPLACE FUNCTION forbid_hypothesis_spec_change() RETURNS trigger AS $$
BEGIN
  IF NEW.spec_hash <> OLD.spec_hash OR NEW.params::text <> OLD.params::text OR NEW.template <> OLD.template
     OR NEW.discovery_from <> OLD.discovery_from OR NEW.discovery_to <> OLD.discovery_to
     OR NEW.confirmation_from IS DISTINCT FROM OLD.confirmation_from OR NEW.confirmation_to IS DISTINCT FROM OLD.confirmation_to
     OR NEW.kind <> OLD.kind OR NEW.owner_id IS DISTINCT FROM OLD.owner_id THEN
    RAISE EXCEPTION 'especificação de hipótese registrada é imutável';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER science_hypotheses_frozen BEFORE UPDATE ON science_hypotheses
  FOR EACH ROW EXECUTE FUNCTION forbid_hypothesis_spec_change();
CREATE OR REPLACE FUNCTION forbid_hypothesis_delete() RETURNS trigger AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM science_experiments WHERE hypothesis_id = OLD.id) THEN
    RAISE EXCEPTION 'hipótese com experimentos registrados não pode ser excluída';
  END IF;
  RETURN OLD;
END $$ LANGUAGE plpgsql;
CREATE TRIGGER science_hypotheses_nodelete BEFORE DELETE ON science_hypotheses
  FOR EACH ROW EXECUTE FUNCTION forbid_hypothesis_delete();
""")


def downgrade():
    op.execute("""
DROP TRIGGER IF EXISTS science_hypotheses_nodelete ON science_hypotheses; DROP FUNCTION IF EXISTS forbid_hypothesis_delete();
DROP TRIGGER IF EXISTS science_hypotheses_frozen ON science_hypotheses; DROP FUNCTION IF EXISTS forbid_hypothesis_spec_change();
DROP TRIGGER IF EXISTS science_experiments_immutable ON science_experiments; DROP FUNCTION IF EXISTS forbid_experiment_change();
""")
    op.drop_table("science_cache")
    op.drop_index("uq_science_task_active", "science_tasks")
    op.drop_table("science_tasks")
    op.drop_table("science_experiments")
    op.drop_table("science_hypotheses")
