# adver-base-media

Imagens públicas dos posts do @adver.base e o time que publica sozinho no Instagram e no Facebook.

## O time (o que roda aqui, sem Chrome e sem computador ligado)

| Membro | Quando | O que faz | Se falhar |
|---|---|---|---|
| **Estrategista + Produtor** (tarefa agendada do Claude, brief em `PRODUTOR.md`) | toda quinta | Escolhe 7 temas, escreve, monta as artes com `studio/render.mjs` (ilustrações e fontes da base) e abre um PR com o rótulo `produtor`. Um subagente revisor confere tudo antes. | Abre issue "FALHA: Produtor". Se nem isso acontecer, o Vigia avisa que a fila está acabando. |
| **Revisor** (`.github/workflows/revisor.yml`) | em todo PR | Confere regras de marca, imagens e horários. Se o PR é do Produtor e passou, faz o merge e os posts entram na fila. O Publicador confere de novo antes de cada post. | Issue "FALHA: Revisor reprovou". |
| **Publicador** (`.github/workflows/publicador.yml`) | a cada 30 min | Sobe no Instagram e na página do Facebook o post da `queue/` cujo horário passou. Um por vez. Confere antes se já está no ar, para nunca duplicar. | Abre issue "FALHA: Publicador — título do post". Tenta 3 vezes e para. |
| **Medidor** (`.github/workflows/vigia.yml`) | todo dia 08:17 de Brasília | Grava seguidores e posts em `metrics/daily.csv`. | Issue "FALHA: Medidor". |
| **Vigia** (mesmo workflow) | todo dia 08:17 | Avisa se um post passou 3 horas do horário sem subir, ou se a fila tem menos de 3 posts. | Issue "FALHA: Vigia — ...". |

Toda falha vira uma issue com o rótulo `falha`, atribuída a @adveroperator, e o GitHub manda e-mail e notificação no app.
Falha repetida comenta na mesma issue. Quando o problema some, a issue fecha sozinha.

## Como pôr um post na fila

1. JPG 1080x1350 em `posts/PASTA/PASTA-01.jpg`, `PASTA-02.jpg`...
2. Um arquivo `queue/AAAA-MM-DD-nome.json`:

```json
{
  "title": "Título do post",
  "publish_at": "2026-12-11T15:30:00Z",
  "images": "posts/PASTA",
  "count": 6,
  "caption": "Legenda",
  "hashtags": "#mei #pequenosnegocios",
  "status": "queued"
}
```

`publish_at` é em UTC (Brasília + 3 horas). Um horário diferente por dia.
Depois de publicar, o Publicador grava `status: published` e os links no próprio arquivo.

## Configuração única: o token da Meta

O Publicador precisa do segredo `META_PAGE_TOKEN`, um token da página Adver.Base que não expira.

1. Abra o [Graph API Explorer](https://developers.facebook.com/tools/explorer/811657585217762/) com o app **Claude Connection**.
2. Em "User or Page", escolha **Get User Access Token** com as permissões `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`, `instagram_content_publish` e `instagram_manage_insights`. Clique em **Generate Access Token**.
3. Clique no ícone (i) ao lado do token, **Open in Access Token Tool**, e depois em **Extend Access Token**. Copie o token longo.
4. Volte ao Explorer, cole esse token longo no campo do token e rode `me/accounts?fields=name,access_token`. O `access_token` da linha **Adver.Base** é o token da página, e ele não expira.
5. Aqui no GitHub: Settings, Secrets and variables, Actions, **New repository secret**. Nome `META_PAGE_TOKEN`, valor o token da página.
6. Em Actions, abra **Medidor e Vigia** e clique em **Run workflow**. Se `metrics/daily.csv` aparecer com os seguidores, está tudo certo.
