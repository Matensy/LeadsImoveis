#!/usr/bin/env python3
"""Gera o site estático da Leads Imóveis.

    python tools/build.py

Lê data/empresa.json, data/imoveis.json e as fotos em
imagens-originais/imoveis/<id>/, e escreve tudo em site/ (pronto para
publicar em qualquer hospedagem de arquivos estáticos).

Todo texto vindo dos dados passa por esc() antes de entrar no HTML.
"""
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from urllib.parse import quote

try:
    from PIL import Image, ImageDraw, ImageOps
except ImportError:
    # Sem Pillow o build ainda funciona com as imagens já processadas
    # (site/img/cache.json); só foto nova ou alterada exige o Pillow.
    Image = ImageDraw = ImageOps = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
SRC = os.path.join(ROOT, 'src')
ORIG = os.path.join(ROOT, 'imagens-originais')
OUT = os.path.join(ROOT, 'site')

E = json.load(open(os.path.join(DATA, 'empresa.json'), encoding='utf-8'))
IMOVEIS = json.load(open(os.path.join(DATA, 'imoveis.json'), encoding='utf-8'))
# SITE_URL e BASE_PATH vêm do GitHub Actions (URL e subcaminho do Pages).
# Sem eles, vale o domínio de data/empresa.json na raiz.
SITE = (os.environ.get('SITE_URL') or E['site']).rstrip('/')
_base = os.environ.get('BASE_PATH', '').strip('/')
BASE = f'/{_base}/' if _base else '/'
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; script-src 'self'; frame-src https://www.google.com; "
       "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self' mailto:")
WA = re.sub(r'\D', '', E['whatsapp'])
ANO = datetime.date.today().year
HOJE = datetime.date.today().isoformat()

NAVY = (20, 39, 66)
AMARELO = (255, 204, 41)

# ---------------------------------------------------------------- helpers


def esc(s):
    return html.escape('' if s is None else str(s), quote=True)


