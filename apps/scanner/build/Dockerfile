# GTC Gate APK build environment (VERIFIER_APP.md §9). Everything Android lives here, not on the host:
# JDK 17 + Android SDK command-line tools in the image; SDK packages and the Gradle cache in named volumes
# (gtc-gate-sdk, gtc-gate-gradle) so they download once. Delete with: docker volume rm gtc-gate-sdk gtc-gate-gradle
FROM node:22-bookworm-slim
ARG UID=1000
ARG GID=1000
# cmdline-tools 19.0: the classic sdkmanager (24.0 replaces it with a separately downloaded "Android CLI")
ARG CMDLINE_TOOLS=commandlinetools-linux-13114758_latest.zip
ARG CMDLINE_TOOLS_SHA1=5fdcc763663eefb86a5b8879697aa6088b041e70
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jdk-headless unzip curl ca-certificates git \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSLo /tmp/clt.zip "https://dl.google.com/android/repository/${CMDLINE_TOOLS}" \
 && echo "${CMDLINE_TOOLS_SHA1}  /tmp/clt.zip" | sha1sum -c \
 && mkdir -p /opt/android-cmdline-tools && unzip -q /tmp/clt.zip -d /opt/android-cmdline-tools && rm /tmp/clt.zip
# Mount points owned by the host user: new named volumes copy this ownership.
RUN mkdir -p /android-sdk /cache/gradle /home/builder && chown -R ${UID}:${GID} /android-sdk /cache /home/builder
ENV ANDROID_HOME=/android-sdk \
    GRADLE_USER_HOME=/cache/gradle \
    HOME=/home/builder \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    PATH=/opt/android-cmdline-tools/cmdline-tools/bin:/android-sdk/platform-tools:$PATH
USER ${UID}:${GID}
