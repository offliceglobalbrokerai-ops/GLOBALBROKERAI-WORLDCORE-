from worldcore.kernel_product.service import KernelProduct

def test_kernel_product_reports_existing_components(tmp_path):
    (tmp_path / "runtime.py").write_text("# runtime", encoding="utf-8")
    report = KernelProduct(tmp_path).status()
    assert report["product"] == "GLOBALBROKERAI Kernel Core"
    assert report["components_expected"] == 8
    assert report["components_present"] == 1
    assert report["status"] == "incomplete"
    assert report["execution_enabled"] is False
    assert report["sandbox_verified"] is False

def test_kernel_product_does_not_execute_components(tmp_path):
    report = KernelProduct(tmp_path).status()
    assert all(not item["present"] for item in report["components"])
    assert report["execution_enabled"] is False
