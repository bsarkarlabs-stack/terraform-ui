# syntax is BuildKit's built-in frontend (no remote frontend image is pulled).
# Offline SBE validator: terraform, tflint + AWS ruleset, trivy, AWS provider mirror.
# Every input is pinned by sha256. Sources are listed in README.md.
FROM hashicorp/terraform:1.17.3@sha256:6d6999dfef9c3b8c2e2b34bd13cd8c5f856b17565933d505c62add4893891a0f AS terraform
FROM ghcr.io/terraform-linters/tflint:v0.66.0@sha256:65b9944a9274c4989492c1d79998c2801664bf8a55fddb4bd3a9e6d73a006ddc AS tflint
FROM aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36 AS trivy

FROM alpine:3.23@sha256:469c9ea410b9215eaee7976ba6c0639039b444be8e5d638f7abbada189971eb2 AS fetch
ADD --checksum=sha256:1589a2266af699cbd5d80737a0fe02e54ec9cf2ca54e7e00ac51c7359056f274 \
    https://releases.hashicorp.com/terraform-provider-aws/5.100.0/terraform-provider-aws_5.100.0_linux_amd64.zip /dl/aws.zip
ADD --checksum=sha256:cdd433fdbc0929e7b9f9709dd9e72237fdfe1fc235674445c284b1e4b94a5c26 \
    https://github.com/terraform-linters/tflint-ruleset-aws/releases/download/v0.50.0/tflint-ruleset-aws_linux_amd64.zip /dl/ruleset.zip
# Unpacked mirror layout, so init links to the read-only copy instead of unpacking into RAM.
RUN mkdir -p /out/mirror/registry.terraform.io/hashicorp/aws/5.100.0/linux_amd64 /out/tflint-plugins \
 && unzip -q /dl/aws.zip -d /out/mirror/registry.terraform.io/hashicorp/aws/5.100.0/linux_amd64 \
 && unzip -q /dl/ruleset.zip -d /out/tflint-plugins \
 && chmod -R a-w,a+rX /out

FROM alpine:3.23@sha256:469c9ea410b9215eaee7976ba6c0639039b444be8e5d638f7abbada189971eb2
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY --from=tflint /usr/local/bin/tflint /usr/local/bin/tflint
COPY --from=trivy /usr/local/bin/trivy /usr/local/bin/trivy
COPY --from=fetch /out/ /opt/
COPY --chmod=0555 check.sh /usr/local/bin/sbe-check
COPY --chmod=0555 worker.sh /usr/local/bin/sbe-worker
# Globbed so the image can be built once to generate the lock file; sbe-check fails without it.
COPY --chmod=0555 terraform.lock.hc[l] empty.conf /opt/validator/
# Approved provider list, and the preparation one-shot that fills the provider-mirror volume (network, no customer
# input). The volume is mounted at /mirror at run time; /mirror is owned by the validator user so a new volume starts
# writable for the preparation and read-only for the validator (which mounts it :ro).
COPY --chmod=0444 provider-manifest.txt /opt/validator/
COPY --chmod=0555 sbe-prep-mirror.sh /usr/local/bin/sbe-prep-mirror
RUN mkdir -p /mirror && chown 10001:10001 /mirror
ENV HOME=/tmp CHECKPOINT_DISABLE=1 TF_IN_AUTOMATION=1 TFLINT_PLUGIN_DIR=/opt/tflint-plugins
USER 10001:10001
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/sbe-check"]
