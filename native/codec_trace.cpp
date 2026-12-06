extern "C" {
#include <bcg729/decoder.h>
#ifdef LAB_DECODER_BATCH
#include "decoder_batch.h"
#endif
#include <bcg729/encoder.h>
#include "typedef.h"
}

#include "luminor_runtime.h"
#include "cpu.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <system_error>
#include <vector>

#ifdef LAB_CANDIDATE
#include "luminor_soa.h"
extern "C" void luminorBatchEncode(bcg729EncoderChannelContextStruct**, const int16_t**,
                                   uint8_t**, uint8_t*, int, int);
#endif

namespace {

struct Backend {
    unsigned search_flags;
    int lpc;
    bool soa = false;
};

Backend backend(const std::string& name) {
#ifdef LAB_STATIC_BACKEND
    if (name != LAB_STATIC_BACKEND) throw std::runtime_error("Wrong static backend");
#endif
#ifdef LAB_CANDIDATE
    constexpr unsigned combined = LUM_PITCH | LUM_FIXED | LUM_ADAPTIVE;
    if (name == "scalar") return {0, 0};
    if (name == "avx2-pitch") return {LUM_PITCH, 0};
    if (name == "avx2-fixed") return {LUM_FIXED, 0};
    if (name == "avx2-adaptive") return {LUM_ADAPTIVE, 0};
    if (name == "avx2-combined") return {combined, 0};
    if (name == "avx2-single") return {0, 1};
    if (name == "avx2-multi") return {0, 8};
    if (name == "avx2-lpc-fast") return {0, 2};
    if (name == "avx2-multi-fast") return {0, 3};
    if (name == "avx2-combined-multi") return {combined, 3};
    if (name == "avx2-auto") return {combined, 4};
    if (name == "avx2-soa") return {0, 0, true};
#else
    if (name == "baseline") return {0, 0};
#endif
    throw std::runtime_error("Unknown trace backend: " + name);
}

using Pcm = std::array<int16_t, 80>;
using Bitstream = std::array<uint8_t, 10>;
using Encoder = std::unique_ptr<bcg729EncoderChannelContextStruct, decltype(&closeBcg729EncoderChannel)>;
using Decoder = std::unique_ptr<bcg729DecoderChannelContextStruct, decltype(&closeBcg729DecoderChannel)>;

struct FrozenFrame {
    Bitstream bits{};
    uint8_t length = 0;
};

struct TraceCorpus {
    std::vector<Pcm> voice;
    std::vector<FrozenFrame> frozen;
};

TraceCorpus read_corpus(const char* path, bool decode_only, int count) {
    std::ifstream input(path, std::ios::binary);
    if (!input) throw std::runtime_error("Cannot open trace input");
    TraceCorpus corpus;
    std::array<uint8_t, 160> bytes{};
    if (decode_only) {
        while (true) {
            const int length = input.get();
            if (length == std::char_traits<char>::eof()) break;
            if (length != 0 && length != 2 && length != 10)
                throw std::runtime_error("Invalid frozen G.729 record length");
            FrozenFrame frame;
            frame.length = static_cast<uint8_t>(length);
            if (!input.read(reinterpret_cast<char*>(frame.bits.data()), length)
                    || !input.read(reinterpret_cast<char*>(bytes.data()), bytes.size()))
                throw std::runtime_error("Truncated frozen G.729 trace record");
            corpus.frozen.push_back(frame);
        }
        if (!input.eof() || input.bad() || corpus.frozen.empty() || corpus.frozen.size() % count)
            throw std::runtime_error("Frozen trace must contain complete frames for all channels");
    } else {
        while (input.read(reinterpret_cast<char*>(bytes.data()), bytes.size())) {
            Pcm frame{};
            for (std::size_t i = 0; i < frame.size(); ++i) {
                const int word = bytes[2 * i] | (bytes[2 * i + 1] << 8);
                frame[i] = static_cast<int16_t>(word <= 32767 ? word : word - 65536);
            }
            corpus.voice.push_back(frame);
        }
        if (!input.eof() || input.bad() || input.gcount() || corpus.voice.size() < static_cast<std::size_t>(count))
            throw std::runtime_error("PCM16LE input requires complete 80-sample frames and at least one frame per channel");
    }
    return corpus;
}

struct CorpusCoverage {
    std::size_t active = 0;
    std::size_t sid = 0;
    std::size_t no_data = 0;
    std::size_t erased = 0;
};

bool paths_alias(const std::filesystem::path& first, const std::filesystem::path& second) {
    if (std::filesystem::weakly_canonical(first) == std::filesystem::weakly_canonical(second))
        return true;
    std::error_code error;
    const bool equivalent = std::filesystem::equivalent(first, second, error);
    // MinGW can report a symlink as existing while opening its missing target fails.
    if (error == std::errc::no_such_file_or_directory)
        return false;
    if (error)
        throw std::filesystem::filesystem_error("cannot check file equivalence", first, second, error);
    return equivalent;
}

#ifdef LAB_DECODER_BATCH
std::size_t full_decoder_batches = 0;
std::size_t avx2_decoder_batches = 0;
std::size_t partial_avx2_decoder_batches = 0;
std::size_t checked_decoder_states = 0;
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
std::size_t short_term_simd_subframes = 0;
std::size_t short_term_partial_simd_subframes = 0;
#ifdef LUM_POSTFILTER_AGC_SIMD
std::size_t agc_simd_subframes = 0;
std::size_t agc_partial_simd_subframes = 0;
#endif
#endif
#ifdef LAB_DECODER_PERSISTENT
std::size_t cached_decoder_batches = 0;
#endif

void check_decoder_buffers(const bcg729DecoderChannelContextStruct& actual,
                           const bcg729DecoderChannelContextStruct& expected) {
    const auto same = [](const auto& a, const auto& b) {
        return std::equal(std::begin(a), std::end(a), std::begin(b));
    };
    if (!same(actual.reconstructedSpeech, expected.reconstructedSpeech)
        || !same(actual.excitationVector, expected.excitationVector)
        || !same(actual.previousqLSP, expected.previousqLSP)
        || !same(actual.previousGainPredictionError, expected.previousGainPredictionError)
        || !same(actual.residualSignalBuffer, expected.residualSignalBuffer)
        || !same(actual.scaledResidualSignalBuffer, expected.scaledResidualSignalBuffer)
        || actual.previousIntPitchDelay != expected.previousIntPitchDelay
        || actual.previousFrameIsActiveFlag != expected.previousFrameIsActiveFlag
        || actual.CNGpseudoRandomSeed != expected.CNGpseudoRandomSeed) {
        throw std::runtime_error("Decoder state differs from upstream");
    }
    ++checked_decoder_states;
}
#endif

struct Channel {
    Encoder encoder;
    Decoder decoder{initBcg729DecoderChannel(), closeBcg729DecoderChannel};
#ifdef LAB_DECODER_BATCH
    Decoder oracle{initBcg729DecoderChannel(), closeBcg729DecoderChannel};
#endif
    std::mt19937 random;
    Pcm pcm{};
    Bitstream bits{};

