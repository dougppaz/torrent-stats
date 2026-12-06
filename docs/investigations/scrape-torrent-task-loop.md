# Investigação: loop infinito de tasks `scrape_torrent` (infohashes re-claimados + tasks invisíveis em `/tasks`)

**Data:** 2026-12-06
**Branch:** `investigate/scrape-torrent-task-loop`
**Status:** causa raiz identificada — correção proposta na seção [10. Correções propostas](#10-correções-propostas-em-ordem-de-prioridade)
**Impacto:** alto (desperdício de recursos do worker, bloat de banco, latência do claim e monitoramento enganoso)

---

## Sumário executivo

Infohashes populares ficam em **loop eterno de claims**: o worker coleta os dados com sucesso, faz upload, e minutos depois o *mesmo* `task_id` volta a ser claimado. Em paralelo, o endpoint `GET /torrents/{hash}/tasks` **não exibe nenhuma task `scrape_torrent`**, embora elas existam no banco.

As três queixas (loop de claim, tasks invisíveis em `/tasks` e explosão de documentos) têm **uma única causa raiz**:

> `TaskRepository.find_by_info_hash()` usa `db.find()` (CouchDB Mango, via `couchdb-python` 1.2) **sem `limit`**, e o `POST /{db}/_find` tem **limite padrão de 25 resultados**. A resposta é truncada na janela dos "25 primeiros `_id`", e a ordenação lexicográfica faz **todas** as tasks `scrape_stats` (≥ 25 para torrents com muitos trackers) classificarem-se **antes** de qualquer task `scrape_torrent`. Para esses infohashes, **nenhum código consegue ver as tasks `scrape_torrent` existentes**: o upload não as completa, o reconciler recria tasks, e o endpoint `/tasks` não as lista.

Consequência em cadeia:

1. O `upload` do worker marca como `completed` apenas o que cabe na janela de 25 — ou, quando a janela só tem `scrape_stats`, **cria uma task `scrape_torrent` nova `completed` ("fantasma") a cada upload**;
2. As tasks antigas ficam presas em `claimed`, voltando a ser claimadas a cada expiração de lease (5 min) — o loop visto nos logs do worker;
3. O reconciler também não enxerga as tasks na janela e **recria a task a cada reconciliação**;
4. O dedup de tasks `scrape_stats` no reconciler também quebra, multiplicando pendings (15.639 em produção);
5. O banco `torrent_stats_tasks` cresce sem limite (19.208 docs no momento da análise), degradando a própria API (claim com média de **11,09 s**).

Detalhe importante: o `find_claimable()` do claim **não** usa Mango — usa a view `tasks/claimable` **sem limite** — e é justamente o único código que ainda "enxerga" as tasks presas. É por isso o ciclo não morre.

---

## 1. Sintomas relatados

### 1.1. Loop de claims nos logs do worker

Os mesmos `task_id` são claimados repetidamente a cada ~35 s, sempre terminando em `Successfully scraped and uploaded`:

```
18:29:01 Claimed task task-d6f3298634b0a2d7a7ab14a91f233c80cab619c6-scrape_torrent-f7160f3d
18:29:03 [INFO] Successfully scraped and uploaded torrent info_hash=d6f3298634b...

18:29:37 Claimed task task-d6f3298634b0a2d7a7ab14a91f233c80cab619c6-scrape_torrent-ffaffcbb
18:29:39 [INFO] Successfully scraped and uploaded torrent info_hash=d6f3298634b...

18:32:59 Claimed task task-d6f3298634b0a2d7a7ab14a91f233c80cab619c6-scrape_torrent-8e6dfdce
18:33:02 [INFO] Successfully scraped and uploaded torrent info_hash=d6f3298634b...

18:33:35 Claimed task task-d6f3298634b0a2d7a7ab14a91f233c80cab619c6-scrape_torrent-27ed934f
18:33:38 [INFO] Successfully scraped and uploaded torrent info_hash=d6f3298634b...

18:34:14 Claimed task task-d6f3298634b0a2d7a7ab14a91f233c80cab619c6-scrape_torrent-f7160f3d  ← MESMO id de 18:29:01
```

Padrão observado:

- **4 `task_id` distintos** rotacionam em ciclos de ~5 min (lease) para o infohash `d6f3298634b0a2d7a7ab14a91f233c80cab619c6`;
- O mesmo comportamento se repete para `02c84178ee9cfd93da58e0462697f71dc3e8d1fb` (2 ids, claimados desde **o dia anterior**) — `346d2a8c` com **236 revisões** e `a901333f` com **233 revisões** (uma revisão por claim);
- Todos os ciclos terminam em `Successfully scraped and uploaded` — ou seja, o worker considera a tarefa **concluída com sucesso**;
- Entre ciclos do mesmo infohash, o worker processa outros infohashes (não é um claim em rajada).

### 1.2. Task `scrape_torrent` não aparece em `GET /torrents/{hash}/tasks`

A resposta do endpoint para o infohash do loop lista **somente** tasks `scrape_stats` — **nenhuma task `scrape_torrent`**, apesar delas existirem. Consulta direta ao banco (Mango com `limit` alto) mostra **172 documentos para o mesmo infohash**, incluindo as 4 em loop.

### 1.3. Banco de tasks cresce sem controle

- `torrent_stats_tasks`: **19.208 documentos**;
- Contagem global por `(task_type, status)` (view `tasks/metrics`):

| task_type | status | docs |
|---|---|---|
| scrape_torrent | completed | 2.476 |
| scrape_torrent | claimed | 72 |
| scrape_torrent | pending | 825 |
| scrape_torrent | failed | 40 |
| scrape_stats | pending | **15.639** |
| scrape_stats | completed | 155 |
| scrape_stats | failed | 1 |

---

## 2. Ambiente e metodologia

| Aspecto | Valor |
|---|---|
| API em produção | `https://torrent-stats.dgls.me` (traefik → 2 réplicas `torrent-stats_api` em swarm, imagem `v1.4.0-rc9`, commit `22697d4`, up 22–25 h) |
| Banco de tarefas | CouchDB 3.5, database `torrent_stats_tasks` |
| Fila de reconciliação | Redis 8.8, zset `torrent:queue:zset` |
| Worker | Go, binário standalone em `ap403-ada`, comunica-se via `X-Worker-Key` |
| Versão local de referência | `v1.4.0-rc8` (main). Diff rc8 → rc9 altera **apenas** logging do reconciler, métrica de fila e versão — lógica idêntica |

Etapas da investigação:

1. **Leitura do código** (claim, upload, reconciler, fila, repositório, modelos) na versão analisada;
2. **API ao vivo**: `GET /health`, `GET /torrents/{hash}/tasks`, `GET /metrics`;
3. **CouchDB direto** (via `ssh` + `docker exec` + `curl`): `_find` com `limit` alto, views `tasks/metrics` e `tasks/claimable`, contagens por hash, revisões (`_rev`), `created_at`/`claimed_at`/`updated_at` comparados aos logs do worker;
4. **Redis**: `zcard`, `zrange ... withscores`, `zscore` de hashes específicos;
5. **Logs das duas réplicas da API**: linhas `Reconciliation finished`, `Worker successfully claimed task`, erros;
6. **Correlação temporal**: `created_at`/`updated_at` dos documentos cruzados com os logs do worker fornecidos.

> Nenhuma credencial foi utilizada ou registrada neste documento; os comandos de verificação da seção [12](#12-apêndice-comandos-de-verificação) usam placeholders.


---

## 3. Evidências forenses nas bases de dados

### 3.1. Caso `d6f3298634b0a2d7a7ab14a91f233c80cab619c6` (loop com 4 task_ids)

Consulta Mango no banco `torrent_stats_tasks` com `limit: 500` (bem acima do padrão):

| Grupo | Docs | Observação |
|---|---|---|
| `scrape_stats` → `pending` | 50 | criados em **duas rajadas**: 12:44:10–12:44:11 e até 13:22:34 |
| `scrape_torrent` → `claimed` | 4 | os 4 ids em loop (`8e6dfdce`, `f7160f3d`, `ffaffcbb`, `27ed934f`) — revs 29–32, criados 12:44/13:22 |
| `scrape_torrent` → `completed` | 118 | **todos com rev=1** e `claimed_at=null` |

Fatos decisivos:

1. **Os 118 documentos `completed` têm `created_at` idêntico aos horários de `Successfully scraped and uploaded` dos logs do worker** — ex.: `b2ce773b` às 18:28:28, `dc4e628b` às 18:29:03, `f1181989` às 18:29:39, `88249de6` às 18:34:16, `ad7a8ef2` às 18:51:40... Ou seja: **cada upload bem-sucedido cria um documento novo `completed`**, em vez de completar as 4 tasks em loop.
2. As 4 tasks em loop têm 29–32 revisões (≈ 1 por claim) e continuam `claimed`, com `claimed_at`/`lease_expires_at` atualizados a cada ciclo de ~5 min — exatamente a cadência do loop nos logs. Nenhuma delas é nunca completada.
3. As 50 tasks `scrape_stats` correspondem a apenas **25 tracker_urls distintos** (21 deles duplicados — 2 tasks por tracker), criadas em pelo menos duas rodadas distintas do reconciler (12:44 e 13:22): **a deduplicação do reconciler não está funcionando**.
4. `GET /torrents/{hash}/tasks` retorna só tasks `scrape_stats`: a consulta do endpoint devolve as 50 primeiras (todas `scrape_stats`) e corta as 122 `scrape_torrent` — os docs existem, mas ficam invisíveis ao endpoint.

### 3.2. Caso `02c84178ee9cfd93da58e0462697f71dc3e8d1fb` (revs 233–236)

| Grupo | Docs |
|---|---|
| `scrape_stats` → `pending` | 11 |
| `scrape_stats` → `completed` | 10 |
| `scrape_torrent` → `claimed` | 2 (`346d2a8c` rev 236, `a901333f` rev 233 — criados no dia **anterior**) |
| `scrape_torrent` → `completed` | 8 |
| `scrape_torrent` → `failed` | 1 |

Dois padrões novos:

1. Como este infohash tem **menos de 25** tasks `scrape_stats` (21), a janela de 25 inclui as 4 primeiras tasks `scrape_torrent` por ordem de `_id` (`07c40751`, `121a55e9`, `21f21a09`, `341b0162` — sufixos hex ordenam antes de `346d`/`a901`/`b437`...). Prova: **os 4 documentos foram completados em massa pelo upload com `updated_at` idêntico** (`18:48:25.926879`, revs 660–663, um rev por claim ao longo de 1 dia). Eles estavam *dentro* da janela; os dois que estão em loop (`346d2a8c`, `a901333f`) têm sufixos que ficam **fora** da janela e nunca são completados.
2. `find_by_info_hash` devolve 25 documentos → o controller de upload marca somente as 4 primeiras por `_id`: **exatamente o comportamento esperado de SELECT truncado pela ordenação do índice**.

### 3.3. Casos `f8bd1bb7…`, `0d323a3e…`, `5c823168…` (recriação contínua pelo reconciler)

| Infohash | `scrape_torrent` docs | Padrão |
|---|---|---|
| f8bd1bb7 | 32 | 25 stats + pendings em 16:53:46 e 18:13:36 (criados pelo reconciler), claimed 1, completed 5 |
| 0d323a3e | 208 | **176 completed** (fantasmas de upload) + 5 claimed presos + 2 pendings |
| 5c823168 | 160 | 119 completed + 2 claimed presos + 1 pending |

Os logs das réplicas mostram o reconciler criando a task a cada reconciliação deste hash:

```
18:13:35,917 Reconciliation finished info_hash=f8bd1bb7... created=1 deleted=0 kept=25
18:13:36,099 Reconciliation finished info_hash=0d323a3e... created=1 deleted=0 kept=25
```

`kept=25` = a janela de 25 (só `scrape_stats`); `created=1` = nova task `scrape_torrent` `pending`. O reconciler **recria** a task porque não enxerga as existentes — mesmo bug.

### 3.4. Fila Redis de reconciliação

- `zcard torrent:queue:zset`: entre **36 e 97** membros ao longo da análise (~30 min);
- Score mais antigo presente: enqueue às 18:20:09, **ainda no zset às 18:56** — membro reconciliado só às **18:57:02** (latência de ~32 min para um hash enfileirado — membro `f1d69077…`, reconciliado no log da réplica 1);
- Os 5 infohashes em loop aparecem/estavam no zset (`0d323a3e…` e `5c823168…` presentes no momento da coleta) — o fluxo GET `/torrents/{hash}` → enqueue → dequeue → reconcile **funciona**, mas com throughput baixo.

### 3.5. Latência e saúde da API

Métricas Prometheus de uma réplica:

| Endpoint | count | soma (s) | média (s) |
|---|---|---|---|
| `POST /worker/tasks/claim` | 2.588 | 28.704,6 | **11,09** |
| `POST /worker/torrents` | 1.905 | 1.694,9 | 0,89 |

- `reconciliation_queue_size` na coleta: 46 (chegou a 97);
- Linhas `Reconciliation finished ... created=N deleted=0 kept=N` nas duas réplicas a cada ~105 s (bursts de ~17–26 hashes + hash avulso), sem `Error in task reconciliation` em 6 h;
- O reconciler estava **vivo** nos dois pods — afastando a hipótese de loop morto.

### 3.6. Verificação da ordenação Mango (fundacional para o bug)

Com os 172 documentos de `d6f3298634b…` ordenados por `_id`, os **25 primeiros são todos `scrape_stats`**:

```
task-…-scrape_stats-1077993727300150181-16f7f53d
…
task-…-scrape_stats-3990338763416479961-db22b1e8   ← 25º documento
```

Alfabeticamente, `scrape_stats-…` < `scrape_torrent-…` (em `scrape_stats`/`scrape_torrent`, a 9ª letra do sufixo `stats` vs `torrent`: `s` < `t`). Com ≥ 25 tasks `scrape_stats` para um infohash, **nenhuma task `scrape_torrent` entra na janela de 25 da consulta Mango**, quaisquer que sejam seus status.


---

## 4. Fluxo do código na versão analisada

```mermaid
sequenceDiagram
    participant U as GET /torrents/{hash}
    participant Q as fila Redis (zset)
    participant R as reconcile_loop (por réplica)
    participant C as POST /worker/tasks/claim
    participant W as worker Go
    participant UP as POST /worker/torrents (upload)

    U->>Q: enqueue(info_hash) zadd NX
    R->>Q: dequeue() zpopmin
    R->>R: reconcile(hash) → cria pendings se "não vê" na janela de 25
    C->>C: find_claimable() via VIEW tasks/claimable (sem limit!)
    C->>C: sort (scrape_torrent primeiro, hits desc, created_at asc)
    C->>C: update_task_status(claimed, lease=300s)
    C->>W: TaskClaimResponse
    W->>W: scrape do torrent (GOT_INFO, timeout 4 min)
    W->>UP: upload do .torrent
    UP->>UP: find_by_info_hash (Mango, limit 25!) → completa o que "vê" ou cria fantasma
    Note over UP: tasks presas fora da janela NUNCA completam
```

Componentes relevantes (arquivo → função):

| Arquivo | Função | Papel no ciclo |
|---|---|---|
| `torrent_stats/db/repository.py` | `TaskRepository.find_by_info_hash` | Seletor Mango `{"info_hash": hash}` **sem `limit`** → 25 docs |
| `torrent_stats/db/repository.py` | `TaskRepository.find_claimable` | 3 consultas à **view** `tasks/claimable` (pending + claimed/scraping com lease vencido) — **sem limite de 25** |
| `torrent_stats/controllers/claim_task.py` | `TaskClaimController.claim_task` | Filtra cooldowns, ordena (scrape_torrent primeiro; hits desc; `created_at` asc), marca `claimed` e devolve trackers |
| `torrent_stats/controllers/upload_torrent.py` | `TorrentUploadController.upload_torrent` | Salva torrent; procura tasks por `find_by_info_hash`; completa as `scrape_torrent` que "vê" — **ou cria um `completed` novo** ("fantasma") se não vir nenhuma |
| `torrent_stats/controllers/submit_tracker_stats.py` | `TrackerStatsController.submit_stats` | Completa/falha a task `scrape_stats` via `find_by_info_hash` (mesma janela de 25!) |
| `torrent_stats/services/task_reconciler.py` | `TaskReconcilerService.reconcile` | Recria `scrape_torrent`/`scrape_stats` se "não vê" na janela; dedup de stats por `tracker_url` **dentro da janela** |
| `torrent_stats/services/task_queue.py` | `TaskQueueService` | zset `torrent:queue:zset`, `zadd NX` / `zpopmin` |
| `torrent_stats/db/models.py` | `TaskDocument.set_id` | `_id = task-<hash>-<tipo>-[hash(tracker_url)-]uuid4(8)` — id **aleatório** |
| `torrent_stats/db/models.py` | `TaskDocument.is_expired` | `claimed` "expira" quando o lease de 300 s vence → volta a ser claimable |
| `worker/tasks/scrape_torrent.go` | `Execute` | scrape → `UploadTorrent` (ACK implícito: **não existe endpoint de ACK**) |

---

## 5. Causa raiz: janela de 25 resultados do Mango (`_find`)

### 5.1. O limite padrão

`TaskRepository.find_by_info_hash` chama `db.find({"selector": {...}})` **sem o campo `limit`**. A documentação do CouchDB (`POST /{db}/_find`) define `limit` com **valor padrão 25**; a biblioteca `couchdb-python` 1.2 repassa a query sem alterações, e o método nunca pagina (mesmo existindo o campo `bookmark` disponível). Resultado: **qualquer consulta por `info_hash` devolve no máximo 25 documentos** — os 25 de menor `_id` (ordem do JSON index `index_tasks/by_info_hash`, desempate por `_id`).

O fallback embutido ("se não vier docs, varre o banco inteiro") só dispara com **0** resultados — a janela parcial (25 docs do "tipo errado") **contorna o fallback** silenciosamente. Em ambientes de teste com poucos documentos (todos < 25 por infohash), a Mango devolve tudo — o bug é invisível.

### 5.2. Por que a janela é preenchida por `scrape_stats`

Cada infohash tem **1 task `scrape_torrent`** e **1 task `scrape_stats` por tracker**. Os trackers vêm da query string do frontend (`…?trackers=…`, ~25 trackers) somados aos 8 `DEFAULT_TRACKERS` do ambiente — o número de tasks `scrape_stats` por infohash facilmente **ultrapassa 25** (e, com duplicações do reconciler, 38–50). Como `scrape_stats-…` < `scrape_torrent-…` na ordenação lexicográfica dos `_id`, a janela de 25 fica ocupada **exclusivamente** por tasks `scrape_stats` nesses infohashes, independentemente do status delas.

### 5.3. Consequências em cadeia (as três queixas, um só motivo)

**A. Upload não completa as tasks presas → loop de claims.**
`TorrentUploadController` busca por `find_by_info_hash`; a janela traz só `scrape_stats` → `scrape_tasks == []` → cai no `else` e **cria uma task nova `completed` a cada upload** (os 118 "fantasmas" de `d6f3298634b…` com rev=1 e `claimed_at=null`; os 176 de `0d323a3e…`; os 119 de `5c823168…`). As tasks presas em `claimed` (fora da janela) nunca são completadas; quando o lease de 300 s expira, voltam a ser claimáveis → o worker re-claima o mesmo `task_id` para sempre. Para infohashes com **menos de 25** stats (`02c84178…`), o upload completa apenas as primeiras por `_id` (4 docs com revs 660–663, `updated_at` idêntico em massa) e deixa as demais em loop — mesmo mecanismo, ponto de corte diferente.

**B. Claim continua "enxergando" as tasks presas → o loop não morre.**
`find_claimable` consulta a **view** `tasks/claimable` (sem limite de 25): pendings e claimed-lease-vencido aparecem normalmente. É o único componente que vê as tasks presas — e quem as mantém vivas. O sort do claim (`created_at` asc) faz as presas **mais antigas** rotacionarem primeiro, explicando a rotação estável de 4/2 ids por infohash nos logs.

**C. Reconciler recria tasks e multiplica `scrape_stats`.**
Com a janela só de stats, o reconciler conclui "não existe task `scrape_torrent`" e **recria** a cada reconciliação (`created=1 deleted=0 kept=25` nos logs). O mesmo vale para o dedup de stats (tasks fora da janela não aparecem → nova task é criada; o prune de duplicatas só age no que a janela revela): 21 dos 25 trackers de `d6f3298634b…` com 2 tasks cada; **15.639 pendings `scrape_stats`** no banco inteiro. Detalhe agravante: os `_id` de `scrape_stats`/trackers incluem `abs(hash(tracker_url))` — hash de string do Python, **randomizado por processo** (`PYTHONHASHSEED`), gerando sufixos numéricos diferentes por réplica/restart e tornando o id não-determinístico entre instâncias.

**D. `GET /torrents/{hash}/tasks` fica cego.**
O endpoint usa a mesma `find_by_info_hash` → devolve só `scrape_stats`. O usuário "não vê a task de scrape_torrent" **exatamente porque o banco tem centenas** — o oposto do aparente.

### 5.4. Por que o upload não é "ACK quebrado do worker"

O protocolo worker→API **não tem endpoint de ACK**: o upload (`POST /worker/torrents`) é o próprio ACK (o handler marca as tasks como `completed`). Os fantasmas com `created_at` iguais aos timestamps de sucesso nos logs provam que o upload **chegou** e foi processado — o problema é o que o handler *enxerga* ao completar, não o transporte.


---

## 6. Cadência do ciclo — reconstrução minuto a minuto

Cross-check entre logs do worker (fornecidos), logs da API e banco, para `d6f3298634b…`:

| Hora (log worker) | Evento | Estado no banco após evento |
|---|---|---|
| 12:44:10/11 | reconciler cria `8e6dfdce` (12:44:10) e `f7160f3d` (12:44:11) — provavelmente por réplicas diferentes | 2 tasks pending |
| 12:44+ | worker claima → `claimed` (lease 5 min) | — |
| 13:22:34 | reconciler recria `ffaffcbb` (+ `27ed934f`) pois "não vê" nada na janela | 4 tasks, todas já em claimed/pending |
| 14:23:34–18:52:19 | 118 uploads → 118 fantasmas `completed` rev=1 | tasks presas intocadas |
| ~18:28:28 | upload OK → fantasma `b2ce773b` | — |
| 18:29:01 | claim `f7160f3d` (lease vencido desde 18:28:28) | rev+1 |
| 18:29:37 | claim `ffaffcbb` (lease de 18:24:xx vencido) | rev+1 |
| 18:32:59 | claim `8e6dfdce` (lease vencido) | rev+1 |
| 18:33:35 | claim `27ed934f` | rev+1 |
| 18:34:14 | claim `f7160f3d` **de novo** (lease de 18:29 venceu) | loop estabelecido, para sempre |

Regras do ciclo:

1. **Claim só acontece quando o lease de 300 s vence** — por isso 4 tasks alternam com ~5 min de espaçamento por task, ocupando o worker continuamente (vários infohashes em loop somadas);
2. **Nada completa a task presa**: o upload olha a janela de 25 e não a vê;
3. **O reconciler não a apaga nem a renova**: também não a vê; e não recria `pending` (a branch `elif` exige ver as tasks na janela);
4. **O worker SEMPRE responde com sucesso** (scrape é barato pós-metadata já obtida), então não há falha que dispare cooldown/failure — os poucos `failed` de `scrape_torrent` (40 no banco) vieram de erros reais de rede/upload.

---

## 7. Hipóteses avaliadas

| # | Hipótese | Veredito | Evidência |
|---|---|---|---|
| 1 | Worker não faz ACK / resposta do upload falha | **Descartada** | Upload é o ACK; fantasmas rev=1 com `created_at` == timestamp de sucesso nos logs |
| 2 | Lease (300 s) menor que o scrape (4 min) → claims simultâneos duplicados | **Descartada como causa** | Scrapes observados de 2–12 s ≪ 300 s; re-claims ocorrem após expiração natural, nunca em paralelo |
| 3 | Cooldowns de falha não respeitados | **Irrelevante** | Tasks presas estão em `claimed`, não `failed`; cooldowns não se aplicam |
| 4 | Fila Redis travada / reconcile loop morto | **Descartada** | Loops vivos nas 2 réplicas (logs até o fim da janela), zpopmin drenando (97→36–42 membros durante a análise) |
| 5 | Bug de concorrência entre 2 réplicas (dup re-claim / dup creation) | **Agravante, não causa** | 2 loops de reconciliação + 2 processos com `PYTHONHASHSEED` diferente geram sufixos de id distintos (ids de stats duplicados entre réplicas: 12:44:10/11); o ciclo fundamental existe com 1 réplica só (janela de 25) |
| 6 | View `tasks/claimable` com índice desatualizado retornando docs inválidos | **Descartada** | A view retornar as tasks presas é correto dado o estado delas (`claimed` com lease vencido) |
| 7 | Banco de dados divergente entre endpoints (claim vs upload vs tasks) | **Descartada** | Todos usam `COUCHDB_TASKS_DB_NAME` default `torrent_stats_tasks`; os env das réplicas confirmam |
| 8 | Regressão no refactor `task-architecture-redis-queue` (PR #38) | **Parcial** | A janela de 25 na `find_by_info_hash` já existia na migração para o banco dedicado (`7043f38`); o PR #38 consolidou o modelo 1 doc por (hash × tipo × tracker), multiplicando os docs por infohash e tornando o limite fatal |

**Questão aberta (não é a causa do loop, mas afeta a operação):** por que o drain da fila faz em rajadas ~105 s, deixando backlog de 36–97 hashes com latência observada de ~32 min, enquanto cada reconcile demora ~90 ms? Possíveis fatores (a aprofundar): lentidão geral do CouchDB sob 19 K docs + claims de 11 s médios (visualização `tasks/claimable` com ~16,5 K rows pending por consulta); sync blocking no event loop por handlers async (`upload_torrent`) com I/O síncrono; starvation do `asyncio.to_thread`. Recomenda-se investigação separada com tracing.

---

## 8. Impacto quantificado (na data da análise)

- **19.208 documentos** em `torrent_stats_tasks` — crescimento descontrolado (fantasmas + pendings duplicados);
- **2.476** tasks `scrape_torrent` `completed` — a maioria fantasmas de upload (rev=1, `claimed_at=null`; ≥ 100 criados só antes do dia da análise) — poluição e métrica de "completude" enganosa;
- **897** tasks `scrape_torrent` em `pending` (825) + `claimed` (72) — em sua maioria presas; fonte contínua de claims falsos;
- **15.639** tasks `scrape_stats` `pending` duplicadas;
- Claim médio de **11,09 s** (worker tem timeout de 10 s → `context deadline exceeded` intermitente — coincide com investigação `worker-claim-timeout.md` de 29/11);
- Backlog da fila de reconciliação com latência de até ~32 min;
- Custo de banda/CPU de scrape desperdiçado a cada ciclo (~35 s no worker) para dados já conhecidos;
- `GET /torrents/{hash}/tasks` inutilizável para depuração (só vê stats).

---

## 9. Por que não apareceu nos testes

- No ambiente de testes, cada infohash tem no máximo ~10 trackers → **nunca ultrapassa a janela de 25**;
- O fallback de varredura completa do `find_by_info_hash` dispara quando a query vem vazia, mascarando o problema com poucos docs;
- Os testes usam fakes de repositório (não exercitam o Mango real).

---

## 10. Correções propostas (em ordem de prioridade)

1. **`find_by_info_hash`: eliminar a janela de 25** — escolher uma:
   - paginação com `bookmark`/`limit` loop (Mango), ou
   - varredura por prefixo de `_id` via `_all_docs` com `startkey/endkey` = `"task-<info_hash>-"`, sem índice secundário (também mais barato), ou
   - seletor com `limit` alto + loop até retornar < limit;
   - **e** tornar o fallback explícito/logado.
2. **Completar por `task_id`** — o claim já devolve `task_id`; o upload deve marcar `completed` **via `task_id`** (update direto), e o `else` (criar `completed` novo) deve ser removido ou restrito a "nenhuma task registrada E torrent novo". Isso elimina os fantasmas mesmo com janela quebrada.
3. **IDs determinísticos** para tasks: `_id = task-<info_hash>-<tipo>` e `task-<info_hash>-<tipo>-<hash estável do tracker_url>` (ex.: sha256 truncado — nunca `hash()` de Python); gravar via upsert (get→save) — elimina recriação e duplicação entre réplicas.
4. **Dedup do reconciler fora da janela**: contar tasks agregadas via view (`tasks/metrics` por `info_hash`) ou consulta paginada antes de criar; prune das duplicatas existentes em produção.
5. **Limpeza de dados**: script one-off para (a) excluir fantasmas (`scrape_torrent` `completed` rev=1 `claimed_at:null`, mantendo 1 por hash), (b) unificar `pending` `scrape_stats` duplicados por tracker, (c) resolver as tasks `claimed` presas (completar se o torrent já tem metadata+trackers). Executar após o fix.
6. **Observabilidade**: alerta para `claimed` > X min, `pending` por hash > 1, tamanho do banco e `reconciliation_queue_size`; já existe `reconciliation_queue_size` (rc9) — adicionar thresholds.
7. (Follow-up) Investigar a lentidão do claim (11 s) e o perfil de rajadas do drain da fila.

## 11. Critérios de aceitação do fix

- Dado um infohash com N≥30 tasks `scrape_stats`, `GET /torrents/<hash>/tasks` RETORNA as tasks `scrape_torrent` (número de docs ≠ 25);
- Após upload bem-sucedido, a task claimada pelo worker fica `completed` (rev+1) e **não** volta a ser claimada em 2 leases;
- Reconcilições consecutivas do mesmo hash não criam tasks novas (`created=0`) quando a task correta já existe;
- Cobertura ≥ 90% mantida.

---

## 12. Apêndice — comandos de verificação

Placeholders a substituir em ambiente seguro (sem credenciais neste documento):

- `<container-curl>`: container com `curl` na rede do CouchDB;
- `<couchdb-url>`: URL interna do CouchDB (com credenciais em variável de ambiente protegida);
- `<container-redis>`/`<redis-cli>`: container/CLI do Redis.

```bash
# 1. Contagem por (task_type, status) — visão agregada
ssh root@vps1.dgls.me "docker exec <container-curl> curl -s \
  '<couchdb-url>/torrent_stats_tasks/_design/tasks/_view/metrics?group=true'"

# 2. Tasks de um infohash SEM limite de 25 (o bug reproduz com limit padrão)
ssh root@vps1.dgls.me "docker exec -i <container-curl> curl -s \
  '<couchdb-url>/torrent_stats_tasks/_find' -H 'Content-Type: application/json' -d @-" <<'JSON'
{"selector":{"info_hash":"<INFOHASH>"},"limit":500}
JSON

# 3. Varredura por prefixo de _id (alternativa sem Mango) — prova que os docs existem
ssh root@vps1.dgls.me "docker exec <container-curl> curl -s \
  '<couchdb-url>/torrent_stats_tasks/_all_docs?include_docs=true&startkey=\"task-<INFOHASH>-\"&endkey=\"task-<INFOHASH>.\"'"

# 4. Fila de reconciliação
ssh root@vps1.dgls.me "docker exec <container-redis> <redis-cli> zcard torrent:queue:zset"
ssh root@vps1.dgls.me "docker exec <container-redis> <redis-cli> zrange torrent:queue:zset 0 -1 WITHSCORES"

# 5. Métricas do API (fila + latência do claim)
curl -s https://torrent-stats.dgls.me/metrics | grep -E 'reconciliation_queue_size|http_request_duration_seconds_(sum|count).*claim'

# 6. Logs por réplica (UM container por comando — docker logs aceita 1 argumento)
ssh root@vps1.dgls.me "docker logs --since 6h <container-api-1> 2>&1 | grep 'Reconciliation finished' | tail"
ssh root@vps1.dgls.me "docker logs --since 6h <container-api-2> 2>&1 | grep 'Worker successfully claimed' | tail"
```

Script rápido de classificação local (recebe a saída JSON do `_find`):

```python
import json, sys
from collections import Counter

data = json.load(sys.stdin)
docs = data.get("docs", [])
print("total:", len(docs))
for k, v in sorted(Counter((d["task_type"], d["status"]) for d in docs).items()):
    print(k, v)
for d in docs:
    if d["task_type"] == "scrape_torrent" and d["status"] != "completed":
        print(d["_id"], d["status"], "rev", d["_rev"].split("-")[0])
```

---

## 13. Investigações relacionadas

| Documento | Relação |
|---|---|
| `worker-claim-timeout.md` | Claim já era lento antes; o bloat atual (19 K docs, 16,5 K rows pending por claim) agrava os 11 s médios |
| `task-recreation-after-cooldown.md` | Ciclo de recriação por cooldown — mesma família de fluxo, já resolvida na época |
| `scrape-stats-claim.md` | Ordenação/prioridade no claim envolvendo scrape_stats |
| PR #38 `refactor/task-architecture-redis-queue` | Migrou tasks para 1 doc por (hash × tipo × tracker), multiplicando os docs por infohash e tornando o limit-25 letal |

