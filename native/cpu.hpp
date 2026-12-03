#pragma once

#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <ostream>
#include <set>
#include <stdexcept>
#include <string>
#include <thread>
#include <tuple>
#include <utility>
#include <vector>

#if defined(_MSC_VER)
#include <intrin.h>
#elif defined(__i386__) || defined(__x86_64__)
#include <cpuid.h>
#endif
#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(__linux__)
#include <sched.h>
#endif

inline bool has_avx2() {
#if defined(_MSC_VER) && (defined(_M_X64) || defined(_M_IX86))
    int registers[4];
    __cpuid(registers, 0);
    if (registers[0] < 7) return false;
    __cpuid(registers, 1);
    if ((registers[2] & ((1 << 27) | (1 << 28))) != ((1 << 27) | (1 << 28))) return false;
    if ((_xgetbv(0) & 6) != 6) return false;
    __cpuidex(registers, 7, 0);
    return (registers[1] & (1 << 5)) != 0;
#elif defined(__i386__) || defined(__x86_64__)
    __builtin_cpu_init();
    return __builtin_cpu_supports("avx2");
#else
    return false;
#endif
}

namespace cpu {

struct LogicalCpu {
    unsigned number;
    unsigned group = 0;
    int core = -1;
    int package = -1;
    int numa_node = -1;
    int efficiency_class = -1;
    std::string kind = "unknown";
};

struct Cache {
    unsigned level;
    std::string type;
    uint64_t bytes;
    std::vector<std::string> shared_cpus;
};

struct Topology {
    std::string source = "unavailable";
    std::string vendor;
    std::string model_name;
    std::string microarchitecture;
    unsigned family = 0;
    unsigned model = 0;
    unsigned stepping = 0;
    int current_numa_node = -1;
    std::vector<std::string> instructions;
    std::vector<LogicalCpu> cpus;
    std::vector<Cache> caches;
};

inline std::string cpu_id(const LogicalCpu& logical) {
#if defined(_WIN32)
    return std::to_string(logical.group) + ":" + std::to_string(logical.number);
#else
    return std::to_string(logical.number);
#endif
}

inline std::array<unsigned, 4> cpuid(unsigned leaf, unsigned subleaf = 0) {
    std::array<unsigned, 4> result{};
#if defined(_MSC_VER) && (defined(_M_X64) || defined(_M_IX86))
    int registers[4];
    __cpuidex(registers, static_cast<int>(leaf), static_cast<int>(subleaf));
    std::memcpy(result.data(), registers, sizeof(registers));
#elif defined(__i386__) || defined(__x86_64__)
    __get_cpuid_count(leaf, subleaf, &result[0], &result[1], &result[2], &result[3]);
#else
    (void)leaf;
    (void)subleaf;
#endif
    return result;
}

inline uint64_t xcr0() {
#if defined(_MSC_VER) && (defined(_M_X64) || defined(_M_IX86))
    return _xgetbv(0);
#elif defined(__i386__) || defined(__x86_64__)
    unsigned low, high;
    __asm__ volatile("xgetbv" : "=a"(low), "=d"(high) : "c"(0));
    return (static_cast<uint64_t>(high) << 32) | low;
#else
    return 0;
#endif
}

inline std::string trim(const std::string& value) {
    const auto first = value.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) return {};
    return value.substr(first, value.find_last_not_of(" \t\r\n") - first + 1);
}