    Channel(bool vad, uint32_t seed, bool encode = true)
        : encoder(encode ? initBcg729EncoderChannel(vad) : nullptr, closeBcg729EncoderChannel), random(seed) {
        if ((encode && !encoder) || !decoder) throw std::runtime_error("Codec allocation failed");
#ifdef LAB_DECODER_BATCH
        if (!oracle) throw std::runtime_error("Reference decoder allocation failed");
#endif
    }

    void fill(int frame, int channel) {
        for (int i = 0; i < static_cast<int>(pcm.size()); ++i) {
            int sample = 0;
            switch ((frame / 16) % 8) {
                case 0: break;
                case 1: sample = i == (frame + channel) % 80 ? 32767 : 0; break;
                case 2: sample = i % 2 == 0 ? -32768 : 32767; break;
                case 3: sample = static_cast<int>(random() & 65535U) - 32768; break;
                case 4: sample = static_cast<int>(random() % 63U) - 31; break;
                case 5: sample = ((frame * 80 + i) % (31 + channel)) * 1000 - 18000; break;
                case 6: sample = i % 2 == 0 ? -32768 : -32767; break;
                case 7: sample = i % 2 == 0 ? 32767 : 32766; break;
            }
            pcm[i] = static_cast<int16_t>(sample);
        }
    }
};

void decode_frame(bcg729DecoderChannelContextStruct* decoder, const Bitstream& bits,
                  uint8_t len, bool erased, Pcm& decoded) {
    if (len != 0 && len != 2 && len != 10) throw std::runtime_error("Invalid G.729 frame length");
    const auto* payload = erased || len == 0 ? nullptr : bits.data();
    bcg729Decoder(decoder, payload, payload ? len : 0, erased, len < 10, 0, decoded.data());
}

void write_frame(std::ofstream& out, const Channel& channel, uint8_t len, const Pcm& decoded) {
    out.put(static_cast<char>(len));
    out.write(reinterpret_cast<const char*>(channel.bits.data()), len);
    for (int16_t sample : decoded) {
        const auto bits = static_cast<uint16_t>(sample);
        out.put(static_cast<char>(bits & 255));
        out.put(static_cast<char>(bits >> 8));
    }
}

template<class... Fields>
void write_fields(std::ofstream& out, const Fields&... fields) {
    (out.write(reinterpret_cast<const char*>(&fields), sizeof(fields)), ...);
}

template<class Word>
void write_values(std::ofstream& out, const Word* begin, std::size_t count) {
    out.write(reinterpret_cast<const char*>(begin), count * sizeof(Word));
}

void write_encoder_state(std::ofstream& out, const bcg729EncoderChannelContextStruct& state) {
    const auto signal_offset = [&](const word16_t* pointer) -> int16_t {
        if (!pointer) return -1;
        for (int16_t i = 0; i < L_LP_ANALYSIS_WINDOW; ++i)
            if (pointer == &state.signalBuffer[i]) return i;
        throw std::runtime_error("Encoder signal pointer is outside its channel buffer");
    };
    const uint8_t has_vad = state.VADChannelContext != nullptr;
    const uint8_t has_dtx = state.DTXChannelContext != nullptr;
    write_values(out, state.signalBuffer, L_LP_ANALYSIS_WINDOW - L_FRAME);
    write_fields(out, signal_offset(state.signalLastInputFrame), signal_offset(state.signalCurrentFrame),
                 state.previousLSPCoefficients, state.previousqLSPCoefficients);
    write_values(out, state.weightedInputSignal, MAXIMUM_INT_PITCH_DELAY);
    write_values(out, state.excitationVector, L_PAST_EXCITATION);
    write_values(out, state.targetSignal, NB_LSP_COEFF);
    write_fields(out, state.lastQuantizedAdaptativeCodebookGain, state.inputX0, state.inputX1,
                 state.outputY2, state.outputY1, state.previousqLSF, state.previousGainPredictionError,
                 has_vad, has_dtx);
    if (has_vad) {
        const auto& vad = *state.VADChannelContext;
        const bcg729VADChannelContextStruct zero{};
        const auto& init = vad.frameCount <= Ni ? vad : zero;
        write_fields(out, init.initEfSum, init.initZCSum, init.initLSFSum, init.nbValidInitFrame,
                     vad.meanZC, vad.meanEf, vad.meanEl, vad.meanLSF, vad.frameCount, vad.updateCount);
        const auto next = vad.frameCount % N0;
        write_values(out, vad.EfBuffer, next);
        write_values(out, vad.EfBuffer + next + 1, N0 - next - 1);
        write_fields(out, vad.SVDm1, vad.SVDm2, vad.Count_inert, vad.secondStageVADSmoothingFlag,
                     vad.smoothingCounter, vad.previousFrameEf, vad.noiseContinuityCounter);
    }
    if (has_dtx) {
        const auto& dtx = *state.DTXChannelContext;
        const bcg729DTXChannelContextStruct zero{};
        const auto& sid = dtx.previousVADflag == 1 ? zero : dtx;
        // The next frame replaces the oldest autocorrelation row and corresponding scale.
        write_values(out, dtx.autocorrelationCoefficients, 6);
        write_values(out, dtx.autocorrelationCoefficientsScale, 6);
        write_fields(out, dtx.previousVADflag, sid.previousResidualEnergy, sid.previousResidualEnergyScale,
                     sid.previousDecodedLogEnergy, sid.count_fr, sid.SIDLPCoefficientAutocorrelation,
                     sid.currentSIDGain, sid.smoothedSIDGain, dtx.pseudoRandomSeed, sid.qLSPCoefficients,
                     dtx.reflectionCoefficients, dtx.decodedLogEnergy);
    }
}

void write_decoder_state(std::ofstream& out, const bcg729DecoderChannelContextStruct& state) {
    const auto& cng = *state.CNGChannelContext;
    // Serialize values and buffer-relative offsets, without addresses or struct padding.
    write_fields(out, state.previousqLSP, state.excitationVector, state.boundedAdaptativeCodebookGain,
                 state.adaptativeCodebookGain, state.fixedCodebookGain, state.reconstructedSpeech,
                 state.pseudoRandomSeed, state.CNGpseudoRandomSeed, state.lastqLSF, state.previousLCodeWord,
                 state.lastValidL0, state.previousIntPitchDelay, state.previousGainPredictionError,
                 state.residualSignalBuffer, state.scaledResidualSignalBuffer,
                 state.longTermFilteredResidualSignalBuffer,
                 state.longTermFilteredResidualSignal - state.longTermFilteredResidualSignalBuffer,
                 state.shortTermFilteredResidualSignalBuffer,
                 state.shortTermFilteredResidualSignal - state.shortTermFilteredResidualSignalBuffer,
                 state.previousAdaptativeGain, state.inputX0, state.inputX1, state.outputY2, state.outputY1,
                 state.previousFrameIsActiveFlag, cng.receivedSIDGain, cng.smoothedSIDGain,
                 cng.qLSP, cng.lastFrameEnergy);
}

void run_sequence(std::ofstream& out, std::ofstream* states, Backend engine, int count, bool vad, uint32_t seed,
                  const TraceCorpus* corpus = nullptr, std::ofstream* encoder_states = nullptr) {
    const bool decode_only = corpus && !corpus->frozen.empty();
    const std::size_t frames = !corpus ? 128 : (decode_only ? corpus->frozen.size() / count : corpus->voice.size());
    CorpusCoverage coverage;
    std::vector<Channel> channels;
    channels.reserve(count);
    for (int i = 0; i < count; ++i) channels.emplace_back(vad, seed + 7919 * i, !decode_only);
#ifdef LAB_DECODER_PERSISTENT
    std::array<LumDecodeHistory, 2> decoder_history{};
#endif
#ifdef LAB_CANDIDATE
    LuminorSoaBatch soa{};
    if (engine.soa && !decode_only) {
        soa.count = count;
        for (int i = 0; i < count; ++i) {
            soa.encoder[i] = channels[i].encoder.get();
            soa.input[i] = channels[i].pcm.data();
            soa.output[i] = channels[i].bits.data();
        }
        luminor_soa_init(&soa);
    }
#endif

    for (std::size_t frame = 0; frame < frames; ++frame) {
        std::array<uint8_t, 16> lengths{};
        if (decode_only) {
            for (int i = 0; i < count; ++i) {
                const auto& packet = corpus->frozen[frame * count + i];
                channels[i].bits = packet.bits;
                lengths[i] = packet.length;
            }
        } else {
            for (int i = 0; i < count; ++i) {
                if (corpus) {
                    const std::size_t start = frames * i / count;
                    channels[i].pcm = corpus->voice[(start + frame) % frames];
                } else {
                    channels[i].fill(static_cast<int>(frame), i);
                }
            }
#ifdef LAB_CANDIDATE
            if (engine.soa) {
                luminor_soa_encode(&soa, lengths.data());
            } else if (engine.lpc) {
                std::array<bcg729EncoderChannelContextStruct*, 16> encoders{};
                std::array<const int16_t*, 16> inputs{};
                std::array<uint8_t*, 16> outputs{};
                for (int i = 0; i < count; ++i) {
                    encoders[i] = channels[i].encoder.get();
                    inputs[i] = channels[i].pcm.data();
                    outputs[i] = channels[i].bits.data();
                }
                luminorBatchEncode(encoders.data(), inputs.data(), outputs.data(), lengths.data(), count, engine.lpc);
            } else
#endif
            {
                for (int i = 0; i < count; ++i) {
                    auto& channel = channels[i];
                    bcg729Encoder(channel.encoder.get(), channel.pcm.data(), channel.bits.data(), &lengths[i]);
                }
            }
        }
        std::array<Pcm, 16> decoded{};
#ifdef LAB_DECODER_BATCH
        std::array<LumDecodeLane, LUM_DECODE_BATCH_WIDTH> pending{};
        unsigned active = 0;
#ifdef LAB_DECODER_PERSISTENT
        std::size_t group_index = 0;
        const bool reverse_lanes = (frame / 8) % 2 != 0;
#else
        const bool reverse_lanes = frame % 2 != 0;
#endif
        const auto decode_pending = [&] {
            if (reverse_lanes) std::reverse(pending.begin(), pending.begin() + active);
            if (lum_decode_batch_uses_simd(active)) {
                ++avx2_decoder_batches;
                partial_avx2_decoder_batches += active < pending.size();
            }
#ifdef LAB_DECODER_PERSISTENT
            cached_decoder_batches += lum_decode_active_batch_cached(pending.data(), active, &decoder_history.at(group_index++));
#elif defined(LUM_POSTFILTER_SYNTHESIS_PAIRS)
            const auto coverage = lum_decode_active_batch_postfilter_coverage(pending.data(), active);
            short_term_simd_subframes += coverage.short_term;
            if (active < pending.size()) short_term_partial_simd_subframes += coverage.short_term;
#ifdef LUM_POSTFILTER_AGC_SIMD
            agc_simd_subframes += coverage.agc;
            if (active < pending.size()) agc_partial_simd_subframes += coverage.agc;
#endif
#else
            lum_decode_active_batch(pending.data(), active);
#endif
        };
#endif
        for (int i = 0; i < count; ++i) {
            const bool erased = (frame + i * 3) % 47 == 31;
            if (corpus) {
                coverage.active += lengths[i] == 10;
                coverage.sid += lengths[i] == 2;
                coverage.no_data += lengths[i] == 0;
                coverage.erased += erased;
            }
#ifdef LAB_DECODER_BATCH
            if (!erased && lengths[i] == 10) {
                pending[active++] = {channels[i].decoder.get(), channels[i].bits.data(), decoded[i].data()};
                if (active == pending.size()) {
                    decode_pending();
                    ++full_decoder_batches;
                    active = 0;
                }
                continue;
            }
#ifdef LAB_DECODER_PERSISTENT
            for (auto& history : decoder_history) history.valid = 0;
#endif
#endif
            decode_frame(channels[i].decoder.get(), channels[i].bits, lengths[i], erased, decoded[i]);
        }
#ifdef LAB_DECODER_BATCH
        if (active) decode_pending();
#endif
        for (int i = 0; i < count; ++i) {
#ifdef LAB_DECODER_BATCH
            const bool erased = (frame + i * 3) % 47 == 31;
            auto& channel = channels[i];
            Pcm expected{};
            decode_frame(channel.oracle.get(), channel.bits, lengths[i], erased, expected);
            if (decoded[i] != expected) throw std::runtime_error("Decoder PCM differs from upstream");
            check_decoder_buffers(*channel.decoder, *channel.oracle);
#endif
            write_frame(out, channels[i], lengths[i], decoded[i]);
            if (states) write_decoder_state(*states, *channels[i].decoder);
            if (encoder_states) write_encoder_state(*encoder_states, *channels[i].encoder);
        }
    }
    if (corpus) {
        std::cout << "corpus frames per channel: " << frames << '\n'
                  << "corpus active payloads: " << coverage.active << '\n'
                  << "corpus SID payloads: " << coverage.sid << '\n'
                  << "corpus no-data frames: " << coverage.no_data << '\n'
                  << "corpus erased frames: " << coverage.erased << '\n';
    }
}

constexpr int lifecycle_lanes = 8;
constexpr int lifecycle_frames = 48;

struct LifecycleCoverage {
    unsigned reopened = 0;
    unsigned reordered = 0;
    unsigned scalar_advances = 0;
    unsigned invalidations = 0;
    unsigned cache_hits = 0;
    unsigned cache_misses = 0;
};

void write_lifecycle_frame(std::ofstream& out, std::ofstream& states, Channel& channel,
                           uint8_t length, bool erased, const Pcm& decoded) {
#ifdef LAB_DECODER_BATCH
    Pcm expected{};
    decode_frame(channel.oracle.get(), channel.bits, length, erased, expected);
    if (decoded != expected) throw std::runtime_error("Lifecycle decoder PCM differs from oracle");
    check_decoder_buffers(*channel.decoder, *channel.oracle);
#else
    (void)erased;
#endif
    write_frame(out, channel, length, decoded);
    write_decoder_state(states, *channel.decoder);
}

void run_lifecycle(std::ofstream& out, std::ofstream& states, uint32_t seed, LifecycleCoverage& coverage) {
    std::vector<Channel> channels;
    channels.reserve(lifecycle_lanes);
    for (int i = 0; i < lifecycle_lanes; ++i) channels.emplace_back(false, seed + 7919 * i);
#ifdef LAB_DECODER_BATCH
    static_assert(lifecycle_lanes == LUM_DECODE_BATCH_WIDTH);
    LumDecodeHistory history{};
    std::array<int, lifecycle_lanes> order{};
    for (int i = 0; i < lifecycle_lanes; ++i) order[i] = i;
    const bool can_cache = lum_decode_batch_uses_simd(lifecycle_lanes);
#endif

    for (int frame = 0; frame < lifecycle_frames; ++frame) {
        const bool reopen = frame == 8 || frame == 32;
        const bool reorder = frame == 16 || frame == 32;
        const bool advance = frame == 24 || frame == 40;
        const int affected = frame == 8 || frame == 24 ? 1 : 5;
#ifdef LAB_DECODER_BATCH
        if ((reopen || reorder || advance) && can_cache && !history.valid)
            throw std::runtime_error("Lifecycle transition requires primed history");
#endif
        if (reopen) {
            auto& channel = channels[affected];
#ifdef LAB_DECODER_BATCH
            // Clear the cached pointers before destroying their owning context.
            history = {};
            channel.oracle.reset();
#endif
            channel.decoder.reset();
            channel.encoder.reset();
            channel = Channel(false, seed + 71 * frame);
            ++coverage.reopened;
            ++coverage.invalidations;
        }
        if (reorder) {
#ifdef LAB_DECODER_BATCH
            std::rotate(order.begin(), order.begin() + 3, order.end());
#endif
            ++coverage.reordered;
        }
        if (advance) {
            auto& channel = channels[affected];
#ifdef LAB_DECODER_BATCH
            // A scalar PLC step changes state at the same address and leaves the lane order intact.
            history.valid = 0;
#endif
            Pcm decoded{};
            decode_frame(channel.decoder.get(), channel.bits, 0, true, decoded);
            write_lifecycle_frame(out, states, channel, 0, true, decoded);
            ++coverage.scalar_advances;
            ++coverage.invalidations;
        }

        std::array<Pcm, lifecycle_lanes> decoded{};
        for (int i = 0; i < lifecycle_lanes; ++i) {
            auto& channel = channels[i];
            channel.fill(frame + 32, i);
            uint8_t length = 0;
            bcg729Encoder(channel.encoder.get(), channel.pcm.data(), channel.bits.data(), &length);
            if (length != 10) throw std::runtime_error("Lifecycle trace expects active speech");
        }
#ifdef LAB_DECODER_BATCH
        std::array<LumDecodeLane, lifecycle_lanes> lanes{};
        for (int lane = 0; lane < lifecycle_lanes; ++lane) {
            const int i = order[lane];
            lanes[lane] = {channels[i].decoder.get(), channels[i].bits.data(), decoded[i].data()};
        }
        const bool hit = lum_decode_active_batch_cached(lanes.data(), lanes.size(), &history) != 0;
        const bool expected_hit = can_cache && frame != 0 && !reopen && !reorder && !advance;
        if (hit != expected_hit || (history.valid != 0) != can_cache)
            throw std::runtime_error("Unexpected lifecycle cache transition at frame " + std::to_string(frame));
        if (can_cache) {
            if (hit) ++coverage.cache_hits;
            else ++coverage.cache_misses;
        }
#else
        for (int i = 0; i < lifecycle_lanes; ++i)
            decode_frame(channels[i].decoder.get(), channels[i].bits, 10, false, decoded[i]);
#endif
        // Write by channel ID so lane permutations can be compared against the scalar reference.
        for (int i = 0; i < lifecycle_lanes; ++i)
            write_lifecycle_frame(out, states, channels[i], 10, false, decoded[i]);
    }
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 2 && std::string(argv[1]) == "--capabilities") {
            std::cout << (has_avx2() ? "avx2\n" : "portable\n");
            return 0;
        }
        const std::string mode = argc >= 2 ? argv[1] : "";
        const bool lifecycle = mode == "--lifecycle";
        const bool voice = mode == "--pcm16le";
        const bool decode_only = mode == "--g729-trace";
        const bool real = voice || decode_only;
        const int first = voice ? 5 : (decode_only ? 4 : (lifecycle ? 2 : 1));
        const bool has_encoder_states = voice && argc == first + 4;
        const bool has_states = argc == first + 3 || has_encoder_states;
        if ((!has_states && argc != first + 2) || ((lifecycle || real) && !has_states))
            throw std::runtime_error("Usage: codec-trace BACKEND OUTPUT [DECODER_STATES]\n"
                                     "       codec-trace --lifecycle baseline OUTPUT DECODER_STATES\n"
                                     "       codec-trace --pcm16le INPUT CHANNELS active|vad BACKEND OUTPUT DECODER_STATES [ENCODER_STATES]\n"
                                     "       codec-trace --g729-trace INPUT CHANNELS BACKEND OUTPUT DECODER_STATES");
        const std::string name = argv[first];
        if (lifecycle && name != "baseline") throw std::runtime_error("Lifecycle trace requires the baseline mode");
        const Backend engine = backend(name);
        if (name.rfind("avx2-", 0) == 0 && !has_avx2()) return 77;

