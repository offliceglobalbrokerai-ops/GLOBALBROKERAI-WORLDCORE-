"""Tests for read-only Linux runtime enforcement verification."""
from pathlib import Path

import pytest

from worldcore.kernel.cgroup_v2 import CgroupV2Limits
from worldcore.kernel.linux_runtime_verifier import (
    LinuxRuntimeVerificationError,
    LinuxRuntimeVerifier,
)


def make_fixture(tmp_path: Path):
    proc = tmp_path / "proc"
    target = proc / "4242"
    host_ns = proc / "self" / "ns"
    target_ns = target / "ns"
    host_ns.mkdir(parents=True)
    target_ns.mkdir(parents=True)
    for name in LinuxRuntimeVerifier.REQUIRED_NAMESPACES:
        (host_ns / name).write_text("host")
        (target_ns / name).write_text("target")

    (target / "stat").write_text("4242 (plugin process) S " + " ".join(
        ["0"] * 19 + ["12345"]
    ) + "\n")
    (target / "status").write_text(
        "Name:\tplugin\nNoNewPrivs:\t1\nSeccomp:\t2\n"
    )
    (target / "cgroup").write_text("0::/worldcore-test\n")
    (target / "mountinfo").write_text(
        "1 0 0:1 / / ro,relatime - ext4 /dev/root ro\n"
    )

    cgroup_root = tmp_path / "cgroup"
    group = cgroup_root / "worldcore-test"
    group.mkdir(parents=True)
    (group / "cgroup.procs").write_text("4242\n")
    limits = CgroupV2Limits(
        cpu_quota_us=50000,
        cpu_period_us=100000,
        memory_max_bytes=134217728,
        pids_max=32,
    )
    (group / "cpu.max").write_text("50000 100000")
    (group / "memory.max").write_text("134217728")
    (group / "pids.max").write_text("32")
    verifier = LinuxRuntimeVerifier(proc_root=proc, cgroup_root=cgroup_root)
    return verifier, limits, target


def test_verifies_kernel_exposed_runtime_controls_and_fingerprints_report(tmp_path):
    verifier, limits, _ = make_fixture(tmp_path)
    report = verifier.verify(
        4242, expected_cgroup_relative_path="/worldcore-test", limits=limits
    )

    assert report["verified"] is True
    assert report["status"] == "verified"
    assert report["blockers"] == []
    assert len(report["report_sha256"]) == 64
    assert report["process_start_time_ticks"] == "12345"
    assert report["generated_at"]


def test_blocks_when_seccomp_is_not_in_filter_mode(tmp_path):
    verifier, limits, target = make_fixture(tmp_path)
    (target / "status").write_text("Name:\tplugin\nNoNewPrivs:\t1\nSeccomp:\t0\n")

    report = verifier.verify(
        4242, expected_cgroup_relative_path="/worldcore-test", limits=limits
    )

    assert report["verified"] is False
    assert "seccomp_filter_mode" in report["blockers"]


def test_blocks_when_cgroup_limit_differs(tmp_path):
    verifier, limits, _ = make_fixture(tmp_path)
    (tmp_path / "cgroup" / "worldcore-test" / "memory.max").write_text("999999")

    report = verifier.verify(
        4242, expected_cgroup_relative_path="/worldcore-test", limits=limits
    )

    assert report["verified"] is False
    assert "cgroup_memory_max_matches" in report["blockers"]


def test_blocks_when_root_mount_is_writable(tmp_path):
    verifier, limits, target = make_fixture(tmp_path)
    (target / "mountinfo").write_text(
        "1 0 0:1 / / rw,relatime - ext4 /dev/root rw\n"
    )

    report = verifier.verify(
        4242, expected_cgroup_relative_path="/worldcore-test", limits=limits
    )

    assert report["verified"] is False
    assert "root_filesystem_read_only" in report["blockers"]


def test_verify_or_raise_fails_closed(tmp_path):
    verifier, limits, target = make_fixture(tmp_path)
    (target / "status").write_text("Name:\tplugin\nNoNewPrivs:\t0\nSeccomp:\t0\n")

    with pytest.raises(LinuxRuntimeVerificationError, match="runtime verification blocked"):
        verifier.verify_or_raise(
            4242, expected_cgroup_relative_path="/worldcore-test", limits=limits
        )


@pytest.mark.parametrize("pid", [0, -1, True, "4242"])
def test_rejects_invalid_pid(tmp_path, pid):
    verifier, limits, _ = make_fixture(tmp_path)
    with pytest.raises(ValueError, match="pid"):
        verifier.verify(
            pid, expected_cgroup_relative_path="/worldcore-test", limits=limits
        )


def test_rejects_cgroup_path_traversal(tmp_path):
    verifier, limits, _ = make_fixture(tmp_path)
    with pytest.raises(ValueError, match="safe absolute"):
        verifier.verify(
            4242, expected_cgroup_relative_path="/../outside", limits=limits
        )


def test_rejects_missing_process_identity(tmp_path):
    verifier, limits, target = make_fixture(tmp_path)
    (target / "stat").unlink()
    with pytest.raises(LinuxRuntimeVerificationError, match="process identity"):
        verifier.verify(
            4242, expected_cgroup_relative_path="/worldcore-test", limits=limits
        )
