/* Leads Imóveis: comportamento do site.
 * Regra de segurança: nada vindo da URL ou de formulários é inserido como HTML.
 * Só usamos textContent, value, hidden e atributos fixos. */
(() => {
  'use strict';

  const $ = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => Array.from(ctx.querySelectorAll(sel));
  const brl = (n) => 'R$ ' + Math.round(n).toLocaleString('pt-BR');

  /* ------------------------------------------------------------ menu */
  const menu = $('#menu');
  const abreMenu = $('[data-abre-menu]');
  if (menu && abreMenu && typeof menu.showModal === 'function') {
    abreMenu.addEventListener('click', () => {
      menu.showModal();
      abreMenu.setAttribute('aria-expanded', 'true');
    });
    menu.addEventListener('close', () => abreMenu.setAttribute('aria-expanded', 'false'));
    $$('[data-fecha]', menu).forEach((b) => b.addEventListener('click', () => menu.close()));
    menu.addEventListener('click', (e) => { if (e.target === menu) menu.close(); });
  }

  /* ------------------------------------------------------------ filtros da listagem */
  const filtros = $('#filtros');
  if (filtros) {
    const cards = $$('[data-imovel]');
    const resultados = $('#resultados');
    const contador = $('#contador');
    const vazio = $('#vazio');
    const painel = $('[data-filtros-painel]');
    const abreFiltros = $('[data-abre-filtros]');
    const selo = $('[data-filtros-ativos]');
    const CHAVES = ['tipo', 'bairro', 'de', 'ate', 'quartos', 'codigo'];

    // Lê a URL (também aceita os parâmetros do site antigo).
    const p = new URLSearchParams(location.search);
    const antigo = { vmi: 'de', vma: 'ate', ref: 'codigo', dormitorios: 'quartos' };
    Object.keys(antigo).forEach((k) => {
      const v = p.get(k);
      if (v && v !== '0' && !p.get(antigo[k])) p.set(antigo[k], v);
    });
    const tipoAntigo = { 'terreno-residencial': 'terreno', lote: 'terreno', 'casa-em-condominio': 'casa' };
    if (tipoAntigo[p.get('tipo')]) p.set('tipo', tipoAntigo[p.get('tipo')]);

    for (const el of filtros.elements) {
      if (!el.name || !p.has(el.name)) continue;
      const v = p.get(el.name);
      if (el.type === 'radio') {
        if ($$(`input[name="${el.name}"]`, filtros).some((r) => r.value === v)) el.checked = el.value === v;
      } else if (el.tagName === 'SELECT') {
        if (Array.from(el.options).some((o) => o.value === v)) el.value = v;
      } else {
        el.value = v.replace(/\D/g, '').slice(0, 6);
      }
    }

    const semZeros = (s) => String(s).replace(/\D/g, '').replace(/^0+/, '');
    const ordenar = {
      recentes: (c) => Number(c.dataset.ordem),
      menor: (c) => Number(c.dataset.preco),
      maior: (c) => -Number(c.dataset.preco),
      area: (c) => -Number(c.dataset.area),
    };

    const aplicar = () => {
      const f = new FormData(filtros);
      const tipo = f.get('tipo') || '';
      const bairro = f.get('bairro') || '';
      const de = Number(f.get('de')) || 0;
      const ate = Number(f.get('ate')) || Infinity;
      const quartos = Number(f.get('quartos')) || 0;
      const codigo = semZeros(f.get('codigo') || '');
      const ordem = ordenar[f.get('ordem')] ? f.get('ordem') : 'recentes';

      let total = 0;
      cards.forEach((c) => {
        const d = c.dataset;
        const preco = Number(d.preco);
        const ok = (!tipo || d.tipo === tipo)
          && (!bairro || d.bairro === bairro)
          && preco >= de && preco <= ate
          && Number(d.quartos) >= quartos
          && (!codigo || semZeros(d.codigo).startsWith(codigo));
        c.hidden = !ok;
        if (ok) total += 1;
      });

      cards.slice().sort((a, b) => ordenar[ordem](a) - ordenar[ordem](b))
        .forEach((c) => resultados.appendChild(c));

      contador.textContent = total === 1 ? '1 imóvel' : `${total} imóveis`;
      vazio.hidden = total !== 0;

      const ativos = CHAVES.filter((k) => f.get(k)).length;
      selo.textContent = String(ativos);
      selo.hidden = ativos === 0;

      const q = new URLSearchParams();
      CHAVES.forEach((k) => { if (f.get(k)) q.set(k, f.get(k)); });
      if (ordem !== 'recentes') q.set('ordem', ordem);
      const s = q.toString();
      history.replaceState(null, '', s ? `?${s}` : location.pathname);
    };

    const fecharPainel = () => {
      if (!painel.classList.contains('is-aberto')) return;
      painel.classList.remove('is-aberto');
      document.documentElement.style.removeProperty('overflow');
      abreFiltros.setAttribute('aria-expanded', 'false');
      abreFiltros.focus();
    };
    abreFiltros.addEventListener('click', () => {
      painel.classList.add('is-aberto');
      document.documentElement.style.overflow = 'hidden';
      abreFiltros.setAttribute('aria-expanded', 'true');
      const primeiro = $('input:checked, select', filtros);
      if (primeiro) primeiro.focus();
    });
    $$('[data-fecha-filtros]', painel).forEach((el) => el.addEventListener('click', fecharPainel));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') fecharPainel(); });

    filtros.addEventListener('input', aplicar);
    filtros.addEventListener('change', aplicar);
    filtros.addEventListener('submit', (e) => { e.preventDefault(); aplicar(); fecharPainel(); });
    filtros.addEventListener('reset', () => setTimeout(aplicar, 0));
    aplicar();
  }

  /* ------------------------------------------------------------ galeria e lightbox */
  const galeria = $('[data-galeria]');
  const lb = $('#lightbox');
  if (galeria && lb && typeof lb.showModal === 'function') {
    const trilho = $('[data-galeria-trilho]', galeria);
    const contador = $('[data-galeria-contador]', galeria);
    const lbTrilho = $('[data-lb-trilho]', lb);
    const lbContador = $('[data-lb-contador]', lb);
    const total = lbTrilho.children.length;
    const atual = (el) => Math.round(el.scrollLeft / Math.max(1, el.clientWidth));

    let quadro = 0;
    trilho.addEventListener('scroll', () => {
      cancelAnimationFrame(quadro);
      quadro = requestAnimationFrame(() => { contador.textContent = `${atual(trilho) + 1} / ${total}`; });
    }, { passive: true });

    // Lightbox: mostra uma foto por vez. O índice fica numa variável, então
    // cada clique/tecla avança exatamente uma foto, sem depender de rolagem.
    const slides = Array.from(lbTrilho.children);
    let foto = 0;
    const mostrar = (i) => {
      foto = (i + total) % total; // do fim volta pro começo e vice-versa
      slides.forEach((s, k) => { s.hidden = k !== foto; });
      // pré-carrega as vizinhas para a próxima troca ser instantânea
      [foto - 1, foto + 1].forEach((k) => {
        const img = $('img', slides[(k + total) % total]);
        if (img) img.loading = 'eager';
      });
      lbContador.textContent = `${foto + 1} / ${total}`;
    };

    const abrir = (i) => {
      mostrar(Math.min(Math.max(0, i), total - 1));
      lb.showModal();
      document.documentElement.style.overflow = 'hidden';
    };

    $$('[data-foto]', galeria).forEach((b) => b.addEventListener('click', () => abrir(Number(b.dataset.foto) || 0)));
    $('[data-lb-ant]', lb).addEventListener('click', () => mostrar(foto - 1));
    $('[data-lb-prox]', lb).addEventListener('click', () => mostrar(foto + 1));
    $$('[data-fecha]', lb).forEach((b) => b.addEventListener('click', () => lb.close()));
    lb.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') { e.preventDefault(); mostrar(foto + 1); }
      if (e.key === 'ArrowLeft') { e.preventDefault(); mostrar(foto - 1); }
    });

    // Arrastar para o lado no celular. Usa eventos de toque (não bloqueiam o
    // zoom de pinça) e ignora o gesto quando a tela está ampliada.
    let toque = null;
    lb.addEventListener('touchstart', (e) => {
      toque = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
    }, { passive: true });
    lb.addEventListener('touchend', (e) => {
      if (!toque || e.changedTouches.length !== 1) return;
      const dx = e.changedTouches[0].clientX - toque.x;
      const dy = e.changedTouches[0].clientY - toque.y;
      toque = null;
      const ampliada = window.visualViewport && window.visualViewport.scale > 1.05;
      if (!ampliada && Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy) * 1.3) mostrar(foto + (dx < 0 ? 1 : -1));
    }, { passive: true });

    // Sem fundo, a página fica visível: clicar fora da foto fecha o visualizador.
    // A <img> ocupa a área toda (object-fit: contain), então calcula onde a foto
    // aparece de fato para saber se o clique foi nela ou nas bordas vazias.
    const naFoto = (img, x, y) => {
      if (!img.naturalWidth) return true;
      const r = img.getBoundingClientRect();
      const prop = img.naturalWidth / img.naturalHeight;
      let w = r.width;
      let h = r.height;
      if (w / h > prop) w = h * prop; else h = w / prop;
      const x0 = r.left + (r.width - w) / 2;
      const y0 = r.top + (r.height - h) / 2;
      return x >= x0 && x <= x0 + w && y >= y0 && y <= y0 + h;
    };
    lb.addEventListener('click', (e) => {
      const alvo = e.target;
      if (alvo.closest('button, .lb__contador')) return;
      if (alvo.tagName === 'IMG' && naFoto(alvo, e.clientX, e.clientY)) return;
      lb.close();
    });

    // Ao fechar, o carrossel da página fica na última foto vista (no celular)
    lb.addEventListener('close', () => {
      document.documentElement.style.removeProperty('overflow');
      if (trilho.scrollWidth > trilho.clientWidth + 1) trilho.scrollTo({ left: foto * trilho.clientWidth, behavior: 'auto' });
    });
  }

  /* ------------------------------------------------------------ compartilhar */
  $$('[data-compartilhar]').forEach((b) => {
    const rotulo = $('span', b);
    const original = rotulo.textContent;
    b.addEventListener('click', async () => {
      const dados = { title: document.title, url: location.href };
      if (navigator.share) {
        try { await navigator.share(dados); } catch (_) { /* cancelado */ }
        return;
      }
      try {
        await navigator.clipboard.writeText(location.href);
        rotulo.textContent = 'Link copiado';
        setTimeout(() => { rotulo.textContent = original; }, 2500);
      } catch (_) { /* sem permissão */ }
    });
  });

  /* ------------------------------------------------------------ máscara de telefone */
  $$('[data-mascara-tel]').forEach((el) => {
    el.addEventListener('input', () => {
      const d = el.value.replace(/\D/g, '').slice(0, 11);
      let s = d;
      if (d.length > 2) s = `(${d.slice(0, 2)}) ${d.slice(2)}`;
      if (d.length > 6) s = `(${d.slice(0, 2)}) ${d.slice(2, d.length - 4)}-${d.slice(-4)}`;
      el.value = s;
    });
  });

  /* ------------------------------------------------------------ formulários → WhatsApp ou e-mail */
  $$('form[data-wa]').forEach((form) => {
    const numero = String(form.dataset.wa).replace(/\D/g, '');
    const email = /^[^\s@<>"]+@[^\s@<>"]+$/.test(form.dataset.email || '') ? form.dataset.email : '';
    const ok = $('[data-form-ok]', form);
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      const linhas = [form.dataset.intro || 'Olá!', ''];
      for (const el of form.elements) {
        if (!el.name || el.type === 'submit' || el.type === 'button') continue;
        const v = String(el.value || '').trim().slice(0, 800);
        if (!v) continue;
        linhas.push(`${el.dataset.rotulo || el.name}: ${v}`);
      }
      const texto = linhas.join('\n');
      const viaEmail = e.submitter && e.submitter.dataset.via === 'email';
      if (viaEmail && email) {
        const assunto = form.dataset.assunto || 'Contato pelo site';
        location.href = `mailto:${email}?subject=${encodeURIComponent(assunto)}&body=${encodeURIComponent(texto)}`;
      } else {
        window.open(`https://wa.me/${numero}?text=${encodeURIComponent(texto)}`, '_blank', 'noopener');
      }
      if (ok) {
        ok.lastChild.textContent = viaEmail
          ? 'Abrimos seu e-mail com a mensagem pronta. É só enviar.'
          : 'Abrimos a conversa com a mensagem pronta. É só enviar.';
        ok.hidden = false;
      }
    });
  });

  /* ------------------------------------------------------------ simulador de financiamento */
  const sim = $('[data-simulador]');
  if (sim) {
    const campo = (n) => sim.elements.namedItem(n);
    const digitos = (s) => Number(String(s).replace(/\D/g, '')) || 0;
    const saida = (n) => $(`[data-sim="${n}"]`);
    const formata = (el) => { const n = digitos(el.value); el.value = n ? n.toLocaleString('pt-BR') : ''; };

    const valorUrl = digitos(new URLSearchParams(location.search).get('valor') || '');
    if (valorUrl > 0 && valorUrl < 1e9) {
      campo('valor').value = valorUrl.toLocaleString('pt-BR');
      campo('entrada').value = Math.round(valorUrl * 0.2).toLocaleString('pt-BR');
    }

    const calcular = () => {
      const valor = digitos(campo('valor').value);
      const entrada = Math.min(digitos(campo('entrada').value), valor);
      const meses = Number(campo('prazo').value) * 12;
      const jurosAno = Math.min(Math.max(parseFloat(String(campo('juros').value).replace(',', '.')) || 0, 0), 50);
      const pv = valor - entrada;
      const i = Math.pow(1 + jurosAno / 100, 1 / 12) - 1;

      saida('financiado').textContent = brl(pv);
      if (pv <= 0 || meses <= 0) {
        saida('price').textContent = '–';
        saida('sac').textContent = '–';
      } else {
        const price = i > 0 ? (pv * i) / (1 - Math.pow(1 + i, -meses)) : pv / meses;
        const amort = pv / meses;
        saida('price').textContent = `${brl(price)}/mês`;
        saida('sac').textContent = `de ${brl(amort + pv * i)} a ${brl(amort + amort * i)}`;
      }
      saida('aviso').hidden = !(valor > 0 && entrada / valor < 0.2);
    };

    $$('[data-dinheiro]', sim).forEach((el) => {
      el.addEventListener('input', () => {
        const fim = el.value.length - el.selectionEnd;
        formata(el);
        const pos = Math.max(0, el.value.length - fim);
        el.setSelectionRange(pos, pos);
      });
    });
    sim.addEventListener('input', calcular);
    sim.addEventListener('change', calcular);
    sim.addEventListener('submit', (e) => { e.preventDefault(); calcular(); });
    calcular();
  }
})();