inline void identify(Topology& topology) {
    const auto id = cpuid(0);
    if (id[0] < 1) return;
    const unsigned vendor[] = {id[1], id[3], id[2]};
    topology.vendor.assign(reinterpret_cast<const char*>(vendor), sizeof(vendor));
    if (cpuid(0x80000000)[0] >= 0x80000004) {
        char model[49]{};
        for (unsigned i = 0; i < 3; ++i) {
            const auto name = cpuid(0x80000002 + i);
            std::memcpy(model + 16 * i, name.data(), 16);
        }
        topology.model_name = trim(model);
    }
    const auto basic = cpuid(1);
    const unsigned base_family = (basic[0] >> 8) & 0xf;
    topology.family = base_family == 0xf ? base_family + ((basic[0] >> 20) & 0xff) : base_family;
    topology.model = (basic[0] >> 4) & 0xf;
    if (base_family == 0x6 || base_family == 0xf) topology.model |= (basic[0] >> 12) & 0xf0;
    topology.stepping = basic[0] & 0xf;

    if (topology.vendor == "AuthenticAMD" && topology.family == 0x19
        && (topology.model <= 0xf || topology.model == 0x21)) {
        topology.microarchitecture = "Zen 3";
    }
    if (topology.vendor == "GenuineIntel" && topology.family == 6 && topology.model == 0x55) {
        if (topology.stepping == 3 || topology.stepping == 4) topology.microarchitecture = "Skylake";
        else if (topology.stepping == 6 || topology.stepping == 7) topology.microarchitecture = "Cascade Lake";
        else if (topology.stepping == 0xb) topology.microarchitecture = "Cooper Lake";
    }

    const auto feature = [&](bool supported, const char* name) {
        if (supported) topology.instructions.emplace_back(name);
    };
    const auto flag = [](unsigned value, unsigned bit) { return (value & (1u << bit)) != 0; };
    const auto ext = id[0] >= 7 ? cpuid(7) : std::array<unsigned, 4>{};
    const auto states = flag(basic[2], 27) ? xcr0() : 0;
    const bool avx = (states & 0x6) == 0x6 && flag(basic[2], 28);
    const bool avx512f = avx && (states & 0xe6) == 0xe6 && flag(ext[1], 16);
    feature(flag(basic[3], 25), "sse");
    feature(flag(basic[3], 26), "sse2");
    feature(flag(basic[2], 0), "sse3");
    feature(flag(basic[2], 9), "ssse3");
    feature(flag(basic[2], 19), "sse4.1");
    feature(flag(basic[2], 20), "sse4.2");
    feature(flag(basic[2], 23), "popcnt");
    feature(avx, "avx");
    feature(avx && flag(ext[1], 5), "avx2");
    feature(avx && flag(basic[2], 12), "fma");
    feature(flag(ext[1], 3), "bmi1");
    feature(flag(ext[1], 8), "bmi2");
    feature(avx512f, "avx512f");
    feature(avx512f && flag(ext[1], 17), "avx512dq");
    feature(avx512f && flag(ext[1], 28), "avx512cd");
    feature(avx512f && flag(ext[1], 30), "avx512bw");
    feature(avx512f && flag(ext[1], 31), "avx512vl");
    feature(avx512f && flag(ext[2], 11), "avx512vnni");
}

#if defined(_WIN32)
inline bool pin_current_thread(const LogicalCpu& logical) {
    if (logical.number >= sizeof(KAFFINITY) * 8 || logical.group > 0xffff) return false;
    GROUP_AFFINITY mask{};
    mask.Group = static_cast<WORD>(logical.group);
    mask.Mask = KAFFINITY{1} << logical.number;
    return SetThreadGroupAffinity(GetCurrentThread(), &mask, nullptr) != 0;
}

template <typename Entry, typename Read, typename Visit>
inline void read_windows_records(Read read, Visit visit) {
    ULONG bytes = 0;
    read(static_cast<Entry*>(nullptr), &bytes);
    for (int attempt = 0; bytes && attempt < 3; ++attempt) {
        std::vector<uint64_t> storage((static_cast<size_t>(bytes) + 7) / 8);
        if (!read(reinterpret_cast<Entry*>(storage.data()), &bytes)) {
            if (GetLastError() == ERROR_INSUFFICIENT_BUFFER) continue;
            return;
        }
        const auto* data = reinterpret_cast<const unsigned char*>(storage.data());
        for (size_t offset = 0; bytes - offset >= 2 * sizeof(DWORD);) {
            const auto* entry = reinterpret_cast<const Entry*>(data + offset);
            if (entry->Size < 2 * sizeof(DWORD) || entry->Size > bytes - offset) break;
            visit(*entry);
            offset += entry->Size;
        }
        return;
    }
}

template <typename Visit>
inline void visit_windows_mask(const GROUP_AFFINITY& mask, Visit visit) {
    for (unsigned number = 0; number < sizeof(KAFFINITY) * 8; ++number) {
        if (mask.Mask & (KAFFINITY{1} << number)) visit(mask.Group, number);
    }
}

