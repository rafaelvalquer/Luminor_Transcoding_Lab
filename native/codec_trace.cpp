extern "C" {
#include <bcg729/decoder.h>
#include <bcg729/encoder.h>
}

#include "luminor_runtime.h"
#include "cpu.hpp"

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

struct Channel {
    Encoder encoder;
    Decoder decoder{initBcg729DecoderChannel(), closeBcg729DecoderChannel};
    std::mt19937 random;
    Pcm pcm{};
    Bitstream bits{};

    Channel(bool vad, uint32_t seed)
        : encoder(initBcg729EncoderChannel(vad), closeBcg729EncoderChannel), random(seed) {
        if (!encoder || !decoder) throw std::runtime_error("Codec allocation failed");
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

void write_frame(std::ofstream& out, Channel& channel, uint8_t len, bool erased) {
    if (len != 0 && len != 2 && len != 10) throw std::runtime_error("Invalid G.729 frame length");
    out.put(static_cast<char>(len));
    out.write(reinterpret_cast<const char*>(channel.bits.data()), len);

    Pcm decoded{};
    const auto* payload = erased || len == 0 ? nullptr : channel.bits.data();
    bcg729Decoder(channel.decoder.get(), payload, payload ? len : 0, erased, len < 10, 0, decoded.data());
    for (int16_t sample : decoded) {
        const auto bits = static_cast<uint16_t>(sample);
        out.put(static_cast<char>(bits & 255));
        out.put(static_cast<char>(bits >> 8));
    }
}

void run_sequence(std::ofstream& out, Backend engine, int count, bool vad, uint32_t seed) {
    std::vector<Channel> channels;
    channels.reserve(count);
    for (int i = 0; i < count; ++i) channels.emplace_back(vad, seed + 7919 * i);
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
        for (int i = 0; i < count; ++i) {
            const bool erased = (frame + i * 3) % 47 == 31;
            write_frame(out, channels[i], lengths[i], erased);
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
        if (argc != 3) throw std::runtime_error("Usage: codec-trace BACKEND OUTPUT");
        const std::string name = argv[1];
        const Backend engine = backend(name);
        if (name.rfind("avx2-", 0) == 0 && !has_avx2()) return 77;

        std::ofstream out(argv[2], std::ios::binary | std::ios::trunc);
        out.exceptions(std::ios::badbit | std::ios::failbit);
        luminor_set_flags(engine.search_flags);
        for (uint32_t seed : {2317U, 123509U}) {
            for (bool vad : {false, true}) {
                for (int count : {1, 4, 8, 13, 16}) run_sequence(out, engine, count, vad, seed);
            }
        }
        out.close();
        return 0;
    } catch (const std::exception& failure) {
        std::cerr << failure.what() << '\n';
        return 1;
    }
}
