# Sports Research RAG and Feed Crawler

**Status:** Local/private research increment. The crawler only fetches administrator-registered RSS/Atom feeds whose terms are recorded and marked approved.

## What this increment provides

- Generic sport slugs and an `all` scope so the research catalog is not hard-coded to cricket and football.
- Competition, season, language, and entity metadata (for example `player:player-123`, `team:club-abc`, or `tournament:league-2026`) on each research document.
- Indexed metadata filters in retrieval, including sport, competition, and entity.
- Admin-only feed registration, approval/disable review, manual crawl enqueueing, and listing of fetch status.
- Periodic scheduling of due, approved source feeds through the durable background-job queue.
- RSS/Atom summary ingestion with canonical citations, publication/fetch times, ETag/Last-Modified handling, content deduplication, and provenance.
- HTTPS-only, public-address DNS checks, no redirects, a same-host feed/article rule, robots.txt checks, per-host delays, response-size/item limits, and entity/XML declaration rejection.
- Feed excerpts only (`metadata_only`); no full article body is fetched or copied. LLM answers still use retrieved excerpts and citations under the existing as-of cutoff.

## Configure a source

Use an authenticated administrator session. First register the feed as pending; record the publisher's terms URL and the intended sport/competition/entity scope.

```json
POST /api/v1/research/sources
{
  "source_name": "Example official tournament feed",
  "feed_url": "https://sports.example.org/competition/news.xml",
  "terms_url": "https://sports.example.org/terms",
  "sport_scope": "football",
  "competition_key": "example-league",
  "season_key": "2026",
  "language": "en",
  "entities": [
    {"entity_type": "tournament", "entity_key": "example-league"},
    {"entity_type": "team", "entity_key": "club-abc"}
  ],
  "crawl_interval_seconds": 3600,
  "reuse_policy": "metadata_only"
}
```

After rights/terms review, approve the source and enable it:

```json
POST /api/v1/research/sources/{source_id}/review
{"license_status": "approved", "enabled": true}
```

Then enqueue an initial fetch:

```text
POST /api/v1/research/sources/{source_id}/crawl
```

The background worker fetches due sources. The first request can take the source's RSS/Atom summaries and stores them as source-cited RAG documents. The crawler skips entries pointing to another hostname and skips items with too little excerpt text. Search and grounded-answer APIs accept filters such as:

```json
POST /api/v1/research/search
{
  "query": "injury and lineup update",
  "sport": "football",
  "competition_key": "example-league",
  "entity_type": "player",
  "entity_key": "player-123",
  "as_of": "2026-12-13T12:00:00Z",
  "limit": 8
}
```

`sport` is a normalized slug or `all`; entity types are open vocabulary and use stable application IDs where available. `all`-scope documents can participate in sport-filtered search. `license_status=blocked` documents are excluded from retrieval.

## Worker and storage

Apply database migrations through the existing Alembic process, including `0015_research_source_catalog`. Run `python -m app.worker` as a separate backend process. `RESEARCH_POLL_SECONDS` controls how often the worker discovers due sources; each feed's interval is independently enforced. The existing `RESEARCH_FEED_URL` normalized-feed integration remains available.

The current vector implementation uses optional local Ollama embeddings stored in PostgreSQL JSON text and a bounded in-process retrieval scan. It is suitable for local validation and a small research corpus; it is not a billion-user vector/search architecture. Before public scale, move retrieval to a dedicated vector/lexical index, add queue leasing/concurrency limits and regional retention policies, evaluate recall/citation quality, and capacity-test ingestion and query paths.

## Coverage policy and remaining work

“Every sport, tournament, and player” is an expansion goal, not a claim that a crawler can guarantee full web coverage. The internet has no complete sports index; sources may be incomplete, paywalled, restricted by robots/terms, delayed, or inaccurate. This implementation discovers documents only from the feeds administrators register. It never bypasses access controls, scrapes arbitrary search results, or treats retrieved text as verified structured match state.

Next work:

1. Create a reviewed source inventory by region, sport, tournament, language, and data type. Record evidence of rights, permitted retention, attribution and update frequency for every source.
2. Add approved search/feed discovery connectors (for example, a licensed search API and sports-data provider APIs) with quotas, pagination and source deduplication. Never use search-engine result scraping as a substitute for an API.
3. Add provider-specific match/player identifiers and entity resolution so aliases, transfers, transliterations, and duplicate names resolve to canonical entities.
4. Extract structured claims into the existing evidence review workflow; do not infer scores or stats from article text when official data is available. Keep conflicting claims quarantined.
5. Add per-source freshness/coverage dashboard, crawl backpressure, dead-letter/retry visibility and operator controls.
6. Evaluate retrieval recall, citation correctness, temporal leakage, language quality, source conflicts and abstention for each sport/competition before using results in predictions.
7. Configure only sources with owner-reviewed terms; source-list expansion needs product/legal/data review.

Until these gates pass, RAG is a cited research aid and does not change model probabilities by itself. All forecasts remain restricted to private/local validation for 2–3 months before any public release decision.