inline void discover_platform(Topology& topology) {
    using ProcessorKey = std::pair<unsigned, unsigned>;
    std::map<ProcessorKey, LogicalCpu> logicals;
    std::vector<std::pair<GROUP_AFFINITY, int>> package_masks;
    std::set<int> classes;
    int core = 0;
    int package = 0;
    const auto read_topology = [](auto* entry, ULONG* bytes) {
        return GetLogicalProcessorInformationEx(RelationAll, entry, bytes);
    };
    read_windows_records<SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX>(read_topology, [&](const auto& entry) {
        if (entry.Relationship == RelationProcessorCore) {
            classes.insert(entry.Processor.EfficiencyClass);
            for (unsigned i = 0; i < entry.Processor.GroupCount; ++i) {
                visit_windows_mask(entry.Processor.GroupMask[i], [&](unsigned group, unsigned number) {
                    logicals.emplace(ProcessorKey{group, number},
                                     LogicalCpu{number, group, core, -1, -1, entry.Processor.EfficiencyClass});
                });
            }
            ++core;
        } else if (entry.Relationship == RelationProcessorPackage) {
            for (unsigned i = 0; i < entry.Processor.GroupCount; ++i) {
                package_masks.emplace_back(entry.Processor.GroupMask[i], package);
            }
            ++package;
        } else if (entry.Relationship == RelationCache) {
            const auto& native_cache = entry.Cache;
            const char* type = native_cache.Type == CacheUnified ? "unified"
                : native_cache.Type == CacheInstruction ? "instruction"
                : native_cache.Type == CacheData ? "data" : "other";
            Cache cache{native_cache.Level, type, native_cache.CacheSize, {}};
            const size_t mask_offset = offsetof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX, Cache)
                + offsetof(CACHE_RELATIONSHIP, GroupMask);
            for (size_t offset = mask_offset; offset + sizeof(GROUP_AFFINITY) <= entry.Size;
                 offset += sizeof(GROUP_AFFINITY)) {
                GROUP_AFFINITY mask;
                std::memcpy(&mask, reinterpret_cast<const unsigned char*>(&entry) + offset, sizeof(mask));
                visit_windows_mask(mask, [&](unsigned group, unsigned number) {
                    cache.shared_cpus.push_back(cpu_id(LogicalCpu{number, group}));
                });
            }
            topology.caches.push_back(std::move(cache));
        }
    });
    for (const auto& [mask, package_id] : package_masks) {
        visit_windows_mask(mask, [&](unsigned group, unsigned number) {
            const auto logical = logicals.find({group, number});
            if (logical != logicals.end()) logical->second.package = package_id;
        });
    }

    const auto process = GetCurrentProcess();
    std::vector<USHORT> groups(GetActiveProcessorGroupCount());
    auto group_count = static_cast<USHORT>(groups.size());
    if (GetProcessGroupAffinity(process, &group_count, groups.data())) groups.resize(group_count);
    else groups.clear();
    DWORD_PTR process_mask = 0, system_mask = 0;
    const bool has_process_mask = groups.size() == 1
        && GetProcessAffinityMask(process, &process_mask, &system_mask) && process_mask;
    if (logicals.empty()) {
        GROUP_AFFINITY current{};
        if (GetThreadGroupAffinity(GetCurrentThread(), &current)) {
            visit_windows_mask(current, [&](unsigned group, unsigned number) {
                logicals.emplace(ProcessorKey{group, number}, LogicalCpu{number, group});
            });
        }
    }

    using ReadCpuSets = decltype(&GetSystemCpuSetInformation);
    const auto kernel = GetModuleHandleW(L"kernel32.dll");
    const auto symbol = GetProcAddress(kernel, "GetSystemCpuSetInformation");
    ReadCpuSets read_cpu_sets = nullptr;
    static_assert(sizeof(read_cpu_sets) == sizeof(symbol));
    std::memcpy(&read_cpu_sets, &symbol, sizeof(read_cpu_sets));
    std::set<ProcessorKey> reserved;
    if (read_cpu_sets) {
        const auto read_sets = [&](auto* entry, ULONG* bytes) {
            const ULONG capacity = entry ? *bytes : 0;
            return read_cpu_sets(entry, capacity, bytes, process, 0);
        };
        read_windows_records<SYSTEM_CPU_SET_INFORMATION>(read_sets, [&](const auto& entry) {
            if (entry.Type != CpuSetInformation || entry.Size < sizeof(entry)) return;
            const auto& set = entry.CpuSet;
            const ProcessorKey key{set.Group, set.LogicalProcessorIndex};
            if (set.Allocated && !set.AllocatedToTargetProcess) reserved.insert(key);
        });
    }

    for (auto& item : logicals) {
        auto& logical = item.second;
        if (!groups.empty() && std::find(groups.begin(), groups.end(), logical.group) == groups.end()) continue;
        if (has_process_mask && !(process_mask & (DWORD_PTR{1} << logical.number))) continue;
        if (reserved.count(item.first)) continue;
        PROCESSOR_NUMBER processor{static_cast<WORD>(logical.group), static_cast<BYTE>(logical.number), 0};
        USHORT node;
        if (GetNumaProcessorNodeEx(&processor, &node) && node != 0xffff) logical.numa_node = node;
        if (classes.size() >= 2) {
            if (logical.efficiency_class == *classes.begin()) logical.kind = "efficiency";
            if (logical.efficiency_class == *classes.rbegin()) logical.kind = "performance";
        }
        topology.cpus.push_back(logical);
    }
    PROCESSOR_NUMBER processor{};
    GetCurrentProcessorNumberEx(&processor);
    USHORT node;
    if (GetNumaProcessorNodeEx(&processor, &node) && node != 0xffff) topology.current_numa_node = node;
    topology.source = core ? "windows-processor-topology" : "windows-thread-affinity";
}

