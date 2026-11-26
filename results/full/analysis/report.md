# Benchmark analysis - grid `full`

Runs: 162; configurations: 81; repetitions per configuration: 2-2; offered load: 200 ops/s; errors in all runs: 19.

Medians over repetitions. Latency is measured from the intended (scheduled) start time, so it includes queueing (open loop). Energy was not measured (no RAPL on the host).
`dispatcher_late` = operations the client released more than 50 ms after their scheduled time (client-side contention; their extra delay is included in the latency).
`bytes_per_write` = engine bytes written in the window / write operations completed; with few writes (read_heavy) background flushing dominates and the value is not a per-operation cost.

## Storage after load

| design | tier | load_s | data_mib | index_mib | total_mib |
|---|---|---|---|---|---|
| embedded | baseline | 2.47 | 9.46 | 6.96 | 16.4 |
| embedded | enterprise | 22.1 | 54.9 | 40.6 | 95.6 |
| embedded | medium | 4.19 | 18.4 | 16.4 | 34.8 |
| normalised | baseline | 3.06 | 12.5 | 4.05 | 16.6 |
| normalised | enterprise | 30.3 | 45.6 | 28.1 | 73.7 |
| normalised | medium | 5.38 | 19.6 | 11.1 | 30.7 |
| referenced | baseline | 1.54 | 7.3 | 7.18 | 14.5 |
| referenced | enterprise | 12.3 | 25.2 | 51.4 | 76.7 |
| referenced | medium | 4.14 | 10.9 | 17.6 | 28.5 |

## Tier `baseline`

| mix | clients | design | throughput | p50_ms | p99_ms | p99_9_ms | bytes_per_write | cpu_pct_mean | dispatcher_late | reps |
|---|---|---|---|---|---|---|---|---|---|---|
| balanced | 8 | normalised | 199 | 2.04 | 84.8 | 161 | 15,987 | 22.4 | 18.5 | 2 |
| balanced | 8 | referenced | 197 | 8.73 | 454 | 923 | 4,094 | 71.3 | 0 | 2 |
| balanced | 8 | embedded | 199 | 2.38 | 28.7 | 59.2 | 2,284 | 36 | 0 | 2 |
| balanced | 32 | normalised | 201 | 2.28 | 29.9 | 90.6 | 19,140 | 28.8 | 4.5 | 2 |
| balanced | 32 | referenced | 200 | 12.7 | 466 | 1,859 | 3,927 | 71.8 | 0 | 2 |
| balanced | 32 | embedded | 201 | 2.51 | 37.9 | 65.5 | 9,179 | 41.6 | 0 | 2 |
| balanced | 128 | normalised | 194 | 2.21 | 29.7 | 72.2 | 14,408 | 29.2 | 296 | 2 |
| balanced | 128 | referenced | 192 | 140 | 4,346 | 12,599 | 4,704 | 93.5 | 2 | 2 |
| balanced | 128 | embedded | 194 | 2.39 | 32 | 61.4 | 7,433 | 37.9 | 0 | 2 |
| read_heavy | 8 | normalised | 199 | 1.29 | 7.02 | 15.2 | 50,680 | 14.8 | 0 | 2 |
| read_heavy | 8 | referenced | 199 | 1.96 | 36.1 | 78 | 726 | 42.5 | 1.5 | 2 |
| read_heavy | 8 | embedded | 199 | 1.13 | 14.9 | 37.7 | 11,998 | 25.6 | 0 | 2 |
| read_heavy | 32 | normalised | 201 | 1.26 | 5.25 | 29.5 | 63,754 | 13.7 | 1 | 2 |
| read_heavy | 32 | referenced | 201 | 1.95 | 26.4 | 50.8 | 729 | 38.6 | 0 | 2 |
| read_heavy | 32 | embedded | 201 | 1.14 | 14.2 | 31.7 | 870 | 25.8 | 0 | 2 |
| read_heavy | 128 | normalised | 194 | 1.32 | 7.39 | 35.7 | 58,166 | 14.4 | 251 | 2 |
| read_heavy | 128 | referenced | 194 | 1.95 | 35.7 | 69.9 | 12,827 | 38.8 | 0 | 2 |
| read_heavy | 128 | embedded | 194 | 1.19 | 16.9 | 35.5 | 20,902 | 27.1 | 0 | 2 |
| write_heavy | 8 | normalised | 199 | 2.78 | 11.3 | 45 | 5,992 | 28.9 | 2.5 | 2 |
| write_heavy | 8 | referenced | 199 | 11 | 576 | 957 | 4,950 | 72.2 | 0.5 | 2 |
| write_heavy | 8 | embedded | 199 | 3.76 | 70.5 | 153 | 11,217 | 46.6 | 11 | 2 |
| write_heavy | 32 | normalised | 201 | 2.94 | 13.1 | 50 | 3,343 | 29.2 | 0.5 | 2 |
| write_heavy | 32 | referenced | 162 | 2,221 | 5,226 | 14,897 | 7,114 | 96.8 | 4.5 | 2 |
| write_heavy | 32 | embedded | 201 | 3.82 | 51.9 | 107 | 14,733 | 50.1 | 0 | 2 |
| write_heavy | 128 | normalised | 194 | 2.99 | 25.1 | 114 | 6,014 | 36 | 242 | 2 |
| write_heavy | 128 | referenced | 192 | 97.9 | 3,055 | 9,240 | 3,837 | 75.8 | 0.5 | 2 |
| write_heavy | 128 | embedded | 194 | 3.43 | 37.4 | 56.9 | 3,626 | 42.2 | 0 | 2 |