        int channels = 0;
        bool vad = false;
        TraceCorpus corpus;
        if (real) {
            const std::string count = argv[3];
            const auto end = count.data() + count.size();
            const auto parsed = std::from_chars(count.data(), end, channels);
            if (parsed.ec != std::errc{} || parsed.ptr != end || channels < 1 || channels > 16)
                throw std::runtime_error("Channel count must be between 1 and 16");
            if (voice) {
                const std::string vad_mode = argv[4];
                if (vad_mode != "active" && vad_mode != "vad")
                    throw std::runtime_error("PCM input mode must be active or vad");
                vad = vad_mode == "vad";
            }
            if (paths_alias(argv[2], argv[first + 1]) || paths_alias(argv[2], argv[first + 2])
                    || paths_alias(argv[first + 1], argv[first + 2]))
                throw std::runtime_error("Input, trace and state paths must be distinct");
            if (has_encoder_states && (paths_alias(argv[2], argv[first + 3])
                    || paths_alias(argv[first + 1], argv[first + 3])
                    || paths_alias(argv[first + 2], argv[first + 3])))
                throw std::runtime_error("Encoder state path must differ from input, trace and decoder state paths");
            corpus = read_corpus(argv[2], decode_only, channels);
        }

        std::ofstream out(argv[first + 1], std::ios::binary | std::ios::trunc);
        out.exceptions(std::ios::badbit | std::ios::failbit);
        std::ofstream states;
        if (has_states) {
            // Creating the trace can make a previously dangling output link resolve.
            if (real && paths_alias(argv[first + 1], argv[first + 2]))
                throw std::runtime_error("Input, trace and state paths must be distinct");
            states.exceptions(std::ios::badbit | std::ios::failbit);
            states.open(argv[first + 2], std::ios::binary | std::ios::trunc);
        }
        std::ofstream encoder_states;
        if (has_encoder_states) {
            if (paths_alias(argv[first + 1], argv[first + 3]) || paths_alias(argv[first + 2], argv[first + 3]))
                throw std::runtime_error("Encoder state path must differ from input, trace and decoder state paths");
            encoder_states.exceptions(std::ios::badbit | std::ios::failbit);
            encoder_states.open(argv[first + 3], std::ios::binary | std::ios::trunc);
        }
        luminor_set_flags(engine.search_flags);
        if (lifecycle) {
            LifecycleCoverage coverage;
            for (uint32_t seed : {2317U, 123509U}) run_lifecycle(out, states, seed, coverage);
            std::cout << "lifecycle reopened channels: " << coverage.reopened << '\n'
                      << "lifecycle reordered batches: " << coverage.reordered << '\n'
                      << "lifecycle scalar advances: " << coverage.scalar_advances << '\n'
                      << "lifecycle explicit invalidations: " << coverage.invalidations << '\n'
                      << "lifecycle cached history hits: " << coverage.cache_hits << '\n'
                      << "lifecycle cached history misses: " << coverage.cache_misses << '\n';
        } else if (real) {
            run_sequence(out, &states, engine, channels, vad, 2317U, &corpus,
                         has_encoder_states ? &encoder_states : nullptr);
        } else {
            for (uint32_t seed : {2317U, 123509U}) {
                for (bool vad : {false, true}) {
                    for (int count : {1, 4, 8, 13, 16})
                        run_sequence(out, has_states ? &states : nullptr, engine, count, vad, seed);
                }
            }
        }
        out.close();
        if (has_states) states.close();
        if (has_encoder_states) encoder_states.close();
#ifdef LAB_DECODER_BATCH
        std::cout << "full decoder batches: " << full_decoder_batches << '\n';
        std::cout << "decoder AVX2 batches: " << avx2_decoder_batches << '\n';
        std::cout << "decoder partial AVX2 batches: " << partial_avx2_decoder_batches << '\n';
        std::cout << "decoder states checked: " << checked_decoder_states << '\n';
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
        std::cout << "postfilter short-term AVX2 subframe batches: " << short_term_simd_subframes << '\n';
        std::cout << "postfilter short-term partial AVX2 subframe batches: " << short_term_partial_simd_subframes << '\n';
#ifdef LUM_POSTFILTER_AGC_SIMD
        std::cout << "postfilter AGC AVX2 subframe batches: " << agc_simd_subframes << '\n';
        std::cout << "postfilter AGC partial AVX2 subframe batches: " << agc_partial_simd_subframes << '\n';
#endif
#endif
#ifdef LAB_DECODER_PERSISTENT
        std::cout << "decoder cached history hits: " << cached_decoder_batches << '\n';
#endif
#endif
        return 0;
    } catch (const std::exception& failure) {
        std::cerr << failure.what() << '\n';
        return 1;
    }
}
