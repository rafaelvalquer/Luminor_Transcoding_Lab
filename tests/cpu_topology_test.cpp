#include "cpu.hpp"

#include <iostream>
#include <sstream>

static void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

static std::vector<unsigned> numbers(const std::vector<cpu::LogicalCpu>& cpus) {
    std::vector<unsigned> result;
    for (const auto& logical : cpus) result.push_back(logical.number);
    return result;
}

int main(int argc, char** argv) {
    try {
        cpu::Topology fixture;
        fixture.current_numa_node = 1;
        fixture.cpus = {
            {0, 0, 0, 0, 0, 0, "efficiency"},
            {1, 0, 1, 0, 0, 1, "performance"},
            {2, 0, 1, 0, 0, 1, "performance"},
            {3, 0, 2, 1, 1, 1, "performance"},
            {4, 0, 2, 1, 1, 1, "performance"},
        };
        require(cpu::select(fixture, "none").empty(), "no-affinity policy");
        require(numbers(cpu::select(fixture, "logical")) == std::vector<unsigned>{0, 1, 2, 3, 4},
                "logical order");
        require(numbers(cpu::select(fixture, "physical")) == std::vector<unsigned>{0, 1, 3, 2, 4},
                "physical policy selects distinct cores first");
        require(numbers(cpu::select(fixture, "smt")) == std::vector<unsigned>{1, 2, 3, 4, 0},
                "SMT policy selects a sibling pair first");
        require(numbers(cpu::select(fixture, "p-cores")) == std::vector<unsigned>{1, 3, 2, 4},
                "performance cores");
        require(numbers(cpu::select(fixture, "e-cores")) == std::vector<unsigned>{0},
                "efficiency cores");
        require(numbers(cpu::select(fixture, "numa")) == std::vector<unsigned>{3, 4}, "local NUMA node");
        require(numbers(cpu::select(fixture, "numa", "", 0)) == std::vector<unsigned>{0, 1, 2},
                "explicit NUMA node");
        require(numbers(cpu::select(fixture, "manual", " 4, 1 ")) == std::vector<unsigned>{4, 1},
                "manual CPU order");
        for (const auto* invalid : {"", "4,", "4,4", "5"}) {
            bool rejected = false;
            try {
                cpu::select(fixture, "manual", invalid);
            } catch (const std::invalid_argument&) {
                rejected = true;
            }
            require(rejected, "invalid manual list was accepted");
        }
        auto restricted = fixture;
        restricted.cpus = cpu::select(fixture, "manual", "1,3");
        bool no_siblings = false;
        try {
            cpu::select(restricted, "smt");
        } catch (const std::invalid_argument&) {
            no_siblings = true;
        }
        require(no_siblings, "SMT policy must reject a mask without an eligible pair");

        const auto detected = cpu::discover();
        const auto& cpus = detected.cpus;
#if defined(_WIN32) || defined(__linux__)
        require(!cpus.empty(), "OS CPU discovery failed");
        bool pinned = false;
        std::thread worker([&] {
            const auto& target = cpus.back();
            if (!cpu::pin_current_thread(target)) return;
#if defined(_WIN32)
            PROCESSOR_NUMBER actual{};
            GetCurrentProcessorNumberEx(&actual);
            pinned = actual.Group == target.group && actual.Number == target.number;
#else
            pinned = sched_getcpu() == static_cast<int>(target.number);
#endif
        });
        worker.join();
        require(pinned, "worker failed to bind to the detected logical CPU");
#endif
        const auto avx2 = std::find(detected.instructions.begin(), detected.instructions.end(), "avx2");
        require((avx2 != detected.instructions.end()) == has_avx2(), "AVX2 feature and runtime gate disagree");
        std::ostringstream json;
        cpu::write_json(json, detected);
        require(json.str().find("\"physical_cores\":") != std::string::npos, "missing topology output");
        if (argc == 2 && std::string(argv[1]) == "--info") std::cout << json.str() << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