## Tier `enterprise`

| mix | clients | design | throughput | p50_ms | p99_ms | p99_9_ms | bytes_per_write | cpu_pct_mean | dispatcher_late | reps |
|---|---|---|---|---|---|---|---|---|---|---|
| balanced | 8 | normalised | 199 | 5.64 | 28.4 | 42.6 | 32,983 | 25.6 | 0 | 2 |
| balanced | 8 | referenced | 93.2 | 13,705 | 29,123 | 32,874 | 83,346 | 93.8 | 2.5 | 2 |
| balanced | 8 | embedded | 199 | 5.18 | 119 | 191 | 41,107 | 54.8 | 0 | 2 |
| balanced | 32 | normalised | 201 | 10.1 | 225 | 281 | 34,922 | 40.3 | 39 | 2 |
| balanced | 32 | referenced | 132 | 8,024 | 16,704 | 34,537 | 54,313 | 90.8 | 6 | 2 |
| balanced | 32 | embedded | 201 | 4.75 | 73.7 | 163 | 32,338 | 48.3 | 0 | 2 |
| balanced | 128 | normalised | 194 | 12.1 | 240 | 459 | 37,748 | 44.5 | 188 | 2 |
| balanced | 128 | referenced | 164 | 1,262 | 12,331 | 47,448 | 27,705 | 88.2 | 19 | 2 |
| balanced | 128 | embedded | 194 | 4.94 | 164 | 336 | 54,409 | 57 | 0 | 2 |
| read_heavy | 8 | normalised | 199 | 1.75 | 12 | 16 | 89,405 | 12.2 | 0 | 2 |
| read_heavy | 8 | referenced | 199 | 2.79 | 39 | 92.5 | 65,520 | 40 | 0 | 2 |
| read_heavy | 8 | embedded | 199 | 2.96 | 24.5 | 51.8 | 13,428 | 32.1 | 0 | 2 |
| read_heavy | 32 | normalised | 201 | 1.68 | 12.4 | 16.2 | 84,321 | 12.6 | 0 | 2 |
| read_heavy | 32 | referenced | 201 | 2.81 | 50.1 | 138 | 13,254 | 40.2 | 0 | 2 |
| read_heavy | 32 | embedded | 201 | 2.89 | 22.6 | 44.2 | 36,555 | 31.7 | 0 | 2 |
| read_heavy | 128 | normalised | 194 | 1.76 | 12.4 | 17.2 | 89,423 | 12.2 | 138 | 2 |
| read_heavy | 128 | referenced | 194 | 2.99 | 44.2 | 88 | 13,079 | 42.8 | 0 | 2 |
| read_heavy | 128 | embedded | 194 | 2.96 | 24.1 | 54.9 | 26,368 | 32.1 | 0 | 2 |
| write_heavy | 8 | normalised | 199 | 8 | 54.8 | 104 | 22,336 | 37.9 | 0 | 2 |
| write_heavy | 8 | referenced | 47.5 | 26,202 | 43,966 | 49,955 | 207,164 | 90.8 | 4.5 | 2 |
| write_heavy | 8 | embedded | 199 | 69 | 987 | 1,057 | 31,626 | 80.7 | 0 | 2 |
| write_heavy | 32 | normalised | 201 | 8.26 | 199 | 298 | 25,511 | 44.5 | 38 | 2 |
| write_heavy | 32 | referenced | 81.9 | 15,458 | 32,219 | 65,307 | 93,693 | 90.3 | 4.5 | 2 |
| write_heavy | 32 | embedded | 187 | 47.4 | 1,476 | 1,658 | 59,909 | 81.4 | 0 | 2 |
| write_heavy | 128 | normalised | 194 | 8.49 | 657 | 1,195 | 20,429 | 50.1 | 254 | 2 |
| write_heavy | 128 | referenced | 129 | 8,811 | 29,797 | 72,810 | 56,243 | 91.1 | 30.5 | 2 |
| write_heavy | 128 | embedded | 194 | 151 | 1,316 | 3,098 | 54,392 | 89.5 | 0 | 2 |