#elif defined(__linux__)

struct LinuxMask {
    explicit LinuxMask(size_t count)
        : bytes(CPU_ALLOC_SIZE(count)), storage((bytes + sizeof(cpu_set_t) - 1) / sizeof(cpu_set_t)) {
        CPU_ZERO_S(bytes, storage.data());
    }

    size_t bytes;
    std::vector<cpu_set_t> storage;
};

inline std::vector<unsigned> linux_allowed_cpus() {
    for (size_t count = CPU_SETSIZE; count <= 1024 * 1024; count *= 2) {
        LinuxMask mask(count);
        if (sched_getaffinity(0, mask.bytes, mask.storage.data()) == 0) {
            std::vector<unsigned> allowed;
            for (unsigned i = 0; i < count; ++i) {
                if (CPU_ISSET_S(i, mask.bytes, mask.storage.data())) allowed.push_back(i);
            }
            return allowed;
        }
        if (errno != EINVAL) break;
    }
    return {};
}

inline bool pin_current_thread(const LogicalCpu& logical) {
    LinuxMask mask(static_cast<size_t>(logical.number) + 1);
    CPU_SET_S(logical.number, mask.bytes, mask.storage.data());
    return sched_setaffinity(0, mask.bytes, mask.storage.data()) == 0;
}

inline std::string read_linux_attribute(const std::filesystem::path& file) {
    std::ifstream input(file);
    std::string value;
    if (std::getline(input, value)) return trim(value);
    return {};
}

inline int parse_int(const std::string& value) {
    int number = -1;
    const auto read = std::from_chars(value.data(), value.data() + value.size(), number);
    return read.ec == std::errc{} && read.ptr == value.data() + value.size() ? number : -1;
}

inline std::vector<std::string> linux_cpu_list(const std::string& list) {
    std::vector<std::string> ids;
    for (size_t start = 0; start < list.size();) {
        const auto end = list.find(',', start);
        const auto range = list.substr(start, end - start);
        const auto separator = range.find('-');
        const int first = parse_int(range.substr(0, separator));
        const int last = separator == std::string::npos ? first : parse_int(range.substr(separator + 1));
        if (first < 0 || last < first || last > 1024 * 1024) return {};
        for (int cpu = first; cpu <= last; ++cpu) ids.push_back(std::to_string(cpu));
        if (end == std::string::npos) break;
        start = end + 1;
    }
    return ids;
}

inline std::filesystem::directory_iterator linux_directory(const std::filesystem::path& path) {
    std::error_code error;
    return std::filesystem::directory_iterator(path, std::filesystem::directory_options::skip_permission_denied, error);
}

