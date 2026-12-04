FROM luminor-transcoding-lab:debian13

RUN apt-get update \
    && apt-get install -y --no-install-recommends rtpengine-daemon binutils \
    && rm -rf /var/lib/apt/lists/*
