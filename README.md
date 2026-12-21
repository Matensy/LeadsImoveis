# Site da Leads Imóveis

Site estático (HTML + CSS + um JS pequeno) gerado a partir de dois arquivos JSON.
Não tem banco de dados nem backend: não há onde injetar código (XSS, SQL etc.).

## Pastas

| Pasta | O que é |
|---|---|
| `data/imoveis.json` | Os imóveis: preço, quartos, áreas, descrição, fotos. **É aqui que se edita.** |
| `data/empresa.json` | Telefone, WhatsApp, e-mail, endereço, redes sociais, CRECI. |
| `imagens-originais/` | Todas as imagens baixadas do site antigo (fotos dos 15 imóveis, logo, favicons). As fotos dos imóveis novos também entram aqui. |
| `src/css/site.css`, `src/js/site.js` | Visual e comportamento. |
| `tools/build.py` | Gera o site. |
| `site/` | **O site pronto.** É esta pasta que vai para a hospedagem. Não edite à mão: ela é apagada e recriada a cada build. |

## Gerar o site

Precisa de Python 3.9+ e do Pillow (`python -m pip install pillow`).

```
python tools/build.py
```

A primeira vez demora ~1,5 min (converte as fotos para WebP em 3 tamanhos). Depois só reprocessa fotos novas.

Para ver no navegador:

```
python -m http.server 8080 --directory site
```

e abra http://localhost:8080

## Adicionar um imóvel

1. Crie a pasta `imagens-originais/imoveis/<id>/` e coloque as fotos (`01.jpg`, `02.jpg`…). A primeira é a capa.
2. Copie um bloco de `data/imoveis.json` e altere. Campos:
   - `id`: número único (só dígitos). `codigo`: o código que o cliente fala no WhatsApp.
   - `slug`: o final da URL, só letras minúsculas, números e hífen.
   - `tipo`: `apartamento`, `casa` ou `terreno`.
   - `preco`, `condominio`, `iptu`, `area_total`, `area_construida`, `quartos`, `suites`, `banheiros`, `vagas`: números, ou `null` se não tiver.
   - `descricao`: texto livre. Linhas que começam com `- ` viram lista; linhas que terminam com `:` viram subtítulo.
   - `pontos_fortes`, `observacoes`, `caracteristicas`, `comodos`, `proximidades`: listas de textos (podem ficar vazias `[]`).
   - `fotos`: lista com os nomes dos arquivos na ordem desejada (ou deixe `[]` para usar a ordem alfabética da pasta).
3. A ordem dos imóveis no arquivo é a ordem do site ("Chegaram por último" mostra os 6 primeiros). Coloque o novo no topo.
4. Rode `python tools/build.py`.

Para tirar um imóvel vendido, apague o bloco dele e rode o build de novo.

## Publicar

Qualquer hospedagem de arquivos estáticos serve. Suba o **conteúdo** da pasta `site/`.

- **GitHub Pages** (configurado): o workflow `.github/workflows/pages.yml` roda o build e publica a cada push na `main`. Em *Settings → Pages*, o *Source* precisa estar em **GitHub Actions**. Para editar um imóvel basta alterar o JSON (e as fotos) e dar push: o site se atualiza sozinho em ~2 min. Para usar o domínio próprio, coloque-o em *Settings → Pages → Custom domain*; o build ajusta as URLs automaticamente. O Pages não envia cabeçalhos personalizados, por isso a CSP também vai numa tag `<meta>` em cada página.
- **Vercel** (projeto importado do GitHub): a cada push a Vercel lê o `vercel.json` da raiz, roda `tools/vercel-build.sh` (que gera o site com `tools/build.py`) e publica a pasta `site/`, com os cabeçalhos de segurança e os redirecionamentos das URLs antigas. Não precisa configurar nada no painel. O `vercel.json` é gerado pelo build: para mudar redirecionamentos ou cabeçalhos, edite `tools/build.py`, não o JSON.
  - As fotos já processadas ficam em `site/img/` com um índice (`site/img/cache.json`). O build só reprocessa foto nova ou alterada, então o deploy é rápido e funciona mesmo se o Pillow não instalar na Vercel. Por isso, depois de adicionar fotos, rode o build no seu computador e faça commit da pasta `site/` junto.
- **Netlify / Cloudflare Pages**: usam os arquivos `_headers` (cabeçalhos de segurança, incluindo CSP) e `_redirects` (URLs do site antigo → novas).
- **Hospedagem com Apache (Hostinger, Locaweb, cPanel)**: usa o `.htaccess` (mesmas regras). Ele é um arquivo oculto: confira se foi enviado.

As URLs dos imóveis são as mesmas do site antigo (`/imovel/<id>/<slug>`), então os links do Google continuam funcionando. Bairros, categorias e páginas antigas (`/noticias`, `/correspondente`, `/buscar`, `/bairro/...`, `/condominio/...`) redirecionam para a listagem com o filtro certo.

O domínio precisa sair da Imobibrasil e apontar para a nova hospedagem.

## Formulários

Sem backend, os formulários (Contato e Vender) montam a mensagem e abrem o **WhatsApp** com o texto pronto, ou o **e-mail** da pessoa. Nada é gravado em servidor.

## Segurança

- Todo texto dos JSON passa por escape antes de entrar no HTML.
- O JS nunca usa `innerHTML`; parâmetros da URL só são aceitos se baterem com uma opção existente (ou, no código, só dígitos).
- Nenhum script ou estilo inline: o site roda com uma CSP estrita (`script-src 'self'`), definida em `_headers` / `.htaccess`.
