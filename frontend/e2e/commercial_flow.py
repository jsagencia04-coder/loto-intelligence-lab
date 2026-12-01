"""E2E do fluxo comercial (Playwright/Chromium) — ambiente SANDBOX.

Uso: BASE=http://localhost:3100 ADMIN_EMAIL=... ADMIN_PASSWORD=... python e2e/commercial_flow.py [pasta_de_capturas]
Cobre: landing (3D + métricas reais), planos, cadastro, verificação de e-mail, paywall (402), checkout sandbox,
liberação após confirmação, Minha assinatura, cancelamento, MFA obrigatório do admin e central administrativa.
"""
import base64
import hashlib
import hmac
import os
import re
import struct
import sys
import time
import uuid

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE", "http://localhost:3100")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
results: list[tuple[str, bool, str]] = []


def totp(secret: str, t: float | None = None) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    h = hmac.new(key, struct.pack(">Q", int((t or time.time()) // 30)), hashlib.sha1).digest()
    o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000).zfill(6)


def step(name):
    def deco(fn):
        def run(*a):
            try:
                fn(*a)
                results.append((name, True, ""))
                print("PASS", name)
            except Exception as e:  # noqa: BLE001
                results.append((name, False, str(e)[:300]))
                print("FAIL", name, "-", str(e)[:300])
        return run
    return deco


def shot(page, name, full=False):
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{name}.png", full_page=full)


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="pt-BR")
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    email = f"e2e-{uuid.uuid4().hex[:8]}@loto-e2e.dev"

    @step("landing: hero, métricas reais e seções 01–13")
    def landing():
        page.goto(BASE + "/", wait_until="networkidle")
        expect(page.locator("h1")).to_be_visible()
        expect(page.get_by_text("concursos na base")).to_be_visible()
        expect(page.locator("text=carregando")).to_have_count(0, timeout=10000)
        for n in ["03", "04", "05", "06", "07", "08", "09", "10", "12", "13"]:
            assert page.locator(f"#s{n}").count() == 1, f"seção {n} ausente"
        page.wait_for_timeout(2500)
        shot(page, "01-landing-hero")
        assert page.locator("canvas").count() >= 1, "canvas 3D não carregou"
        shot(page, "02-landing-full", full=True)
    landing()

    @step("planos: preços do catálogo e alternância anual")
    def planos():
        page.goto(BASE + "/planos", wait_until="networkidle")
        expect(page.get_by_text("R$ 59,90").first).to_be_visible()
        expect(page.get_by_text("AMBIENTE DE TESTES (SANDBOX)").first).to_be_visible()
        page.get_by_role("radio", name=re.compile("Anual")).click()
        expect(page.get_by_text("R$ 599,00").first).to_be_visible()
        shot(page, "03-planos", full=True)
    planos()

    @step("cadastro + verificação de e-mail (link sandbox)")
    def signup():
        page.goto(BASE + "/assinar?plano=pro&periodo=month", wait_until="networkidle")
        page.get_by_label("Nome").fill("Teste E2E")
        page.get_by_label("E-mail", exact=True).fill(email)
        page.locator("input[autocomplete=new-password]").fill("senha-e2e-segura-1")
        page.locator("label", has_text="Tenho 18 anos").locator("input").check()
        page.locator("label", has_text="Li e aceito os").locator("input").check()
        page.get_by_role("button", name="Criar conta").click()
        expect(page.get_by_text("Confirme seu e-mail")).to_be_visible()
        shot(page, "04-verificar-email")
        page.get_by_role("link", name="Confirmar meu e-mail").click()
        expect(page.get_by_text("E-mail confirmado")).to_be_visible()
    signup()

    @step("paywall: usuário sem plano recebe 402 com convite aos planos")
    def paywall():
        page.goto(BASE + "/lab/estatistica", wait_until="networkidle")
        expect(page.get_by_text("Recurso de um plano superior").first).to_be_visible(timeout=15000)
        shot(page, "05-paywall")
    paywall()

    @step("checkout sandbox → pagamento aprovado → acesso liberado")
    def checkout():
        page.goto(BASE + "/assinar?plano=pro&periodo=month", wait_until="networkidle")
        expect(page.get_by_text("Escolha seu plano")).to_be_visible()
        page.locator("label", has_text="Concordo com a renovação").locator("input").check()
        shot(page, "06-assinar-plano")
        page.get_by_role("button", name="Ir para o pagamento").click()
        expect(page.get_by_text("PAGAMENTO SIMULADO")).to_be_visible()
        shot(page, "07-checkout-sandbox")
        page.get_by_role("button", name="Simular pagamento aprovado").click()
        expect(page.get_by_text("Assinatura ativa")).to_be_visible(timeout=20000)
        shot(page, "08-retorno")
        page.goto(BASE + "/lab/estatistica", wait_until="networkidle")
        page.wait_for_timeout(2000)
        assert page.get_by_text("Recurso de um plano superior").count() == 0, "acesso não liberado"
        page.goto(BASE + "/lab/ciencia/arena", wait_until="networkidle")
        expect(page.get_by_text("Recurso de um plano superior").first).to_be_visible(timeout=15000)  # Arena é Elite AI
    checkout()

    @step("Minha assinatura: status, fatura, uso e cancelamento agendado")
    def mine():
        page.goto(BASE + "/lab/assinatura", wait_until="networkidle")
        expect(page.get_by_text("Ativa", exact=True)).to_be_visible()
        expect(page.get_by_text("Paga", exact=True)).to_be_visible()
        shot(page, "09-minha-assinatura", full=True)
        page.get_by_role("button", name="Cancelar assinatura").click()
        page.get_by_role("button", name="Confirmar cancelamento").click()
        expect(page.get_by_text("Cancelamento agendado")).to_be_visible()
        page.get_by_role("button", name="Reativar assinatura").click()
        expect(page.get_by_text("Ativa", exact=True)).to_be_visible()
    mine()

    @step("mobile: landing e planos legíveis (390px)")
    def mobile():
        m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = m.new_page()
        mp.goto(BASE + "/", wait_until="networkidle")
        mp.wait_for_timeout(1500)
        w = mp.evaluate("document.documentElement.scrollWidth")
        assert w <= 392, f"rolagem horizontal no mobile ({w}px)"
        shot(mp, "10-mobile-landing")
        mp.goto(BASE + "/planos", wait_until="networkidle")
        shot(mp, "11-mobile-planos", full=True)
        mp.goto(BASE + "/lab/entrar", wait_until="networkidle")
        shot(mp, "12-mobile-entrar")
        m.close()
    mobile()

    if ADMIN_EMAIL and ADMIN_PASSWORD:
        actx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="pt-BR")
        ap = actx.new_page()

        @step("admin: MFA obrigatório → configuração TOTP → central administrativa")
        def admin():
            ap.goto(BASE + "/lab/entrar", wait_until="networkidle")
            ap.get_by_label("E-mail", exact=True).fill(ADMIN_EMAIL)
            ap.get_by_label("Senha", exact=True).fill(ADMIN_PASSWORD)
            ap.get_by_role("button", name="Entrar").click()
            ap.wait_for_url(re.compile(r"/lab$"))
            ap.goto(BASE + "/lab/admin", wait_until="networkidle")
            expect(ap.get_by_text("Autenticação em dois fatores necessária").first).to_be_visible(timeout=15000)
            ap.goto(BASE + "/lab/seguranca", wait_until="networkidle")
            ap.get_by_role("button", name="Configurar MFA").click()
            secret = ap.get_by_text(re.compile("^Chave: ")).inner_text().split("Chave: ")[1].strip()
            ap.get_by_label("2. Digite o código exibido").fill(totp(secret))
            ap.get_by_role("button", name="Ativar").click()
            expect(ap.get_by_text("MFA ativado. Nos próximos")).to_be_visible()
            shot(ap, "13-seguranca-mfa")
            ap.goto(BASE + "/lab/admin", wait_until="networkidle")
            expect(ap.get_by_text("Sandbox (testes — sem dinheiro)")).to_be_visible(timeout=15000)
            shot(ap, "14-admin-dashboard", full=True)
            for tab in ["Clientes", "Planos", "Financeiro", "Marketing", "Infraestrutura", "Configurações"]:
                ap.get_by_role("tab", name=tab).click()
                ap.wait_for_timeout(1200)
                assert ap.locator("[role=alert].text-rose-200, [role=alert].text-rose-300").count() == 0, f"erro na aba {tab}"
                shot(ap, f"15-admin-{tab.lower()}", full=True)
            # novo login exige o código
            ap2 = browser.new_context().new_page()
            ap2.goto(BASE + "/lab/entrar", wait_until="networkidle")
            ap2.get_by_label("E-mail", exact=True).fill(ADMIN_EMAIL)
            ap2.get_by_label("Senha", exact=True).fill(ADMIN_PASSWORD)
            ap2.get_by_role("button", name="Entrar").click()
            expect(ap2.get_by_label(re.compile("Código do aplicativo autenticador"))).to_be_visible()
            ap2.get_by_label(re.compile("Código do aplicativo autenticador")).fill(totp(secret))
            ap2.get_by_role("button", name="Confirmar código").click()
            ap2.wait_for_url(re.compile(r"/lab$"))
        admin()

    browser.close()
    real = [e for e in errors if "WebGL" not in e]
    results.append(("sem erros de JavaScript nas páginas", not real, "; ".join(real)[:300]))
    print("\n".join(f"{'PASS' if ok else 'FAIL'}  {n}{'  — ' + d if d else ''}" for n, ok, d in results))
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} etapas aprovadas")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)
