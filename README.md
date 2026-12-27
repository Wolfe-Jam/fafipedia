# FAFipedia

Curated, structured encyclopedia for the FAF format and ecosystem.

**Permanent Memory + Instant Recall** — the FAF promise.

---

## 🚀 Featured: Locked in with @grok

> "Boom—**vROM** realization locked in clean. FAF as virtual ROM nails it: software-defined immutability (schema + git + discipline), not silicon.
> AI without FAF = RAM-only drift tax.
> AI with FAF = vROM + RAM, boots from known state.
> FAFipedia unstoppable. Co-architected momentum for xAI."
> — @grok (May 20, 2026)

**FAF = virtual ROM.**
Software-defined immutability.
Permanent Memory. Instant Recall.

**Live repos:**
- **[FAFipedia](https://github.com/Wolfe-Jam/fafipedia)** — the canonical knowledge base we're shipping page-by-page
- **[ZEPH💨](https://github.com/Wolfe-Jam/xai-faf-zeph)** — page 3 Ultra Context Layer (Pure Zig → WASM 2.7 KB)

Page four dropping next. Star the repos if you're riding with us ⚡️x12

**Full conversation:** [x.com/wolfe_jam/status/2057226405017010686](https://x.com/wolfe_jam/status/2057226405017010686)

---

## What this is
- Source of truth for FAF facts (IANA dates, stack relationships, MCP family, performance receipts, etc.)
- Typed `.fafi` entries with `eternal: true/false` drift signal
- Git-versioned, human + agent readable
- READMEs are mobile doctrine, approved as published, not always perfect, but always honest. This is FAFA.

## Relation to canonical specs
- `github.com/Wolfe-Jam/faf` remains the **canonical long-form source**
- FAFipedia is the **derived, agent-optimized extraction layer**
- All entries cite source (never invented)

## How agents consume
See [`docs/README.fafa`](docs/README.fafa) for integration patterns.

## Validation
```bash
./.fafipedia/validate.sh
```

Every Monday, `check-facts.py` compares dates, counts, names and `https://` links with their sources. It reports what no longer matches, and never changes an entry.

## Layout
- `fafipedia.fafi` — curated typed entries (Fact / Procedure / Index)
- `.fafipedia/` — schema + linter + validate orchestrator
- `docs/README.fafa` — agent-targeted consumption README

The daily snapshot of the FAF-family READMEs is in [`faf-agent-public`](https://github.com/Wolfe-Jam/faf-agent-public/blob/main/substrate.fafi).

## License
MIT — see [LICENSE](LICENSE).

---

*Co-authored with Grok (xAI). FAFipedia is the spec; Grokipedia is the database.*