## Tier `medium`

| mix | clients | design | throughput | p50_ms | p99_ms | p99_9_ms | bytes_per_write | cpu_pct_mean | dispatcher_late | reps |
|---|---|---|---|---|---|---|---|---|---|---|
| balanced | 8 | normalised | 199 | 2.34 | 25.6 | 42.9 | 25,726 | 28.9 | 0 | 2 |
| balanced | 8 | referenced | 191 | 206 | 1,162 | 2,078 | 8,599 | 73.2 | 0 | 2 |
| balanced | 8 | embedded | 199 | 2.4 | 31.6 | 51.1 | 11,478 | 38.3 | 0 | 2 |
| balanced | 32 | normalised | 201 | 2.18 | 31.9 | 68.6 | 23,198 | 30.6 | 8 | 2 |
| balanced | 32 | referenced | 198 | 13.6 | 522 | 2,224 | 9,476 | 79.2 | 12 | 2 |
| balanced | 32 | embedded | 201 | 2.41 | 36.5 | 69 | 14,640 | 41.4 | 1.5 | 2 |
| balanced | 128 | normalised | 194 | 2.25 | 30.2 | 89.9 | 22,186 | 30.6 | 272 | 2 |
| balanced | 128 | referenced | 191 | 102 | 5,535 | 17,158 | 14,861 | 96.1 | 0 | 2 |
| balanced | 128 | embedded | 194 | 2.54 | 38.3 | 77.7 | 14,030 | 39.1 | 0.5 | 2 |
| read_heavy | 8 | normalised | 199 | 1.19 | 30.2 | 66.1 | 69,112 | 13.9 | 0 | 2 |
| read_heavy | 8 | referenced | 199 | 2.01 | 32.9 | 71.5 | 18,410 | 42.7 | 0.5 | 2 |
| read_heavy | 8 | embedded | 199 | 1.2 | 16.8 | 30.4 | 15,185 | 28 | 0 | 2 |
| read_heavy | 32 | normalised | 201 | 1.19 | 6.31 | 33.7 | 75,529 | 13.8 | 0.5 | 2 |
| read_heavy | 32 | referenced | 201 | 2.09 | 46.5 | 120 | 21,026 | 45.6 | 0 | 2 |
| read_heavy | 32 | embedded | 201 | 1.12 | 11.4 | 33.4 | 960 | 26.1 | 0 | 2 |
| read_heavy | 128 | normalised | 194 | 1.2 | 7.08 | 28.4 | 65,721 | 13.8 | 258 | 2 |
| read_heavy | 128 | referenced | 194 | 2.08 | 34.3 | 64.3 | 765 | 42.5 | 0 | 2 |
| read_heavy | 128 | embedded | 194 | 1.13 | 23.8 | 108 | 28,447 | 26.4 | 4.5 | 2 |
| write_heavy | 8 | normalised | 199 | 2.95 | 21.3 | 88.3 | 14,498 | 33.4 | 0 | 2 |
| write_heavy | 8 | referenced | 131 | 5,726 | 9,200 | 14,082 | 33,888 | 95.5 | 0.5 | 2 |
| write_heavy | 8 | embedded | 199 | 3.47 | 42.5 | 71.5 | 18,322 | 46.6 | 0 | 2 |
| write_heavy | 32 | normalised | 201 | 3.01 | 31.8 | 104 | 13,216 | 35.7 | 1.5 | 2 |
| write_heavy | 32 | referenced | 200 | 41.7 | 798 | 7,103 | 12,292 | 80.8 | 0 | 2 |
| write_heavy | 32 | embedded | 201 | 3.61 | 57.4 | 121 | 25,551 | 51.6 | 0 | 2 |
| write_heavy | 128 | normalised | 194 | 2.83 | 14.2 | 53 | 13,320 | 30.1 | 230 | 2 |
| write_heavy | 128 | referenced | 178 | 227 | 7,807 | 16,442 | 11,861 | 86.3 | 2.5 | 2 |
| write_heavy | 128 | embedded | 194 | 3.62 | 46.4 | 70.1 | 16,887 | 47.7 | 0 | 2 |

