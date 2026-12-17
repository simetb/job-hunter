# Tools to build the installers from any system and without data from the machine.
FROM debian:13-slim AS debian
RUN apt-get update && apt-get install -y --no-install-recommends nsis && rm -rf /var/lib/apt/lists/*

FROM archlinux:latest AS arch
RUN pacman -Syu --noconfirm --needed fakeroot binutils debugedit && pacman -Scc --noconfirm
