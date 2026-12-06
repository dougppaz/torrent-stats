# Investigação: loop infinito de tasks `scrape_torrent` (infohashes re-claimados + tasks invisíveis em `/tasks`)

**Data:** 2026-12-06
**Branch:** `investigate/scrape-torrent-task-loop`
**Status:** causa raiz identificada — correção proposta na seção [Recomendações](#11-recomendações)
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
- O mesmo comportamento se repete para `02c84178ee9cfd93da58e0462697f71dc3e8d1fb` (2 ids, desde **26 horários antes**) — `346d2a8c` com **236 revisões** e `a901333f` com **233 revisões** (uma revisão por claim);
- Todos os ciclos terminam em `Successfully scraped and uploaded` — ou seja, o worker considera a tarefa **concluída com sucesso**;
- Entre ciclos do mesmo infohash, o worker processa outros infohashes (não é um claim em rajada).

### 1.2. Task `scrape_torrent` não aparece em `GET /torrents/{hash}/tasks`

A resposta do endpoint para o infohash do loop lista **somente** tasks `scrape_torrent` em `pending`... **nenhuma task `scrape_torrent`** — apenas `scrape_stats`. Consulta direta ao banco (Mango com `limit` alto) mostra **172 documentos para o mesmo infohash**, incluindo as 4 tasks em loop.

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

- *continua: seções 3–12*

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
| 0d323a3e | 208 | **176 completed** (phantomas de upload) + 5 claimed presos + 2 pendings |
| 5c823168 | 160 | 119 completed + 2 claimed presos + 1 pending |

Os logs das réplicas mostram o reconciler criando a task a cada reconciliação deste hash:

```
18:13:35,917 Reconciliation finished info_hash=f8bd1bb7... created=1 deleted=0 kept=25
18:13:36,099 Reconciliation finished info_hash=0d323a3e... created=1 deleted=0 kept=25
```

`kept=25` = a janela de 25 (só `scrape_stats`); `created=1` = nova task `scrape_torrent` `pending`. O reconciler **recria** a task porque não enxerga as existentes — mesmo bug.

### 3.4. Fila Redis de reconciliação

- `zcard torrent:queue:zset`: entre **36 e 97** membros ao longo da análise (~30 min);
- Score mais antigo presente: enqueue às 18:20:09, **ainda no zset às 18:56** — membro reconcilado só às **18:57:02** (latência de ~32 min para um hash enfileirado — membro `f1d69077…`, reconciliado no log da réplica 1);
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

Alfabeticamente, `scrape_stats-…` < `scrape_torrent-…` (`_stats` < `_torse`). Com ≥ 25 tasks `scrape_stats` para um infohash, **nenhuma task `scrape_torrent` entra na janela de 25 da consulta Mango**, quaisquer que sejam seus status.

- *continua: seções 4–12*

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
    UP->>UP: find_by_info_hash (Mango, limit 25!) → completa o que "vê" ou cria phantom
    Note over UP: tasks presas fora da janela NUNCA completam
```

Componentes relevantes (arquivo → função):

| Arquivo | Função | Papel no ciclo |
|---|---|---|
| `torrent_stats/db/repository.py` | `TaskRepository.find_by_info_hash` | Selector Mango `{"info_hash": hash}` **sem `limit`** → 25 docs |
| `torrent_stats/db/repository.py` | `TaskRepository.find_claimable` | 3 consultas à **view** `tasks/claimable` (pending + claimed/scraping com lease vencido) — **sem limite de 25** |
| `torrent_stats/controllers/claim_task.py` | `TaskClaimController.claim_task` | Filtra cooldowns, ordena (scrape_torrent primeiro; hits desc; `created_at` asc), marca `claimed` e devolve trackers |
| `torrent_stats/controllers/upload_torrent.py` | `TorrentUploadController.upload_torrent` | Salva torrent; procura tasks por `find_by_info_hash`; completa as `scrape_torrent` que "vê" — **ou cria um `completed` novo** ("phantom") se não vir nenhuma |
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

O fallback embutido ("se não vier docs, varre o banco inteiro") só dispara com **0** resultados — a janela parcial (25 docs do "tipo errado") **contorna o fallback** silenciosamente. Pior: no fallback de varredura também não há filtro de limite, mascarando o bug em ambiente de teste com poucos documentos.

### 5.2. Por que a janela é preenchida por `scrape_stats`

Cada infohash tem **1 task `scrape_torrent`** e **1 task `scrape_stats` por tracker**. Os trackers vêm da query string do frontend (`…?trackers=…`, ~25 trackers) somados aos 8 `DEFAULT_TRACKERS` do ambiente — o número de tasks `scrape_stats` por infohash facilmente **ultrapassa 25** (e, com duplicações do reconciler, 38–50). Como `scrape_stats-…` < `scrape_torrent-…` na ordenação lexicográfica dos `_id`, a janela de 25 fica ocupada **exclusivamente** por tasks `scrape_stats` nesses infohashes, independentemente do status delas.

### 5.3. Consequências em cadeia (as três queixas, um só motivo)

**A. Upload não completa as tasks presas → loop de claims.**
`TorrentUploadController` busca por `find_by_info_hash`; a janela traz só `scrape_stats` → `scrape_tasks == []` → cai no `else` e **cria uma task nova `completed` a cada upload** (os 118 "phantomas" de `d6f3298634b…` com rev=1 e `claimed_at=null`; os 176 de `0d323a3e…`; os 119 de `5c823168…`). As tasks presas em `claimed` (fora da janela) nunca são completadas, expirem o lease de 300 s e voltam a ser claimáveis → o worker re-claima o mesmo `task_id` para sempre. Para infohashes com **menos de 25** stats (`02c84178…`), o upload completa apenas as primeiras por `_id` (4 docs com revs 660–663, `updated_at` idêntico em massa) e deixa as demais em loop — mesmo mecanismo, ponto de corte diferente.

**B. Claim continua "enxergando" as tasks presas → o loop não morre.**
`find_claimable` consulta a **view** `tasks/claimable` (sem limite de 25): pendings e claimed-lease-vencido aparecem normalmente. É o único componente que vê as tasks presas — e quem as mantém vivas. O sort do claim (`created_at` asc) faz as presas **mais antigas** rotacionarem primeiro, explicando a rotação estável de 4/2 ids por infohash nos logs.

**C. Reconciler recria tasks e multiplica `scrape_stats`.**
Com a janela só de stats, o reconciler conclui "não existe task `scrape_torrent`" e **recria** a cada reconciliação (`created=1 deleted=0 kept=25` nos logs). O mesmo vale para o dedup de stats (tasks fora da janela não aparecem → nova task é criada; o prune de duplicatas só age no que a janela revela): 21 dos 25 trackers de `d6f3298634b…` com 2 tasks cada; **15.639 pendings `scrape_stats`** no banco inteiro. Detalhe agravante: os `_id` de `scrape_stats`/trackers incluem `abs(hash(tracker_url))` — hash de string do Python, **randomizado por processo** (`PYTHONHASHSEED`), gerando sufixos numéricos diferentes por réplica/restart e tornando o id não-determinístico entre instâncias.

**D. `GET /torrents/{hash}/tasks` fica cego.**
O endpoint usa a mesma `find_by_info_hash` → devolve só `scrape_stats`. O usuário "não vê a task de scrape_torrent" **exatamente porque o banco tem centenas** — o oposto do aparente.

### 5.4. Por que o upload não é "ACK quebrado do worker"

O protocolo worker→API **não tem endpoint de ACK**: o upload (`POST /worker/torrents`) é o próprio ACK (o handler marca as tasks como `completed`). Os phantomas com `created_at` iguais aos timestamps de sucesso nos logs provam que o upload **chegou** e foi processado — o problema é o que o handler *enxerga* ao completar, não o transporte.

- *continua: seções 6–12*

