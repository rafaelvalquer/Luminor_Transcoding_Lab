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
#include <cstdint>
#include <fstream>
#include <iostream>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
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

    Channel(bool vad, uint32_t seed)
        : encoder(initBcg729EncoderChannel(vad), closeBcg729EncoderChannel), random(seed) {
        if (!encoder || !decoder) throw std::runtime_error("Codec allocation failed");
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

void run_sequence(std::ofstream& out, std::ofstream* states, Backend engine, int count, bool vad, uint32_t seed) {
    std::vector<Channel> channels;
    channels.reserve(count);
    for (int i = 0; i < count; ++i) channels.emplace_back(vad, seed + 7919 * i);
#ifdef LAB_DECODER_PERSISTENT
    std::array<LumDecodeHistory, 2> decoder_history{};
#endif
#ifdef LAB_CANDIDATE
    LuminorSoaBatch soa{};
    if (engine.soa) {
        soa.count = count;
        for (int i = 0; i < count; ++i) {
            soa.encoder[i] = channels[i].encoder.get();
            soa.input[i] = channels[i].pcm.data();
            soa.output[i] = channels[i].bits.data();
        }
        luminor_soa_init(&soa);
    }
#endif

    for (int frame = 0; frame < 128; ++frame) {
        std::array<uint8_t, 16> lengths{};
        for (int i = 0; i < count; ++i) channels[i].fill(frame, i);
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
        }
    }
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 2 && std::string(argv[1]) == "--capabilities") {
            std::cout << (has_avx2() ? "avx2\n" : "portable\n");
            return 0;
        }
        if (argc != 3 && argc != 4) throw std::runtime_error("Usage: codec-trace BACKEND OUTPUT [DECODER_STATES]");
        const std::string name = argv[1];
        const Backend engine = backend(name);
        if (name.rfind("avx2-", 0) == 0 && !has_avx2()) return 77;

        std::ofstream out(argv[2], std::ios::binary | std::ios::trunc);
        out.exceptions(std::ios::badbit | std::ios::failbit);
        std::ofstream states;
        if (argc == 4) {
            states.exceptions(std::ios::badbit | std::ios::failbit);
            states.open(argv[3], std::ios::binary | std::ios::trunc);
        }
        luminor_set_flags(engine.search_flags);
        for (uint32_t seed : {2317U, 123509U}) {
            for (bool vad : {false, true}) {
                for (int count : {1, 4, 8, 13, 16})
                    run_sequence(out, argc == 4 ? &states : nullptr, engine, count, vad, seed);
            }
        }
        out.close();
        if (argc == 4) states.close();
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
