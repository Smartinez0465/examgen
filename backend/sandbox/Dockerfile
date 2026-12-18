# x86-64 gcc sandbox for verifying generated C/asm answers.
# Runtime lockdown (no network, read-only fs, memory/pid limits) is applied by app/verify.py.
FROM gcc:14
RUN useradd --create-home sandbox
USER sandbox
WORKDIR /tmp
