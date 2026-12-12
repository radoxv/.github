# Canonical Kickoff Template — `radoxv/*`

Update this file in place after each wave retrospective; never create `-v2` copies.
Render with `python3 industrial_plan/radoxv-ops.py render-kickoff <repo>` so
dependency tags (`v_deps`), surfaces, `vlint` baseline, and the registered
error-code range are resolved live.

---

```markdown
Obiettivo: creare il repository `{{REPO}}` in `/home/luradkiewi/work/repos/radoxv/{{REPO}}` (`radoxv/{{REPO}}`, {{PHASE}} del DAG dell'ecosistema V6: **dipendenze runtime consentite esclusivamente {{ALLOWED_DEPS}}**, 0 cicli).

Il repo è già stato inizializzato dal `v-repo-template` aggiornato (profilo `{{PROFILE}}`, `vlint.toml` `version = 2` con policy `vlint {{VLINT_VERSION}}`, shared CI defaults, `radoxv`, MIT, Sponsor `rad-ox`, git `main` configurato con `Lukasz Radkiewicz <275622300+rad-ox@users.noreply.github.com>`). Sostituisci lo starter `{{REPO}}/counter.v` e rimuovi ogni residuo di template non necessario (`docs/benchmark.md`, `docs/cases.md`, `docs/oss-publishing.md`, `docs/profile-id.txt`, `docs/profile.md`, `docs/ring-pilot.md`, `tools/drift/counter.*`).

### Fonti canoniche da leggere subito (già accessibili via `--add-dir`)
1. `/home/luradkiewi/work/repos/radoxv/industrial_plan/V_API_Standard_v6.md` (Design Standard 0.2: grammatica API, nomi, errori, ownership, leggi)
2. `/home/luradkiewi/work/repos/radoxv/industrial_plan/V_Ecosistema_Industriale_v6_registry.json` e `rad-ox_Architettura_Repository_V6.html` (repository `radoxv/{{REPO}}`, superfici assegnate: {{SURFACES}})
3. `/home/luradkiewi/work/repos/radoxv/industrial_plan/V_Ecosistema_Industriale_v6.html` (schede delle superfici di `{{REPO}}` + sezioni trasversali rilevanti)
4. **Repo di riferimento già pubblicati**:
   - Dipendenze live da riusare (**dogfooding progressivo**: riusa direttamente i tipi/framing/policy pubblici dei layer inferiori invece di duplicarli!): {{REF_REPOS}}
   - Riferimento tooling più fresco (`storage` / `check` / `tasks`): `vlint.toml` `version = 2` (`vlint {{VLINT_VERSION}}`), `.github/workflows/ci.yml` con shared CI defaults (nessun pin hardcoded di `vlint_version`/`vlint_sha256`, **`v_deps` separato da virgole**: `'{{V_DEPS}}'`), `tools/check_docs.py` senza versioni di tool hardcodate in `README.md`.
5. `vlint` (`{{VLINT_VERSION}}`, già installato nel PATH): policy `vlint.toml` `version = 2` (`gc_none = true`, `v_version = "0.5.3"`).

### Vincolo aciclico del DAG & igiene strutturale (dal Giorno 1)
- Dipendenze runtime ammesse: **ESCLUSIVAMENTE** {{ALLOWED_DEPS}} (+ V 0.5.3 `vlib`/OS/C ABI), verificate da `python3 tools/check_imports.py` (vietato `drift_v` e ogni repo di layer superiore/laterale). Verifica che `ci.yml` elenchi in `v_deps` anche eventuali dipendenze transitive richieste dai moduli importati.
- **Root pulita e simmetrica a `storage`/`check`:**
  - Root solo per: `v.mod`, `{{REPO}}.v` (con `pub const version = '0.1.0'` allineata a `v.mod`), `*_test.v`, submoduli (verifica zero collisioni `vlib` con `build-submodule-vlib-conflict`, es. mai `log/` o `io/`), `examples/`, `docs/`, `tools/`, `.drift/`, `.github/`, `Makefile`, `vlint.toml` (`version = 2`), `.v-version`, `README.md`, `AGENTS.md`, `CHANGELOG.md`, `LICENSE`.
  - Usa l'alias canonico `import base.context as bctx` per distinguere il contesto dell'ecosistema da `vlib/context`; altrimenti mantieni il nome naturale del modulo, senza alias inutili come `bclock` per `base.clock`.
  - Tutto il tooling e DRIFT sotto `tools/` (`tools/v-commit`, `tools/drift/{cli-version,revision,bridges/drift_v,tests,run-drift.sh,run-pr-tests.sh}`): mai `bridges/`, `ci/`, `drift_tests/`, `.v-commit`, `.drift-*`, `.v.mod.stop` in root.
  - 100% in inglese, LF-only, zero slop; in `README.md` riferirsi ai pin machine-readable invece di hardcodare versioni di tool; in `CHANGELOG.md` usa intestazioni pulite `## X.Y.Z` (senza data: il timestamp è nel tag Git/GitHub Release); URL GitHub assoluti in `.github/pull_request_template.md`; link a `docs/upstream-v.md`, Countergreen e Assertide in `AGENTS.md`.
{{EXTRA_NOTES}}