## Pairwise comparisons pooled over client counts (Dunn-Holm, Cliff's delta)

Positive delta: first design has the larger value (for latency: slower).

| tier | mix | metric | a | b | z | p_holm | cliffs_delta | effect |
|---|---|---|---|---|---|---|---|---|
| baseline | balanced | p50_ms | normalised | referenced | -3.89 | 3.0e-04 | -1 | large |
| baseline | balanced | p50_ms | normalised | embedded | -1.95 | 0.103 | -1 | large |
| baseline | balanced | p50_ms | referenced | embedded | 1.95 | 0.103 | 1 | large |
| baseline | balanced | p99_ms | normalised | referenced | -2.97 | 0.00882 | -0.944 | large |
| baseline | balanced | p99_ms | normalised | embedded | -0.27 | 0.787 | -0.167 | small |
| baseline | balanced | p99_ms | referenced | embedded | 2.7 | 0.0137 | 1 | large |
| baseline | balanced | bytes_per_write | normalised | referenced | 3.35 | 0.0024 | 1 | large |
| baseline | balanced | bytes_per_write | normalised | embedded | 2.49 | 0.0257 | 1 | large |
| baseline | balanced | bytes_per_write | referenced | embedded | -0.865 | 0.387 | -0.444 | medium |
| baseline | read_heavy | p50_ms | normalised | referenced | -1.95 | 0.103 | -1 | large |
| baseline | read_heavy | p50_ms | normalised | embedded | 1.95 | 0.103 | 1 | large |
| baseline | read_heavy | p50_ms | referenced | embedded | 3.89 | 3.0e-04 | 1 | large |
| baseline | read_heavy | p99_ms | normalised | referenced | -3.89 | 3.0e-04 | -1 | large |
| baseline | read_heavy | p99_ms | normalised | embedded | -1.95 | 0.103 | -1 | large |
| baseline | read_heavy | p99_ms | referenced | embedded | 1.95 | 0.103 | 1 | large |
| baseline | read_heavy | bytes_per_write | normalised | referenced | 3.62 | 8.7e-04 | 1 | large |
| baseline | read_heavy | bytes_per_write | normalised | embedded | 2.22 | 0.0532 | 1 | large |
| baseline | read_heavy | bytes_per_write | referenced | embedded | -1.41 | 0.16 | -0.722 | large |
| baseline | write_heavy | p50_ms | normalised | referenced | -3.9 | 2.9e-04 | -1 | large |
| baseline | write_heavy | p50_ms | normalised | embedded | -1.95 | 0.103 | -1 | large |
| baseline | write_heavy | p50_ms | referenced | embedded | 1.95 | 0.103 | 1 | large |
| baseline | write_heavy | p99_ms | normalised | referenced | -3.84 | 3.7e-04 | -1 | large |
| baseline | write_heavy | p99_ms | normalised | embedded | -2 | 0.0908 | -1 | large |
| baseline | write_heavy | p99_ms | referenced | embedded | 1.84 | 0.0908 | 0.944 | large |
| baseline | write_heavy | bytes_per_write | normalised | referenced | 0.0541 | 0.957 | 0 | negligible |
| baseline | write_heavy | bytes_per_write | normalised | embedded | -1.35 | 0.479 | -0.444 | medium |
| baseline | write_heavy | bytes_per_write | referenced | embedded | -1.41 | 0.479 | -0.5 | large |
| enterprise | balanced | p50_ms | normalised | referenced | -2.27 | 0.0463 | -1 | large |
| enterprise | balanced | p50_ms | normalised | embedded | 1.3 | 0.194 | 0.667 | large |
| enterprise | balanced | p50_ms | referenced | embedded | 3.57 | 0.00108 | 1 | large |
| enterprise | balanced | p99_ms | normalised | referenced | -3.03 | 0.00738 | -1 | large |
| enterprise | balanced | p99_ms | normalised | embedded | -0.216 | 0.829 | -0.111 | negligible |
| enterprise | balanced | p99_ms | referenced | embedded | 2.81 | 0.00985 | 1 | large |
| enterprise | balanced | bytes_per_write | normalised | referenced | -0.162 | 1 | -0.0556 | negligible |
| enterprise | balanced | bytes_per_write | normalised | embedded | -0.649 | 1 | -0.222 | small |
| enterprise | balanced | bytes_per_write | referenced | embedded | -0.487 | 1 | -0.167 | small |
| enterprise | read_heavy | p50_ms | normalised | referenced | -2.27 | 0.0463 | -1 | large |
| enterprise | read_heavy | p50_ms | normalised | embedded | -3.57 | 0.00108 | -1 | large |
| enterprise | read_heavy | p50_ms | referenced | embedded | -1.3 | 0.194 | -0.667 | large |
| enterprise | read_heavy | p99_ms | normalised | referenced | -3.9 | 2.9e-04 | -1 | large |
| enterprise | read_heavy | p99_ms | normalised | embedded | -1.95 | 0.103 | -1 | large |
| enterprise | read_heavy | p99_ms | referenced | embedded | 1.95 | 0.103 | 1 | large |
| enterprise | read_heavy | bytes_per_write | normalised | referenced | 2.6 | 0.0189 | 0.944 | large |
| enterprise | read_heavy | bytes_per_write | normalised | embedded | 2.92 | 0.0105 | 0.944 | large |
| enterprise | read_heavy | bytes_per_write | referenced | embedded | 0.324 | 0.746 | 0.167 | small |
| enterprise | write_heavy | p50_ms | normalised | referenced | -3.84 | 3.7e-04 | -1 | large |
| enterprise | write_heavy | p50_ms | normalised | embedded | -2 | 0.0908 | -1 | large |
| enterprise | write_heavy | p50_ms | referenced | embedded | 1.84 | 0.0908 | 0.944 | large |
| enterprise | write_heavy | p99_ms | normalised | referenced | -3.73 | 5.7e-04 | -1 | large |
| enterprise | write_heavy | p99_ms | normalised | embedded | -1.62 | 0.105 | -0.833 | large |
| enterprise | write_heavy | p99_ms | referenced | embedded | 2.11 | 0.0699 | 1 | large |
| enterprise | write_heavy | bytes_per_write | normalised | referenced | -3.03 | 0.00738 | -0.778 | large |
| enterprise | write_heavy | bytes_per_write | normalised | embedded | -2.16 | 0.0611 | -1 | large |
| enterprise | write_heavy | bytes_per_write | referenced | embedded | 0.865 | 0.387 | 0.556 | large |
| medium | balanced | p50_ms | normalised | referenced | -3.57 | 0.00108 | -1 | large |
| medium | balanced | p50_ms | normalised | embedded | -1.3 | 0.194 | -0.667 | large |
| medium | balanced | p50_ms | referenced | embedded | 2.27 | 0.0463 | 1 | large |
| medium | balanced | p99_ms | normalised | referenced | -3.19 | 0.00426 | -1 | large |
| medium | balanced | p99_ms | normalised | embedded | -0.541 | 0.589 | -0.278 | small |
| medium | balanced | p99_ms | referenced | embedded | 2.65 | 0.0161 | 1 | large |
| medium | balanced | bytes_per_write | normalised | referenced | 3.24 | 0.00353 | 1 | large |
| medium | balanced | bytes_per_write | normalised | embedded | 2.6 | 0.0189 | 1 | large |
| medium | balanced | bytes_per_write | referenced | embedded | -0.649 | 0.516 | -0.333 | medium |
| medium | read_heavy | p50_ms | normalised | referenced | -2.27 | 0.0463 | -1 | large |
| medium | read_heavy | p50_ms | normalised | embedded | 1.3 | 0.194 | 0.667 | large |
| medium | read_heavy | p50_ms | referenced | embedded | 3.57 | 0.00108 | 1 | large |
| medium | read_heavy | p99_ms | normalised | referenced | -2.87 | 0.0125 | -0.667 | large |
| medium | read_heavy | p99_ms | normalised | embedded | -1.03 | 0.304 | -0.667 | large |
| medium | read_heavy | p99_ms | referenced | embedded | 1.84 | 0.132 | 0.944 | large |
| medium | read_heavy | bytes_per_write | normalised | referenced | 3.14 | 0.00513 | 1 | large |
| medium | read_heavy | bytes_per_write | normalised | embedded | 2.7 | 0.0137 | 1 | large |
| medium | read_heavy | bytes_per_write | referenced | embedded | -0.433 | 0.665 | -0.222 | small |
| medium | write_heavy | p50_ms | normalised | referenced | -3.89 | 3.0e-04 | -1 | large |
| medium | write_heavy | p50_ms | normalised | embedded | -1.95 | 0.103 | -1 | large |
| medium | write_heavy | p50_ms | referenced | embedded | 1.95 | 0.103 | 1 | large |
| medium | write_heavy | p99_ms | normalised | referenced | -3.84 | 3.7e-04 | -1 | large |
| medium | write_heavy | p99_ms | normalised | embedded | -1.84 | 0.0908 | -0.944 | large |
| medium | write_heavy | p99_ms | referenced | embedded | 2 | 0.0908 | 1 | large |
| medium | write_heavy | bytes_per_write | normalised | referenced | -0.703 | 1 | -0.222 | small |
| medium | write_heavy | bytes_per_write | normalised | embedded | -0.919 | 1 | -0.333 | medium |
| medium | write_heavy | bytes_per_write | referenced | embedded | -0.216 | 1 | -0.0556 | negligible |