def slug(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def milhar(n):
    return f'{int(round(n)):,}'.replace(',', '.')


def brl(n):
    return 'R$\u00a0' + milhar(n)


def m2(n):
    return f'{milhar(n)} m²'


def plural(n, um, varios):
    return f'{n} {um if n == 1 else varios}'


def wa_link(msg):
    return f'https://wa.me/{WA}?text={quote(msg)}'


def tel_link():
    return 'tel:+' + WA


def maps_link():
    q = f"{E['endereco']}, {E['bairro']}, {E['cidade']} - {E['uf']}"
    return 'https://www.google.com/maps/search/?api=1&query=' + quote(q)


def maps_embed():
    q = f"{E['endereco']}, {E['cidade']} - {E['uf']}"
    return 'https://www.google.com/maps?q=' + quote(q) + '&output=embed'


def jsonld(obj):
    # "</" escapado para que nada dentro do JSON feche a tag <script>
    return ('<script type="application/ld+json">'
            + json.dumps(obj, ensure_ascii=False).replace('</', '<\\/')
            + '</script>')


TIPOS = {
    'apartamento': {'um': 'Apartamento', 'varios': 'Apartamentos', 'min': 'apartamentos', 'schema': 'Apartment'},
    'casa': {'um': 'Casa', 'varios': 'Casas', 'min': 'casas', 'schema': 'House'},
    'terreno': {'um': 'Terreno', 'varios': 'Terrenos', 'min': 'terrenos', 'schema': 'Place'},
}

FAIXAS = [
    ('Até R$\u00a0150\u00a0mil', 0, 150000),
    ('De R$\u00a0150 a 250\u00a0mil', 150001, 250000),
    ('Acima de R$\u00a0250\u00a0mil', 250001, 0),
]


def titulo(im):
    t = TIPOS[im['tipo']]['um']
    if im.get('quartos'):
        return f"{t} com {plural(im['quartos'], 'quarto', 'quartos')}"
    if im.get('area_total'):
        return f"{t} de {m2(im['area_total'])}"
    return t


def url_imovel(im):
    return f"imovel/{im['id']}/{im['slug']}/"


def fatos(im):
    """Fatos curtos para o card: (ícone, texto)."""
    f = []
    if im.get('quartos'):
        f.append(('cama', plural(im['quartos'], 'quarto', 'quartos')))
    if im.get('vagas'):
        f.append(('carro', plural(im['vagas'], 'vaga', 'vagas')))
    area = im.get('area_construida') or im.get('area_total')
    if area:
        f.append(('area', m2(area)))
    return f


def no_faixa(im, de, ate):
    return im['preco'] >= de and (not ate or im['preco'] <= ate)


# ---------------------------------------------------------------- ícones

ICONES = {
    'cama': '<path d="M3 19v-8a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v8M3 15h18M6.5 9V6.5a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1V9"/>',
    'banho': '<path d="M3.5 12h17v1.5a5.5 5.5 0 0 1-5.5 5.5H9a5.5 5.5 0 0 1-5.5-5.5V12zM6 12V6.5a2.5 2.5 0 0 1 4.8-1M7 19l-1 2M17 19l1 2"/>',
    'carro': '<path d="M4 16v-3l1.7-4.3A2 2 0 0 1 7.6 7.5h8.8a2 2 0 0 1 1.9 1.2L20 13v3M4 13h16M4 16h16v2.5H4zM6 18.5V20M18 18.5V20"/><circle cx="7.5" cy="14.5" r=".6"/><circle cx="16.5" cy="14.5" r=".6"/>',
    'area': '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    'porta': '<path d="M6 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17M3 21h18M14.5 12h.01"/>',
    'pin': '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>',
    'fone': '<path d="M5.5 3.5h3l1.8 4.6-2.3 1.4a11 11 0 0 0 6.5 6.5l1.4-2.3 4.6 1.8v3a2 2 0 0 1-2.2 2A17 17 0 0 1 3.5 5.7a2 2 0 0 1 2-2.2z"/>',
    'email': '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.5 7 8.5 6 8.5-6"/>',
    'menu': '<path d="M4 7h16M4 12h16M4 17h16"/>',
    'fechar': '<path d="M6 6l12 12M18 6 6 18"/>',
    'esq': '<path d="m15 5-7 7 7 7"/>',
    'dir': '<path d="m9 5 7 7-7 7"/>',
    'camera': '<path d="M4 8h3l1.5-2.5h7L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    'filtro': '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    'compartilhar': '<circle cx="18" cy="5.5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="18.5" r="2.5"/><path d="m8.2 10.8 7.6-4.1M8.2 13.2l7.6 4.1"/>',
    'check': '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    'instagram': '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.2" cy="6.8" r=".4"/>',
    'calculadora': '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8.5 11.5h.01M12 11.5h.01M15.5 11.5h.01M8.5 15h.01M12 15h.01M15.5 15v2.5M8.5 18h.01M12 18h.01"/>',
}
ICONES_CHEIOS = {
    'whatsapp': '<path d="M17.47 14.38c-.3-.15-1.76-.87-2.03-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.94 1.16-.17.2-.35.22-.64.08-.3-.15-1.26-.47-2.39-1.48-.88-.79-1.48-1.76-1.65-2.06-.17-.3-.02-.46.13-.6.13-.14.3-.35.44-.52.15-.18.2-.3.3-.5.1-.2.05-.37-.02-.52-.08-.15-.67-1.61-.92-2.2-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.8.37-.27.3-1.04 1.02-1.04 2.48 0 1.46 1.07 2.88 1.21 3.07.15.2 2.1 3.2 5.08 4.49.71.3 1.26.49 1.7.63.71.22 1.36.2 1.87.12.57-.09 1.76-.72 2-1.42.25-.69.25-1.29.18-1.41-.08-.13-.28-.2-.57-.35M12.05 21.79h-.01a9.87 9.87 0 0 1-5.03-1.38l-.36-.21-3.74.98 1-3.65-.24-.37a9.86 9.86 0 0 1-1.51-5.26c0-5.45 4.44-9.88 9.89-9.88 2.64 0 5.12 1.03 6.99 2.9a9.82 9.82 0 0 1 2.89 6.99c0 5.45-4.44 9.88-9.88 9.88m8.41-18.3A11.82 11.82 0 0 0 12.05 0C5.5 0 .16 5.34.16 11.89c0 2.1.55 4.14 1.59 5.95L.06 24l6.3-1.65a11.88 11.88 0 0 0 5.68 1.45h.01c6.55 0 11.89-5.34 11.89-11.9 0-3.17-1.24-6.16-3.48-8.4z"/>',
    'facebook': '<path d="M13.5 21v-7.6h2.6l.4-3.1h-3V8.4c0-.9.3-1.5 1.5-1.5h1.6V4.2a21 21 0 0 0-2.3-.1c-2.3 0-3.9 1.4-3.9 4v2.2H7.8v3.1h2.6V21z"/>',
}


def sprite():
    s = ['<svg class="sprite" aria-hidden="true" focusable="false" width="0" height="0"><defs>']
    for k, v in ICONES.items():
        s.append(f'<symbol id="i-{k}" viewBox="0 0 24 24"><g fill="none" stroke="currentColor" '
                 f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{v}</g></symbol>')
    for k, v in ICONES_CHEIOS.items():
        s.append(f'<symbol id="i-{k}" viewBox="0 0 24 24"><g fill="currentColor">{v}</g></symbol>')
    s.append('</defs></svg>')
    return ''.join(s)


def ico(nome, cls='ico'):
    return f'<svg class="{cls}" aria-hidden="true" focusable="false"><use href="#i-{nome}"/></svg>'


# ---------------------------------------------------------------- imagens

LARGURAS = (480, 960, 1600)


CACHE_ARQ = os.path.join(OUT, 'img', 'cache.json')
CACHE = {}       # lido no início do build
NOVO_CACHE = {}  # só o que foi usado neste build; gravado no fim


def assinatura(path, extra=''):
    return hashlib.sha1(open(path, 'rb').read()).hexdigest()[:16] + extra


def exige_pillow(o_que):
    if Image is None:
        sys.exit(f'Para processar {o_que} é preciso o Pillow, que não está instalado. '
                 'Instale com:  python -m pip install pillow')


def processa_fotos(im):
    pasta = os.path.join(ORIG, 'imoveis', im['id'])
    destino = os.path.join(OUT, 'img', 'imoveis', im['id'])
    os.makedirs(destino, exist_ok=True)
    nomes = im.get('fotos') or sorted(
        f for f in os.listdir(pasta) if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')))
    fotos = []
    for n, nome in enumerate(nomes, 1):
        src = os.path.join(pasta, nome)
        base = f'{n:02d}'
        chave = f"imoveis/{im['id']}/{base}"
        sig = assinatura(src)
        og = os.path.join(destino, 'og.jpg')
        c = CACHE.get(chave)
        if c and c['sha'] == sig and all(os.path.exists(os.path.join(OUT, v['arq'])) for v in c['v']) \
                and (n > 1 or os.path.exists(og)):
            NOVO_CACHE[chave] = c
            fotos.append(c)
            continue

        exige_pillow(f'a foto {nome} do imóvel {im["id"]}')
        with Image.open(src) as bruto:
            img = ImageOps.exif_transpose(bruto).convert('RGB')
        w0, h0 = img.size
        variantes = []
        for alvo in LARGURAS:
            w = min(alvo, w0)
            if variantes and w == variantes[-1]['w']:
                break
            h = round(h0 * w / w0)
            arq = f'{base}-{alvo}.webp'
            img.resize((w, h), Image.LANCZOS).save(os.path.join(destino, arq), 'WEBP', quality=78, method=5)
            variantes.append({'arq': f"img/imoveis/{im['id']}/{arq}", 'w': w, 'h': h})
        if n == 1:
            ImageOps.fit(img, (1200, 630), Image.LANCZOS).save(og, 'JPEG', quality=80, optimize=True)
        c = {'sha': sig, 'v': variantes, 'w': w0, 'h': h0}
        NOVO_CACHE[chave] = c
        fotos.append(c)
    return fotos


def img_tag(r, foto, sizes, alt='', cls='', lazy=True, ate=None):
    vs = [x for x in foto['v'] if ate is None or x['w'] <= ate] or foto['v'][:1]
    ss = ', '.join(f"{r}{x['arq']} {x['w']}w" for x in vs)
    v = vs[-1]
    attrs = [f'src="{r}{esc(v["arq"])}"', f'srcset="{esc(ss)}"', f'sizes="{esc(sizes)}"',
             f'width="{v["w"]}" height="{v["h"]}"', f'alt="{esc(alt)}"', 'decoding="async"']
    if lazy:
        attrs.append('loading="lazy"')
    if cls:
        attrs.append(f'class="{cls}"')
    return '<img ' + ' '.join(attrs) + '>'


ICONES_PNG = ((32, 'favicon-32.png'), (180, 'apple-touch-icon.png'), (512, 'icon-512.png'))
MARCA_VERSAO = '-m1'  # mude se alterar o desenho do favicon ou do og.jpg


def marca():
    """Logo: cópia original, versão clara (rodapé), versão chapada em azul (placa) e ícones."""
    d = os.path.join(OUT, 'img')
    di = os.path.join(d, 'icones')
    os.makedirs(di, exist_ok=True)

    # favicon vetorial: telhado amarelo sobre o azul do logo
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           '<rect width="64" height="64" rx="14" fill="#142742"/>'
           '<path d="M15 34 32 18l17 16" fill="none" stroke="#FFCC29" stroke-width="7.5" '
           'stroke-linecap="round" stroke-linejoin="round"/>'
           '<rect x="25.5" y="37" width="13" height="11" rx="2" fill="#FFCC29"/></svg>')
    open(os.path.join(OUT, 'favicon.svg'), 'w', encoding='utf-8').write(svg)

    src = os.path.join(ORIG, 'site', 'logo.png')
    sig = assinatura(src, MARCA_VERSAO)
    saidas = [os.path.join(d, x) for x in ('logo.png', 'logo-claro.png', 'logo-azul.png', 'og.jpg')]
    saidas += [os.path.join(di, nome) for _, nome in ICONES_PNG]
    c = CACHE.get('marca')
    if not (c and c['sha'] == sig and all(os.path.exists(x) for x in saidas)):
        exige_pillow('o logo')
        logo = Image.open(src).convert('RGBA')
        logo.save(os.path.join(d, 'logo.png'), optimize=True)
        px = logo.load()
        claro = logo.copy()
        escuro = logo.copy()
        pc, pe = claro.load(), escuro.load()
        for y in range(logo.height):
            for x in range(logo.width):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                if r + g + b < 300:  # azul do logo vira branco no fundo escuro
                    pc[x, y] = (255, 255, 255, a)
                pe[x, y] = NAVY + (a,)
        claro.save(os.path.join(d, 'logo-claro.png'), optimize=True)
        escuro.save(os.path.join(d, 'logo-azul.png'), optimize=True)

        for tam, nome in ICONES_PNG:
            k = tam / 64
            big = Image.new('RGBA', (tam * 4, tam * 4), (0, 0, 0, 0))
            dr = ImageDraw.Draw(big)
            s4 = 4 * k
            dr.rounded_rectangle([0, 0, tam * 4 - 1, tam * 4 - 1],
                                 radius=14 * s4 if nome != 'apple-touch-icon.png' else 0, fill=NAVY)
            dr.line([(15 * s4, 34 * s4), (32 * s4, 18 * s4), (49 * s4, 34 * s4)],
                    fill=AMARELO, width=round(7.5 * s4), joint='curve')
            for cx, cy in ((15, 34), (49, 34)):
                rr = 3.75 * s4
                dr.ellipse([cx * s4 - rr, cy * s4 - rr, cx * s4 + rr, cy * s4 + rr], fill=AMARELO)
            dr.rounded_rectangle([25.5 * s4, 37 * s4, 38.5 * s4, 48 * s4], radius=2 * s4, fill=AMARELO)
            big.resize((tam, tam), Image.LANCZOS).save(os.path.join(di, nome))

        # imagem de compartilhamento padrão
        og = Image.new('RGB', (1200, 630), NAVY)
        lc = claro.copy()
        lc.thumbnail((760, 200), Image.LANCZOS)
        og.paste(lc, ((1200 - lc.width) // 2, (630 - lc.height) // 2 - 20), lc)
        ImageDraw.Draw(og).rectangle([0, 600, 1200, 630], fill=AMARELO)
        og.save(os.path.join(d, 'og.jpg'), quality=85)
        c = {'sha': sig, 'w': logo.width, 'h': logo.height}

    NOVO_CACHE['marca'] = c
    for _, nome in ICONES_PNG:
        shutil.copyfile(os.path.join(di, nome), os.path.join(OUT, nome))
    return c['w'], c['h']


# ---------------------------------------------------------------- layout

NAV = [
    ('imovel/', 'Imóveis'),
    ('seu-imovel/', 'Vender'),
    ('financiamento/', 'Financiamento'),
    ('sobre/', 'A empresa'),
    ('contato/', 'Contato'),
]

LOGO_W, LOGO_H = 500, 75
VERSAO = ''


def header(r, ativo):
    def ac(href):
        return ' aria-current="page"' if href == ativo else ''
    links = ''.join(f'<a href="{r}{href}"{ac(href)}>{esc(txt)}</a>' for href, txt in NAV)
    links_menu = ''.join(f'<li><a href="{r}{href}"{ac(href)}>{esc(txt)}</a></li>'
                         for href, txt in [('', 'Início')] + NAV)
    wa = wa_link('Olá! Vim pelo site da Leads Imóveis.')
    return f'''<header class="topo">
  <div class="caixa topo__in">
    <a class="topo__logo" href="{r}" aria-label="Leads Imóveis, página inicial"><img src="{r}img/logo.png" alt="Leads Imóveis" width="{LOGO_W}" height="{LOGO_H}"></a>
    <nav class="topo__nav" aria-label="Principal">{links}</nav>
    <a class="botao botao--placa topo__wa" href="{esc(wa)}" target="_blank" rel="noopener">{ico('whatsapp')}<span>{esc(E['telefone'])}</span></a>
    <button class="topo__menu" type="button" data-abre-menu aria-controls="menu" aria-expanded="false">{ico('menu')}<span>Menu</span></button>
  </div>
</header>
<dialog class="menu" id="menu" aria-label="Menu">
  <div class="menu__topo">
    <img src="{r}img/logo.png" alt="Leads Imóveis" width="{LOGO_W}" height="{LOGO_H}">
    <button class="botao-icone" type="button" data-fecha aria-label="Fechar menu">{ico('fechar')}</button>
  </div>
  <nav aria-label="Menu"><ul class="menu__lista">{links_menu}</ul></nav>
  <div class="menu__contato">
    <a class="botao botao--placa botao--largo" href="{esc(wa)}" target="_blank" rel="noopener">{ico('whatsapp')}Chamar no WhatsApp</a>
    <a class="botao botao--linha botao--largo" href="{tel_link()}">{ico('fone')}Ligar {esc(E['telefone'])}</a>
  </div>
</dialog>'''


def footer(r):
    tipos = ''.join(
        f'<li><a href="{r}imovel/?tipo={k}">{esc(v["varios"])}</a></li>' for k, v in TIPOS.items())
    faixas = ''.join(
        f'<li><a href="{r}imovel/?{"de=" + str(de) + "&amp;" if de else ""}{"ate=" + str(ate) if ate else ""}">{esc(n)}</a></li>'
        for n, de, ate in FAIXAS)
    return f'''<footer class="rodape">
  <div class="caixa rodape__grade">
    <div class="rodape__marca">
      <img src="{r}img/logo-claro.png" alt="Leads Imóveis" width="{LOGO_W}" height="{LOGO_H}" loading="lazy">
      <p>Imobiliária em Ribeirão Preto, no bairro {esc(E['bairro'])}.</p>
      <div class="rodape__redes">
        <a href="{esc(E['instagram'])}" target="_blank" rel="noopener" aria-label="Instagram da Leads Imóveis">{ico('instagram')}</a>
        <a href="{esc(E['facebook'])}" target="_blank" rel="noopener" aria-label="Facebook da Leads Imóveis">{ico('facebook')}</a>
      </div>
    </div>
    <div>
      <h2 class="rodape__tit">Fale com a gente</h2>
      <ul class="rodape__lista">
        <li><a href="{esc(wa_link('Olá! Vim pelo site da Leads Imóveis.'))}" target="_blank" rel="noopener">{ico('whatsapp')}{esc(E['telefone'])}</a></li>
        <li><a href="mailto:{esc(E['email'])}">{ico('email')}{esc(E['email'])}</a></li>
        <li><a href="{esc(maps_link())}" target="_blank" rel="noopener">{ico('pin')}{esc(E['endereco'])}<br>{esc(E['bairro'])}, {esc(E['cidade'])}/{esc(E['uf'])}</a></li>
      </ul>
    </div>
    <div>
      <h2 class="rodape__tit">Imóveis à venda</h2>
      <ul class="rodape__lista">{tipos}{faixas}</ul>
    </div>
    <div>
      <h2 class="rodape__tit">A Leads</h2>
      <ul class="rodape__lista">
        <li><a href="{r}sobre/">A empresa</a></li>
        <li><a href="{r}seu-imovel/">Vender seu imóvel</a></li>
        <li><a href="{r}financiamento/">Financiamento</a></li>
        <li><a href="{r}contato/">Contato</a></li>
      </ul>
    </div>
  </div>
  <div class="caixa rodape__base">
    <p>© {ANO} {esc(E['nome'])}. Todos os direitos reservados.{' CRECI ' + esc(E['creci']) + '.' if E.get('creci') else ''}</p>
  </div>
</footer>'''


def flutuante():
    return (f'<a class="wa-flutuante" href="{esc(wa_link("Olá! Vim pelo site da Leads Imóveis."))}" '
            f'target="_blank" rel="noopener" aria-label="Conversar no WhatsApp">{ico("whatsapp")}</a>')


def pagina(caminho, titulo_pag, descricao, main, *, ativo='', og=None, ld=None, classe='', wa_flutuante=True):
    prof = caminho.count('/')
    r = '../' * prof
    canonical = f'{SITE}/{caminho}'
    og_img = f'{SITE}/{og or "img/og.jpg"}'
    lds = ''.join(jsonld(x) for x in (ld or []))
    doc = f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(titulo_pag)}</title>
<meta name="description" content="{esc(descricao)}">
<link rel="canonical" href="{esc(canonical)}">
<meta name="theme-color" content="#142742">
<meta property="og:type" content="website">
<meta property="og:locale" content="pt_BR">
<meta property="og:site_name" content="{esc(E['nome'])}">
<meta property="og:title" content="{esc(titulo_pag)}">
<meta property="og:description" content="{esc(descricao)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_img)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{r}favicon.svg" type="image/svg+xml">
<link rel="icon" href="{r}favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{r}apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&amp;display=swap">
<link rel="stylesheet" href="{r}css/site.css?v={VERSAO}">
<script src="{r}js/site.js?v={VERSAO}" defer></script>
{lds}
</head>
<body class="{esc(classe)}">
<a class="pular" href="#conteudo">Pular para o conteúdo</a>
{sprite()}
{header(r, ativo)}
<main id="conteudo">
{main(r)}
</main>
{footer(r)}
{flutuante() if wa_flutuante else ''}
</body>
</html>
'''
    destino = os.path.join(OUT, caminho, 'index.html') if not caminho.endswith('.html') else os.path.join(OUT, caminho)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    open(destino, 'w', encoding='utf-8').write(doc)
    PAGINAS.append(caminho)


PAGINAS = []

# ---------------------------------------------------------------- componentes


def placa(preco, cls=''):
    return f'<span class="placa {cls}">{esc(brl(preco))}</span>'


def card(r, im, fotos, ordem=0, lazy=True, cab='h3'):
    f = fotos[im['id']]
    lis = ''.join(f'<li>{ico(i)}{esc(t)}</li>' for i, t in fatos(im))
    alt = f"{titulo(im)} em {im['bairro']}"
    return f'''<article class="card" data-imovel data-tipo="{esc(im['tipo'])}" data-bairro="{esc(slug(im['bairro']))}" data-preco="{im['preco']}" data-quartos="{im.get('quartos') or 0}" data-area="{im.get('area_total') or 0}" data-codigo="{esc(im['codigo'])}" data-ordem="{ordem}">
  <a class="card__link" href="{r}{url_imovel(im)}">
    <div class="card__foto">
      {img_tag(r, f[0], '(min-width: 1240px) 380px, (min-width: 700px) 46vw, 94vw', alt=alt, lazy=lazy, ate=960)}
      <span class="card__qtd">{ico('camera')}{len(f)}<span class="sr"> fotos</span></span>
      {placa(im['preco'])}
    </div>
    <div class="card__corpo">
      <{cab} class="card__tit">{esc(titulo(im))}</{cab}>
      <p class="card__local">{esc(im['bairro'])}</p>
      <ul class="fatos">{lis}</ul>
    </div>
  </a>
</article>'''


def opcoes_bairro(sel=''):
    cont = {}
    for im in IMOVEIS:
        cont[im['bairro']] = cont.get(im['bairro'], 0) + 1
    return ''.join(f'<option value="{esc(slug(b))}">{esc(b)}</option>' for b in sorted(cont, key=lambda x: slug(x)))


def secao_titulo(texto, link=None, id_=None):
    lk = f'<a class="link" href="{esc(link[0])}">{esc(link[1])}</a>' if link else ''
    i = f' id="{id_}"' if id_ else ''
    return f'<div class="secao__cab"><h2 class="titulo"{i}>{esc(texto)}</h2>{lk}</div>'


# ---------------------------------------------------------------- páginas


def pg_inicio(fotos):
    cont = {k: sum(1 for i in IMOVEIS if i['tipo'] == k) for k in TIPOS}
    recentes = IMOVEIS[:6]

    def main(r):
        chips = ''.join(
            f'<li><a href="{r}imovel/?tipo={k}"><strong>{cont[k]}</strong> {esc(TIPOS[k]["min"] if cont[k] != 1 else TIPOS[k]["um"].lower())}</a></li>'
            for k in TIPOS if cont[k])
        grade = '\n'.join(card(r, im, fotos, i, lazy=i > 1) for i, im in enumerate(recentes))
        faixas = []
        for nome, de, ate in FAIXAS:
            ims = [i for i in IMOVEIS if no_faixa(i, de, ate)]
            q = ('de=' + str(de) if de else '') + ('&amp;' if de and ate else '') + ('ate=' + str(ate) if ate else '')
            mini = ''.join(
                img_tag(r, fotos[i['id']][0], '96px', ate=480, cls='faixa__mini') for i in ims[:3])
            faixas.append(f'''<a class="faixa" href="{r}imovel/?{q}">
  <span class="faixa__valor">{esc(nome)}</span>
  <span class="faixa__qtd">{plural(len(ims), 'imóvel', 'imóveis')}</span>
  <span class="faixa__fotos" aria-hidden="true">{mini}</span>
</a>''')
        wa = wa_link('Olá! Vim pelo site da Leads Imóveis.')
        return f'''<section class="hero">
  <div class="caixa hero__in">
    <div class="hero__texto">
      <h1 class="hero__tit">Imóveis à venda em Ribeirão Preto</h1>
      <p class="hero__lead">Apartamentos, casas e terrenos com fotos, preço e todos os detalhes. Gostou de algum? Fale direto com a gente pelo WhatsApp.</p>
      <form class="busca" action="{r}imovel/" method="get" role="search" aria-label="Buscar imóveis">
        <label class="campo"><span class="campo__rot">Tipo</span>
          <select name="tipo"><option value="">Todos</option>{''.join(f'<option value="{k}">{esc(v["um"])}</option>' for k, v in TIPOS.items())}</select></label>
        <label class="campo"><span class="campo__rot">Bairro</span>
          <select name="bairro"><option value="">Todos os bairros</option>{opcoes_bairro()}</select></label>
        <label class="campo"><span class="campo__rot">Valor até</span>
          <select name="ate"><option value="">Qualquer valor</option>{''.join(f'<option value="{v}">{esc(brl(v))}</option>' for v in (150000, 200000, 300000, 400000, 700000))}</select></label>
        <button class="botao botao--placa" type="submit">Buscar imóveis</button>
      </form>
      <ul class="hero__tipos" aria-label="Imóveis por tipo">{chips}</ul>
    </div>
    <a class="vende" href="{esc(wa)}" target="_blank" rel="noopener" aria-label="Vende-se. Fale com a Leads Imóveis pelo WhatsApp {esc(E['telefone'])}">
      <span class="vende__placa">
        <span class="vende__tit">Vende-se</span>
        <span class="vende__fone">{ico('whatsapp')}{esc(E['telefone'])}</span>
        <img class="vende__logo" src="{r}img/logo-azul.png" alt="" width="{LOGO_W}" height="{LOGO_H}">
      </span>
    </a>
  </div>
</section>

<section class="secao" aria-labelledby="t-recentes">
  <div class="caixa">
    {secao_titulo('Chegaram por último', (r + 'imovel/', f'Ver os {len(IMOVEIS)} imóveis'), 't-recentes')}
    <div class="grade">{grade}</div>
  </div>
</section>

<section class="secao secao--nevoa" aria-labelledby="t-faixa">
  <div class="caixa">
    {secao_titulo('Quanto você quer investir?', None, 't-faixa')}
    <div class="faixas">{''.join(faixas)}</div>
  </div>
</section>

<section class="secao" aria-label="Serviços">
  <div class="caixa paineis">
    <div class="painel painel--azul">
      <h2 class="painel__tit">Quer vender seu imóvel?</h2>
      <p>A gente avalia com você o preço certo, fotografa, anuncia e acompanha a negociação até a escritura.</p>
      <a class="botao botao--placa" href="{r}seu-imovel/">Anunciar meu imóvel</a>
    </div>
    <div class="painel painel--claro">
      <h2 class="painel__tit">Financiamento sem dor de cabeça</h2>
      <p>Somos correspondente Caixa: ajudamos a simular, juntar os documentos e acompanhar o financiamento até a aprovação.</p>
      <a class="botao botao--azul" href="{r}financiamento/">Simular a parcela</a>
    </div>
  </div>
</section>

<section class="secao secao--nevoa" aria-labelledby="t-sobre">
  <div class="caixa sobre-curto">
    <div>
      <h2 class="titulo" id="t-sobre">Uma imobiliária de Ribeirão Preto</h2>
      <p class="texto-grande">Atendimento personalizado, ética e transparência em cada negociação. Nosso escritório fica no bairro {esc(E['bairro'])}.</p>
      <a class="link" href="{r}sobre/">Conheça a Leads Imóveis</a>
    </div>
    <ul class="contatos">
      <li><a href="{esc(maps_link())}" target="_blank" rel="noopener">{ico('pin')}<span><strong>{esc(E['endereco'])}</strong><br>{esc(E['bairro'])}, {esc(E['cidade'])}/{esc(E['uf'])}</span></a></li>
      <li><a href="{esc(wa)}" target="_blank" rel="noopener">{ico('whatsapp')}<span><strong>{esc(E['telefone'])}</strong><br>WhatsApp e telefone</span></a></li>
      <li><a href="mailto:{esc(E['email'])}">{ico('email')}<span><strong>{esc(E['email'])}</strong><br>E-mail</span></a></li>
    </ul>
  </div>
</section>'''

    ld = {
        '@context': 'https://schema.org', '@type': 'RealEstateAgent', 'name': E['nome'],
        'url': SITE + '/', 'logo': SITE + '/img/logo.png', 'image': SITE + '/img/og.jpg',
        'telephone': E['telefone'], 'email': E['email'],
        'address': {'@type': 'PostalAddress', 'streetAddress': E['endereco'], 'addressLocality': E['cidade'],
                    'addressRegion': E['uf'], 'postalCode': E['cep'].replace('-', ''), 'addressCountry': 'BR'},
        'sameAs': [E['instagram'], E['facebook']],
    }
    pagina('', 'Leads Imóveis | Imobiliária em Ribeirão Preto - SP',
           f'Apartamentos, casas e terrenos à venda em Ribeirão Preto. {len(IMOVEIS)} imóveis com fotos e preço. Fale com a Leads Imóveis pelo WhatsApp {E["telefone"]}.',
           main, ld=[ld], classe='pg-inicio')


def pg_lista(fotos):
    def main(r):
        cards = '\n'.join(card(r, im, fotos, i, lazy=i > 2) for i, im in enumerate(IMOVEIS))
        radios_tipo = '<label class="chip"><input type="radio" name="tipo" value="" checked><span>Todos</span></label>' + ''.join(
            f'<label class="chip"><input type="radio" name="tipo" value="{k}"><span>{esc(v["varios"])}</span></label>' for k, v in TIPOS.items())
        radios_q = '<label class="chip"><input type="radio" name="quartos" value="" checked><span>Tanto faz</span></label>' + ''.join(
            f'<label class="chip"><input type="radio" name="quartos" value="{n}"><span>{n}+</span></label>' for n in (1, 2, 3))
        de = ''.join(f'<option value="{v}">{esc(brl(v))}</option>' for v in (100000, 150000, 200000, 300000, 500000))
        ate = ''.join(f'<option value="{v}">{esc(brl(v))}</option>' for v in (150000, 200000, 250000, 300000, 400000, 500000, 700000))
        wa_busca = wa_link('Olá! Não achei no site o imóvel que procuro. Vocês podem me ajudar? Procuro: ')
        return f'''<div class="cabecalho">
  <div class="caixa">
    <nav aria-label="Trilha"><ol class="trilha"><li><a href="{r}">Início</a></li><li aria-current="page">Imóveis à venda</li></ol></nav>
    <h1 class="cabecalho__tit">Imóveis à venda</h1>
    <p class="cabecalho__sub">{len(IMOVEIS)} imóveis em Ribeirão Preto</p>
  </div>
</div>
<div class="caixa lista">
  <div class="lista__barra">
    <button class="botao botao--linha" type="button" data-abre-filtros aria-controls="filtros-painel" aria-expanded="false">{ico('filtro')}Filtrar<span class="contagem" data-filtros-ativos hidden></span></button>
    <p class="lista__total" aria-live="polite"><strong id="contador">{len(IMOVEIS)} imóveis</strong></p>
    <label class="campo campo--linha"><span class="campo__rot">Ordenar</span>
      <select name="ordem" form="filtros">
        <option value="recentes">Mais recentes</option><option value="menor">Menor preço</option>
        <option value="maior">Maior preço</option><option value="area">Maior área</option>
      </select></label>
  </div>
  <div class="filtros" id="filtros-painel" data-filtros-painel>
    <div class="filtros__fundo" data-fecha-filtros></div>
    <form class="filtros__form" id="filtros" action="{r}imovel/" method="get" aria-label="Filtros">
      <div class="filtros__topo">
        <h2 class="filtros__tit">Filtrar imóveis</h2>
        <button class="botao-icone" type="button" data-fecha-filtros aria-label="Fechar filtros">{ico('fechar')}</button>
      </div>
      <fieldset class="grupo"><legend>Tipo</legend><div class="chips">{radios_tipo}</div></fieldset>
      <label class="campo"><span class="campo__rot">Bairro</span>
        <select name="bairro"><option value="">Todos os bairros</option>{opcoes_bairro()}</select></label>
      <div class="campo-duplo">
        <label class="campo"><span class="campo__rot">Valor de</span><select name="de"><option value="">Mínimo</option>{de}</select></label>
        <label class="campo"><span class="campo__rot">até</span><select name="ate"><option value="">Máximo</option>{ate}</select></label>
      </div>
      <fieldset class="grupo"><legend>Quartos</legend><div class="chips">{radios_q}</div></fieldset>
      <label class="campo"><span class="campo__rot">Código do imóvel</span>
        <input name="codigo" inputmode="numeric" maxlength="6" autocomplete="off" placeholder="Ex.: 1078"></label>
      <div class="filtros__acoes">
        <button class="botao botao--linha" type="reset">Limpar</button>
        <button class="botao botao--azul" type="submit" data-fecha-filtros-submit>Ver imóveis</button>
      </div>
    </form>
  </div>
  <div class="lista__resultados">
    <div class="grade" id="resultados">{cards}</div>
    <div class="vazio" id="vazio" hidden>
      <h2 class="vazio__tit">Nenhum imóvel com esses filtros</h2>
      <p>Tente tirar algum filtro ou conte pra gente o que você procura: muitas vezes temos opções que ainda não estão no site.</p>
      <div class="vazio__acoes">
        <button class="botao botao--linha" type="reset" form="filtros">Limpar filtros</button>
        <a class="botao botao--placa" href="{esc(wa_busca)}" target="_blank" rel="noopener">{ico('whatsapp')}Pedir ajuda pelo WhatsApp</a>
      </div>
    </div>
  </div>
</div>'''

    pagina('imovel/', 'Imóveis à venda em Ribeirão Preto | Leads Imóveis',
           'Veja todos os apartamentos, casas e terrenos à venda pela Leads Imóveis em Ribeirão Preto. Filtre por tipo, bairro, preço e quartos.',
           main, ativo='imovel/', classe='pg-lista')


def desc_html(txt):
    out, ul = [], []

    def fecha():
        if ul:
            out.append('<ul class="lista-desc">' + ''.join(f'<li>{esc(x)}</li>' for x in ul) + '</ul>')
            ul.clear()
    for linha in txt.split('\n'):
        l = linha.strip()
        if l.startswith('- '):
            ul.append(l[2:])
            continue
        fecha()
        if not l:
            continue
        if l.endswith(':') and len(l) < 60:
            out.append(f'<h3 class="sub">{esc(l[:-1])}</h3>')
        else:
            out.append(f'<p>{esc(l)}</p>')
    fecha()
    return '\n'.join(out)


def pg_imovel(im, fotos):
    f = fotos[im['id']]
    tit = titulo(im)
    tipo = TIPOS[im['tipo']]
    local = f"{im['bairro']}, {im['cidade']}/{im['uf']}"
    caminho = url_imovel(im)
    url_abs = f'{SITE}/{caminho}'
    msg = (f"Olá! Tenho interesse no imóvel cód. {im['codigo']}: {tit} em {im['bairro']}, "
           f"{brl(im['preco'])}.\n{url_abs}")
    wa = wa_link(msg)
    alt_base = f"{tit} em {im['bairro']}"

    ficha = []
    for rot, val, i in (
        ('Área total', im.get('area_total') and m2(im['area_total']), 'area'),
        ('Área construída', im.get('area_construida') and m2(im['area_construida']), 'area'),
        ('Quartos', im.get('quartos'), 'cama'),
        ('Suítes', im.get('suites'), 'porta'),
        ('Banheiros', im.get('banheiros'), 'banho'),
        ('Vagas', im.get('vagas'), 'carro'),
    ):
        if val:
            ficha.append(f'<div>{ico(i)}<dt>{esc(rot)}</dt><dd>{esc(val)}</dd></div>')

    custos = []
    if im.get('condominio'):
        custos.append(f'<div><dt>Condomínio</dt><dd>{esc(brl(im["condominio"]))}<small>/mês</small></dd></div>')
    if im.get('iptu'):
        custos.append(f'<div><dt>IPTU</dt><dd>{esc(brl(im["iptu"]))}</dd></div>')

    extras = []
    if im.get('condominio_nome'):
        extras.append(('Empreendimento', [im['condominio_nome']]))
    if im.get('endereco'):
        extras.append(('Endereço', [im['endereco']]))

    def grupo_chips(t, itens):
        lis = ''.join(f'<li>{ico("check")}{esc(x)}</li>' for x in itens)
        return f'<div class="itens"><h3 class="sub">{esc(t)}</h3><ul class="itens__lista">{lis}</ul></div>'

    grupos = ''.join(grupo_chips(t, its) for t, its in (
        ('Características', im.get('caracteristicas')), ('Cômodos', im.get('comodos')),
        ('Perto do imóvel', im.get('proximidades'))) if its)

    destaques = ''
    if im.get('pontos_fortes') or im.get('observacoes'):
        pf = ''.join(f'<li>{esc(x)}</li>' for x in im.get('pontos_fortes', []))
        ob = ''.join(f'<li>{esc(x)}</li>' for x in im.get('observacoes', []))
        destaques = '<aside class="destaque">' + (
            f'<h3 class="sub">Pontos fortes</h3><ul>{pf}</ul>' if pf else '') + (
            f'<h3 class="sub">Observações</h3><ul>{ob}</ul>' if ob else '') + '</aside>'

    # relacionados: mesmo tipo primeiro, depois preço mais próximo
    outros = sorted((x for x in IMOVEIS if x['id'] != im['id']),
                    key=lambda x: (x['tipo'] != im['tipo'], abs(x['preco'] - im['preco'])))[:3]

    def main(r):
        itens = []
        for i, foto in enumerate(f):
            itens.append(
                f'<li class="galeria__slide"><button class="galeria__item" type="button" data-foto="{i}" '
                f'aria-label="Ampliar foto {i + 1} de {len(f)}">'
                + img_tag(r, foto, '(min-width: 960px) 50vw, 100vw', alt=f'{alt_base}, foto {i + 1}',
                          lazy=i > 0, ate=960)
                + '</button></li>')
        mais = len(f) - 5
        lb = ''.join(
            f'<li class="lb__slide">{img_tag(r, foto, "100vw", alt=f"{alt_base}, foto {i + 1}", lazy=True)}</li>'
            for i, foto in enumerate(f))
        cards = '\n'.join(card(r, x, fotos, i, cab='h3') for i, x in enumerate(outros))
        lista_tipo = f'{r}imovel/?tipo={im["tipo"]}'
        return f'''<div class="caixa">
  <nav aria-label="Trilha"><ol class="trilha trilha--imovel"><li><a href="{r}">Início</a></li><li><a href="{r}imovel/">Imóveis</a></li><li><a href="{lista_tipo}">{esc(tipo['varios'])}</a></li><li aria-current="page">Cód. {esc(im['codigo'])}</li></ol></nav>
</div>
<div class="galeria" data-galeria data-qtd="{min(len(f), 5)}">
  <ul class="galeria__trilho" data-galeria-trilho>{''.join(itens)}</ul>
  <span class="galeria__contador" data-galeria-contador aria-hidden="true">1 / {len(f)}</span>
  <button class="galeria__todas" type="button" data-foto="{min(5, len(f) - 1) if mais > 0 else 0}">{ico('camera')}{'+' + str(mais) + ' fotos' if mais > 0 else 'Ver fotos'}</button>
</div>
<div class="caixa imovel">
  <article class="imovel__principal">
    <header class="imovel__cab">
      <p class="imovel__codigo">{esc(tipo['um'])} à venda <span>Cód. {esc(im['codigo'])}</span></p>
      <h1 class="imovel__tit">{esc(tit)}</h1>
      <p class="imovel__local">{ico('pin')}{esc(local)}</p>
      {placa(im['preco'], 'placa--grande')}
    </header>
    <dl class="ficha">{''.join(ficha)}</dl>
    {f'<dl class="custos">{"".join(custos)}</dl>' if custos else ''}
    <section class="imovel__secao" aria-labelledby="t-desc">
      <h2 class="imovel__h2" id="t-desc">Sobre o imóvel</h2>
      {''.join(f'<p class="extra"><strong>{esc(t)}:</strong> {esc(v[0])}</p>' for t, v in extras)}
      <div class="desc">{desc_html(im['descricao'])}</div>
      {destaques}
      {grupos}
    </section>
    <section class="imovel__secao simula" aria-labelledby="t-fin">
      {ico('calculadora', 'ico ico--grande')}
      <div>
        <h2 class="imovel__h2" id="t-fin">Quanto fica a parcela?</h2>
        <p>Faça uma simulação de financiamento com o valor deste imóvel. Somos correspondente Caixa e ajudamos com todo o processo.</p>
        <a class="link" href="{r}financiamento/?valor={im['preco']}#simulador">Simular financiamento de {esc(brl(im['preco']))}</a>
      </div>
    </section>
  </article>
  <aside class="imovel__lado">
    <div class="contato-card">
      <p class="contato-card__tit">Gostou deste imóvel?</p>
      <p class="contato-card__txt">Fale com a Leads Imóveis e agende uma visita. Informe o código <strong>{esc(im['codigo'])}</strong>.</p>
      <a class="botao botao--placa botao--largo" href="{esc(wa)}" target="_blank" rel="noopener">{ico('whatsapp')}Chamar no WhatsApp</a>
      <a class="botao botao--linha botao--largo" href="{tel_link()}">{ico('fone')}Ligar {esc(E['telefone'])}</a>
      <button class="link-botao" type="button" data-compartilhar>{ico('compartilhar')}<span>Compartilhar este imóvel</span></button>
    </div>
  </aside>
</div>
<section class="secao secao--nevoa" aria-labelledby="t-outros">
  <div class="caixa">
    {secao_titulo('Veja também', (r + 'imovel/', 'Todos os imóveis'), 't-outros')}
    <div class="grade grade--3">{cards}</div>
  </div>
</section>
<div class="barra-contato">
  <div class="barra-contato__preco"><span>Cód. {esc(im['codigo'])}</span><strong>{esc(brl(im['preco']))}</strong></div>
  <a class="botao botao--placa" href="{esc(wa)}" target="_blank" rel="noopener">{ico('whatsapp')}WhatsApp</a>
</div>
<dialog class="lb" id="lightbox" aria-label="Fotos: {esc(alt_base)}">
  <div class="lb__topo">
    <span class="lb__contador" data-lb-contador>1 / {len(f)}</span>
    <button class="botao-icone botao-icone--claro" type="button" data-fecha aria-label="Fechar fotos">{ico('fechar')}</button>
  </div>
  <ul class="lb__trilho" data-lb-trilho>{lb}</ul>
  <button class="lb__nav lb__nav--esq" type="button" data-lb-ant aria-label="Foto anterior">{ico('esq')}</button>
  <button class="lb__nav lb__nav--dir" type="button" data-lb-prox aria-label="Próxima foto">{ico('dir')}</button>
</dialog>'''

    ld = {
        '@context': 'https://schema.org', '@type': 'RealEstateListing', 'name': f'{tit} em {im["bairro"]}',
        'url': url_abs, 'image': [f"{SITE}/{v['v'][-1]['arq']}" for v in f[:6]],
        'description': f'{tit} à venda em {local}.',
        'offers': {'@type': 'Offer', 'price': im['preco'], 'priceCurrency': 'BRL', 'availability': 'https://schema.org/InStock'},
        'about': {'@type': tipo['schema'], 'address': {'@type': 'PostalAddress', 'addressLocality': im['cidade'],
                                                         'addressRegion': im['uf'], 'addressCountry': 'BR'}},
    }
    desc = f"{tit} à venda em {im['bairro']}, {im['cidade']}/{im['uf']}, por {brl(im['preco'])}"
    partes = [x for x in (im.get('area_total') and f"{m2(im['area_total'])} de área total",
                          im.get('vagas') and plural(im['vagas'], 'vaga', 'vagas')) if x]
    if partes:
        desc += ', ' + ', '.join(partes)
    desc += f". Cód. {im['codigo']}. Leads Imóveis."
    pagina(caminho, f"{tit} à venda em {im['bairro']}, Ribeirão Preto | {brl(im['preco'])}",
           desc, main, ativo='imovel/', og=f"img/imoveis/{im['id']}/og.jpg", ld=[ld],
           classe='pg-imovel', wa_flutuante=False)


def form_campo(rotulo, nome, tipo='text', obrig=True, extra='', area=False, opcoes=None):
    req = ' required' if obrig else ''
    opc = '' if obrig else ' <span class="opcional">(opcional)</span>'
    if area:
        ctrl = f'<textarea name="{nome}" rows="4" maxlength="800" data-rotulo="{esc(rotulo)}"{req}{extra}></textarea>'
    elif opcoes:
        ctrl = (f'<select name="{nome}" data-rotulo="{esc(rotulo)}"{req}>'
                + ''.join(f'<option value="{esc(o)}">{esc(o)}</option>' for o in opcoes) + '</select>')
    else:
        ctrl = f'<input name="{nome}" type="{tipo}" data-rotulo="{esc(rotulo)}"{req}{extra}>'
    return f'<label class="campo"><span class="campo__rot">{esc(rotulo)}{opc}</span>{ctrl}</label>'


def pg_vender():
    def main(r):
        return f'''<div class="cabecalho">
  <div class="caixa">
    <nav aria-label="Trilha"><ol class="trilha"><li><a href="{r}">Início</a></li><li aria-current="page">Vender seu imóvel</li></ol></nav>
    <h1 class="cabecalho__tit">Venda seu imóvel com a Leads</h1>
    <p class="cabecalho__sub">Conte um pouco sobre o imóvel e a gente retorna pelo WhatsApp.</p>
  </div>
</div>
<div class="caixa duas-colunas">
  <section aria-labelledby="t-como">
    <h2 class="titulo titulo--menor" id="t-como">Como funciona</h2>
    <ol class="passos">
      <li><strong>Você conta sobre o imóvel.</strong> Pelo formulário ou direto no WhatsApp.</li>
      <li><strong>Avaliamos juntos.</strong> Visitamos o imóvel e definimos um preço justo de venda.</li>
      <li><strong>Divulgamos.</strong> Fotos, anúncio no site e nas redes, e atendimento a quem se interessar.</li>
      <li><strong>Cuidamos da negociação.</strong> Propostas, documentação e financiamento até a escritura.</li>
    </ol>
  </section>
  <section class="form-card" aria-labelledby="t-form">
    <h2 class="titulo titulo--menor" id="t-form">Dados do imóvel</h2>
    <form class="form" data-wa="{WA}" data-email="{esc(E['email'])}" data-assunto="Quero vender meu imóvel" data-intro="Olá! Quero vender meu imóvel pela Leads." action="mailto:{esc(E['email'])}" method="post" enctype="text/plain">
      {form_campo('Seu nome', 'nome', extra=' maxlength="80" autocomplete="name"')}
      {form_campo('Seu telefone', 'telefone', 'tel', extra=' maxlength="16" autocomplete="tel" inputmode="tel" data-mascara-tel')}
      {form_campo('Tipo de imóvel', 'tipo', opcoes=['Casa', 'Apartamento', 'Terreno', 'Comercial', 'Outro'])}
      {form_campo('Bairro', 'bairro', extra=' maxlength="80"')}
      {form_campo('Valor que você espera', 'valor', obrig=False, extra=' maxlength="20" inputmode="numeric"')}
      {form_campo('Conte mais sobre o imóvel', 'detalhes', obrig=False, area=True)}
      <div class="form__acoes">
        <button class="botao botao--placa" type="submit">{ico('whatsapp')}Enviar pelo WhatsApp</button>
        <button class="botao botao--linha" type="submit" data-via="email">{ico('email')}Enviar por e-mail</button>
      </div>
      <p class="form__ok" data-form-ok hidden role="status">{ico('check')}Abrimos a conversa com a mensagem pronta. É só enviar.</p>
    </form>
  </section>
</div>'''
    pagina('seu-imovel/', 'Venda seu imóvel em Ribeirão Preto | Leads Imóveis',
           'Quer vender sua casa, apartamento ou terreno em Ribeirão Preto? A Leads Imóveis avalia, divulga e cuida da negociação até a escritura.',
           main, ativo='seu-imovel/', classe='pg-vender')


BANCOS = [
    ('Caixa', 'https://www.caixa.gov.br/voce/habitacao/Paginas/default.aspx'),
    ('Banco do Brasil', 'https://www.bb.com.br/site/pra-voce/financiamentos/financiamento-imobiliario/'),
    ('Itaú', 'https://www.itau.com.br/emprestimos-financiamentos/credito-imobiliario'),
    ('Bradesco', 'https://banco.bradesco/html/classic/produtos-servicos/emprestimo-e-financiamento/imoveis/index.shtm'),
    ('Santander', 'https://www.santander.com.br/emprestimos/credito/imobiliario/'),
]


def pg_financiamento():
    def main(r):
        prazos = ''.join(f'<option value="{a}"{" selected" if a == 30 else ""}>{a} anos</option>' for a in (10, 15, 20, 25, 30, 35))
        bancos = ''.join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(n)}</a></li>' for n, u in BANCOS)
        wa = wa_link('Olá! Quero ajuda com o financiamento de um imóvel.')
        return f'''<div class="cabecalho">
  <div class="caixa">
    <nav aria-label="Trilha"><ol class="trilha"><li><a href="{r}">Início</a></li><li aria-current="page">Financiamento</li></ol></nav>
    <h1 class="cabecalho__tit">Financiamento imobiliário</h1>
    <p class="cabecalho__sub">Simule a parcela aqui e conte com a gente para o resto.</p>
  </div>
</div>
<div class="caixa duas-colunas duas-colunas--simulador">
  <section class="form-card" id="simulador" aria-labelledby="t-sim">
    <h2 class="titulo titulo--menor" id="t-sim">Simulador de parcela</h2>
    <form class="form simulador" data-simulador action="#simulador">
      <label class="campo"><span class="campo__rot">Valor do imóvel</span><span class="prefixo"><span aria-hidden="true">R$</span><input name="valor" inputmode="numeric" maxlength="13" value="200.000" data-dinheiro></span></label>
      <label class="campo"><span class="campo__rot">Entrada</span><span class="prefixo"><span aria-hidden="true">R$</span><input name="entrada" inputmode="numeric" maxlength="13" value="40.000" data-dinheiro></span></label>
      <div class="campo-duplo">
        <label class="campo"><span class="campo__rot">Prazo</span><select name="prazo">{prazos}</select></label>
        <label class="campo"><span class="campo__rot">Juros ao ano</span><span class="sufixo"><input name="juros" inputmode="decimal" maxlength="5" value="11,5"><span aria-hidden="true">%</span></span></label>
      </div>
    </form>
    <dl class="resultado" aria-live="polite">
      <div><dt>Valor financiado</dt><dd data-sim="financiado">R$ 160.000</dd></div>
      <div class="resultado__destaque"><dt>Parcela fixa (tabela Price)</dt><dd data-sim="price">–</dd></div>
      <div><dt>Parcelas decrescentes (SAC)</dt><dd data-sim="sac">–</dd></div>
    </dl>
    <p class="aviso" data-sim="aviso" hidden>A maioria dos bancos financia até 80% do valor do imóvel, então a entrada costuma ser de pelo menos 20%.</p>
    <p class="nota">Estimativa sem seguros, taxas e correção. As condições finais dependem da análise de crédito do banco.</p>
  </section>
  <div>
    <section class="painel painel--azul" id="correspondente" aria-labelledby="t-corr">
      <h2 class="painel__tit" id="t-corr">Somos correspondente Caixa</h2>
      <p>Agilize o financiamento do seu imóvel com a nossa equipe: fazemos a simulação, ajudamos a reunir os documentos e acompanhamos o processo junto ao banco até a assinatura do contrato.</p>
      <a class="botao botao--placa" href="{esc(wa)}" target="_blank" rel="noopener">{ico('whatsapp')}Falar sobre financiamento</a>
    </section>
    <section class="bancos" aria-labelledby="t-bancos">
      <h2 class="titulo titulo--menor" id="t-bancos">Simule direto no banco</h2>
      <p>Sites de crédito imobiliário dos principais bancos:</p>
      <ul class="bancos__lista">{bancos}</ul>
    </section>
  </div>
</div>'''
    pagina('financiamento/', 'Financiamento imobiliário e simulador de parcela | Leads Imóveis',
           'Simule a parcela do financiamento do seu imóvel. A Leads Imóveis é correspondente Caixa e ajuda com a documentação até a aprovação.',
           main, ativo='financiamento/', classe='pg-fin')


def pg_sobre():
    def main(r):
        return f'''<div class="cabecalho">
  <div class="caixa">
    <nav aria-label="Trilha"><ol class="trilha"><li><a href="{r}">Início</a></li><li aria-current="page">A empresa</li></ol></nav>
    <h1 class="cabecalho__tit">A Leads Imóveis</h1>
    <p class="cabecalho__sub">Imobiliária em Ribeirão Preto, no bairro {esc(E['bairro'])}.</p>
  </div>
</div>
<div class="caixa duas-colunas">
  <section class="texto" aria-label="Quem somos">
    <p class="texto-grande">A Leads Imóveis nasceu para construir sua história no mercado imobiliário de Ribeirão Preto de forma sólida, confiável e duradoura.</p>
    <p>Somos uma imobiliária atuante, com um histórico de ótimas negociações. Ética profissional e transparência são, para nós, imprescindíveis no mercado imobiliário.</p>
    <p>Buscamos a excelência oferecendo atendimento personalizado, o que traz segurança a todos os negócios realizados e satisfação aos nossos clientes.</p>
    <p>Trabalhamos com dinamismo e profissionalismo para ser uma das empresas mais eficientes do mercado imobiliário da região.</p>
    <p><strong>Venha com a gente e faça parte desta família você também.</strong></p>
  </section>
  <section class="form-card" aria-labelledby="t-onde">
    <h2 class="titulo titulo--menor" id="t-onde">Onde estamos</h2>
    <ul class="contatos contatos--coluna">
      <li><a href="{esc(maps_link())}" target="_blank" rel="noopener">{ico('pin')}<span><strong>{esc(E['endereco'])}</strong><br>{esc(E['bairro'])}, {esc(E['cidade'])}/{esc(E['uf'])}<br>CEP {esc(E['cep'])}</span></a></li>
      <li><a href="{esc(wa_link('Olá! Vim pelo site da Leads Imóveis.'))}" target="_blank" rel="noopener">{ico('whatsapp')}<span><strong>{esc(E['telefone'])}</strong><br>WhatsApp e telefone</span></a></li>
      <li><a href="mailto:{esc(E['email'])}">{ico('email')}<span><strong>{esc(E['email'])}</strong><br>E-mail</span></a></li>
    </ul>
    <iframe class="mapa" src="{esc(maps_embed())}" title="Mapa: {esc(E['endereco'])}, {esc(E['cidade'])}" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>
  </section>
</div>'''
    pagina('sobre/', 'A empresa | Leads Imóveis, imobiliária em Ribeirão Preto',
           'Conheça a Leads Imóveis: imobiliária em Ribeirão Preto com atendimento personalizado, ética e transparência em cada negociação.',
           main, ativo='sobre/', classe='pg-sobre')


def pg_contato():
    def main(r):
        return f'''<div class="cabecalho">
  <div class="caixa">
    <nav aria-label="Trilha"><ol class="trilha"><li><a href="{r}">Início</a></li><li aria-current="page">Contato</li></ol></nav>
    <h1 class="cabecalho__tit">Fale com a Leads</h1>
    <p class="cabecalho__sub">O jeito mais rápido é o WhatsApp. Respondemos por lá.</p>
  </div>
</div>
<div class="caixa duas-colunas">
  <section aria-labelledby="t-canais">
    <h2 class="titulo titulo--menor" id="t-canais">Canais de atendimento</h2>
    <ul class="contatos contatos--coluna">
      <li><a href="{esc(wa_link('Olá! Vim pelo site da Leads Imóveis.'))}" target="_blank" rel="noopener">{ico('whatsapp')}<span><strong>{esc(E['telefone'])}</strong><br>WhatsApp</span></a></li>
      <li><a href="{tel_link()}">{ico('fone')}<span><strong>{esc(E['telefone'])}</strong><br>Telefone</span></a></li>
      <li><a href="mailto:{esc(E['email'])}">{ico('email')}<span><strong>{esc(E['email'])}</strong><br>E-mail</span></a></li>
      <li><a href="{esc(maps_link())}" target="_blank" rel="noopener">{ico('pin')}<span><strong>{esc(E['endereco'])}</strong><br>{esc(E['bairro'])}, {esc(E['cidade'])}/{esc(E['uf'])}</span></a></li>
      <li><a href="{esc(E['instagram'])}" target="_blank" rel="noopener">{ico('instagram')}<span><strong>@leadsimoveisrp</strong><br>Instagram</span></a></li>
    </ul>
    <iframe class="mapa" src="{esc(maps_embed())}" title="Mapa: {esc(E['endereco'])}, {esc(E['cidade'])}" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></iframe>
  </section>
  <section class="form-card" aria-labelledby="t-msg">
    <h2 class="titulo titulo--menor" id="t-msg">Mande uma mensagem</h2>
    <form class="form" data-wa="{WA}" data-email="{esc(E['email'])}" data-assunto="Contato pelo site" data-intro="Olá! Vim pelo site da Leads Imóveis." action="mailto:{esc(E['email'])}" method="post" enctype="text/plain">
      {form_campo('Seu nome', 'nome', extra=' maxlength="80" autocomplete="name"')}
      {form_campo('Seu telefone', 'telefone', 'tel', obrig=False, extra=' maxlength="16" autocomplete="tel" inputmode="tel" data-mascara-tel')}
      {form_campo('Assunto', 'assunto', opcoes=['Quero comprar um imóvel', 'Quero vender meu imóvel', 'Financiamento', 'Outro assunto'])}
      {form_campo('Mensagem', 'mensagem', area=True)}
      <div class="form__acoes">
        <button class="botao botao--placa" type="submit">{ico('whatsapp')}Enviar pelo WhatsApp</button>
        <button class="botao botao--linha" type="submit" data-via="email">{ico('email')}Enviar por e-mail</button>
      </div>
      <p class="form__ok" data-form-ok hidden role="status">{ico('check')}Abrimos a conversa com a mensagem pronta. É só enviar.</p>
    </form>
  </section>
</div>'''
    pagina('contato/', 'Contato | Leads Imóveis, Ribeirão Preto',
           f'Fale com a Leads Imóveis pelo WhatsApp {E["telefone"]}, e-mail ou visite a gente na {E["endereco"]}, {E["bairro"]}, Ribeirão Preto.',
           main, ativo='contato/', classe='pg-contato')


def pg_404():
    def main(r):
        return f'''<div class="caixa erro">
  <p class="placa placa--grande">404</p>
  <h1 class="cabecalho__tit">Esta página não existe mais</h1>
  <p>O imóvel pode ter sido vendido ou o endereço mudou. Veja os imóveis disponíveis ou fale com a gente.</p>
  <div class="vazio__acoes">
    <a class="botao botao--azul" href="{r}imovel/">Ver imóveis à venda</a>
    <a class="botao botao--linha" href="{r}contato/">Falar com a Leads</a>
  </div>
</div>'''
    # 404 é servido em qualquer profundidade: usa caminhos absolutos
    pagina('404.html', 'Página não encontrada | Leads Imóveis', 'Página não encontrada.',
           lambda r: main(BASE), classe='pg-404')
    # corrige links relativos do topo/rodapé para absolutos
    p = os.path.join(OUT, '404.html')
    s = open(p, encoding='utf-8').read()
    s = re.sub(r'(href|src|srcset)="(?!https?:|mailto:|tel:|#|/)', lambda m: f'{m.group(1)}="{BASE}', s)
    open(p, 'w', encoding='utf-8').write(s)
    PAGINAS.remove('404.html')


# ---------------------------------------------------------------- redirecionamentos

# URLs do site antigo -> novas (formato _redirects; também gera o vercel.json)
REGRAS = [
    ('/noticias', '/'),
    ('/noticias/*', '/'),
    ('/correspondente', '/financiamento/#correspondente'),
    ('/buscar', '/imovel/'),
    ('/mobile', '/'),
    ('/mobile/*', '/'),
    ('/imovel/venda', '/imovel/'),
    ('/imovel/venda/terreno-residencial/*', '/imovel/?tipo=terreno'),
    ('/imovel/venda/apartamento/*', '/imovel/?tipo=apartamento'),
    ('/imovel/venda/casa/*', '/imovel/?tipo=casa'),
    ('/imovel/venda/terreno/*', '/imovel/?tipo=terreno'),
    ('/bairro/ribeirao-preto/:bairro', '/imovel/?bairro=:bairro'),
    ('/bairro', '/imovel/'),
    ('/condominio/*', '/imovel/'),
    ('/imovel/4317888/apartamento-venda-ribeirao-preto-sp-campos-eliseos',
     '/imovel/4317888/apartamento-venda-ribeirao-preto-sp-campos-eliseos-condominio-vitoria-parque-campos-eliseos/'),
]


def redirecionamentos():
    regras = REGRAS
    open(os.path.join(OUT, '_redirects'), 'w', encoding='utf-8').write(
        ''.join(f'{a}  {b}  301\n' for a, b in regras))

    # páginas-ponte para hospedagens sem _redirects
    for antigo, novo in (('noticias/', ''), ('correspondente/', 'financiamento/#correspondente'),
                         ('buscar/', 'imovel/')):
        d = os.path.join(OUT, antigo)
        os.makedirs(d, exist_ok=True)
        rel = '../' + novo
        open(os.path.join(d, 'index.html'), 'w', encoding='utf-8').write(
            f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Leads Imóveis</title>'
            f'<meta name="robots" content="noindex"><link rel="canonical" href="{SITE}/{novo}">'
            f'<meta http-equiv="refresh" content="0; url={rel}"></head>'
            f'<body><a href="{rel}">Continuar</a></body></html>')


def extras_servidor():
    csp = CSP + "; frame-ancestors 'none'"
    cab = {
        'Content-Security-Policy': csp,
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'strict-origin-when-cross-origin',
        'X-Frame-Options': 'DENY',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), interest-cohort=()',
        'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
    }
    # Netlify / Cloudflare Pages
    open(os.path.join(OUT, '_headers'), 'w', encoding='utf-8').write(
        '/*\n' + ''.join(f'  {k}: {v}\n' for k, v in cab.items())
        + '/img/*\n  Cache-Control: public, max-age=31536000, immutable\n')
    # Apache (Hostinger, Locaweb, cPanel...)
    ht = ['# Gerado por tools/build.py', 'Options -Indexes', 'ErrorDocument 404 /404.html', '',
          '<IfModule mod_headers.c>']
    ht += [f'  Header always set {k} "{v}"' for k, v in cab.items()]
    ht += ['  <FilesMatch "\\.(webp|jpg|png|svg)$">', '    Header set Cache-Control "public, max-age=31536000, immutable"',
           '  </FilesMatch>', '</IfModule>', '', '<IfModule mod_rewrite.c>', '  RewriteEngine On',
           '  RewriteCond %{HTTPS} off', '  RewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [L,R=301]',
           '  RewriteRule ^noticias/?$ / [L,R=301]',
           '  RewriteRule ^correspondente/?$ /financiamento/#correspondente [L,R=301,NE]',
           '  RewriteRule ^buscar/?$ /imovel/ [L,R=301]',
           '  RewriteRule ^mobile(/.*)?$ / [L,R=301]',
           '  RewriteRule ^imovel/venda/?$ /imovel/ [L,R=301]',
           '  RewriteRule ^imovel/venda/terreno-residencial(/.*)?$ /imovel/?tipo=terreno [L,R=301]',
           '  RewriteRule ^imovel/venda/(apartamento|casa|terreno)(/.*)?$ /imovel/?tipo=$1 [L,R=301]',
           '  RewriteRule ^bairro/ribeirao-preto/([a-z0-9-]+)/?$ /imovel/?bairro=$1 [L,R=301]',
           '  RewriteRule ^(bairro|condominio)(/.*)?$ /imovel/ [L,R=301]',
           '  RewriteRule ^imovel/4317888/apartamento-venda-ribeirao-preto-sp-campos-eliseos/?$ '
           '/imovel/4317888/apartamento-venda-ribeirao-preto-sp-campos-eliseos-condominio-vitoria-parque-campos-eliseos/ [L,R=301]',
           '</IfModule>', '']
    open(os.path.join(OUT, '.htaccess'), 'w', encoding='utf-8').write('\n'.join(ht))

    # Vercel (importada pelo GitHub): lê o vercel.json da RAIZ do repositório.
    # Ele diz como gerar o site (tools/vercel-build.sh), onde fica (site/),
    # e traz os mesmos cabeçalhos e redirecionamentos dos outros servidores.
    redir = []
    for origem, destino in REGRAS:
        origem = origem[:-2] + '/:resto*' if origem.endswith('/*') else origem
        for fonte in (origem, origem + '/'):  # com e sem barra final
            redir.append({'source': fonte, 'destination': destino, 'permanent': True})
    vercel = {
        '$schema': 'https://openapi.vercel.sh/vercel.json',
        'framework': None,
        'installCommand': '',
        'buildCommand': 'sh tools/vercel-build.sh',
        'outputDirectory': 'site',
        'trailingSlash': True,
        'headers': [
            {'source': '/(.*)', 'headers': [{'key': k, 'value': v} for k, v in cab.items()]},
            {'source': '/img/(.*)', 'headers': [{'key': 'Cache-Control', 'value': 'public, max-age=31536000, immutable'}]},
        ],
        'redirects': redir,
    }
    with open(os.path.join(ROOT, 'vercel.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(vercel, f, ensure_ascii=False, indent=2)
        f.write('\n')

    open(os.path.join(OUT, 'robots.txt'), 'w', encoding='utf-8').write(
        f'User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n')
    urls = ''.join(f'  <url><loc>{esc(SITE + "/" + p)}</loc><lastmod>{HOJE}</lastmod></url>\n' for p in PAGINAS)
    open(os.path.join(OUT, 'sitemap.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + urls + '</urlset>\n')


# ---------------------------------------------------------------- principal


def valida():
    ids = set()
    for im in IMOVEIS:
        for k in ('id', 'codigo', 'slug', 'tipo', 'bairro', 'preco', 'descricao'):
            if im.get(k) in (None, ''):
                sys.exit(f'Imóvel {im.get("id")}: campo "{k}" vazio em data/imoveis.json')
        if im['tipo'] not in TIPOS:
            sys.exit(f'Imóvel {im["id"]}: tipo "{im["tipo"]}" inválido (use {", ".join(TIPOS)})')
        if not re.fullmatch(r'\d+', im['id']) or not re.fullmatch(r'[a-z0-9-]+', im['slug']):
            sys.exit(f'Imóvel {im["id"]}: id deve ter só números e slug só letras minúsculas, números e hífen')
        if im['id'] in ids:
            sys.exit(f'Imóvel {im["id"]} repetido')
        ids.add(im['id'])
        if not os.path.isdir(os.path.join(ORIG, 'imoveis', im['id'])):
            sys.exit(f'Imóvel {im["id"]}: faltam as fotos em imagens-originais/imoveis/{im["id"]}/')


def main():
    global VERSAO, LOGO_W, LOGO_H
    valida()
    os.makedirs(OUT, exist_ok=True)
    # limpa páginas antigas (mantém img/ para não reprocessar fotos)
    for nome in os.listdir(OUT):
        p = os.path.join(OUT, nome)
        if nome == 'img':
            continue
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    # remove fotos de imóveis que saíram do ar
    pasta_img = os.path.join(OUT, 'img', 'imoveis')
    if os.path.isdir(pasta_img):
        for d in os.listdir(pasta_img):
            if d not in {i['id'] for i in IMOVEIS}:
                shutil.rmtree(os.path.join(pasta_img, d))

    for sub in ('css', 'js'):
        shutil.copytree(os.path.join(SRC, sub), os.path.join(OUT, sub))
    h = hashlib.sha1()
    for sub in ('css', 'js'):
        for f in sorted(os.listdir(os.path.join(SRC, sub))):
            h.update(open(os.path.join(SRC, sub, f), 'rb').read())
    VERSAO = h.hexdigest()[:8]

    if os.path.exists(CACHE_ARQ):
        CACHE.update(json.load(open(CACHE_ARQ, encoding='utf-8')))
    if Image is None:
        print('Pillow não instalado: usando as imagens já processadas.')
    LOGO_W, LOGO_H = marca()
    print('Processando fotos...')
    fotos = {}
    for im in IMOVEIS:
        fotos[im['id']] = processa_fotos(im)
        print(f"  {im['id']}  {len(fotos[im['id']])} fotos")
    with open(CACHE_ARQ, 'w', encoding='utf-8') as f:
        json.dump(NOVO_CACHE, f, ensure_ascii=False, indent=1, sort_keys=True)

    pg_inicio(fotos)
    pg_lista(fotos)
    for im in IMOVEIS:
        pg_imovel(im, fotos)
    pg_vender()
    pg_financiamento()
    pg_sobre()
    pg_contato()
    pg_404()
    redirecionamentos()
    extras_servidor()
    print(f'Pronto: {len(PAGINAS)} páginas em {OUT}')


if __name__ == '__main__':
    main()
