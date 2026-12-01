"""Gera as capturas REAIS usadas na landing (public/screens/*.webp) a partir da plataforma em execução.
Uso: BASE=http://localhost:3100 python e2e/capture_screens.py   (requer ambiente sandbox para assinar o plano de captura)"""
import io
import os
import uuid

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE", "http://localhost:3100")
OUT = os.path.join(os.path.dirname(__file__), "..", "public", "screens")
PAGES = {"visao-geral": "/lab", "science-lab": "/lab/ciencia", "resultados": "/lab/resultados", "simulador": "/lab/simulador"}

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    ctx.add_init_script("localStorage.setItem('lil_consent_v1', JSON.stringify({analytics:false,decidedAt:new Date().toISOString()}))")
    page = ctx.new_page()
    r = ctx.request
    email = f"captura-{uuid.uuid4().hex[:8]}@loto-e2e.dev"
    reg = r.post(f"{BASE}/api/auth/register", data={"email": email, "password": "senha-captura-123", "name": "Captura", "accept_terms": True}).json()
    tok = reg["sandbox_verification_link"].split("token=")[1]
    r.post(f"{BASE}/api/auth/verify-email", data={"token": tok})
    co = r.post(f"{BASE}/api/billing/checkout", data={"plan": "elite_ai", "interval": "month", "accept_terms": True}).json()
    r.post(f"{BASE}/api/billing/sandbox/{co['session_id']}/pay", data={"outcome": "approved"})
    os.makedirs(OUT, exist_ok=True)
    for name, path in PAGES.items():
        page.goto(BASE + path, wait_until="networkidle")
        if name == "simulador":
            btn = page.get_by_role("button", name="Executar simulação")
            if btn.count():
                btn.first.click()
        page.add_style_tag(content='a[href="/lab/assinatura"].hidden{visibility:hidden}')
        page.wait_for_timeout(9000 if name == "simulador" else 3500)
        img = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        img.save(os.path.join(OUT, f"{name}.webp"), "WEBP", quality=82, method=6)
        print(name, os.path.getsize(os.path.join(OUT, f"{name}.webp")) // 1024, "KB")
    b.close()