## Per-operation service time (median of per-run p50, ms; all mixes and client counts)

Service time = completion - actual start (excludes queueing in the client).

| tier | op | normalised | referenced | embedded |
|---|---|---|---|---|
| baseline | cancel_order | 1.51 | 2.89 | 2.16 |
| baseline | order_history | 1.19 | 2.66 | 1.07 |
| baseline | place_order | 3.06 | 6.15 | 3.71 |
| baseline | price_update | 3.79 | 13.5 | 4.48 |
| baseline | read_order | 0.975 | 1.89 | 0.819 |
| baseline | top_sellers | 22.4 | 310 | 17.2 |
| baseline | update_order | 2.75 | 6.95 | 2.46 |
| enterprise | cancel_order | 7.28 | 6.32 | 5.07 |
| enterprise | order_history | 1.59 | 4.23 | 2.46 |
| enterprise | place_order | 10.4 | 15.4 | 8.88 |
| enterprise | price_update | 11.7 | 94.9 | 10.4 |
| enterprise | read_order | 1.44 | 3.5 | 2.19 |
| enterprise | top_sellers | 28.7 | 1,154 | 20.1 |
| enterprise | update_order | 9.42 | 30.6 | 5.15 |
| medium | cancel_order | 1.56 | 3.46 | 2.26 |
| medium | order_history | 1.14 | 3.12 | 1.04 |
| medium | place_order | 3.01 | 7.73 | 3.7 |
| medium | price_update | 3.82 | 23.5 | 4.81 |
| medium | read_order | 0.936 | 2.29 | 0.81 |
| medium | top_sellers | 28.2 | 397 | 17.4 |
| medium | update_order | 2.68 | 8.34 | 2.45 |

