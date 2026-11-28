# ThingsDB built from source, so it also runs on arm64 (the official image is amd64 only).
FROM alpine:3.20 AS builder
ARG THINGSDB_VERSION=v1.11.1
RUN apk add --no-cache git gcc g++ make cmake libuv-dev musl-dev pcre2-dev yajl-dev curl-dev util-linux-dev linux-headers
WORKDIR /tmp
RUN git clone --depth 1 --branch ${THINGSDB_VERSION} --recurse-submodules --shallow-submodules https://github.com/thingsdb/ThingsDB.git thingsdb
WORKDIR /tmp/thingsdb
RUN cmake -DCMAKE_BUILD_TYPE=Release . && make -j"$(nproc)"

FROM alpine:3.20
RUN apk add --no-cache pcre2 libuv yajl libcurl tzdata util-linux && mkdir -p /data /modules
COPY --from=builder /tmp/thingsdb/thingsdb /usr/local/bin/thingsdb
ENV THINGSDB_BIND_CLIENT_ADDR=0.0.0.0 \
    THINGSDB_BIND_NODE_ADDR=0.0.0.0 \
    THINGSDB_HTTP_API_PORT=9210 \
    THINGSDB_HTTP_STATUS_PORT=8080 \
    THINGSDB_MODULES_PATH=/modules \
    THINGSDB_STORAGE_PATH=/data
EXPOSE 9200 9210 8080
VOLUME ["/data"]
ENTRYPOINT ["/usr/local/bin/thingsdb"]
CMD ["--init"]
