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

(continua: seções 3–12)
