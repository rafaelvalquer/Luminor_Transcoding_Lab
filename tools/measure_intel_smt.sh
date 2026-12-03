#!/usr/bin/env bash
# Compare the same validated encoder builds on each vCPU and on both siblings.
set -euo pipefail

bin=$(realpath "${1:?matrix bin directory}")
output=$(realpath -m "${2:?new output directory}")
repeats=${3:?number of repetitions}
shift 3
mkdir "$output"

engines=(baseline-lto pitch-parallel-avx2-native-lto pitch-parallel-vl128-native-lto
         pitch-parallel-vl256-native-lto pitch-parallel-bw512-native-lto)
if (($#)); then engines=("$@"); fi
placements=(0 1 0,1)
for engine in "${engines[@]}"; do sha256sum "$bin/lab-$engine"; done > "$output/binaries.sha256"
"$bin/lab-baseline-lto" --info > "$output/topology.json"
cgroup=$(cut -d: -f3 /proc/self/cgroup)
{
    while [[ -n $cgroup ]]; do
        if [[ -r /sys/fs/cgroup$cgroup/cpu.max ]]; then
            printf '%s ' "$cgroup"
            cat "/sys/fs/cgroup$cgroup/cpu.max"
        fi
        cgroup=${cgroup%/*}
    done
} > "$output/cpu.max"
head -n 1 /proc/stat > "$output/cpu-before.txt"

cases=()
for engine in "${engines[@]}"; do
    for placement in "${placements[@]}"; do cases+=("$engine/$placement"); done
done
for ((rep=1; rep<=repeats; ++rep)); do
    for ((i=0; i<${#cases[@]}; ++i)); do
        index=$i
        if ((rep % 2 == 0)); then index=$((${#cases[@]} - i - 1)); fi
        engine=${cases[index]%/*}
        cpus=${cases[index]#*/}
        workers=1
        if [[ $cpus == 0,1 ]]; then workers=2; fi
        trial="$rep-$engine-cpu${cpus/,/-}"
        "$bin/lab-$engine" --backend baseline --mode throughput --direction encode --law pcma \
            --calls "$((200 * workers))" --workers "$workers" --affinity manual --cpus "$cpus" \
            --seconds 2 --warmup 1 --seed 174 > "$output/$trial.jsonl"
    done
    printf '%s/%s complete\n' "$rep" "$repeats"
done

head -n 1 /proc/stat > "$output/cpu-after.txt"
