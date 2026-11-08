# whisper.cpp HTTP server (CPU). Speech-to-text for the voice input, English model.
FROM debian:bookworm-slim AS build
ARG WHISPER_CPP_VERSION=v1.7.6
RUN apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=5 update && apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=5 install -y --no-install-recommends git cmake build-essential ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch ${WHISPER_CPP_VERSION} https://github.com/ggml-org/whisper.cpp /src
WORKDIR /src
RUN cmake -B build -DCMAKE_BUILD_TYPE=Release -DWHISPER_BUILD_TESTS=OFF -DBUILD_SHARED_LIBS=OFF \
    && cmake --build build --target whisper-server -j"$(nproc)"

FROM debian:bookworm-slim
RUN apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=5 update && apt-get -o Acquire::ForceIPv4=true -o Acquire::Retries=5 install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 whisper
COPY --from=build /src/build/bin/whisper-server /usr/local/bin/whisper-server
USER whisper
EXPOSE 8080
ENTRYPOINT ["whisper-server"]