inline void discover_platform(Topology& topology) {
    topology.source = "linux-sysfs-and-sched-affinity";
    const int current_cpu = sched_getcpu();
    std::map<std::string, int> cores;
    std::set<std::tuple<unsigned, std::string, std::string>> cache_keys;
    for (unsigned number : linux_allowed_cpus()) {
        LogicalCpu logical{number};
        const auto directory = std::filesystem::path("/sys/devices/system/cpu") / ("cpu" + std::to_string(number));
        logical.package = parse_int(read_linux_attribute(directory / "topology/physical_package_id"));
        auto siblings = read_linux_attribute(directory / "topology/core_cpus_list");
        if (siblings.empty()) siblings = read_linux_attribute(directory / "topology/thread_siblings_list");
        if (!siblings.empty()) {
            logical.core = cores.try_emplace(siblings, static_cast<int>(cores.size())).first->second;
        }
        for (const auto& entry : linux_directory(directory)) {
            const auto node = entry.path().filename().string();
            if (node.compare(0, 4, "node") == 0) logical.numa_node = parse_int(node.substr(4));
        }
        for (const auto& entry : linux_directory(directory / "cache")) {
            if (entry.path().filename().string().compare(0, 5, "index") != 0) continue;
            const int level = parse_int(read_linux_attribute(entry.path() / "level"));
            const auto type = read_linux_attribute(entry.path() / "type");
            const auto shared = read_linux_attribute(entry.path() / "shared_cpu_list");
            auto ids = linux_cpu_list(shared);
            auto size = read_linux_attribute(entry.path() / "size");
            if (level < 1 || type.empty() || ids.empty() || size.empty()) continue;
            uint64_t multiplier = 1;
            if (size.back() == 'K' || size.back() == 'M') {
                multiplier = size.back() == 'K' ? 1024 : 1024 * 1024;
                size.pop_back();
            }
            const int capacity = parse_int(size);
            if (capacity < 1 || !cache_keys.emplace(level, type, shared).second) continue;
            topology.caches.push_back(Cache{static_cast<unsigned>(level), type, multiplier * capacity, std::move(ids)});
        }
        if (current_cpu >= 0 && static_cast<unsigned>(current_cpu) == number) {
            topology.current_numa_node = logical.numa_node;
        }
        topology.cpus.push_back(logical);
    }

    const auto max_leaf = cpuid(0)[0];
    if (topology.vendor == "GenuineIntel" && max_leaf >= 0x1a && (cpuid(7)[3] & (1u << 15))) {
        // Pin a disposable thread to each eligible CPU so the caller's affinity remains intact.
        std::thread probe([&] {
            for (auto& logical : topology.cpus) {
                if (!pin_current_thread(logical)) continue;
                const auto type = cpuid(0x1a)[0] >> 24;
                if (type == 0x20) logical.kind = "efficiency";
                if (type == 0x40) logical.kind = "performance";
            }
        });
        probe.join();
    }
}
#else
inline bool pin_current_thread(const LogicalCpu&) { return false; }
inline void discover_platform(Topology&) {}
#endif

inline Topology discover() {
    Topology topology;
    identify(topology);
    discover_platform(topology);
    return topology;
}

inline std::vector<LogicalCpu> select(const Topology& topology, const std::string& policy,
                                      const std::string& manual = "", int numa_node = -1) {
    if (policy == "none") return {};
    if (policy == "logical") return topology.cpus;
    if (policy == "manual") {
        std::vector<LogicalCpu> selected;
        std::set<std::string> seen;
        for (size_t start = 0;;) {
            const auto end = manual.find(',', start);
            auto id = trim(manual.substr(start, end - start));
#if defined(_WIN32)
            if (!id.empty() && id.find(':') == std::string::npos) id = "0:" + id;
#endif
            const auto it = std::find_if(topology.cpus.begin(), topology.cpus.end(),
                                         [&](const auto& logical) { return cpu_id(logical) == id; });
            if (it == topology.cpus.end()) throw std::invalid_argument("Unavailable manual CPU: " + id);
            if (!seen.insert(id).second) throw std::invalid_argument("Duplicate manual CPU: " + id);
            selected.push_back(*it);
            if (end == std::string::npos) return selected;
            start = end + 1;
        }
    }
    if (policy != "physical" && policy != "smt" && policy != "p-cores" && policy != "e-cores" && policy != "numa") {
        throw std::invalid_argument("Unknown affinity policy: " + policy);
    }
    if (policy == "numa" && numa_node < 0) numa_node = topology.current_numa_node;
    if (policy == "numa" && numa_node < 0) throw std::invalid_argument("Local NUMA node is unavailable");

    std::vector<std::vector<LogicalCpu>> cores;
    std::map<int, size_t> core_order;
    for (const auto& logical : topology.cpus) {
        if ((policy == "p-cores" && logical.kind != "performance")
            || (policy == "e-cores" && logical.kind != "efficiency")
            || (policy == "numa" && logical.numa_node != numa_node)) continue;
        if (logical.core < 0) throw std::invalid_argument("Physical core topology is unavailable");
        const auto slot = core_order.try_emplace(logical.core, cores.size());
        if (slot.second) cores.emplace_back();
        cores[slot.first->second].push_back(logical);
    }
    if (cores.empty()) throw std::invalid_argument("No CPUs available for affinity policy: " + policy);

    std::vector<LogicalCpu> selected;
    if (policy == "smt") {
        // Select an actual sibling pair first even when early cores have only one eligible CPU.
        std::stable_sort(cores.begin(), cores.end(), [](const auto& a, const auto& b) { return a.size() > b.size(); });
        if (cores.front().size() < 2) throw std::invalid_argument("No eligible SMT siblings");
        for (const auto& siblings : cores) selected.insert(selected.end(), siblings.begin(), siblings.end());
    } else {
        size_t max_siblings = 0;
        for (const auto& siblings : cores) max_siblings = std::max(max_siblings, siblings.size());
        for (size_t lane = 0; lane < max_siblings; ++lane) {
            for (const auto& siblings : cores) {
                if (lane < siblings.size()) selected.push_back(siblings[lane]);
            }
        }
    }
    return selected;
}

