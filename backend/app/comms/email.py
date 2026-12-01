"""Comunicação por e-mail: modelos profissionais, fila (outbox) e envio por SMTP.

- Transacional (cadastro, segurança, cobrança) separado de marketing (só com opt-in e com descadastro).
- Sem SMTP configurado, as mensagens ficam na fila com status ``queued`` e aparecem na central administrativa.
- Nenhuma mensagem incentiva apostas, recuperação de perdas ou gastos.
"""
from __future__ import annotations

import html
import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import OutboxEmail

log = logging.getLogger("loto.email")

FOOTER = ("LOTO INTELLIGENCE LAB — software independente de análise estatística. Não prevê resultados nem garante "
          "premiações. Sem vínculo institucional com a CAIXA. Uso exclusivo para maiores de 18 anos.")

T = {
    "welcome": ("transacional", "Boas-vindas ao LOTO INTELLIGENCE LAB",
                "Olá{name}!\n\nSua conta foi criada. No laboratório você explora resultados históricos, probabilidades exatas e "
                "experimentos estatísticos reproduzíveis.\n\nAcesse: {base}/lab"),
    "verify_email": ("transacional", "Confirme seu e-mail",
                     "Olá{name}!\n\nPara confirmar seu e-mail, acesse o link abaixo (válido por 48 horas):\n{link}\n\n"
                     "Se você não criou esta conta, ignore esta mensagem."),
    "password_reset": ("transacional", "Redefinição de senha",
                       "Olá{name}!\n\nRecebemos um pedido para redefinir sua senha. Acesse (válido por 1 hora):\n{link}\n\n"
                       "Se não foi você, ignore esta mensagem; sua senha continua a mesma."),
    "subscription_activated": ("transacional", "Assinatura ativada — plano {plan}",
                               "Olá{name}!\n\nSua assinatura do plano {plan} está ativa até {period_end}.\n"
                               "Você pode acompanhar ou cancelar a qualquer momento em {base}/lab/assinatura."),
    "payment_confirmed": ("transacional", "Pagamento confirmado — {amount}",
                          "Olá{name}!\n\nConfirmamos o pagamento de {amount} referente ao plano {plan} "
                          "(período até {period_end}).\nHistórico e comprovantes: {base}/lab/assinatura"),
    "renewal": ("transacional", "Assinatura renovada — plano {plan}",
                "Olá{name}!\n\nSua assinatura do plano {plan} foi renovada até {period_end} ({amount})."),
    "payment_failed": ("transacional", "Pagamento não confirmado",
                       "Olá{name}!\n\nNão recebemos a confirmação do pagamento do plano {plan}. O acesso continua até "
                       "{grace_until}. Para regularizar ou cancelar: {base}/lab/assinatura"),
    "cancellation": ("transacional", "Cancelamento registrado",
                     "Olá{name}!\n\nO cancelamento do plano {plan} foi registrado. {detail}\nNenhuma nova cobrança será feita."),
    "refund": ("transacional", "Reembolso registrado — {amount}",
               "Olá{name}!\n\nRegistramos o reembolso de {amount}. O prazo de crédito depende do meio de pagamento."),
    "contract_change": ("transacional", "Atualização de documentos contratuais",
                        "Olá{name}!\n\nO documento \"{document}\" foi atualizado (versão {version}). Consulte: {base}{path}"),
    "maintenance": ("transacional", "Aviso de manutenção programada",
                    "Olá{name}!\n\nHaverá manutenção programada em {when}. {detail}"),
}


def render(template: str, **ctx) -> tuple[str, str, str, str]:
    category, subject, body = T[template]
    s = get_settings()
    ctx = {"base": s.public_base_url.rstrip("/"), **ctx}
    ctx["name"] = f", {ctx['name']}" if ctx.get("name") else ""
    subject = subject.format(**{k: ctx.get(k, "") for k in ("plan", "amount")})
    text = body.format_map(_Safe(ctx)) + "\n\n—\n" + FOOTER
    if category == "marketing":
        text += f"\nPara deixar de receber comunicações promocionais: {ctx['base']}/lab/notificacoes"
    paras = "".join(f"<p style='margin:0 0 14px'>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in body.format_map(_Safe(ctx)).split("\n\n"))
    page = (f"<div style='background:#070B14;padding:32px;font-family:Inter,Arial,sans-serif'>"
            f"<div style='max-width:560px;margin:auto;background:#0D1525;border:1px solid #1f2a44;border-radius:16px;padding:28px;color:#F8FAFC'>"
            f"<p style='letter-spacing:.2em;font-size:11px;color:#00E5A0;margin:0 0 16px'>LOTO INTELLIGENCE LAB</p>"
            f"<h1 style='font-size:20px;margin:0 0 18px'>{html.escape(subject)}</h1>{paras}"
            f"<p style='font-size:11px;color:#94A3B8;margin-top:24px'>{html.escape(FOOTER)}</p></div></div>")
    return category, subject, text, page


class _Safe(dict):
    def __missing__(self, k):
        return ""


def queue(db: Session, template: str, to: str, user_id: int | None = None, dedup_key: str | None = None, **ctx) -> OutboxEmail | None:
    category, subject, text, page = render(template, **ctx)
    r = db.execute(pg_insert(OutboxEmail).values(user_id=user_id, to_email=to, template=template, category=category,
                                                 subject=subject, body_text=text, body_html=page, status="queued",
                                                 dedup_key=dedup_key, created_at=datetime.now(timezone.utc))
                   .on_conflict_do_nothing(index_elements=["dedup_key"]).returning(OutboxEmail.id))
    row = r.first()
    db.commit()
    return db.get(OutboxEmail, row[0]) if row else None


def smtp_configured() -> bool:
    s = get_settings()
    return bool(s.smtp_host and s.smtp_from)


def flush(db: Session, limit: int = 50) -> dict:
    """Envia e-mails pendentes (chamado pelo worker de sincronização)."""
    if not smtp_configured():
        return {"sent": 0, "pending": db.query(OutboxEmail).filter(OutboxEmail.status == "queued").count(), "smtp": False}
    s = get_settings()
    sent = failed = 0
    rows = db.scalars(select(OutboxEmail).where(OutboxEmail.status == "queued").order_by(OutboxEmail.id).limit(limit)).all()
    if not rows:
        return {"sent": 0, "pending": 0, "smtp": True}
    try:
        srv = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
        if s.smtp_starttls:
            srv.starttls()
        if s.smtp_user:
            srv.login(s.smtp_user, s.smtp_password or "")
    except (OSError, smtplib.SMTPException) as e:
        log.warning("SMTP indisponível", extra={"error": str(e)[:200]})
        return {"sent": 0, "pending": len(rows), "smtp": True, "error": "smtp_unavailable"}
    for m in rows:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.smtp_from, m.to_email, m.subject
        msg.set_content(m.body_text)
        msg.add_alternative(m.body_html, subtype="html")
        try:
            srv.send_message(msg)
            m.status, m.sent_at = "sent", datetime.now(timezone.utc)
            sent += 1
        except smtplib.SMTPException as e:
            m.status, m.error = "failed", str(e)[:500]
            failed += 1
    srv.quit()
    db.commit()
    return {"sent": sent, "failed": failed, "smtp": True}
