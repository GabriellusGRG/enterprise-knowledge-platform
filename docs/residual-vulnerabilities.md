# Residual findings in the application image

**30 November 2026.** Checksum-verified Trivy 0.76.2 returned 56 High package/advisory matches, 13 distinct CVEs and zero Critical findings. The Debian Security Tracker confirmed that Trixie still lists the affected source packages as vulnerable. The scanner reported no fixed package version in this image's release. Debian tracks priority and remediation by source package, which can differ from scanner severity and counts.

The exposure assessment is limited to the supplied Compose profile with generated inputs, trusted operators and the original dependency boundaries. The application services run as an unprivileged user, with a read-only root, all capabilities dropped, a memory ceiling and `no-new-privileges`. They expose the HTTP interface on loopback and have no host mount or Docker socket. Exposure was checked through installed package and executable inspection and review of the running commands and supported input paths.

| Finding | Installed Debian group and affected component | Update or mitigation | Effective lab exposure and residual risk |
| --- | --- | --- | --- |
| [CVE-2025-69720](https://security-tracker.debian.org/tracker/CVE-2025-69720) | ncurses group, terminal capability inspection via `infocmp` | No Trixie fix. Debian unstable records a fix at 6.6+20251231-1. Keep terminal database inspection outside application work. | The workload does not invoke `infocmp` on supplied data. **Low.** |
| [CVE-2026-107494](https://security-tracker.debian.org/tracker/CVE-2026-107494) | OpenSSL group, memory growth in QUIC connection handling | Trixie fix postponed. Use the documented HTTP/TCP paths and retain the memory ceiling. | No configured QUIC connection path in the application workload. **Low.** |
| [CVE-2026-119373](https://security-tracker.debian.org/tracker/CVE-2026-119373) | `libsqlite3-0`, FTS5 merge logic | No Trixie fix. SQLite 3.54.0 includes the upstream fix. Debian unstable records 3.54.1-1. Retain PostgreSQL search. | SQLite can load in Python, while the application uses PostgreSQL and has no SQLite FTS5 input path. **Low.** |
| [CVE-2026-119374](https://security-tracker.debian.org/tracker/CVE-2026-119374) | `libsqlite3-0`, FTS5 secure deletion with a corrupt index | No Trixie fix. SQLite 3.54.0 includes the upstream fix. Debian unstable records 3.54.1-1. Keep SQLite files out of import and restore. | The lab reads generated source documents and restores PostgreSQL dumps and S3 objects. It has no SQLite index deletion path. **Low.** |
| [CVE-2026-119379](https://security-tracker.debian.org/tracker/CVE-2026-119379) | `libsqlite3-0`, SQLite session changesets | No Trixie fix. SQLite 3.54.0 includes the upstream fix. Debian unstable records 3.54.1-1. Keep SQLite changesets outside the supported input. | The application exposes no SQLite session or changeset API. **Low.** |
| [CVE-2026-124709](https://security-tracker.debian.org/tracker/CVE-2026-124709) | OpenSSL group, memory growth in QUIC server handling | Trixie fix postponed. Retain loopback over TCP. | The configured frontend server has no QUIC listener. **Low.** |
| [CVE-2026-16742](https://security-tracker.debian.org/tracker/CVE-2026-16742) | systemd group, the `systemd-homed` service | No Trixie fix. Debian unstable records 261.2-1. Keep host login and home management outside the container. | The application does not contain or run the affected service. **Low.** |
| [CVE-2026-54369](https://security-tracker.debian.org/tracker/CVE-2026-54369) | `libacl1`, pathname-based ACL operations | No Trixie fix. Debian unstable records 2.4.0-1. Retain the unprivileged profile and keep ACL changes away from inputs. | No privileged ACL administration on application paths. **Low.** |
| [CVE-2026-76642](https://security-tracker.debian.org/tracker/CVE-2026-76642) | util-linux group, mount-helper cleanup and post-mount hooks | No Trixie fix. Debian unstable records 2.42.3-1. Retain the capability restrictions and runtime-managed mounts. | Mount binaries are present. The workload does not use privileged mount hooks. **Low under the supplied isolation.** |
| [CVE-2026-78408](https://security-tracker.debian.org/tracker/CVE-2026-78408) | util-linux group, privileged `nsenter` cgroup handling | No Trixie fix. Debian unstable records 2.42.4-1. Keep namespace and cgroup administration outside the workload. | The application has no privileged namespace-entry operation. **Low under the supplied isolation.** |
| [CVE-2026-78409](https://security-tracker.debian.org/tracker/CVE-2026-78409) | util-linux group, delegated subdirectory mounts | Debian continues to list Trixie as vulnerable. Debian unstable records 2.42.4-1. Keep delegated mounts outside the workload. | There is no authorized `fstab` mount for the application user. **Low under the supplied isolation.** |
| [CVE-2026-78410](https://security-tracker.debian.org/tracker/CVE-2026-78410) | util-linux group, privileged restricted bind mounts | No Trixie fix. Debian unstable records 2.42.3-1. Retain privilege and host-mount restrictions. | The application neither issues privileged bind mounts nor accepts mount paths. **Low under the supplied isolation.** |
| [CVE-2026-9538](https://security-tracker.debian.org/tracker/CVE-2026-9538) | Perl group, Archive::Tar before 3.10 | Trixie fix postponed. Debian unstable records 5.42.3-1. Exclude user tar imports and keep the memory ceiling. | Perl is installed. Supported import and recovery do not pass supplied tar input to Archive::Tar. **Low with generated input and trusted recovery bundles.** |

**Binary package matches reported by Trivy**

- ncurses 6.5+20250216-2 · `ncurses-bin`, `ncurses-base`, `libncursesw6`, `libtinfo6`.
- OpenSSL 3.5.9-1~deb13u1 · `openssl`, `libssl3t64`, `openssl-provider-legacy`.
- SQLite 3.46.1-7+deb13u2 · `libsqlite3-0`.
- systemd 257.13-1~deb13u1 · `libsystemd0`, `libudev1`.
- ACL 2.3.2-2+b1 · `libacl1`.
- util-linux 1:2.41.5-0+deb13u1 · `bsdutils`, `libblkid1`, `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `mount`, `util-linux`. The ninth binary is `login` 1:4.16.0-2+really2.41.5-0+deb13u1. These nine binaries account for 36 matches across four CVEs.
- Perl 5.40.1-6+deb13u1 · `perl`, `perl-base`, `perl-modules-5.40`, `libperl5.40`.

## Base image decision

Keep the tested digest-pinned Trixie image for this laboratory. Bookworm removes some affected component paths, retains other advisories and defaults to the PostgreSQL 15 client. It would need an additional PostgreSQL 17 client source to keep backup compatibility. Alpine would change libc and package/wheel compatibility and require a new acceptance and recovery cycle for the application. PostgreSQL and S3 already use their separately validated Alpine images. The reviewed exposure for the supplied lab does not justify either migration or mixing stable and unstable Debian packages.

Reassess when stable updates become available or before expanding the network, mount or input boundaries. The publication scope is source code and static files. Keep the image for local laboratory use. [Threat model](security.md) · [Verification evidence](test-evidence.md)