### Approccio TOP-DOWN obbligatorio (5 fasi + Plumbline integrato)
1. **Struttura:** definisci layout root/submoduli di `{{REPO}}`, `{{REPO}}.v` (`pub const version = '0.1.0'`), `Makefile` (con `make vet` che copre **tutti** i `.v` inclusi `*_test.v`!), `vlint.toml` (`version = 2`), `.github/workflows/ci.yml` (`v_deps: '{{V_DEPS}}'`, shared `vlint_version` default, `run_tsan: {{RUN_TSAN}}`), `.github/workflows/release.yml`, `tools/check_imports.py`, `tools/check_docs.py`, `tools/package.sh` e perimetro `.drift/`.
   - Usa lo **stesso SHA immutabile a 40 caratteri del commit taggato** per `radoxv/.github/.github/workflows/v-library-ci.yml@<SHA> # v1.0.0` e `radoxv/.github/.github/workflows/v-library-release.yml@<SHA> # v1.0.0`, aggiornandoli insieme: mai `@main`, mai SHA obsoleti o misti.
   - La CI riusa la cache `~/.vmodules` per `v_deps`, con chiave per OS, elenco dipendenze e `.v-version`, anche su Windows. Su Linux esegue `drift check .drift` se esistono `.drift/config.toml` e `tools/drift/cli-version` (`run_drift_check: true` di default).
   - Configura `.github/workflows/release.yml` su push di tag `vX.Y.Z`: chiama `v-library-release.yml` per pubblicare automaticamente la GitHub Release con gli asset verificati e l'attestazione di provenienza SLSA. Segui l'esempio in [Wave Playbook](https://github.com/radoxv/.github/blob/main/docs/wave-playbook.md#shared-ci-and-tagged-releases).
2. **Docs (prima del codice):** `README.md` (con Quick Start compilabile via `make check-docs`), `AGENTS.md`, `CHANGELOG.md`, `docs/{architecture,api-design,ownership-lifetime,laws,contract,testing,governance,evidence,release}.md` e `docs/modules/<mod>.md` per ogni modulo. Dichiarare onestamente i confini delle garanzie.
3. **Interfacce & Contratti (`drift` + `drift-review`):** definisci firme pubbliche V, range codici errore disgiunti assegnato dal registro: **{{ERROR_RANGE}}** (`errors.new_literal(...)`), policy esplicite (`.unset` e zero-value fail-closed; error atomicity), contratti DRIFT `.drift/contracts/*.toml` (con `scope.indirect = "none"` o array esplicito, mai `"unknown"` che blocca `DR-E602`; max 12 casi per contratto; `bind.code`/`scope.code` completo verificato via `drift sweep .drift/contracts --root . --json`, e import qualificati `import {{REPO}}.<submod>` in `tools/drift/tests/`) e leggi matematiche con oracoli indipendenti. **Prima di passare al codice**, esegui review indipendente (`Rev`) e avversaria (`Adv`) su struttura + docs + interfacce e integra tutti i rilievi materiali.
   - Docstring anche su `pub struct` e `pub enum`, non solo su `pub fn`; metodo pubblico `.validate() !` sui `*Config`. Niente campi di input `pub: valid` o `pub: initialized` di tipo `bool`. Per `*_into` usa `(inputs..., mut dst, policy/limits...)`, con nome canonico `dst`.
   - A fine Fase 3 crea un commit locale di struttura, docs e interfacce/contratti già rivisti. Inizia la Fase 4 con working tree pulito: usa lo SHA del commit come base per il diff Countergreen.
4. **Codice, Pre-flight & Countergreen (`vlint` + `drift` gate + `countergreen`):** fai implementare codice, unit/negative/boundary/concurrency test (per `.build` nei test file-backed preferisci `os.mkdir('.build')` o `os.temp_dir()` invece di `os.mkdir_all` che invoca `os.stat` `vlang/v#33522`!), law/model test con seed pinnati ed esempi da `Impl`.
   - **Nota tecnica V 0.5.3 `-gc none` & `-skip-unused`:** isola unwrap di Result scalari stretti / `x := obj.method()!` se provocano `memdup` leak sotto LSan (`vlang/v#33658`); evita metodi con receiver `&T` che restituiscono `!R` contenente puntatori/`voidptr` (promozione heap `memdup` in escape analysis: preferisci ritorno non-Result o helper mut-out); evita `vlib/log` (`vlang/v#33871`), `os.stat` (`vlang/v#33522`), `os.mmap_open` (`vlang/v#33659`) e ridichiarazioni Win32 C già in `vlib` (`vlang/v#33872`). Se importi moduli con campi generici non istanziati dal chiamante (es. `storage.journal` -> `HashMap[u64, int]` sotto `-skip-unused`), verifica la compilazione C in `ext-probe`. Nei test file-backed usa `os.temp_dir()` o `os.mkdir_all` su `.build/...` (checkout CI puliti non pre-creano `.build/`).
   - **Pre-flight locale obbligatorio prima del primo push:** `V_C_ERROR_BUG_REPORT_DISABLED=1 make check` (`check-imports`, `check-docs`, `ext-probe`, `fmt`, `vet` su tutti i file **inclusi `*_test.v`**, `test`, `lsan` **0 leak**, `tsan` **0 race** dove applicabile, `lint` con `vlint {{VLINT_VERSION}}` **0 diagnostiche**, `bridge-provenance`, `drift-check`, `drift-gate`, `drift sweep`) + cross-check veloce `v -os windows -check`.
   - Esegui review finale `Rev` + `Adv` e una passata **`countergreen`** pre-push per integrare eventuali test/assert mancanti e puntare al **verde al primo push su GitHub**.
5. **Release, Hardening & Assertide (`assertide`):** dopo approvazione owner sui contratti DRIFT, verifica CI verde su Linux e Windows, esegui `tools/harden-github-repo.sh --repo radoxv/{{REPO}} --ci-check "ci / ci-gate" --topics "{{TOPICS}}" --discussions`, `make package` + `SHA256SUMS`, verifica evidenze/SHA di chiusura con **`assertide`** (nessun claim stale o fuori scope), pubblica il tag annotato `v0.1.0` e verifica che il workflow automatico abbia pubblicato la GitHub Release e l'attestazione; segnala a fine sessione ogni finding utile per la retrospettiva di wave (bug V/`vlib`, regole `vlint`, gap nei layer inferiori).

### Roster modelli obbligatorio (passa esplicitamente `model` e `reasoning_effort` ai subagent)
- **Anal** (Lead — tu + analisi/architettura/docs/interfacce): `gemini-4-neon`, `reasoning_effort: "xhigh"`
- **Impl** (Implementazione codice e test): `gemini-4-hydrogen`, `reasoning_effort: "medium"`
- **Rev** (Review indipendente): `claude-fable-5.2`, `reasoning_effort: "medium"`
- **Adv** (Review avversaria su edge-case, concurrency/UB/overflow, leak `-gc none`, Design Standard 0.2, falsi verdi): `gpt-6.2-astra`, `reasoning_effort: "high"`

### Vincoli operativi
- In chat italiana usa sempre "slice" (mai "fetta/fette").
- Separa rigorosamente mechanism da policy (zero default nascosti; enum `.unset` e zero-value fail-closed; error atomicity).
- Git: committa sempre come `Lukasz Radkiewicz <275622300+rad-ox@users.noreply.github.com>`, **mai** `DelfinoSimpatico` e **mai** trailer `Co-authored-by: Copilot`. Non eseguire mai `drift approve` al posto dell'owner.
- Procedi spedito attraverso Fase 1 → Fase 2 → Fase 3 (inclusa review `Rev`+`Adv`) fermandoti solo ai veri confini di approvazione utente (approvazione contratti DRIFT o trade-off bloccanti di API pubblica prima della Fase 4). Inizia subito dalla lettura delle fonti e dei repo di riferimento, poi Fase 1 (Struttura).
```