## Kruskal-Wallis (pooled over client counts)

| tier | mix | metric | kw_H | kw_p |
|---|---|---|---|---|
| baseline | balanced | p50_ms | 15.2 | 5.1e-04 |
| baseline | balanced | p99_ms | 10.8 | 0.00447 |
| baseline | balanced | p99_9_ms | 11.6 | 0.0031 |
| baseline | balanced | bytes_per_write | 12.1 | 0.00234 |
| baseline | balanced | cpu_pct_mean | 15.2 | 5.1e-04 |
| baseline | read_heavy | p50_ms | 15.2 | 5.1e-04 |
| baseline | read_heavy | p99_ms | 15.2 | 5.1e-04 |
| baseline | read_heavy | p99_9_ms | 9.4 | 0.00908 |
| baseline | read_heavy | bytes_per_write | 13.3 | 0.00127 |
| baseline | read_heavy | cpu_pct_mean | 15.2 | 4.9e-04 |
| baseline | write_heavy | p50_ms | 15.2 | 5.1e-04 |
| baseline | write_heavy | p99_ms | 14.7 | 6.3e-04 |
| baseline | write_heavy | p99_9_ms | 11.4 | 0.00334 |
| baseline | write_heavy | bytes_per_write | 2.54 | 0.281 |
| baseline | write_heavy | cpu_pct_mean | 15.2 | 5.1e-04 |
| enterprise | balanced | p50_ms | 13.1 | 0.00146 |
| enterprise | balanced | p99_ms | 11.4 | 0.00332 |
| enterprise | balanced | p99_9_ms | 11.4 | 0.00338 |
| enterprise | balanced | bytes_per_write | 0.456 | 0.796 |
| enterprise | balanced | cpu_pct_mean | 13.7 | 0.00107 |
| enterprise | read_heavy | p50_ms | 13.1 | 0.00146 |
| enterprise | read_heavy | p99_ms | 15.2 | 5.1e-04 |
| enterprise | read_heavy | p99_9_ms | 15.2 | 5.1e-04 |
| enterprise | read_heavy | bytes_per_write | 10.2 | 0.00596 |
| enterprise | read_heavy | cpu_pct_mean | 15.2 | 5.1e-04 |
| enterprise | write_heavy | p50_ms | 14.7 | 6.3e-04 |
| enterprise | write_heavy | p99_ms | 14 | 9.1e-04 |
| enterprise | write_heavy | p99_9_ms | 13.7 | 0.00108 |
| enterprise | write_heavy | bytes_per_write | 9.73 | 0.00771 |
| enterprise | write_heavy | cpu_pct_mean | 13.1 | 0.00146 |
| medium | balanced | p50_ms | 13.1 | 0.00146 |
| medium | balanced | p99_ms | 11.7 | 0.00294 |
| medium | balanced | p99_9_ms | 11.4 | 0.00332 |
| medium | balanced | bytes_per_write | 11.8 | 0.00275 |
| medium | balanced | cpu_pct_mean | 14.4 | 7.6e-04 |
| medium | read_heavy | p50_ms | 13.1 | 0.00146 |
| medium | read_heavy | p99_ms | 8.43 | 0.0148 |
| medium | read_heavy | p99_9_ms | 5.13 | 0.0767 |
| medium | read_heavy | bytes_per_write | 11.6 | 0.0031 |
| medium | read_heavy | cpu_pct_mean | 15.2 | 5.0e-04 |
| medium | write_heavy | p50_ms | 15.2 | 5.1e-04 |
| medium | write_heavy | p99_ms | 14.7 | 6.3e-04 |
| medium | write_heavy | p99_9_ms | 11.6 | 0.0031 |
| medium | write_heavy | bytes_per_write | 0.924 | 0.63 |
| medium | write_heavy | cpu_pct_mean | 15.2 | 5.1e-04 |