inline void write_string(std::ostream& output, const std::string& value) {
    output << '"';
    for (const unsigned char character : value) {
        if (character == '"' || character == '\\') output << '\\';
        if (character < 32) {
            constexpr char digits[] = "0123456789abcdef";
            output << "\\u00" << digits[character >> 4] << digits[character & 15];
        } else {
            output << character;
        }
    }
    output << '"';
}

inline void write_strings(std::ostream& output, const std::vector<std::string>& values) {
    output << '[';
    const char* separator = "";
    for (const auto& value : values) {
        output << separator;
        write_string(output, value);
        separator = ",";
    }
    output << ']';
}

inline void write_json(std::ostream& output, const Topology& topology) {
    std::map<int, unsigned> cores;
    std::set<unsigned> groups;
    std::set<int> nodes;
    unsigned performance = 0, efficiency = 0;
    for (const auto& logical : topology.cpus) {
        if (logical.core >= 0) ++cores[logical.core];
        groups.insert(logical.group);
        if (logical.numa_node >= 0) nodes.insert(logical.numa_node);
    }
    const bool complete_cores = !topology.cpus.empty()
        && std::all_of(topology.cpus.begin(), topology.cpus.end(), [](const auto& logical) { return logical.core >= 0; });
    const auto smt = std::any_of(cores.begin(), cores.end(), [](const auto& core) { return core.second > 1; });
    std::set<int> typed;
    for (const auto& logical : topology.cpus) {
        if (logical.core < 0 || logical.kind == "unknown" || !typed.insert(logical.core).second) continue;
        if (logical.kind == "performance") ++performance;
        if (logical.kind == "efficiency") ++efficiency;
    }
    output << "{\"avx2\":" << (has_avx2() ? "true" : "false")
           << ",\"logical_cpus\":" << (topology.cpus.empty() ? std::thread::hardware_concurrency() : topology.cpus.size())
           << ",\"physical_cores\":";
    if (complete_cores) output << cores.size(); else output << "null";
    output << ",\"smt_visible\":" << (smt ? "true" : complete_cores ? "false" : "null")
           << ",\"performance_cores\":" << performance << ",\"efficiency_cores\":" << efficiency
           << ",\"processor_groups\":" << groups.size() << ",\"numa_nodes\":" << nodes.size()
           << ",\"current_numa_node\":" << topology.current_numa_node
           << ",\"family\":" << topology.family << ",\"model\":" << topology.model
           << ",\"stepping\":" << topology.stepping << ",\"vendor\":";
    write_string(output, topology.vendor);
    output << ",\"model_name\":";
    write_string(output, topology.model_name);
    output << ",\"microarchitecture\":";
    write_string(output, topology.microarchitecture);
    output << ",\"topology_source\":";
    write_string(output, topology.source);
    output << ",\"instructions\":";
    write_strings(output, topology.instructions);
    output << ",\"cpus\":[";
    const char* separator = "";
    for (const auto& logical : topology.cpus) {
        output << separator << "{\"id\":";
        write_string(output, cpu_id(logical));
        output << ",\"number\":" << logical.number << ",\"group\":" << logical.group
               << ",\"core\":" << logical.core << ",\"package\":" << logical.package
               << ",\"numa_node\":" << logical.numa_node << ",\"efficiency_class\":" << logical.efficiency_class
               << ",\"kind\":";
        write_string(output, logical.kind);
        output << '}';
        separator = ",";
    }
    output << "],\"caches\":[";
    separator = "";
    for (const auto& cache : topology.caches) {
        output << separator << "{\"level\":" << cache.level << ",\"type\":";
        write_string(output, cache.type);
        output << ",\"bytes\":" << cache.bytes << ",\"shared_cpus\":";
        write_strings(output, cache.shared_cpus);
        output << '}';
        separator = ",";
    }
    output << "]}";
}

} // namespace cpu
