# Min-Cost Flow — RHS-Scaling & Orlin's Strongly Polynomial

Implementazione in C++17 e studio sperimentale dei due algoritmi di flusso a costo minimo
presentati in **Orlin, J. B. (1989)** — _"A faster strongly polynomial minimum cost
flow algorithm"_.

Progetto per il corso di **Algorithm Engineering**

---

## Indice

1. [Contesto](#contesto)
2. [Requisiti](#requisiti)
3. [Compilazione](#compilazione)
4. [Esecuzione rapida](#esecuzione-rapida)
5. [Formato di input (DIMACS)](#formato-di-input-dimacs)
6. [Struttura del progetto](#struttura-del-progetto)
7. [Riproduzione degli esperimenti](#riproduzione-degli-esperimenti)
8. [Output e metriche](#output-e-metriche)
9. [Documentazione aggiuntiva](#documentazione-aggiuntiva)
10. [Riferimenti](#riferimenti)

---

## Contesto

Sono implementati **due algoritmi** per il problema del flusso a costo minimo su reti
dirette con capacità (opzionali) sugli archi:

| Algoritmo                     | Complessità (uncapacitata) | Complessità (capacitata)  | Descrizione                                                                                                  |
| ----------------------------- | -------------------------- | ------------------------- | ------------------------------------------------------------------------------------------------------------ |
| **RHS-Scaling**               | `O(n log U · S(n,m))`      | `O((m+n) log U · S(n,m))` | Scaling sui bit di `b(i)`, Dijkstra con costi ridotti, augmentation su cammino minimo.                       |
| **Orlin Strongly Polynomial** | `O(n log n · S(n,m))`      | `O((m+n) log n · S(n,m))` | RHS-Scaling + contrazioni di archi con flusso alto, completa rigenerazione di Δ e fase di espansione finale. |

Le reti capacitate vengono gestite tramite la trasformazione della **Sezione 5** del paper
(nodi ausiliari): ogni arco `(i,j)` con capacità `u_ij` diventa un nodo ausiliario `k` con
`b(k) = −u_ij`, aumentando la rete da `(n, m)` a `(n+m, 2m)`. Il formato di input viene
rilevato automaticamente dal numero di campi per riga `a`.

---

## Requisiti

| Componente        | Versione usata                   | Note                                                                                                                   |
| ----------------- | -------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Compilatore C++17 | `g++ 14.2.0` (MinGW64 via MSYS2) | Compatibile con qualsiasi `g++ ≥ 9`, `clang++ ≥ 10`.                                                                   |
| CMake             | `≥ 3.16`                         |                                                                                                                        |
| Ninja             | qualsiasi                        | Generatore preferito; si può sostituire con `Make` (`-G "Unix Makefiles"`).                                            |
| Python            | `≥ 3.9`                          | Necessario solo per rigenerare istanze e riprodurre i grafici. Pacchetti: `numpy`, `pandas`, `matplotlib`, `networkx`. |

Il codice è **self-contained**: non dipende da librerie esterne (nessun Boost, nessun
LEMON). Usa solo la STL.

---

## Compilazione

```bash
# Configurazione (una tantum)
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release

# Build
cmake --build build
```

L'eseguibile viene prodotto in `build/alg_cpp.exe` (Windows) o `build/alg_cpp` (Linux/Mac).

Per una build di debug con AddressSanitizer + UndefinedBehaviorSanitizer:

```bash
cmake -B build-debug -G Ninja -DCMAKE_BUILD_TYPE=Debug
cmake --build build-debug
```

---

## Esecuzione rapida

Dalla radice del progetto:

```bash
# Output leggibile su un'istanza di prova
./build/alg_cpp.exe tests/test_uncap.min

# Output CSV (con header)
./build/alg_cpp.exe --csv tests/test_uncap.min

# Output CSV senza header (per appending)
./build/alg_cpp.exe --csv --no-header tests/test_uncap.min

# Input da stdin
./build/alg_cpp.exe < tests/test_cap.min
```

Il programma esegue **entrambi** gli algoritmi sulla stessa istanza, confronta i costi
ottimi (devono coincidere) e stampa le metriche di entrambi.

### Istanze di prova incluse

Nella cartella `tests/` sono fornite tre piccole istanze verificabili a mano:

| File                   | Tipo  | Nodi | Archi | Costo ottimo | Note                                           |
| ---------------------- | ----- | ---- | ----- | ------------ | ---------------------------------------------- |
| `tests/test_uncap.min` | uncap | 4    | 5     | **30**       | Diamante sorgente→pozzo, singolo percorso.     |
| `tests/test_cap.min`   | cap   | 4    | 4     | **38**       | Capacità stretta: forza lo split del flusso.   |
| `tests/test_multi.min` | uncap | 5    | 6     | **25**       | Due sorgenti e due pozzi con nodo di transito. |

Le istanze usate per gli esperimenti (molto più grandi) non sono tracciate nel repository
e vanno rigenerate da seed riproducibili — vedi [Riproduzione degli esperimenti](#riproduzione-degli-esperimenti).

---

## Formato di input (DIMACS)

Il formato è il `.min` standard del **DIMACS Network Flow Challenge**:

```
c   commento
p min  <n>  <m>            # n nodi, m archi
n   <id>  <supply>         # supply > 0 = sorgente, < 0 = pozzo
a   <from> <to> <cost>              # arco UNCAPACITATO (3 campi)
a   <from> <to> <low> <cap> <cost>  # arco CAPACITATO   (5 campi)
```

- I nodi sono 1-indexed nel formato DIMACS (convertiti internamente a 0-indexed).
- Il tipo di arco (cap/uncap) è rilevato dal **numero di campi** della riga `a`.
- Per gli archi capacitati si assume `low = 0`.

Esempio minimale (`tests/test1.min`):

```
p min 4 5
n 1 10
n 4 -10
a 1 2 1
a 1 3 2
a 2 3 1
a 2 4 3
a 3 4 1
```

---

## Struttura del progetto

```
alg-cpp/
├── src/                    Sorgenti C++ (≈ 1840 righe, 11 file)
│   ├── main.cpp              Parsing DIMACS + orchestrazione
│   ├── graph.h               Rappresentazione paired-arcs
│   ├── capacitated.h         Trasformazione cap → uncap (Sez. 5)
│   ├── rhs_scaling.*         RHS-Scaling (Sez. 3)
│   ├── orlin.*               Orlin strongly polynomial (Sez. 4)
│   ├── dijkstra.h            4 varianti di Dijkstra
│   ├── maxflow.h             Edmonds-Karp (usato nella fase di espansione)
│   ├── union_find.h          DSU (contrazioni)
│   └── metrics.h             Timer + raccolta metriche
│
├── tools/                     Script Python per benchmark e analisi
│   ├── gen_graph.py             generatore di istanze DIMACS
│   ├── gen_instances.py         griglie sperimentali (exp1–5)
│   ├── run_benchmarks.py        esecuzione automatica + raccolta CSV
│   ├── summarize_results.py     aggregazione su più seed
│   ├── plot_results.py          grafici matplotlib
│   └── compare_nx.py            verifica correttezza vs NetworkX
│
├── tests/                Istanze .min (non tracciate; generare localmente)
│
├── results/              CSV e Markdown dei risultati
│   └── figures/          Grafici (PNG, 300 dpi)
│
├── docs/
│   └── orlin_1989.pdf                  Paper originale
│
├── CMakeLists.txt
└── README.md             (questo file)
```

---

## Riproduzione degli esperimenti

> **I risultati sono già inclusi nel repository.** In [`results/`](results/) sono presenti i CSV
> grezzi, le tabelle aggregate in Markdown e i grafici (PNG 300 dpi) in
> [`results/figures/`](results/figures/): è possibile consultare l'output dei benchmark
> senza dover eseguire alcuno script.

Le istanze di test `.min` **non sono tracciate** nel repository (centinaia di file
facilmente rigenerabili appesantirebbero il repo senza valore aggiunto). Sono
riproducibili **bit-a-bit** dai seed: ogni filename nei CSV di `results/` codifica
`n`, `p`, `U` e il `seed` (es. `n00800_p010_U100M_s8001787.min`), e `gen_graph.py` è
deterministico sul seed.

Per eseguire **tutto** da zero (istanze + benchmark + grafici):

```bash
# 1. Compilare l'eseguibile (se non già fatto)
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build

# 2. Installare le dipendenze Python
pip install -r requirements.txt

# 3. Generare le istanze di tutti gli esperimenti
python tools/gen_instances.py

# 4. Eseguire i benchmark (produce i CSV in results/)
python tools/run_benchmarks.py

# 5. Aggregare in file markdown e generare i grafici
python tools/summarize_results.py
python tools/plot_results.py
```

Per eseguire un singolo esperimento:

```bash
python tools/gen_instances.py   --exp 1
python tools/run_benchmarks.py  --exp 1
python tools/plot_results.py    --exp 1
```

### Descrizione degli esperimenti

| ID       | Obiettivo                                      | Griglia                                                                                                    |
| -------- | ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| **exp1** | Scalabilità su rete uncapacitata               | `n ∈ {50, 100, 200, 400, 800, 1600}` (×2), `p ∈ {0.05, 0.10, 0.15}`, `U ∈ {10², 10⁵, 10⁸}`, 3 seed         |
| **exp2** | Scalabilità su rete capacitata                 | `n ∈ {20, 40, 80, 160}` (×2), `p ∈ {0.05, 0.10, 0.15}`, `U ∈ {10², 10⁵, 10⁸}`, 3 seed                      |
| **exp3** | Impatto della densità a `n` fisso              | uncap: `n=500`, `p ∈ {0.01…0.64}` (×2); cap: `n=50`, `p ∈ {0.04…0.64}` (×2); `U=10⁵` fisso, 3 seed         |
| **exp4** | Impatto di `U` (weakly vs strongly polynomial) | uncap: `n=500, p=0.10`; cap: `n=50, p=0.10`; `U ∈ {10², 10³, …, 10¹¹}` (×10, 10 valori), 3 seed            |
| **exp5** | Overhead della trasformazione cap → uncap      | `n ∈ {10, 20, 40, 80, 160}` (×2), `p ∈ {0.025, 0.05, 0.10}`, `U=10⁵`, stesso grafo in entrambe le modalità |

> **Tempo totale stimato** (CPU moderna, single-thread): ~1 ora per exp1+exp2,
> pochi minuti per exp3, exp4, exp5.

---

## Output e metriche

Esecuzione in modalità CSV (`--csv`) produce una riga per ciascun algoritmo con i
seguenti campi:

| Colonna          | Significato                                                                  |
| ---------------- | ---------------------------------------------------------------------------- |
| `algorithm`      | `RHS-Scaling` \| `Orlin`                                                     |
| `nodes`, `arcs`  | Dimensioni della rete effettivamente risolta (dopo eventuale trasformazione) |
| `U`              | `max\|b(i)\|` iniziale                                                       |
| `feasible`       | `1` se il problema ammette flusso ammissibile, `0` altrimenti                |
| `optimal_cost`   | Costo ottimo (dovrebbe coincidere fra i due algoritmi)                       |
| `time_ns`        | Tempo di esecuzione in nanosecondi                                           |
| `scaling_phases` | Numero di fasi Δ eseguite                                                    |
| `augmentations`  | Numero di cammini aumentanti                                                 |
| `dijkstra_calls` | Numero di chiamate a Dijkstra                                                |
| `arc_scans`      | Archi esaminati complessivamente da Dijkstra                                 |
| `contractions`   | (Solo Orlin) numero di contrazioni eseguite                                  |
| `cost_redefs`    | (Solo Orlin) numero di ridefinizioni dei costi                               |

### Verifica di correttezza

Lo script `tools/compare_nx.py` confronta il costo ottimo con l'implementazione di
riferimento di **NetworkX** (`network_simplex`). Tutte le istanze di test sono state
verificate con questo metodo.

---

## Documentazione aggiuntiva

- **`docs/orlin_1989.pdf`** — paper originale di riferimento.
- **`results/*.md`** — tabelle riassuntive dei risultati sperimentali.
- **`results/figures/*.png`** — grafici.

---

## Riferimenti

> Orlin, J. B. (1989). _A faster strongly polynomial minimum cost flow algorithm_.
> **Operations Research**, 41(2), 338–350.

---

## Autore

**Alessandro Cianfaglione** — _Mat. 296203_
Progetto per il corso di Algorithm Engineering, A.A. 2025/2026.
