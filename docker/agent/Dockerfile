# Agent image: Hermes runtime + the OSINT workspace + the FastAPI backend.
#
# Base is the official, pre-built Hermes image rather than a source install.
# Reasons, measured on the build host:
#   - the upstream installer compiles a Python toolchain, a Node toolchain,
#     pnpm and the TUI/web bundles; a trial run was still installing node
#     dependencies after ten minutes;
#   - the official image is 4.67 GB and already contains all of that, plus an
#     s6 supervision tree;
#   - installing it again inside this Dockerfile would duplicate 2-3 GB and add
#     ten minutes to every rebuild.
#
# The 4.67 GB is inherited, not added to. This layer adds the workspace, two
# Python virtual environments and tor.
FROM nousresearch/hermes-agent:latest

# Everything the official image lacks for this application:
#   tor, obfs4proxy - the dark-web collection engine
#   procps          - the backend's Stop button inspects /proc for turn workers
#   tini            - PID 1 that reaps zombies and forwards signals, because
#                     this image overrides s6 as the entrypoint (see below)
#   locales         - the report tooling expects UTF-8
RUN apt-get -o Acquire::Retries=3 update && \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
        tor obfs4proxy procps tini locales && \
    rm -rf /var/lib/apt/lists/* && \
    sed -i 's/^# *en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen 2>/dev/null || true; \
    locale-gen 2>/dev/null || true

ENV LANG=C.UTF-8 LC_ALL=C.UTF-8

# The workspace. Copied in at build time; the case tree, logs and event feed are
# volumes at run time, so a rebuild never touches the intelligence product.
WORKDIR /opt/osint-intelligence
COPY . /opt/osint-intelligence/

# The official image runs the agent as the unprivileged `hermes` user, and the
# backend must spawn `hermes -z` as that same user or the agent cannot write to
# its own profile. So the workspace belongs to hermes, not root.
RUN chown -R hermes:hermes /opt/osint-intelligence

# Backend environment, built with the image's own Python (3.14.9). Verified:
# fastapi 0.165.0, uvicorn 0.54.0 and pydantic 2.14.4 all install and import on
# 3.14, so the pins from dashboard/backend/requirements.txt carry over unchanged.
RUN /opt/hermes/.venv/bin/python -m venv /opt/osint-intelligence/dashboard/backend/venv && \
    /opt/osint-intelligence/dashboard/backend/venv/bin/pip install -q --upgrade pip && \
    /opt/osint-intelligence/dashboard/backend/venv/bin/pip install -q \
        -r /opt/osint-intelligence/dashboard/backend/requirements.txt && \
    chown -R hermes:hermes /opt/osint-intelligence/dashboard/backend/venv

# Dark-web engine environment. Optional at run time: without a Tor circuit the
# engine reports the capability as unavailable rather than failing.
RUN /opt/hermes/.venv/bin/python -m venv /opt/osint-intelligence/tools/onionclaw/venv && \
    /opt/osint-intelligence/tools/onionclaw/venv/bin/pip install -q --upgrade pip && \
    /opt/osint-intelligence/tools/onionclaw/venv/bin/pip install -q \
        -r /opt/osint-intelligence/tools/onionclaw/vendor/requirements.txt && \
    chown -R hermes:hermes /opt/osint-intelligence/tools/onionclaw/venv

COPY docker/agent/entrypoint.sh /usr/local/bin/osint-entrypoint.sh
RUN chmod +x /usr/local/bin/osint-entrypoint.sh

# The base image's entrypoint boots an s6 tree whose main program is the Hermes
# TUI. This application needs a different main program, so the entrypoint is
# replaced. tini stands in for s6 as PID 1: the two things s6 was providing
# here, zombie reaping and signal forwarding, are the two things tini provides.
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/osint-entrypoint.sh"]
CMD []

# 8000 backend (proxied by the web container), 8787 report screen
EXPOSE 8000 8787
