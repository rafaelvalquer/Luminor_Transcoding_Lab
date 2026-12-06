ARG RTPENGINE_BASE=luminor-transcoding-lab:rtpengine-v061
FROM ${RTPENGINE_BASE}

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-pylibsrtp=0.12.0-1 \
    && rm -rf /var/lib/apt/lists/*
